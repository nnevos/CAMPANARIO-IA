"""Perfis, sessao anonima, autoria e escopos de memoria (sessao 12). Testes DETERMINISTICOS (sem modelo): provam o
isolamento que impede um agente de presumir quem e a pessoa ou de ver memorias de outro perfil/agente."""
from __future__ import annotations

import sqlite3

import pytest
from test_nucleo import camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.db import Database
from campanario_nucleo.memoria import Escopo, Memoria, _origem
from campanario_nucleo.tools import ToolError


def _conv(camp, user_id=-1, anonima=False, persona=""):
    c = camp.db.create_conversation(user_id=user_id, anonima=anonima)
    if persona:
        camp.db.set_persona(c["id"], persona)
    camp.toolboxes.pop(c["id"], None)
    tb = camp.toolbox(c["id"])
    return camp.db.conversation(c["id"]), tb


def test_perfil_principal_e_atual(camp):
    perfis = camp.usuarios.list()
    assert len(perfis) == 1 and perfis[0]["criador"] == 1 and perfis[0]["atual"]
    assert perfis[0]["nome"] == "Perfil principal"           # nenhum nome presumido
    ana = camp.usuarios.create("Ana")
    camp.usuarios.set_current(ana["id"])
    assert camp.db.create_conversation()["user_id"] == ana["id"]
    with pytest.raises(ValueError):
        camp.usuarios.delete(perfis[0]["id"])                 # o criador nao e removido


def test_memorias_pessoais_nao_vazam_entre_perfis(camp):
    principal = camp.usuarios.current_id()
    ana = camp.usuarios.create("Ana")["id"]
    c1, tb1 = _conv(camp, principal)
    tb1.call("lembrar", {"informacao": "Chama-se Lucas e mora em Recife", "tipo": "usuario"})
    camp.db.add_message(c1["id"], "user", "Meu projeto secreto do telhado solar")
    c2, tb2 = _conv(camp, ana)
    camp.db.add_message(c2["id"], "user", "oi, quem sou eu?")
    sp = camp.system_prompt(camp.db.conversation(c2["id"]), tb2)
    assert "Lucas" not in sp and 'Nome do perfil, escrito na interface: "Ana"' in sp
    assert "criador deste Campanario e outro perfil" in sp
    rec = tb2.call("recordar", {"consulta": "Lucas telhado solar Recife"})
    assert "Lucas" not in rec and "telhado" not in rec
    with pytest.raises(ToolError, match="outro perfil"):
        tb2.call("ler_conversa_anterior", {"conversa_id": c1["id"]})
    mid = camp.memory.active("usuario")[0]["id"]
    with pytest.raises(ToolError, match="nao pertence"):
        tb2.call("esquecer_memoria", {"memoria_id": mid})
    # o dono continua vendo
    sp1 = camp.system_prompt(camp.db.conversation(c1["id"]), tb1)
    assert "Chama-se Lucas" in sp1


def test_sessao_anonima(camp):
    camp.memory.add("Prefere respostas curtas", "usuario")
    c, tb = _conv(camp, anonima=True)
    assert c["anonima"] == 1 and c["user_id"] is None
    camp.db.add_message(c["id"], "user", "oi")
    sp = camp.system_prompt(c, tb)
    assert "Sessao anonima" in sp and "respostas curtas" not in sp
    with pytest.raises(ToolError, match="anonima"):
        tb.call("lembrar", {"informacao": "Gosta de jazz", "tipo": "usuario"})
    assert "fato" in tb.call("lembrar", {"informacao": "Jazz surgiu em Nova Orleans", "tipo": "fato"})
    assert camp.db.messages(c["id"])[0]["author"] == "anonimo"
    # conversas anonimas nao aparecem para nenhum perfil
    assert c["id"] not in [x["id"] for x in camp.db.conversations(user=camp.usuarios.current_id())]


def test_memoria_individual_e_relacional_dos_agentes(camp):
    uid = camp.usuarios.current_id()
    ana = camp.usuarios.create("Ana")["id"]
    c, tb = _conv(camp, uid, persona="morgana")
    tb.presentes = [f"usuario:{uid}", "agente:todd"]
    tb.call("lembrar", {"informacao": "Gosto de céus sem lua para observar", "tipo": "persona"})
    tb.call("lembrar", {"informacao": "Gosta de discutir mitologia comigo", "tipo": "relacao", "sobre": "usuario"})
    tb.call("lembrar", {"informacao": "Todd discorda de mim sobre astrologia", "tipo": "relacao", "sobre": "Todd"})
    with pytest.raises(ToolError, match="nao e participante"):
        tb.call("lembrar", {"informacao": "x", "tipo": "relacao", "sobre": "Fulano"})
    rel = camp.memory.active("relacao")
    assert {m["about"] for m in rel} == {f"usuario:{uid}", "agente:todd"}
    assert all(m["author"] == "agente:morgana" for m in rel)
    m_esc = Escopo(uid, "morgana")
    blk, _ = camp.memory.context_block("astronomia", escopo=m_esc, presentes=[f"usuario:{uid}", "agente:todd"])
    assert "céus sem lua" in blk and "mitologia" in blk and "astrologia" in blk
    # Todd nao ve a memoria individual nem as relacoes de Morgana
    blk_t, _ = camp.memory.context_block("astronomia", escopo=Escopo(uid, "todd"))
    assert "céus sem lua" not in blk_t and "mitologia" not in blk_t
    # Morgana com outra pessoa: a relacao com o primeiro perfil nao aparece
    blk_a, _ = camp.memory.context_block("astronomia", escopo=Escopo(ana, "morgana"), presentes=[f"usuario:{ana}"])
    assert "mitologia" not in blk_a and "céus sem lua" in blk_a
    # o Campanario neutro nao guarda memoria de persona
    c2, tb2 = _conv(camp, uid)
    with pytest.raises(ToolError, match="so um agente"):
        tb2.call("lembrar", {"informacao": "x", "tipo": "persona"})


