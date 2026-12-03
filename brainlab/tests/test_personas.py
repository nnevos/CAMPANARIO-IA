"""Personas (sessao 11): opcionais, editaveis, removiveis, com memoria propria; sem persona nada muda.
Testes DETERMINISTICOS com modelo falso: provam o encaminhamento (prompt, memoria, API), nao a qualidade da voz da
persona, que depende do modelo real."""
from __future__ import annotations

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.db import Database
from campanario_nucleo.personas import Personas, slugify


def test_exemplos_semeados_uma_vez_e_removiveis(tmp_path):
    db = Database(tmp_path / "p.sqlite3")
    ps = Personas(db)
    assert [p["slug"] for p in ps.list()] == ["morgana", "todd"]
    assert ps.delete("todd")
    assert [p["slug"] for p in Personas(Database(tmp_path / "p.sqlite3")).list()] == ["morgana"]   # nao volta
    nova = ps.create({"nome": "Morgana", "fala": "formal", "acento": "inexistente"})
    assert nova["slug"] == "morgana-2" and nova["acento"] == "ciano"
    assert ps.update("morgana-2", {"resumo": "outra"})["resumo"] == "outra"
    assert slugify("Ágata Ñ!") == "agata-n"


def test_prompt_com_e_sem_persona(camp):
    conv = camp.db.create_conversation()
    camp.db.add_message(conv["id"], "user", "oi")
    tb = camp.toolbox(conv["id"])
    neutro = camp.system_prompt(camp.db.conversation(conv["id"]), tb)
    assert "Persona ativa" not in neutro and "Morgana" not in neutro
    camp.db.set_persona(conv["id"], "morgana")
    sp = camp.system_prompt(camp.db.conversation(conv["id"]), tb)
    assert "Persona ativa: Morgana" in sp and "persona artificial" in sp and "Nunca muda fatos" in sp
    # a parte tecnica do prompt e identica: a persona so acrescenta o bloco de identidade e muda a composicao real
    # da conversa (sessao 13: "## Integrantes desta conversa" diz 0 agentes no neutro e 1 com a persona)
    def tecnica(t):
        return t.split("\n## Integrantes desta conversa")[0].rstrip()
    assert "1 agente: Morgana (voce)" in sp and "## Integrantes desta conversa" not in neutro
    assert tecnica(sp.replace(camp.personas.prompt_block("morgana") + "\n", "", 1)) == tecnica(neutro)


def test_memoria_da_persona_e_meta_da_resposta(camp):
    conv = camp.db.create_conversation()
    camp.db.set_persona(conv["id"], "todd")
    events, emit = _collect()
    out = camp.send(conv["id"], "Oi, tudo bem?", emit)
    assert out["meta"]["persona"] == {"slug": "todd", "nome": "Todd", "acento": "rubi"}
    tb = camp.toolbox(conv["id"])
    assert "persona (lembranca" in str(tb.schemas(has_documents=False))
    tb.call("lembrar", {"informacao": "Todd acha que café coado é melhor que expresso", "tipo": "persona"})
    m = camp.memory.active("persona", persona="todd")
    assert [x["text"] for x in m] == ["Todd acha que café coado é melhor que expresso"]
    camp.db.add_message(conv["id"], "user", "qual café você prefere?")
    assert "café coado" in camp.system_prompt(camp.db.conversation(conv["id"]), tb)
    # remover a persona: conversas voltam ao neutro e a memoria dela some
    camp.personas.delete("todd")
    assert camp.db.conversation(conv["id"])["persona"] == "" and camp.memory.active("persona", persona="todd") == []


def test_api_personas(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    p = client.post("/api/personas", json={"nome": "Lia", "fala": "breve", "acento": "violeta"}).json()
    assert p["slug"] == "lia" and client.post("/api/personas", json={"nome": " "}).status_code == 400
    assert client.put("/api/personas/lia", json={"resumo": "guia"}).json()["resumo"] == "guia"
    cid = client.post("/api/conversas").json()["id"]
    assert client.put(f"/api/conversas/{cid}/persona", json={"persona": "nao-existe"}).status_code == 404
    client.put(f"/api/conversas/{cid}/persona", json={"persona": "lia"})
    assert client.get(f"/api/conversas/{cid}").json()["persona"] == "lia"
    assert client.delete("/api/personas/lia").json()["ok"]
    assert client.get(f"/api/conversas/{cid}").json()["persona"] == ""
    assert {x["slug"] for x in client.get("/api/personas").json()} == {"morgana", "todd"}
