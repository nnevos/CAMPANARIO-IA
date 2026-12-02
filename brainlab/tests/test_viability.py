"""Experimento de viabilidade — testa so a INFRAESTRUTURA (servidor de modelo FALSO, respostas roteirizadas).
Nada aqui mede inteligencia: o objetivo e garantir que o experimento rode no Windows do usuario sem surpresas
(laco de tool-calling, sandbox, ferramentas de documento, pontuacao, relatorio, avaliacao cega, consolidacao)."""
from __future__ import annotations

import csv
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "evals"):
    sys.path.insert(0, str(p))

from viability import run as vrun  # noqa: E402
from viability.agent import grounding_report  # noqa: E402


class _Fake(BaseHTTPRequestHandler):
    """Imita /api/tags e /api/chat do Ollama. Com ferramentas: 1a chamada pede python (e busca, se houver),
    depois responde com o resultado observado. Sem ferramentas: resposta fixa."""
    log_message = lambda *a, **k: None  # noqa: E731

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "fake:1b"}]} if self.path == "/api/tags" else {"version": "0.0-fake"})

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert d["options"]["num_ctx"] > 0
        msgs = d["messages"]
        tool_msgs = [m for m in msgs if m["role"] == "tool"]
        if d.get("tools") and not tool_msgs:
            names = {t["function"]["name"] for t in d["tools"]}
            calls = [{"function": {"name": "python", "arguments": {"code": "print(90*2/3/3, 52.5)"}}}]
            if "search_documents" in names:
                calls.append({"function": {"name": "search_documents", "arguments": {"query": "alcance Longo"}}})
            calls.append({"function": {"name": "inexistente", "arguments": {}}})
            msg = {"role": "assistant", "content": "", "tool_calls": calls}
        elif tool_msgs:
            obs = tool_msgs[0]["content"]
            msg = {"role": "assistant", "content": f"Resultado observado: {obs.strip()} (52,5)"}
        else:
            msg = {"role": "assistant", "content": "Nao sei responder."}
        self._send({"message": msg, "prompt_eval_count": 100, "eval_count": 10})


@pytest.fixture()
def fake_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Fake)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_casos_validos_e_gabaritos_herdados():
    cases = vrun.load_cases()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)) and sum(c["group"] == "geral" for c in cases) >= 14
    calc = next(c for c in cases if c["id"] == "controlada:calculo_filtrado")
    orig = next(c for c in json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
                if c["id"] == "calculo_filtrado")
    assert calc["expected_values"] == orig["expected_values"]     # gabarito inalterado
    assert vrun.content_score(next(c for c in cases if c["id"] == "g_primos"), "Existem 1.229 primos.")["ok"]
    assert vrun.content_score(next(c for c in cases if c["id"] == "g_primos"), "Existem 1230 primos.")["ok"] is False
    assert vrun.content_score(next(c for c in cases if c["id"] == "g_explicar_crianca"), "x")["ok"] is None


def test_experimento_ponta_a_ponta_com_servidor_falso(fake_server, tmp_path):
    from campanario_lab.shared.config import LabConfig

    args = SimpleNamespace(models="fake:1b,ausente:7b", arms="bare,contexto,nucleo", backend="ollama",
                           url=fake_server, num_ctx=8192, temperature=0.0, think="default", max_steps=4, repeat=1,
                           only="g_fracao,calculo_filtrado", seed=1, out=str(tmp_path / "exp"))
    out = vrun.execute(args, LabConfig(data_dir=tmp_path, pdf_engine="pdfplumber"), log=lambda *a: None)
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    rows = rep["rows"]
    assert rep["state"]["skipped_models"] == ["ausente:7b"]
    assert {(r["arm"], r["id"]) for r in rows} == {("bare", "g_fracao"), ("nucleo", "g_fracao"),
                                                   ("bare", "controlada:calculo_filtrado"),
                                                   ("contexto", "controlada:calculo_filtrado"),
                                                   ("nucleo", "controlada:calculo_filtrado")}
    nuc = [r for r in rows if r["arm"] == "nucleo"]
    assert all(r["ok"] and r["calls"] == 2 and r["tools"] == 3 and r["tool_errors"] == 1 for r in nuc), nuc
    assert all(r["ok"] is False for r in rows if r["arm"] != "nucleo")
    run = json.loads((out / "runs" / nuc[0]["run"]).read_text(encoding="utf-8"))
    assert any(m["role"] == "tool" and "20.0 52.5" in m["content"] for m in run["transcript"])  # sandbox real
    ctx = json.loads((out / "runs" / next(r["run"] for r in rows if r["arm"] == "contexto")).read_text("utf-8"))
    assert "Ferramenta" in ctx["transcript"][1]["content"]                 # documentos inteiros no prompt
    assert "| fake:1b | nucleo |" in (out / "report.md").read_text(encoding="utf-8")
    # avaliacao cega: rotulos sem modelo/braco; chave separada; consolidacao das notas
    cega = (out / "avaliacao_cega.md").read_text(encoding="utf-8")
    assert "nucleo" not in cega and "fake:1b" not in cega
    with open(out / "notas.csv", encoding="utf-8-sig") as f:
        notas = list(csv.reader(f, delimiter=";"))
    key = json.loads((out / "chave_cega.json").read_text(encoding="utf-8"))
    for row in notas[1:]:
        row[2] = "3" if key[f"{row[0]}#{row[1]}"]["arm"] == "nucleo" else "0"
    with open(out / "notas.csv", "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f, delimiter=";").writerows(notas)
    cons = vrun.consolidate(out)
    assert "| fake:1b | nucleo | 2 | 3.00 | 100% |" in cons and "| fake:1b | bare | 2 | 0.00 | 0% |" in cons


def test_relatorio_de_fundamentacao_nao_bloqueia():
    class TB:
        seen = {"d1:c4": "o limite e 350 reais"}
        outputs = ["52.5"]
    g = grounding_report("Limite de 350 [d1:c4], media 52,5 e 999 [d9:c1].", "pergunta", TB)
    assert g["invalid_citations"] == ["d9:c1"] and g["numbers_without_origin"] == ["999"]


class _FakeOpenAI(BaseHTTPRequestHandler):
    log_message = lambda *a, **k: None  # noqa: E731
    seen: list = []

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOpenAI.seen.append(d)
        if any(m["role"] == "tool" for m in d["messages"]):
            msg = {"role": "assistant", "content": "pronto"}
        else:
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "python", "arguments": "{\"code\": \"print(1)\"}"}}]}
        body = json.dumps({"choices": [{"message": msg}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_backend_compativel_openai_llama_cpp():
    from viability.backends import OpenAIBackend

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOpenAI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        b = OpenAIBackend("m", f"http://127.0.0.1:{srv.server_address[1]}")
        r = b.chat([{"role": "user", "content": "x"}], [{"type": "function", "function": {"name": "python"}}])
        assert r.tool_calls[0].arguments == {"code": "print(1)"} and r.tokens_in == 5
        msgs = [{"role": "user", "content": "x"}, b.assistant_message(r), b.tool_message(r.tool_calls[0], "1")]
        r2 = b.chat(msgs, None)
        assert r2.content == "pronto"
        sent = _FakeOpenAI.seen[-1]["messages"]
        assert sent[1]["tool_calls"][0]["id"] == "c1" and sent[2]["tool_call_id"] == "c1"
        assert isinstance(sent[1]["tool_calls"][0]["function"]["arguments"], str)
    finally:
        srv.shutdown()