def test_autoria_das_mensagens(camp):
    uid = camp.usuarios.current_id()
    c, _tb = _conv(camp, uid)
    camp.db.add_message(c["id"], "user", "oi")
    camp.db.add_message(c["id"], "assistant", "ola", {"persona": {"slug": "todd"}})
    camp.db.add_message(c["id"], "assistant", "ola neutro")
    assert [m["author"] for m in camp.db.messages(c["id"])] == [f"usuario:{uid}", "agente:todd", "campanario"]


def test_migracao_preserva_dados_e_marca_origem(tmp_path):
    p = tmp_path / "antigo.sqlite3"
    c = sqlite3.connect(p)
    c.executescript(
        "CREATE TABLE conversations(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, created REAL, updated REAL, "
        "summary TEXT DEFAULT '', summary_upto INTEGER DEFAULT 0);"
        "CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER, role TEXT, content TEXT, meta TEXT,"
        " created REAL);"
        "CREATE TABLE memories(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created REAL);"
        "CREATE TABLE legacy_imports(kind TEXT, source_id TEXT, target_id INTEGER, imported REAL);"
        "INSERT INTO conversations(title, created, updated) VALUES('velha', 1, 1);"
        "INSERT INTO messages(conv_id, role, content, meta, created) VALUES(1,'user','oi','{}',1);"
        "INSERT INTO messages(conv_id, role, content, meta, created) VALUES(1,'assistant','ola',"
        "'{\"persona\": {\"slug\": \"morgana\"}}',2);"
        "INSERT INTO memories(text, created) VALUES('Nome: Fulano de Tal', 1);"
        "INSERT INTO memories(text, created) VALUES('Gosta de café', 2);"
        "INSERT INTO legacy_imports VALUES('memoria', '7', 1, 3);")
    c.commit()
    c.close()
    db = Database(p)
    mem = Memoria(db)
    ms = {m["text"]: m for m in mem.active()}
    assert len(ms) == 2 and ms["Nome: Fulano de Tal"]["author"] == "importado" and ms["Gosta de café"]["author"] == "anterior"
    assert ms["Gosta de café"]["user_id"] == 1 and db.conversation(1)["user_id"] == 1
    assert [m["author"] for m in db.messages(1)] == ["usuario:1", "agente:morgana"]
    blk, _ = mem.context_block("oi")
    # sessao 13: memorias pessoais nao confirmadas nao entram sozinhas no contexto (origem do "Neves"); so a contagem
    assert "Fulano" not in blk and "café" not in blk and "2 memoria(s) antiga(s)" in blk
    found = mem.search("Fulano", 5, escopo=Escopo(1, ""))
    assert found and "importada do Campanario anterior; confirme antes de afirmar" in _origem(found[0])
    # confirmada pela pessoa na interface: volta ao contexto
    mem.confirm(ms["Nome: Fulano de Tal"]["id"])
    blk, _ = mem.context_block("oi")
    assert "Nome: Fulano de Tal" in blk and "1 memoria(s) antiga(s)" in blk


def test_api_de_perfis(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    cl = TestClient(create_app(camp))
    base = cl.get("/api/usuarios").json()
    principal = base["atual"]
    bia = cl.post("/api/usuarios", json={"nome": "Bia", "descricao": "irmã"}).json()
    cid_p = cl.post("/api/conversas").json()["id"]
    assert cl.put("/api/usuarios/atual", json={"id": bia["id"]}).json()["atual"] == bia["id"]
    cid_b = cl.post("/api/conversas").json()["id"]
    assert [c["id"] for c in cl.get("/api/conversas").json()] == [cid_b]         # cada perfil ve as suas
    assert {c["id"] for c in cl.get("/api/conversas?perfil=todos").json()} >= {cid_p, cid_b}
    cid_a = cl.post("/api/conversas?anonima=true").json()
    assert cid_a["anonima"] == 1
    camp.memory.add("Bia gosta de vôlei", "usuario")
    assert [m["text"] for m in cl.get(f"/api/memorias?perfil={bia['id']}").json()] == ["Bia gosta de vôlei"]
    assert cl.put(f"/api/usuarios/{bia['id']}", json={"nome": "Beatriz"}).json()["nome"] == "Beatriz"
    assert cl.delete(f"/api/usuarios/{principal}").status_code == 400
    r = cl.delete(f"/api/usuarios/{bia['id']}").json()
    assert r["ok"] and r["atual"] == principal and cl.get(f"/api/memorias?perfil={bia['id']}").json() == []
    assert cl.put("/api/usuarios/atual", json={"id": None}).json()["atual"] is None   # modo anonimo
