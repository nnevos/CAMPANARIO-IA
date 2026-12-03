"""Sessao 13: correcao das regressoes da conversa coletiva.

- composicao REAL no prompt (o Campanario nao e agente; 0 agentes sem integrantes; silenciados marcados);
- integrante unico silenciado nao fala; mencao (`para`) da prioridade sem mudar a composicao; `somente` explicito;
- contrato versionado da API (deteccao de servidor antigo aberto) e persistencia dos integrantes entre reinicios.

Testes DETERMINISTICOS (prompt, persistencia, API) e SIMULADOS (Ollama falso com decisoes roteirizadas). Eles provam o
mecanismo, nao a qualidade das decisoes de quem fala, que depende do modelo real."""
from __future__ import annotations

import json

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.service import Campanario
from campanario_nucleo.web import API_VERSION


def _grupo(camp, *slugs):
    conv = camp.db.create_conversation()
    for s in slugs:
        camp.participantes.add(conv["id"], s)
    return conv["id"]


def _sys(camp, cid, agent=""):
    conv = camp.db.conversation(cid)
    return camp.system_prompt(conv, camp.toolbox(cid))


def test_sem_agentes_nao_ha_conversa_nem_inferencia(camp):
    # sessao 14 (substitui a conversa neutra da sessao 13): sem integrante, o Campanario nao responde
    import pytest

    from campanario_nucleo.service import SemInterlocutor

    cid = _grupo(camp)
    n = len(FakeOllama.requests)
    with pytest.raises(SemInterlocutor) as e:
        camp.send(cid, "Quantos agentes ha aqui?", _collect()[1])
    assert e.value.codigo == "sem_integrantes"
    assert len(FakeOllama.requests) == n and camp.db.messages(cid) == []      # nada gravado, nada gerado


def test_composicao_real_com_dois_e_com_silenciado(camp):
    cid = _grupo(camp, "morgana", "todd")
    blk = camp.integrantes_block(camp.db.conversation(cid), "morgana")
    assert blk.count("agentes:") == 1 and "2 agentes: Morgana (voce), Todd" in blk
    assert "nao e um integrante" in blk and "nao conta" in blk
    camp.participantes.mute(cid, "todd", True)
    blk = camp.integrantes_block(camp.db.conversation(cid), "morgana")
    assert "Todd (silenciado: acompanha, mas nao fala)" in blk
    # no grupo, o bloco GRUPO do coordenador traz a mesma contagem
    FakeOllama.coord = [json.dumps({"proximo": "morgana"}), json.dumps({"proximo": None})]
    camp.participantes.mute(cid, "todd", False)
    camp.send(cid, "oi", _collect()[1])
    sysp = [r for r in FakeOllama.requests if "## Persona ativa: Morgana" in r["messages"][0]["content"]][-1]
    sysp = sysp["messages"][0]["content"]
    assert "Integrantes (2 agentes)" in sysp and "nao um integrante nem um agente" in sysp


def test_unico_integrante_silenciado_nao_fala(camp):
    import pytest

    from campanario_nucleo.service import SemInterlocutor

    cid = _grupo(camp, "morgana")
    camp.participantes.mute(cid, "morgana", True)
    n = len(FakeOllama.requests)
    with pytest.raises(SemInterlocutor) as e:
        camp.send(cid, "oi", _collect()[1])
    assert e.value.codigo == "todos_silenciados"
    assert len(FakeOllama.requests) == n                     # nenhuma chamada ao modelo
    assert camp.db.messages(cid) == []


def test_mencao_da_prioridade_sem_mudar_a_composicao(camp):
    cid = _grupo(camp, "morgana", "todd")
    # mencionou Todd (fala primeiro, sem chamada de coordenacao), mas Morgana tambem quis complementar:
    # a mencao e prioridade, nao exclusividade
    FakeOllama.coord = [json.dumps({"proximo": "morgana", "funcao": "complementar"}), json.dumps({"proximo": None})]
    fim = camp.send(cid, "@Todd o que acha?", _collect()[1], para=["todd"])
    assert [f["agente"] for f in fim["falas"]] == ["todd", "morgana"]
    assert [p["agente"] for p in camp.participantes.list(cid)] == ["morgana", "todd"]   # composicao intacta


