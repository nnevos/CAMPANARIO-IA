"""Sessao 3 (DETERMINISTICO/SIMULADO): diagnostico por etapa, verificacao de ambiente, instalacao de modelos,
benchmark pela interface. Nenhum modelo real e usado."""
from __future__ import annotations

import json
import sys
import threading
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals", ROOT / "tests"):
    sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402

from campanario_lab.cognition.store import KnowledgeStore  # noqa: E402
from campanario_lab.diagnostics import diagnose  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402


# ------------------------------------------------------------------ diagnostico
def _run(**kw):
    base = {"status": "ok", "steps": [{"step": 1, "error": None}], "events": [], "text": "",
            "tool_calls": [{"tool": "search_documents"}], "evidence": {}, "blocks": [], "warnings": []}
    base.update(kw)
    return base


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    import make_fixtures

    fx = tmp_path_factory.mktemp("fx")
    make_fixtures.main(str(fx))
    s = KnowledgeStore(tmp_path_factory.mktemp("db") / "k.sqlite3")
    for f in sorted(fx.iterdir()):
        s.add_file(f, prefer_docling=False)
    return s


def test_diag_modelo_indisponivel():
    d = diagnose(_run(status="error", error="Error in generating model output: Connection refused", tool_calls=[]))
    assert d["primary_stage"] == "modelo"


def test_diag_modelo_fora_do_formato():
    steps = [{"step": i, "error": "Error in code parsing: regex pattern not found"} for i in range(3)]
    assert diagnose(_run(status="unverified", steps=steps))["primary_stage"] == "modelo"


def test_diag_sem_ferramentas():
    assert diagnose(_run(tool_calls=[]))["primary_stage"] == "ferramentas"


def test_diag_execucao_sem_recuperacao():
    steps = [{"step": 1, "error": None}, {"step": 2, "error": "SandboxError: Execucao excedeu 30s"}]
    d = diagnose(_run(status="unverified", steps=steps))
    assert d["primary_stage"] == "execucao"


def test_diag_extracao_recuperacao_compreensao(store):
    # termo inexistente na base -> extracao
    d = diagnose(_run(text="resposta"), [["Zirconio Lunar"]], store)
    assert d["primary_stage"] == "extracao"
    # termo existe na base, mas nao foi lido -> recuperacao
    d = diagnose(_run(text="resposta"), [["Rota Segura"]], store)
    assert d["primary_stage"] == "recuperacao"
    # lido, mas ausente da resposta -> compreensao
    ev = {"d1:c2": {"text": "| 20% | Rota Segura, +1 em Percepção |"}}
    d = diagnose(_run(text="recebe Mapa Mental", evidence=ev), [["Rota Segura"]], store)
    assert d["primary_stage"] == "compreensao"


def test_diag_verificacao_com_conteudo_correto(store):
    rej = [{"kind": "check", "ok": False, "error": "x"}]
    d = diagnose(_run(status="unverified", text="Rota Segura", events=rej, blocks=["b"]), [["Rota Segura"]], store)
    assert d["primary_stage"] == "verificacao" and "rigida" in d["findings"][0]["why"]


def test_diag_roteiro_esgotado_e_classificado_como_modelo():
    d = diagnose(_run(status="error", error="Error in generating model output: ScriptedModel sem respostas"))
    assert d["primary_stage"] == "modelo"


def test_diag_sem_gabarito_declara_limite():
    d = diagnose(_run())
    assert d["primary_stage"] is None and d["has_ground_truth"] is False


# ------------------------------------------------------------------ Ollama falso (version/tags/ps/pull)
class FakeOllama(BaseHTTPRequestHandler):
    models = [{"name": "modelo-a:7b", "size": 4_000_000_000, "details": {"parameter_size": "7B",
               "quantization_level": "Q4_K_M"}}]

    def log_message(self, *a):
        pass

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/version":
            self._json({"version": "0.99.0"})
        elif self.path == "/api/tags":
            self._json({"models": self.models})
        else:
            self._json({"models": []})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        lines = [{"status": "pulling", "total": 100, "completed": 50}, {"status": "success"}]
        body = "\n".join(json.dumps(x) for x in lines).encode()
        type(self).models = self.models + [{"name": payload["model"], "size": 1, "details": {}}]
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def fake_ollama():
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _wait(c, job):
    for _ in range(300):
        j = c.get(f"/api/jobs/{job}").json()
        if j["done"]:
            return j
        time.sleep(0.1)
    raise AssertionError("job nao terminou")


