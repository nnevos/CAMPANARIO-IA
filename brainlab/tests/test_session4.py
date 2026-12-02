"""Sessao 4 (DETERMINISTICO/SIMULADO): importacao com progresso/cancelamento/OCR sob demanda, base atomica e
concorrente, perguntas bloqueadas ate o documento estar disponivel, atividade ao vivo, cancelamento do laco,
benchmark persistente (parcial, cancelado, interrompido), historico e downloads. Nenhum modelo real e usado."""
from __future__ import annotations

import io
import json
import sys
import threading
import time
import types
import zipfile
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402

from campanario_lab.cognition import ingest  # noqa: E402
from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402


def _pdf_with_blank_page(path: Path, pages: int = 3, blank: int = 2) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(1, pages + 1):
        if i != blank:
            c.drawString(72, 750, f"Pagina {i}: o farol de Aldebaran opera com lentes de quartzo e mapas antigos.")
        c.showPage()
    c.save()
    return path


def _wait(c, job, limit=30.0):
    t = time.time()
    while time.time() - t < limit:
        j = c.get(f"/api/jobs/{job}").json()
        if j["done"]:
            return j
        time.sleep(0.05)
    raise AssertionError("job nao terminou")


# ------------------------------------------------------------------ ingestao
def test_pdf_progresso_e_aviso_de_pagina_sem_texto(tmp_path):
    pdf = _pdf_with_blank_page(tmp_path / "a.pdf")
    seen = []
    doc = ingest.parse_file(pdf, prefer_docling=False, progress=lambda s, f, d: seen.append((s, f, d)))
    assert seen[0][0] == "analisando camada de texto" and seen[-1][1] == 1.0
    assert doc.stats["pages"] == 3 and doc.stats["pages_without_text"] == 1
    assert any("sem camada de texto" in w for w in doc.warnings)
    assert any("Aldebaran" in b.text for b in doc.blocks)


def test_pdf_cancelamento(tmp_path):
    pdf = _pdf_with_blank_page(tmp_path / "a.pdf")
    ev = threading.Event()
    ev.set()
    with pytest.raises(ingest.ImportCancelled):
        ingest.parse_file(pdf, prefer_docling=False, cancel=ev)


def test_ocr_so_nos_lotes_com_pagina_sem_texto(tmp_path, monkeypatch):
    """Docling simulado: verifica a POLITICA (OCR apenas onde falta camada de texto), nao a qualidade do OCR."""
    pdf = _pdf_with_blank_page(tmp_path / "b.pdf", pages=12, blank=10)   # lotes 1-8 (texto) e 9-12 (com branca)
    calls = []

    class FakeDoc:
        def iterate_items(self):
            return iter([])

    class FakeConv:
        def __init__(self, ocr):
            self.ocr = ocr

        def convert(self, path, page_range, raises_on_error):
            calls.append((page_range, self.ocr))
            return types.SimpleNamespace(status="ConversionStatus.SUCCESS", document=FakeDoc())

    monkeypatch.setitem(sys.modules, "docling", types.ModuleType("docling"))
    monkeypatch.setattr(ingest, "_docling_converter", lambda ocr: FakeConv(ocr))
    doc = ingest.parse_file(pdf, prefer_docling=True)
    assert calls == [((1, 8), False), ((9, 12), True)]
    assert doc.stats["ocr_pages"] == 1 and doc.engine == "docling+docling+ocr"


