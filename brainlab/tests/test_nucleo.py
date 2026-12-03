"""Nucleo do Campanario (sessao 9) - testes de INFRAESTRUTURA com servidor de modelo FALSO.

Nada aqui mede inteligencia: verificam o laco de tool-calling nativo, streaming, sandbox real, documentos,
contexto (anexos e resumo), persistencia, API web e os backends. O modelo real e avaliado usando o sistema.
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from campanario_nucleo.agent import run_turn  # noqa: E402
from campanario_nucleo.llm import OllamaBackend, OpenAIBackend  # noqa: E402
from campanario_nucleo.service import Campanario  # noqa: E402


def _last_user(msgs):
    return next((m["content"] for m in reversed(msgs) if m["role"] == "user"), "")


class FakeOllama(BaseHTTPRequestHandler):
    """Imita /api/chat (streaming NDJSON) do Ollama com respostas roteirizadas pela ultima mensagem."""
    log_message = lambda *a, **k: None  # noqa: E731
    requests: list = []
    fail_format_once = {"done": False}
    vision: set = set()          # modelos que o /api/show declara com capacidade "vision"
    coord: list = []             # respostas roteirizadas do coordenador do grupo (sessao 12), em ordem
    reflexao: list = []          # respostas roteirizadas da reflexao dos agentes

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._json({"models": [{"name": "gpt-oss:20b"}, {"name": "qwen3:14b"}]})
        else:
            self._json({"version": "0.0-fake"})

    def _stream(self, chunks):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for c in chunks:
            self.wfile.write((json.dumps(c) + "\n").encode())
            self.wfile.flush()

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            caps = ["completion", "tools"] + (["vision"] if d.get("model") in FakeOllama.vision else [])
            return self._json({"capabilities": caps})
        FakeOllama.requests.append(d)
        msgs = d["messages"]
        if any(m.get("images") for m in msgs):
            return self._json({"message": {"role": "assistant", "content": f"Vejo um quadrado vermelho "
                               f"({len(msgs[-1]['images'][0])} bytes b64). Texto visivel: 'PLACA 42'."}, "done": True})
        system = msgs[0]["content"] if msgs and msgs[0]["role"] == "system" else ""
        if system.startswith(("Voce coordena a vez de falar", "Voce decide se a mensagem da pessoa aciona")):
            return self._json({"message": {"role": "assistant", "content": FakeOllama.coord.pop(0) if FakeOllama.coord
                               else '{"proximo": null}'}, "done": True})
        if "Releia o trecho de conversa" in system:
            return self._json({"message": {"role": "assistant", "content": FakeOllama.reflexao.pop(0)
                               if FakeOllama.reflexao else '{"memorias": []}'}, "done": True})
        user = _last_user(msgs)
        tool_msgs = [m for m in msgs[[i for i, m in enumerate(msgs) if m["role"] == "user"][-1]:] if m["role"] == "tool"]
        done = {"done": True, "done_reason": "stop", "prompt_eval_count": 120, "eval_count": 30}

        def say(text, thinking="Vou responder."):
            return [{"message": {"role": "assistant", "content": "", "thinking": thinking}, "done": False},
                    *({"message": {"role": "assistant", "content": w}, "done": False} for w in text.split("|")), done]

        def call(name, args):
            return [{"message": {"role": "assistant", "content": "", "thinking": f"Preciso de {name}."}, "done": False},
                    {"message": {"role": "assistant", "content": "", "tool_calls": [
                        {"function": {"name": name, "arguments": args}}]}, "done": False}, done]

        if "Resuma a parte antiga" in user:
            return self._stream(say("- RESUMO: o usuario falou de jardinagem."))
        if "formato" in user and not FakeOllama.fail_format_once["done"]:
            FakeOllama.fail_format_once["done"] = True
            return self._json({"error": "error parsing tool call: raw='print(1)', err=invalid character 'p'"}, 500)
        if "calcule" in user and d.get("tools") and not tool_msgs:
            return self._stream(call("executar_codigo", {"codigo": "x = 2**10\nprint(x)"}))
        if "grafico" in user and d.get("tools") and not tool_msgs:
            return self._stream(call("executar_codigo", {"codigo": (
                "import matplotlib.pyplot as plt\nplt.bar(['jan', 'fev', 'mar'], [10, 14, 9])\n"
                "plt.title('Vendas')\nprint(salvar_grafico('vendas.png'))")}))
        if "aprofunde" in user and d.get("tools") and not tool_msgs:
            return self._stream(call("aprofundar", {"motivo": "problema dificil"}))
        if "busque" in user and d.get("tools") and not tool_msgs:
            return self._stream(call("buscar_documentos", {"consulta": "prazo de entrega"}))
        if "arquivo" in user and d.get("tools") and not tool_msgs:
            return self._stream(call("executar_codigo",
                                     {"codigo": "salvar_arquivo('dados.csv', 'a,b\\n1,2\\n')\nprint('ok')"}))
        if tool_msgs:
            obs = tool_msgs[-1]["content"]
            cite = ""
            if "[d" in obs:
                cite = " [" + obs.split("[", 2)[1].split("]")[0] + "]"
            return self._stream(say(f"Resultado:| {obs.strip()[:200]}{cite}"))
        if "cite" in user or "Verificacao de proveniencia" in user:   # insiste mesmo depois da revisao
            return self._stream(say("Conforme o anexo [d1:c1] e tambem [d9:c9]."))
        if "## Conversa em grupo" in system:
            nome = system.split("## Persona ativa: ", 1)[1].split(" ", 1)[0]
            reuso = " (reaproveitei o calculo)" if "Resultados de ferramentas ja obtidos" in system else ""
            return self._stream(say(f"[{nome}]: Aqui é {nome}.| Ponto novo{reuso}."))
        return self._stream(say("Olá!| Tudo bem por aqui."))


@pytest.fixture()
def ollama():
    FakeOllama.requests = []
    FakeOllama.fail_format_once = {"done": False}
    FakeOllama.vision = set()
    FakeOllama.coord = []
    FakeOllama.reflexao = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture()
def camp(ollama, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = Campanario(tmp_path / "dados")
    c.update_settings({"url": ollama, "embed_model": "off", "pdf_engine": "pdfplumber"})
    yield c
    c.close()


def _collect():
    events = []
    return events, (lambda kind, data: events.append((kind, data)))


AGENTE_TESTE = {"nome": "Teste", "resumo": "agente de teste"}


def agente_teste(camp) -> str:
    """Sessao 14: toda conversa precisa de um agente responsavel; os testes do laco usam um agente minimo."""
    return (camp.personas.get("teste") or camp.personas.create(AGENTE_TESTE))["slug"]


def nova_conversa(camp, **kw) -> dict:
    conv = camp.db.create_conversation(**kw)
    camp.participantes.add(conv["id"], agente_teste(camp))
    return camp.db.conversation(conv["id"])


def test_conversa_simples_streaming_persistencia_e_formato_nativo(camp):
    conv = nova_conversa(camp)
    events, emit = _collect()
    out = camp.send(conv["id"], "Oi, tudo bem?", emit)
    kinds = [k for k, _ in events]
    assert "thinking" in kinds and kinds.count("text") == 2 and kinds[-1] == "done"
    assert out["content"] == "Olá! Tudo bem por aqui." and out["meta"]["status"] == "ok"
    req = FakeOllama.requests[-1]
    assert req["think"] == "medium" and req["options"]["num_ctx"] == 32768 and req["stream"] is True
    names = {t["function"]["name"] for t in req["tools"]}
    assert "python" not in names and "browser" not in names and "executar_codigo" in names
    assert "buscar_documentos" not in names                       # sem documentos, sem ferramentas de documento
    msgs = camp.db.messages(conv["id"])
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert camp.db.conversation(conv["id"])["title"] == "Oi, tudo bem?"
    # segundo turno: historico inclui so as respostas finais, sem o raciocinio do turno anterior
    camp.send(conv["id"], "E agora?", emit)
    sent = FakeOllama.requests[-1]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert "thinking" not in sent[2]


def test_ferramenta_de_codigo_roda_no_sandbox_e_raciocinio_volta_no_turno(camp):
    conv = nova_conversa(camp)
    events, emit = _collect()
    out = camp.send(conv["id"], "calcule 2 elevado a 10", emit)
    ends = [d for k, d in events if k == "tool_end"]
    assert ends and ends[0]["output"].strip() == "1024" and not ends[0]["error"]
    assert "1024" in out["content"] and out["meta"]["calls"] == 2
    second = FakeOllama.requests[-1]["messages"]
    asst = [m for m in second if m["role"] == "assistant"][-1]
    assert asst["tool_calls"][0]["function"]["name"] == "executar_codigo" and asst["thinking"].startswith("Preciso")
    assert second[-1] == {"role": "tool", "content": "1024", "tool_name": "executar_codigo"}
    # variaveis persistem na conversa (mesmo sandbox)
    assert camp.toolbox(conv["id"]).sandbox.run("print(x + 1)") == "1025"


def test_rejeicao_de_formato_e_repetida_e_contada(camp):
    conv = nova_conversa(camp)
    events, emit = _collect()
    out = camp.send(conv["id"], "teste de formato", emit)
    assert out["meta"]["status"] == "ok" and out["meta"]["format_errors"] == 1
    assert any(k == "retry" for k, _ in events)


def test_documento_anexado_entra_inteiro_e_citacao_e_verificada(camp, tmp_path):
    doc = tmp_path / "contrato.md"
    doc.write_text("# Contrato\n\nO prazo de entrega e de 30 dias corridos.\n\nMulta de 2% por atraso.", encoding="utf-8")
    outro = tmp_path / "manual.md"
    outro.write_text("# Manual\n\nLigue o aparelho.", encoding="utf-8")
    r = camp.import_file(doc, doc.name)
    camp.import_file(outro, outro.name)
    conv = nova_conversa(camp)
    camp.db.attach(conv["id"], r["doc_id"])
    events, emit = _collect()
    out = camp.send(conv["id"], "cite o anexo", emit)
    system = FakeOllama.requests[-1]["messages"][0]["content"]
    assert "Documento anexado: contrato.md" in system and "30 dias corridos" in system
    assert "Biblioteca" in system and "manual.md" in system and "Ligue o aparelho" not in system
    assert "buscar_documentos" in {t["function"]["name"] for t in FakeOllama.requests[-1]["tools"]}
    assert out["meta"]["citations"] == ["d1:c1", "d9:c9"] and out["meta"]["unverified"] == ["d9:c9"]
    # M16.2: citacao de trecho nunca lido volta UMA vez ao modelo; se ele insistir, a resposta sai com o aviso
    assert out["meta"]["revisao_citacoes"] == ["d9:c9"]
    assert sum(1 for k, d in events if k == "retry" and "citacoes" in d.get("reason", "")) == 1


def test_documento_grande_fica_nas_ferramentas_de_busca(camp, tmp_path):
    doc = tmp_path / "grande.md"
    doc.write_text("# Regras\n\n" + "\n\n".join(f"Paragrafo {i} sobre assuntos gerais." * 30 for i in range(120)) +
                   "\n\nO prazo de entrega e de 45 dias.", encoding="utf-8")
    r = camp.import_file(doc, doc.name)
    camp.update_settings({"num_ctx": 8192})
    conv = nova_conversa(camp)
    camp.db.attach(conv["id"], r["doc_id"])
    events, emit = _collect()
    out = camp.send(conv["id"], "busque o prazo de entrega", emit)
    system = FakeOllama.requests[0]["messages"][0]["content"]
    assert "grandes demais" in system and "45 dias" not in system
    found = [d["output"] for k, d in events if k == "tool_end"]
    assert found and "45 dias" in found[0] and "[d1:c" in found[0]
    assert out["meta"]["citations"] and out["meta"]["unverified"] == []


def test_resumo_automatico_quando_o_historico_nao_cabe(camp):
    camp.update_settings({"num_ctx": 4096})
    conv = nova_conversa(camp)
    for i in range(6):
        camp.db.add_message(conv["id"], "user", f"Pergunta {i} sobre jardinagem. " + "detalhe " * 300)
        camp.db.add_message(conv["id"], "assistant", f"Resposta {i}. " + "explicacao " * 300)
    events, emit = _collect()
    camp.send(conv["id"], "E sobre adubo?", emit)
    c = camp.db.conversation(conv["id"])
    assert "RESUMO" in c["summary"] and c["summary_upto"] > 0
    sent = FakeOllama.requests[-1]["messages"]
    assert "RESUMO" in sent[0]["content"] and len(sent) < 14 and sent[-1]["content"] == "E sobre adubo?"


def test_arquivo_gerado_no_sandbox_e_memoria(camp):
    conv = nova_conversa(camp)
    events, emit = _collect()
    out = camp.send(conv["id"], "gere um arquivo csv", emit)
    expected = b"a,b\n1,2\n"            # bytes exatos em qualquer sistema (sem conversao para CRLF no Windows)
    saved = camp.files_root / str(conv["id"]) / "dados.csv"
    assert saved.read_bytes() == expected
    assert out["meta"]["files"] == [{"name": "dados.csv", "bytes": len(expected)}]
    assert saved.stat().st_size == len(expected)
    tb = camp.toolbox(conv["id"])
    assert "guardado" in tb.call("lembrar", {"informacao": "O usuario se chama Ana."})
    camp.send(conv["id"], "Oi", emit)
    assert "O usuario se chama Ana." in FakeOllama.requests[-1]["messages"][0]["content"]
    # nome de arquivo malicioso nao escapa da pasta da conversa
    tb.call("salvar_arquivo", {"nome": "../../fora.txt", "conteudo": "x"})
    assert (camp.files_root / str(conv["id"]) / "fora.txt").exists()


def test_sandbox_bloqueia_arquivos_e_erros_voltam_ao_modelo(camp):
    tb = camp.toolbox(camp.db.create_conversation()["id"])
    with pytest.raises(Exception, match="(?i)open|not allowed|forbidden|bloquead"):
        tb.call("executar_codigo", {"codigo": "open('x.txt','w').write('a')"})
    with pytest.raises(Exception, match="inexistente"):
        tb.call("python", {"code": "print(1)"})


def test_api_web_sse_documentos_memoria_config(camp, tmp_path):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    assert "Campanário" in client.get("/").text
    st = client.get("/api/estado").json()
    assert st["server_ok"] and st["model_ok"] and "gpt-oss:20b" in st["models"]
    cid = client.post("/api/conversas", json={"participantes": [agente_teste(camp)]}).json()["id"]
    with client.stream("POST", f"/api/conversas/{cid}/mensagens", json={"content": "calcule algo"}) as r:
        body = "".join(r.iter_text())
    assert "event: tool_end" in body and "event: done" in body
    conv = client.get(f"/api/conversas/{cid}").json()
    assert len(conv["messages"]) == 2 and conv["messages"][1]["meta"]["steps"][1]["name"] == "executar_codigo"
    # documento enviado pela conversa e anexado ao terminar
    info = client.post(f"/api/documentos?conversa={cid}",
                       files={"file": ("nota.md", b"# Nota\n\nTexto da nota.", "text/markdown")}).json()
    for _ in range(100):
        st = client.get(f"/api/documentos/importacoes/{info['job']}").json()
        if st["status"] != "processing":
            break
        threading.Event().wait(0.05)
    assert st["status"] == "ready"
    assert client.get(f"/api/conversas/{cid}").json()["attached"][0]["name"] == "nota.md"
    assert client.get("/api/trechos/d1:c1").json()["doc"] == "nota.md"
    assert client.post("/api/documentos", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
    client.post("/api/memorias", json={"text": "Prefere respostas curtas."})
    assert client.get("/api/memorias").json()[0]["text"] == "Prefere respostas curtas."
    cfg = client.put("/api/config", json={"reasoning": "alto", "num_ctx": 65536}).json()
    assert cfg["reasoning"] == "alto" and json.loads((camp.root / "configuracoes.json").read_text())["num_ctx"] == 65536
    with client.stream("POST", f"/api/conversas/{cid}/refazer") as r:
        assert "event: done" in "".join(r.iter_text())
    assert len(client.get(f"/api/conversas/{cid}").json()["messages"]) == 2
    assert client.delete(f"/api/conversas/{cid}").json()["ok"]


def test_modelo_sem_raciocinio_e_outros_modelos(ollama):
    b = OllamaBackend("qwen3:14b", ollama, reasoning="desligado")
    assert b._think() is False
    assert OllamaBackend("gpt-oss:20b", ollama, reasoning="alto")._think() == "high"
    assert OllamaBackend("llama3:8b", ollama, reasoning="medio")._think() is True


def test_limite_de_etapas_forca_resposta_sem_ferramentas(ollama):
    class TB:
        def call(self, name, args, conv_id=None):
            return "resultado"

    class Loop(OllamaBackend):
        def chat(self, messages, tools=None, on_delta=None, cancel=None):
            from campanario_nucleo.llm import Reply, ToolCall
            if tools:
                return Reply(tool_calls=[ToolCall("1", "executar_codigo", {"codigo": "1"})])
            return Reply(content="Parcial: o que consegui.")

    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    res = run_turn(Loop("m", ollama), msgs, TB(), [{"type": "function"}], lambda *a: None, max_steps=3)
    assert res.status == "limit" and res.answer.startswith("Parcial") and res.calls == 3


class FakeOpenAI(BaseHTTPRequestHandler):
    log_message = lambda *a, **k: None  # noqa: E731
    seen: list = []

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.seen.append(d)
        if any(m["role"] == "tool" for m in d["messages"]):
            chunks = [{"choices": [{"delta": {"content": "Pronto: "}}]}, {"choices": [{"delta": {"content": "1"}}]},
                      {"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 9,
                                                                                     "completion_tokens": 2}}]
        else:   # chamada de ferramenta fragmentada (como o llama.cpp envia)
            chunks = [{"choices": [{"delta": {"reasoning_content": "pensar"}}]},
                      {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {
                          "name": "executar_codigo", "arguments": "{\"codigo\": \"pri"}}]}}]},
                      {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "nt(1)\"}"}}]}}]},
                      {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for c in chunks:
            self.wfile.write(f"data: {json.dumps(c)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


def test_backend_compativel_openai_streaming_com_ferramentas():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        b = OpenAIBackend("gpt-oss-20b", f"http://127.0.0.1:{srv.server_address[1]}")
        r = b.chat([{"role": "user", "content": "x"}], [{"type": "function", "function": {"name": "executar_codigo"}}])
        assert r.thinking == "pensar" and r.tool_calls[0].arguments == {"codigo": "print(1)"}
        assert FakeOpenAI.seen[-1]["reasoning_effort"] == "medium"
        msgs = [{"role": "user", "content": "x"}, b.assistant_message(r), b.tool_message(r.tool_calls[0], "1")]
        r2 = b.chat(msgs)
        assert r2.content == "Pronto: 1" and r2.tokens_in == 9
        sent = FakeOpenAI.seen[-1]["messages"]
        assert sent[1]["tool_calls"][0]["id"] == "c1" and sent[2]["tool_call_id"] == "c1"
    finally:
        srv.shutdown()


def test_copia_da_biblioteca_do_brainlab(camp, tmp_path):
    from campanario_lab.cognition.store import KnowledgeStore as OldStore

    lab = tmp_path / "lab_data"
    old = OldStore(lab / "knowledge.sqlite3")
    csv = tmp_path / "planilha.csv"
    csv.write_text("item,valor\ncaneta,2\nlapis,1\n", encoding="utf-8")
    old.add_file(csv)
    assert camp.status()["brainlab_library"]
    assert camp.import_brainlab_library() == 1
    tables = camp.store.tables()
    assert tables and camp.store.load_table(tables[0]["id"]).shape == (2, 2)
    assert camp.store.search("caneta")
    assert Path(tables[0]["csv_path"]).parent == camp.store.tables_dir


def test_interromper_preserva_o_texto_ja_gerado(ollama):
    import threading as th

    from campanario_nucleo.llm import Cancelled

    class Slow(OllamaBackend):
        def chat(self, messages, tools=None, on_delta=None, cancel=None):
            on_delta("text", "Primeira parte da resposta")
            cancel.set()
            raise Cancelled()

    ev = th.Event()
    res = run_turn(Slow("m", ollama), [{"role": "user", "content": "u"}], None, [], lambda *a: None, ev)
    assert res.status == "cancelled" and res.answer == "Primeira parte da resposta"
