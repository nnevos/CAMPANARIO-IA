"""Sessao 14: captura os pedidos EXATOS que o nucleo envia ao modelo (Ollama falso so para gravar), para reexecutar
no gpt-oss-20b real com rodar.py. Uso: capturar.py <saida.json>"""
import json, sys, threading, tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path
REPO = Path("/home/user/CAMPANARIO-IA")
sys.path[:0] = [str(REPO / "brainlab" / "tests"), str(REPO / "brainlab")]
if __name__ == "__main__":
    from test_nucleo import FakeOllama
    from campanario_nucleo.service import Campanario
    srv = ThreadingHTTPServer(("127.0.0.1", 11669), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    camp = Campanario(Path(tempfile.mkdtemp()) / "dados")
    camp.update_settings({"url": "http://127.0.0.1:11669", "embed_model": "off"})
    out = {}
    nada = lambda k, d: None
    def ultimo(pred):
        return [r for r in FakeOllama.requests if pred(r)][-1]
    def cortar(r):
        msgs = list(r["messages"])
        while msgs[-1]["role"] not in ("user",) and len(msgs) > 2:
            msgs.pop()
        return {"messages": msgs, "tools": r["tools"]}
    # A) individual: Todd e um calculo (ferramenta real esperada)
    c = camp.db.create_conversation()["id"]; camp.participantes.preencher_padrao(c, ["todd"])
    camp.send(c, "Quanto é 25% de 80?", nada)
    out["todd_25"] = cortar(ultimo(lambda r: r.get("tools") and "## Persona ativa: Todd" in r["messages"][0]["content"]))
    # B) Reconhecimento individual: Morgana abre a conversa vazia
    c = camp.db.create_conversation(modo="reconhecimento")["id"]; camp.participantes.preencher_padrao(c, ["morgana"])
    n = len(FakeOllama.requests)
    camp.continuar(c, nada)
    r = [x for x in FakeOllama.requests[n:] if x.get("tools")][0]
    out["recon_abertura"] = {"messages": r["messages"], "tools": r["tools"]}
    # C) Reconhecimento: a pessoa diz como prefere ser chamada (gravar no perfil e decisao do agente)
    camp.db.db.execute("UPDATE messages SET content=? WHERE conv_id=?", ("Oi! Eu sou a Morgana, um dos agentes deste Campanário. Como você prefere que eu te chame?", c))
    camp.db.db.commit()
    camp.send(c, "Pode me chamar de Lu.", nada)
    out["recon_tratamento"] = cortar(ultimo(lambda r: r.get("tools") and "## Persona ativa: Morgana" in r["messages"][0]["content"]))
    # D) coletivo: turno do Todd numa pergunta de opiniao + fato
    c = camp.db.create_conversation()["id"]; camp.participantes.preencher_padrao(c, ["morgana", "todd"])
    FakeOllama.coord = [json.dumps({"proximo": "todd", "funcao": "responder"}), json.dumps({"proximo": None})]
    camp.send(c, "Plutão é planeta? E o que vocês acham dessa decisão?", nada)
    out["grupo_todd"] = cortar(ultimo(lambda r: r.get("tools") and "## Persona ativa: Todd" in r["messages"][0]["content"]))
    camp.close()
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print({k: (len(v["messages"]), len(v["messages"][0]["content"]), [m["role"] for m in v["messages"]][-2:], len(v["tools"])) for k, v in out.items()})