# ------------------------------------------------------------------ base
def test_gravacao_atomica_sem_documento_pela_metade(tmp_path, monkeypatch):
    import make_fixtures
    import pandas as pd

    make_fixtures.main(str(tmp_path / "fx"))
    s = KnowledgeStore(tmp_path / "k.sqlite3")
    calls = {"n": 0}
    orig = pd.DataFrame.to_csv

    def flaky(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disco cheio (simulado)")
        return orig(self, *a, **k)

    monkeypatch.setattr(pd.DataFrame, "to_csv", flaky)
    with pytest.raises(OSError):
        s.add_file(tmp_path / "fx" / "vendas_2025.xlsx")
    assert s.documents() == [] and s.tables() == []
    assert not list(s.tables_dir.glob("*.csv"))         # nenhum CSV orfao
    monkeypatch.setattr(pd.DataFrame, "to_csv", orig)
    assert s.add_file(tmp_path / "fx" / "vendas_2025.xlsx")["status"] == "indexado"
    # falha depois de gravar parte das tabelas (PDF com 2 tabelas): nada fica pela metade
    calls["n"] = 0

    def flaky2(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disco cheio (simulado)")
        return orig(self, *a, **k)
    monkeypatch.setattr(pd.DataFrame, "to_csv", flaky2)
    before = set(s.tables_dir.glob("*.csv"))
    with pytest.raises(OSError):
        s.add_file(tmp_path / "fx" / "manual_expedicao.pdf", prefer_docling=False)
    assert [d["name"] for d in s.documents()] == ["vendas_2025.xlsx"] and set(s.tables_dir.glob("*.csv")) == before


def test_leituras_concorrentes_durante_importacao(tmp_path):
    import make_fixtures

    make_fixtures.main(str(tmp_path / "fx"))
    s = KnowledgeStore(tmp_path / "k.sqlite3")
    s.add_file(tmp_path / "fx" / "manual_expedicao.pdf", prefer_docling=False)
    errors, stop = [], threading.Event()

    def reader():
        while not stop.is_set():
            try:
                s.search("Rota Segura", 3)
                s.documents()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

    ts = [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in ts]
    for f in sorted((tmp_path / "fx").iterdir()):
        s.add_file(f, prefer_docling=False)
    stop.set()
    [t.join() for t in ts]
    assert not errors and len(s.documents()) >= 4


def test_registro_de_importacoes_e_interrompidas(tmp_path):
    s = KnowledgeStore(tmp_path / "k.sqlite3")
    i = s.create_import("x.pdf", "/tmp/x.pdf")
    s.update_import(i, status="processing", stage="extraindo", progress=0.5)
    assert s.active_imports()[0]["stage"] == "extraindo"
    s2 = KnowledgeStore(tmp_path / "k.sqlite3")       # "reinicio" do servidor
    assert s2.mark_interrupted_imports() == 1 and s2.active_imports() == []
    assert s2.imports()[0]["status"] == "interrupted"


# ------------------------------------------------------------------ web: importacao em segundo plano
def _scripted_factory(cfg, holder):
    from test_cognition import SCRIPT

    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.engines.smolagents_engine import SmolagentsEngine
    from campanario_lab.shared.llm import ScriptedModel

    return lambda model, critic: CognitionBrain(holder["store"], SmolagentsEngine(ScriptedModel(list(SCRIPT))),
                                                cfg, max_steps=6)


def test_importacao_em_segundo_plano_com_progresso_e_bloqueio_de_perguntas(tmp_path, monkeypatch):
    import make_fixtures

    from campanario_lab.cognition import store as store_mod
    from campanario_lab.web.app import create_app

    make_fixtures.main(str(tmp_path / "fx"))
    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    holder = {}
    c = TestClient(create_app(cfg, brain_factory=_scripted_factory(cfg, holder)))
    from campanario_lab.cli import open_store
    holder["store"] = open_store(cfg)
    # sem documentos: pergunta recusada com mensagem clara
    r = c.post("/api/ask", json={"question": "oi?"})
    assert r.status_code == 409 and "importe" in r.json()["detail"]

    gate, real_parse = threading.Event(), store_mod.parse_file

    def slow_parse(path, prefer_docling=True, progress=None, cancel=None):
        progress("extraindo", 0.5, "paginas 1-8 de 16")
        while not gate.is_set():
            if cancel is not None and cancel.is_set():
                raise ingest.ImportCancelled()
            time.sleep(0.02)
        return real_parse(path, prefer_docling=False, progress=progress, cancel=cancel)

    monkeypatch.setattr(store_mod, "parse_file", slow_parse)
    pdf = (tmp_path / "fx" / "manual_expedicao.pdf").read_bytes()
    up = c.post("/api/docs?background=true", files={"file": ("manual.pdf", pdf)}).json()
    assert up["job"] and up["import_id"]
    for _ in range(200):
        act = c.get("/api/imports").json()["active"]
        if act and act[0]["stage"] == "extraindo":
            break
        time.sleep(0.02)
    assert act[0]["progress"] == 0.5 and act[0]["job"] == up["job"]
    r = c.post("/api/ask", json={"question": "qual a mais forte?"})
    assert r.status_code == 409 and "manual.pdf" in r.json()["detail"]          # documento ainda indisponivel
    gate.set()
    j = _wait(c, up["job"])
    assert j["error"] is None and j["result"]["status"] == "indexado"
    stages = [e["stage"] for e in j["events"] if e["kind"] == "import"]
    assert "extraindo" in stages and stages[-1] == "disponivel"
    assert all("elapsed" in e for e in j["events"] if e["kind"] == "import")
    assert c.get("/api/imports").json()["imports"][0]["status"] == "ready"
    # agora a pergunta e aceita e a atividade ao vivo traz modelo, execucao e ferramentas
    job = c.post("/api/ask", json={"question": "qual a ferramenta mais forte?"}).json()["job"]
    j = _wait(c, job)
    assert j["result"]["status"] == "ok", j
    kinds = {(e["kind"], e.get("phase")) for e in j["events"]}
    assert {("model", "start"), ("model", "end"), ("exec", "start"), ("exec", "end"), ("tool", None)} <= kinds
    assert ("started", None) in kinds


def test_cancelar_importacao(tmp_path, monkeypatch):
    from campanario_lab.cognition import store as store_mod
    from campanario_lab.web.app import create_app

    def endless(path, prefer_docling=True, progress=None, cancel=None):
        while not cancel.is_set():
            progress("extraindo", None, "...")
            time.sleep(0.02)
        raise ingest.ImportCancelled()

    monkeypatch.setattr(store_mod, "parse_file", endless)
    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    c = TestClient(create_app(cfg))
    up = c.post("/api/docs?background=true", files={"file": ("x.md", b"# t\ntexto")}).json()
    time.sleep(0.1)
    assert c.post(f"/api/jobs/{up['job']}/cancel").json()["cancel_requested"]
    j = _wait(c, up["job"])
    assert j["error"] == "cancelado pelo usuario"
    imp = c.get("/api/imports").json()
    assert imp["active"] == [] and imp["imports"][0]["status"] == "cancelled"
    assert c.get("/api/docs").json()["documents"] == []
    assert c.post("/api/docs?background=true", files={"file": ("v.md", b"")}).status_code == 400   # vazio
    assert c.post("/api/jobs/naoexiste/cancel").status_code == 404


# ------------------------------------------------------------------ cancelamento do laco
class _CancelAfter:
    """Modelo roteirizado que pede cancelamento depois de N chamadas (simula o clique do usuario)."""

    def __new__(cls, replies, n, ev):
        from campanario_lab.shared.llm import ScriptedModel

        class M(ScriptedModel):
            def generate(self, *a, **k):
                out = super().generate(*a, **k)
                if len(self.calls) >= n:
                    ev.set()
                return out
        return M(replies)


def test_cancelar_investigacao_em_andamento(tmp_path):
    import make_fixtures
    from test_cognition import SCRIPT

    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.engines.smolagents_engine import SmolagentsEngine

    make_fixtures.main(str(tmp_path / "fx"))
    cfg = replace(LabConfig(), data_dir=tmp_path / "lab")
    s = KnowledgeStore(tmp_path / "k.sqlite3")
    for f in sorted((tmp_path / "fx").iterdir()):
        s.add_file(f, prefer_docling=False)
    ev = threading.Event()
    brain = CognitionBrain(s, SmolagentsEngine(_CancelAfter(list(SCRIPT), 1, ev)), cfg, max_steps=6)
    events = []
    res = brain.ask("qual a ferramenta mais forte?", on_event=events.append, cancel=ev)
    assert res.status == "cancelled" and res.run_file and Path(res.run_file).exists()
    assert sum(1 for e in events if e.kind == "model" and e.data.get("phase") == "start") == 1


def test_executor_cancela_codigo_em_execucao():
    from campanario_lab.engines.smolagents_engine import AUTHORIZED_IMPORTS
    from campanario_lab.sandbox.executor import SandboxError, SubprocessExecutor

    ex = SubprocessExecutor(AUTHORIZED_IMPORTS, timeout_seconds=30)
    ex.send_tools({})
    ev = threading.Event()
    ex.cancel = ev
    threading.Timer(1.5, ev.set).start()
    t = time.time()
    with pytest.raises(SandboxError, match="cancelada"):
        ex("x = 0\nwhile True:\n    x += 1")
    assert time.time() - t < 10
    ex.cleanup()


# ------------------------------------------------------------------ Ollama em streaming (ganchos)
class StreamOllama(BaseHTTPRequestHandler):
    payloads: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        type(self).payloads.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        for i in range(30):
            self.wfile.write((json.dumps({"message": {"content": f"t{i} "}, "done": False}) + "\n").encode())
            self.wfile.flush()
            time.sleep(0.05)
        self.wfile.write((json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 7,
                                      "eval_count": 30}) + "\n").encode())


