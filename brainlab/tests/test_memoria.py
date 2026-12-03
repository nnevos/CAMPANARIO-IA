"""Memoria (sessao 11): tipos, deduplicacao, correcao com historico, recuperacao por contexto e memoria episodica.
Testes DETERMINISTICOS (sem modelo) e um teste de ferramentas pelo Toolbox; nao medem inteligencia."""
from __future__ import annotations

from test_nucleo import FakeOllama, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.db import Database
from campanario_nucleo.memoria import Memoria, fts_query


def test_tipos_duplicata_e_similares(tmp_path):
    mem = Memoria(Database(tmp_path / "m.sqlite3"))
    a = mem.add("O usuário trabalha como engenheiro civil em Curitiba", "usuario")
    assert a["status"] == "novo"
    again = mem.add("o usuario  trabalha como ENGENHEIRO civil em curitiba", "usuario")
    assert again == {"id": a["id"], "status": "ja_existia", "similares": []}
    near = mem.add("O usuário agora trabalha como engenheiro de software em Curitiba", "usuario")
    assert near["status"] == "novo" and [m["id"] for m in near["similares"]] == [a["id"]]
    assert mem.add("x", "tipo_invalido")["id"] and mem.get(mem.active()[-1]["id"])["kind"] == "usuario"


def test_correcao_preserva_historico_e_apagar_remove_tudo(tmp_path):
    mem = Memoria(Database(tmp_path / "m.sqlite3"))
    a = mem.add("Projeto principal: reforma da cozinha", "usuario")["id"]
    b = mem.correct(a, "Projeto principal: reforma do banheiro (a cozinha terminou)")["id"]
    assert [m["id"] for m in mem.active()] == [b]
    assert [m["id"] for m in mem.history(b)] == [b, a] and mem.get(a)["status"] == "substituida"
    assert mem.search("cozinha reforma")[0]["id"] == b              # substituida nao volta pela busca
    assert mem.delete(b) and mem.get(a) is None and mem.active() == []


def test_contexto_recupera_so_o_relevante(tmp_path):
    db = Database(tmp_path / "m.sqlite3")
    mem = Memoria(db)
    mem.add("Prefere respostas objetivas", "usuario")
    mem.add("Para orçamentos de obra, somar 15% de reserva técnica funcionou bem", "procedimento")
    mem.add("A senha do wifi do sítio fica no caderno azul", "fato")
    for i in range(30):
        mem.add(f"Fato irrelevante número {i} sobre astronomia de estrelas", "fato")
    block, ids = mem.context_block("Monte um orçamento da obra da garagem")
    assert "Prefere respostas objetivas" in block and "reserva técnica" in block
    assert "wifi" not in block and block.count("astronomia") == 0
    assert "use recordar" in block.lower() or "Use recordar" in block
    assert mem.get(ids[-1])["uses"] >= 1                            # uso registrado (ranking futuro)


def test_memoria_de_persona_fica_separada(tmp_path):
    mem = Memoria(Database(tmp_path / "m.sqlite3"))
    mem.add("Gosto de astronomia e de noites claras", "persona", persona="morgana")
    mem.add("Acho astronomia entediante", "persona", persona="todd")
    assert [m["persona"] for m in mem.search("astronomia", persona="morgana")] == ["morgana"]
    block, _ = mem.context_block("vamos falar de astronomia", persona="todd")
    assert "entediante" in block and "noites claras" not in block
    block0, _ = mem.context_block("vamos falar de astronomia")
    assert "entediante" not in block0                                # sem persona: memorias de persona nao entram
    assert mem.add("geral", "persona")["id"] and mem.active("persona", persona="")[0]["persona"] == ""


def test_busca_em_conversas_anteriores_e_fts_seguro(tmp_path):
    db = Database(tmp_path / "m.sqlite3")
    mem = Memoria(db)
    c1 = db.create_conversation("Viagem")["id"]
    db.add_message(c1, "user", "Quero planejar a viagem para Lisboa em maio")
    db.add_message(c1, "assistant", "Sugiro três dias em Lisboa e dois no Porto.")
    c2 = db.create_conversation("Outra")["id"]
    db.add_message(c2, "user", "Receita de bolo")
    hits = mem.search_conversations("o que decidimos sobre Lisboa?", exclude_conv=c2)
    assert [h["conversa"] for h in hits] == [c1] and "«" in hits[0]["trecho"]
    assert mem.search_conversations("lisboa", exclude_conv=c1) == []
    assert fts_query('a" OR b; DROP') == '"drop"'                     # sem sintaxe FTS vinda do texto
    assert mem.search_conversations('"" ** NEAR(') == []


def test_bases_antigas_sao_migradas(tmp_path):
    import sqlite3
    p = tmp_path / "old.sqlite3"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE memories(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created REAL);"
                    "INSERT INTO memories(text, created) VALUES('Mora em Recife', 1);")
    c.commit()
    c.close()
    db = Database(p)
    assert db.memories()[0]["text"] == "Mora em Recife" and db.memories()[0]["kind"] == "usuario"
    assert Memoria(db).search("Recife")[0]["text"] == "Mora em Recife"


def test_ferramentas_de_memoria(camp):
    conv = camp.db.create_conversation()
    tb = camp.toolbox(conv["id"])
    tb.conv_id = conv["id"]
    out = tb.call("lembrar", {"informacao": "Usa o editor VS Code", "tipo": "usuario"})
    mid = int(out.split("[m")[1].split("]")[0])
    assert "ja estava" in tb.call("lembrar", {"informacao": "Usa o editor VS Code"})
    assert "atualizada" in tb.call("corrigir_memoria", {"memoria_id": f"[m{mid}]", "nova_informacao": "Usa o editor Neovim"})
    camp.db.add_message(camp.db.create_conversation()["id"], "user", "Configurar o Neovim com plugins de Python")
    rec = tb.call("recordar", {"consulta": "Neovim"})
    assert "Usa o editor Neovim" in rec and "Conversas anteriores" in rec
    other = int(rec.split("conversa ")[1].split(" ")[0])
    assert "plugins de Python" in tb.call("ler_conversa_anterior", {"conversa_id": other})
    new_id = camp.memory.active()[0]["id"]
    assert "apagada" in tb.call("esquecer_memoria", {"memoria_id": new_id}) and camp.memory.active() == []
    # o prompt do sistema traz as memorias relevantes e o guia de memoria
    camp.memory.add("Prefere tabelas em comparações", "usuario")
    camp.db.add_message(conv["id"], "user", "Compare dois notebooks")
    sp = camp.system_prompt(camp.db.conversation(conv["id"]), tb)
    assert "Prefere tabelas" in sp and "corrigir_memoria" in sp


def test_api_memoria(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    client = TestClient(create_app(camp))
    a = client.post("/api/memorias", json={"text": "Mora em Natal", "kind": "usuario"}).json()
    b = client.put(f"/api/memorias/{a['id']}", json={"text": "Mora em Fortaleza"}).json()
    assert [m["text"] for m in client.get("/api/memorias").json()] == ["Mora em Fortaleza"]
    assert [m["text"] for m in client.get(f"/api/memorias/{b['id']}/historico").json()] == ["Mora em Fortaleza",
                                                                                            "Mora em Natal"]
    assert client.put("/api/memorias/9999", json={"text": "x"}).status_code == 404
    client.delete(f"/api/memorias/{b['id']}")
    assert client.get("/api/memorias").json() == []
