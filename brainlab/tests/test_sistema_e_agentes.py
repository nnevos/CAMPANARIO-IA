"""Sessao 14: separacao definitiva entre sistema e agentes.

O Campanario e o sistema; toda resposta conversacional tem um agente responsavel. Sem agente disponivel, o backend
NAO inicia geracao (nem por API direta) e devolve uma mensagem operacional deterministica. Conversa nova recebe todos
os agentes habilitados; Reconhecimento e conduzido pelos agentes e grava o tratamento real da pessoa no perfil.

Testes DETERMINISTICOS (estado, rotas, persistencia) e SIMULADOS (Ollama falso). Provam o mecanismo de despacho, nao
a naturalidade das conversas, que depende do modelo real."""
from __future__ import annotations

import json

import pytest
from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.service import SemInterlocutor
from campanario_nucleo.usuarios import PERFIL_PRINCIPAL, author_label


def _cliente(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    return TestClient(create_app(camp))


def _sem_personas(camp):
    for p in camp.personas.list():
        camp.personas.delete(p["slug"])


def test_sistema_sem_nenhum_agente_nao_conversa_nem_pela_api(camp):
    _sem_personas(camp)
    cl = _cliente(camp)
    st = cl.get("/api/estado").json()
    assert st["agentes"] == 0 and st["agentes_disponiveis"] == 0
    assert cl.get("/api/interlocutor").json()["codigo"] == "sem_agentes"
    cid = cl.post("/api/conversas").json()["id"]
    assert cl.get(f"/api/conversas/{cid}").json()["participantes"] == []
    n = len(FakeOllama.requests)
    r = cl.post(f"/api/conversas/{cid}/mensagens", json={"content": "oi"})
    assert r.status_code == 409 and r.json()["codigo"] == "sem_agentes" and r.json()["sistema"] is True
    assert "Crie seu primeiro agente" in r.json()["detail"]
    for rota in ("continuar", "refazer"):
        assert cl.post(f"/api/conversas/{cid}/{rota}").status_code == 409
    assert len(FakeOllama.requests) == n and camp.db.messages(cid) == []        # nenhuma inferencia, nada gravado
    # o resto do sistema continua acessivel sem agentes
    assert cl.get("/api/memorias").status_code == 200 and cl.get("/api/documentos").status_code == 200
    assert cl.get("/api/config").status_code == 200


def test_primeiro_agente_e_conversa_nova_com_todos_os_habilitados(camp):
    cl = _cliente(camp)
    iris = cl.post("/api/personas", json={"nome": "Iris", "resumo": "curiosa"}).json()
    cl.put("/api/personas/todd", json={"habilitado": False})                 # indisponivel: fora do padrao
    c = cl.post("/api/conversas").json()
    assert [p["agente"] for p in c["participantes"]] == sorted(["morgana", iris["slug"]])
    sub = cl.post("/api/conversas", json={"participantes": ["morgana"]}).json()  # subconjunto escolhido
    assert [p["agente"] for p in sub["participantes"]] == ["morgana"]
    # o padrao vale so para conversas novas: a composicao existente nao muda
    cl.put("/api/personas/todd", json={"habilitado": True})
    assert [p["agente"] for p in cl.get(f"/api/conversas/{sub['id']}").json()["participantes"]] == ["morgana"]


def test_agente_desabilitado_nao_fala_e_bloqueia_se_for_o_unico(camp):
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "todd")
    camp.personas.update("todd", {"habilitado": False})
    with pytest.raises(SemInterlocutor) as e:
        camp.send(cid, "oi", _collect()[1])
    assert e.value.codigo == "agentes_indisponiveis"
    # no grupo, o desabilitado nao entra na lista de quem pode falar
    camp.participantes.add(cid, "morgana")
    assert [p["agente"] for p in camp.participantes.ativos(cid)] == ["morgana"]
    blk = camp.integrantes_block(camp.db.conversation(cid), "morgana")
    assert "Todd (desabilitado: nao fala)" in blk


def test_toda_resposta_tem_agente_responsavel(camp):
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "morgana")
    events, emit = _collect()
    out = camp.send(cid, "oi", emit)
    assert out["author"] == "agente:morgana"
    assert [m["author"] for m in camp.db.messages(cid)][-1] == "agente:morgana"
    assert all(d.get("author", "agente:").startswith("agente:") for k, d in events if k == "done")
    with pytest.raises(SemInterlocutor):                    # nao existe turno do Campanario neutro
        camp._turno(cid, emit, None, agente="")


def test_remover_todos_preserva_historico_e_bloqueia_refazer_sem_apagar(camp):
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "morgana")
    camp.send(cid, "oi", _collect()[1])
    antes = camp.db.messages(cid)
    camp.participantes.remove(cid, "morgana")
    with pytest.raises(SemInterlocutor) as e:
        camp.regenerate(cid, _collect()[1])
    assert e.value.codigo == "sem_integrantes"
    assert camp.db.messages(cid) == antes                    # a resposta anterior nao foi apagada
    with pytest.raises(SemInterlocutor):
        camp.continuar(cid, _collect()[1])