def test_somente_explicito_limita_a_quem_foi_chamado(camp):
    cid = _grupo(camp, "morgana", "todd")
    n = len(FakeOllama.requests)
    FakeOllama.coord = [json.dumps({"proximo": "morgana"}), json.dumps({"proximo": None})]
    fim = camp.send(cid, "Só o Todd: e aí?", _collect()[1], para=["todd"], somente=True)
    assert [f["agente"] for f in fim["falas"]] == ["todd"]
    assert len(FakeOllama.requests) == n + 1                 # so o turno do Todd: nenhuma coordenacao extra
    # a mensagem seguinte volta ao coletivo, sem nada guardado
    FakeOllama.coord = [json.dumps({"proximo": "morgana"}), json.dumps({"proximo": None})]
    fim = camp.send(cid, "e vocês?", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]


def test_contrato_da_api_e_rotas_de_integrantes(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    cl = TestClient(create_app(camp))
    assert cl.get("/api/whoami").json()["api"] == API_VERSION
    assert cl.get("/api/estado").json()["api"] == API_VERSION
    cid = cl.post("/api/conversas", json={"participantes": []}).json()["id"]
    ps = cl.post(f"/api/conversas/{cid}/participantes", json={"agente": "morgana"}).json()
    ps = cl.post(f"/api/conversas/{cid}/participantes", json={"agente": "todd"}).json()
    assert [p["agente"] for p in ps] == ["morgana", "todd"]
    ps = cl.patch(f"/api/conversas/{cid}/participantes/todd", json={"agente": "todd", "silenciado": True}).json()
    assert [p["silenciado"] for p in ps] == [False, True]
    assert [p["agente"] for p in cl.get(f"/api/conversas/{cid}").json()["participantes"]] == ["morgana", "todd"]
    ps = cl.delete(f"/api/conversas/{cid}/participantes/morgana").json()
    assert [p["agente"] for p in ps] == ["todd"]
    r = cl.post(f"/api/conversas/{cid}/mensagens", json={"content": "oi", "para": ["todd"], "somente": True})
    assert r.status_code == 409 and r.json()["codigo"] == "todos_silenciados"   # Todd segue silenciado: aviso do sistema
    cl.patch(f"/api/conversas/{cid}/participantes/todd", json={"agente": "todd", "silenciado": False})
    r = cl.post(f"/api/conversas/{cid}/mensagens", json={"content": "oi", "para": ["todd"], "somente": True})
    assert r.status_code == 200                                  # campo aceito pelo contrato


def test_integrantes_persistem_entre_reinicios(camp, tmp_path):
    cid = _grupo(camp, "morgana", "todd")
    camp.participantes.mute(cid, "todd", True)
    url = camp.settings.url
    camp.close()
    c2 = Campanario(tmp_path / "dados")
    c2.update_settings({"url": url, "embed_model": "off"})
    try:
        ps = c2.participantes.list(cid)
        assert [(p["agente"], p["silenciado"]) for p in ps] == [("morgana", False), ("todd", True)]
    finally:
        c2.close()
        camp.close = lambda: None                                # fixture ja fechada acima


def test_agente_novo_usa_a_mesma_arquitetura(camp):
    camp.personas.create({"nome": "Iris", "resumo": "curiosa"})
    cid = _grupo(camp, "iris", "todd")
    blk = camp.integrantes_block(camp.db.conversation(cid), "iris")
    assert "2 agentes: Iris (voce), Todd" in blk
    FakeOllama.coord = [json.dumps({"proximo": "iris"}), json.dumps({"proximo": None})]
    fim = camp.send(cid, "oi", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["iris"]