def test_ollama_streaming_com_progresso_e_cancelamento():
    from smolagents.models import ChatMessage, MessageRole

    from campanario_lab.core.contracts import OperationCancelled
    from campanario_lab.shared.llm import OllamaModel

    srv = HTTPServer(("127.0.0.1", 0), StreamOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        m = OllamaModel("m", f"http://127.0.0.1:{srv.server_port}")
        msgs = [ChatMessage(role=MessageRole.USER, content=[{"type": "text", "text": "oi"}])]
        prog = []
        m.on_progress = prog.append
        out = m.generate(msgs)
        assert StreamOllama.payloads[-1]["stream"] is True and out.content.startswith("t0 t1")
        assert out.token_usage.output_tokens == 30 and prog
        m.on_progress, ev = None, threading.Event()
        m.cancel = ev
        threading.Timer(0.3, ev.set).start()
        with pytest.raises(OperationCancelled):
            m.generate(msgs)
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ benchmark persistente
def _fresh_factory(cfg_, store_, model, critic):
    from test_cognition import SCRIPT

    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.engines.smolagents_engine import SmolagentsEngine
    from campanario_lab.shared.llm import ScriptedModel

    class Fresh:
        def ask(self, q, sources=None, on_event=None, cancel=None):
            b = CognitionBrain(store_, SmolagentsEngine(ScriptedModel(list(SCRIPT))), cfg_, max_steps=6)
            return b.ask(q, sources, on_event, cancel=cancel)
    return Fresh()


def test_benchmark_grava_a_cada_caso_e_sobrevive_a_cancelamento(tmp_path):
    from campanario_lab import evaluation

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    cases = evaluation.load_cases(None, ["superlativo_com_calculo", "agregacao_planilha", "calculo_filtrado"])
    ev, seen = threading.Event(), []

    def on_progress(e):
        seen.append(e)
        if e.get("phase") == "case" and e["status"] == "done":
            out = Path(cfg.data_dir / "evals" / e_id[0])
            rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
            assert len(rep["rows"]) == e["index"]               # gravado ANTES de seguir para o proximo caso
            if e["index"] == 2:
                ev.set()                                        # usuario cancela no meio
    e_id = []
    orig = on_progress

    def capture(e):
        if e.get("phase") == "start":
            e_id.append(e["id"])
        orig(e)
    res = evaluation.run(cfg, ["roteiro"], cases, brain_factory=_fresh_factory, on_progress=capture, cancel=ev)
    assert res["status"] == "cancelled" and len(res["rows"]) == 2
    st = json.loads((Path(res["dir"]) / "status.json").read_text(encoding="utf-8"))
    assert st["status"] == "cancelled" and st["done_cases"] == 2 and st["total"] == 3
    assert "cancelada (parcial)" in (Path(res["dir"]) / "report.md").read_text(encoding="utf-8")
    idx = [e["index"] for e in seen if e.get("phase") == "case" and e["status"] == "running"]
    assert idx == [1, 2] and all(e["total"] == 3 for e in seen if e.get("phase") == "case")
    # processo "morto" no meio: status running com outro pid -> historico mostra interrompida
    st.update(status="running", pid=-1)
    (Path(res["dir"]) / "status.json").write_text(json.dumps(st), encoding="utf-8")
    assert evaluation.history(cfg)[0]["status"] == "interrupted"


def test_web_benchmark_historico_e_downloads(tmp_path):
    from campanario_lab.web.app import create_app

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    c = TestClient(create_app(cfg, eval_brain_factory=_fresh_factory))
    assert c.post("/api/eval", json={"models": [], "cases": ["agregacao_planilha"]}).status_code == 400
    job = c.post("/api/eval", json={"models": ["roteiro"], "cases": ["superlativo_com_calculo"]}).json()["job"]
    j = _wait(c, job, 60)
    assert j["error"] is None, j["error"]
    eid = j["result"]["id"]
    phases = [e.get("phase") for e in j["events"] if e["kind"] == "eval"]
    assert phases[0] == "start" and "activity" in phases and phases[-1] == "end", str(phases)
    hist = c.get("/api/evals").json()["evals"]
    assert hist[0]["id"] == eid and hist[0]["status"] == "completed" and hist[0]["summary"][0]["passed"] == 1
    md = c.get(f"/api/evals/{eid}/report.md")
    assert md.status_code == 200 and "attachment" in md.headers["content-disposition"] and "concluída" in md.text
    assert c.get(f"/api/evals/{eid}/report.json").json()["rows"][0]["ok"]
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/api/evals/{eid}/download.zip").content))
    names = z.namelist()
    assert f"{eid}/report.md" in names and "ambiente.json" in names and any("/runs/" in n for n in names)
    assert not any("fixtures" in n for n in names)
    assert c.get(f"/api/evals/{eid}").json()["status"]["status"] == "completed"
    assert c.get("/api/evals/../../etc/report.md").status_code in (400, 404)
    assert c.get("/api/evals/20990101-000000/report.md").status_code == 404
    assert c.get("/api/evals/abc/report.json").status_code == 400
    assert any(x["id"] == job for x in c.get("/api/jobs").json()["jobs"])


def test_web_cancelar_benchmark_preserva_parcial(tmp_path):
    from campanario_lab.web.app import create_app

    started = threading.Event()

    def slow_factory(cfg_, store_, model, critic):
        inner = _fresh_factory(cfg_, store_, model, critic)

        class Slow:
            def ask(self, q, sources=None, on_event=None, cancel=None):
                res = inner.ask(q, sources, on_event, cancel)
                started.set()
                for _ in range(100):
                    if cancel is not None and cancel.is_set():
                        break
                    time.sleep(0.02)
                return res
        return Slow()

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    c = TestClient(create_app(cfg, eval_brain_factory=slow_factory))
    job = c.post("/api/eval", json={"models": ["roteiro"], "cases": [
        "superlativo_com_calculo", "agregacao_planilha", "calculo_filtrado"]}).json()["job"]
    assert started.wait(30)
    c.post(f"/api/jobs/{job}/cancel")
    j = _wait(c, job, 60)
    assert j["result"]["status"] == "cancelled" and 1 <= len(j["result"]["rows"]) < 3
    assert c.get("/api/jobs").json()["jobs"][0]["state"] == "cancelled"
    eid = j["result"]["id"]
    assert c.get(f"/api/evals/{eid}/report.md").status_code == 200
    assert c.get("/api/evals").json()["evals"][0]["status"] == "cancelled"