def test_conversa_antiga_sem_agentes_continua_legivel_e_volta_com_integrante(camp):
    cid = camp.db.create_conversation("Conversa anterior", origin="legado")["id"]
    camp.db.add_message(cid, "user", "Oi, Campanario")
    camp.db.add_message(cid, "assistant", "Ola! (resposta antiga)")
    camp.db.db.execute("UPDATE messages SET author='campanario' WHERE conv_id=? AND role='assistant'", (cid,))
    camp.db.db.commit()
    assert camp.interlocutor(cid)["codigo"] == "sem_integrantes"
    camp.participantes.add(cid, "todd")
    camp.send(cid, "E agora?", _collect()[1])
    req = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    hist = req["messages"][1:]
    # a fala antiga fica como registro historico, nunca atribuida ao Todd nem tratada como dele
    assert hist[1]["role"] == "user" and hist[1]["content"].startswith("[Campanario (registro antigo)]: Ola!")
    assert [m["author"] for m in camp.db.messages(cid)][:2] == [f"usuario:{camp.usuarios.current_id()}", "campanario"]


def test_prompt_trata_o_campanario_como_sistema(camp):
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "morgana")
    sp = camp.system_prompt(camp.db.conversation(cid), camp.toolbox(cid))
    assert sp.startswith("Voce e um agente que habita o Campanario") and "nao e um agente nem um interlocutor" in sp
    assert "fato verificado, inferencia, hipotese, opiniao sua ou incerteza" in sp
    assert "interface neutra" not in sp


def test_tratamento_da_pessoa_sem_identificador_interno(camp):
    uid = camp.usuarios.current_id()
    assert camp.usuarios.get(uid)["nome"] == PERFIL_PRINCIPAL
    assert camp.usuarios.tratamento(uid) == "Pessoa"
    assert author_label(f"usuario:{uid}", camp.usuarios) == "Pessoa"
    cid = camp.db.create_conversation()["id"]
    camp.participantes.add(cid, "morgana")
    sp = camp.system_prompt(camp.db.conversation(cid), camp.toolbox(cid))
    assert "nunca o use como nome ou forma de tratamento" in sp


def test_reconhecimento_conduzido_pelos_agentes_grava_tratamento(camp):
    cl = _cliente(camp)
    c = cl.post("/api/conversas", json={"reconhecimento": True, "participantes": ["morgana", "todd"]}).json()
    assert c["modo"] == "reconhecimento" and len(c["participantes"]) == 2
    tb = camp.toolbox(c["id"])
    tb.user_id = camp.usuarios.current_id()
    tb.persona = "morgana"
    sp = camp.system_prompt(camp.db.conversation(c["id"]), tb)
    assert "## Conversa de reconhecimento" in sp and "registrar_tratamento" in sp
    assert "registrar_tratamento" in {t["function"]["name"] for t in tb.schemas(has_documents=False)}
    # a pessoa disse como quer ser chamada: o agente registra no perfil real
    assert "registrado" in tb.call("registrar_tratamento", {"tratamento": "  Lu  "})
    uid = camp.usuarios.current_id()
    assert camp.usuarios.get(uid)["tratamento"] == "Lu" and camp.usuarios.tratamento(uid) == "Lu"
    sp = camp.system_prompt(camp.db.conversation(c["id"]), tb)
    assert 'prefere ser chamada de "Lu"' in sp
    # o agente abre o reconhecimento (rodada espontanea coordenada pelo modelo; aqui, decisoes simuladas)
    FakeOllama.coord = [json.dumps({"proximo": "todd", "funcao": "apresentar-se"}), json.dumps({"proximo": None})]
    fim = camp.continuar(c["id"], _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["todd"]
    # editavel nos Ajustes
    assert cl.put(f"/api/usuarios/{uid}", json={"tratamento": "Luiza"}).json()["tratamento"] == "Luiza"


def test_sessao_anonima_nao_recebe_ferramenta_de_tratamento(camp):
    c = camp.db.create_conversation(anonima=True)
    camp.participantes.add(c["id"], "morgana")
    tb = camp.toolbox(c["id"])
    tb.user_id = None
    assert "registrar_tratamento" not in {t["function"]["name"] for t in tb.schemas(has_documents=False)}


def test_reconhecimento_individual_o_agente_abre_a_conversa(camp):
    c = camp.db.create_conversation(modo="reconhecimento")
    camp.participantes.preencher_padrao(c["id"], ["morgana"])
    fim = camp.continuar(c["id"], _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]          # sem chamada de coordenacao
    assert [m["author"] for m in camp.db.messages(c["id"])] == ["agente:morgana"]
    # depois de aberta, "deixar conversarem" com um agente so nao o faz falar sozinho de novo
    assert camp.continuar(c["id"], _collect()[1])["falas"] == []


def test_reconhecimento_em_grupo_nao_fica_mudo(camp):
    # o coordenador (simulado) diz que ninguem fala: no Reconhecimento recem-aberto, abre quem tem mais iniciativa;
    # numa conversa comum, o silencio decidido pelo modelo e respeitado (test_coletivo)
    c = camp.db.create_conversation(modo="reconhecimento")
    camp.participantes.preencher_padrao(c["id"], ["morgana", "todd"])
    FakeOllama.coord = [json.dumps({"proximo": None}), json.dumps({"proximo": None})]
    fim = camp.continuar(c["id"], _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]          # iniciativa 60 x 45