def test_health_detecta_ollama_modelos_e_dependencias(fake_ollama, tmp_path):
    from campanario_lab.shared.health import check

    h = check(replace(LabConfig(), data_dir=tmp_path, ollama_url=fake_ollama))
    assert h["ollama"]["reachable"] and h["ollama"]["version"] == "0.99.0"
    assert [m["name"] for m in h["models_installed"]][0] == "modelo-a:7b"
    assert all(h["required"].values()) and h["data_dir_writable"]
    h2 = check(replace(LabConfig(), data_dir=tmp_path, ollama_url="http://127.0.0.1:9"))
    assert not h2["ok"] and any("Ollama" in p for p in h2["problems"])


def test_web_saude_instalacao_e_modelo_padrao(fake_ollama, tmp_path):
    from campanario_lab.web.app import create_app

    cfg = replace(LabConfig(), data_dir=tmp_path, ollama_url=fake_ollama, model="nao-instalado:1b")
    c = TestClient(create_app(cfg))
    assert c.get("/api/health").json()["ollama"]["reachable"]
    assert c.get("/api/models").json()["default"] == "modelo-a:7b"     # padrao ausente -> usa o instalado
    assert c.post("/api/models/pull", json={"name": "x; rm -rf /"}).status_code == 400
    j = _wait(c, c.post("/api/models/pull", json={"name": "qwen3:8b"}).json()["job"])
    assert j["error"] is None and j["result"]["status"] == "success"
    assert any(e.get("percent") == 50.0 for e in j["events"])
    assert "qwen3:8b" in [m["name"] for m in c.get("/api/models").json()["installed"]]


def _scripted_factory(cfg_, store_, model, critic):
    from test_cognition import SCRIPT

    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.engines.smolagents_engine import SmolagentsEngine
    from campanario_lab.shared.llm import ScriptedModel

    class FreshPerQuestion:   # um roteiro novo a cada pergunta (o benchmark reutiliza o cerebro entre casos)
        def ask(self, q, sources=None, on_event=None):
            brain = CognitionBrain(store_, SmolagentsEngine(ScriptedModel(list(SCRIPT))), cfg_, max_steps=6)
            return brain.ask(q, sources, on_event)

    return FreshPerQuestion()


def test_web_benchmark_controlado_e_real_com_diagnostico(tmp_path):
    import make_fixtures

    from campanario_lab.web.app import create_app

    cfg = replace(LabConfig(), data_dir=tmp_path / "lab", ollama_url="http://127.0.0.1:9")
    c = TestClient(create_app(cfg, eval_brain_factory=_scripted_factory))
    # controlado: o roteiro responde "Besta pesada" -> passa no caso de superlativo, falha no de planilha
    j = _wait(c, c.post("/api/eval", json={"models": ["roteiro"], "cases": [
        "superlativo_com_calculo", "agregacao_planilha"]}).json()["job"])
    assert j["error"] is None, j["error"]
    rows = {r["id"]: r for r in j["result"]["rows"]}
    assert rows["superlativo_com_calculo"]["ok"] and rows["superlativo_com_calculo"]["failure_stage"] is None
    assert not rows["agregacao_planilha"]["ok"] and rows["agregacao_planilha"]["failure_stage"] in (
        "recuperacao", "compreensao", "extracao")
    name = Path(rows["agregacao_planilha"]["run_file"]).name
    assert c.get(f"/api/runs/{name}/diagnosis").json()["has_ground_truth"]
    # real: exige base com documentos
    assert c.post("/api/eval", json={"models": ["r"], "suite": "base"}).status_code == 400
    make_fixtures.main(str(tmp_path / "fx"))
    c.post("/api/docs", files={"file": ("manual.pdf", (tmp_path / "fx" / "manual_expedicao.pdf").read_bytes())})
    case = {"id": "real1", "question": "qual a mais forte?", "must_include": [["besta"]]}
    j = _wait(c, c.post("/api/eval", json={"models": ["r"], "suite": "base", "custom_cases": [case]}).json()["job"])
    assert j["error"] is None and j["result"]["rows"][0]["ok"]
    z = c.get("/api/diagnostics.zip")
    import io
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert {"ambiente.json", "diagnostico_resumo.json", "LEIA.txt"} <= set(names)
    assert any(n.startswith("evals/") and n.endswith("report.md") for n in names)
