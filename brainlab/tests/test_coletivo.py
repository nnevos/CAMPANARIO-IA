"""Conversa coletiva, coordenacao de turnos e evolucao por reflexao (sessao 12).

Testes SIMULADOS: o Ollama falso devolve decisoes de coordenacao e reflexoes roteirizadas. Eles provam o mecanismo
(quem fala, limites, nada de laco infinito, autoria, contexto do grupo, reaproveitamento de ferramentas, isolamento e
validacao das memorias formadas), NAO a qualidade das decisoes, que depende do modelo real."""
from __future__ import annotations

import json

from test_nucleo import FakeOllama, _collect, camp, ollama  # noqa: F401  (fixtures)

from campanario_nucleo.coletivo import Coordenador


def _grupo(camp, *slugs):
    conv = camp.db.create_conversation()
    for s in slugs:
        camp.participantes.add(conv["id"], s)
    return conv["id"]


def _coord(*decisoes):
    FakeOllama.coord = [json.dumps(d) for d in decisoes]


def test_participantes_entram_saem_silenciam(camp):
    cid = _grupo(camp, "morgana")
    assert camp.db.conversation(cid)["persona"] == "morgana"          # um so agente = modo individual
    camp.participantes.add(cid, "todd")
    assert camp.db.conversation(cid)["persona"] == ""
    assert [p["agente"] for p in camp.participantes.ativos(cid)] == ["morgana", "todd"]
    camp.participantes.mute(cid, "todd", True)
    assert [p["agente"] for p in camp.participantes.ativos(cid)] == ["morgana"]
    camp.participantes.remove(cid, "morgana")
    assert [p["agente"] for p in camp.participantes.list(cid)] == ["todd"]
    camp.personas.delete("todd")
    assert camp.participantes.list(cid) == []


def test_rodada_com_dois_agentes_autoria_e_fim_natural(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "morgana", "funcao": "responder", "motivo": "pergunta para ela"},
           {"proximo": "todd", "funcao": "discordar", "motivo": "tem outra visao"},
           {"proximo": None})
    events, emit = _collect()
    fim = camp.send(cid, "Morgana, o que acha de astrologia?", emit)
    assert [f["agente"] for f in fim["falas"]] == ["morgana", "todd"] and fim["motivo"] == "pausa natural"
    assert fim["coordenacao"] == 3
    kinds = [k for k, _ in events]
    assert kinds.count("turn_start") == 2 and kinds.count("done") == 2 and kinds[-1] == "round_end"
    msgs = camp.db.messages(cid)
    assert [m["author"] for m in msgs] == [f"usuario:{camp.usuarios.current_id()}", "agente:morgana", "agente:todd"]
    assert msgs[1]["content"].startswith("Aqui é Morgana") and msgs[2]["content"].startswith("Aqui é Todd")  # rotulo removido
    # o agente ve as falas dos outros rotuladas com o nome, e as proprias como assistant
    req_todd = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    hist = req_todd["messages"][1:]
    assert hist[-1]["role"] == "user" and hist[-1]["content"].startswith("[Morgana]: Aqui é Morgana")
    sysp = req_todd["messages"][0]["content"]
    assert "## Conversa em grupo" in sysp and "discordar" in sysp and "Morgana" in sysp
    # identidade do agente vem no fim do prompt (prefixo comum reaproveitavel pelo cache do servidor)
    assert sysp.index("## Persona ativa") > sysp.index("Internet")


def test_limite_de_falas_e_ninguem_duas_vezes_seguidas(camp):
    # sessao 15: o teto e de seguranca (anti-ciclo), nao uma cota; aqui reduzido a 3 para o teste
    camp.update_settings({"coletivo_falas": 3, "coletivo_seguranca": 3})
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "morgana"}, {"proximo": "morgana"}, {"proximo": "todd"})   # 2a decisao invalida (repetida)
    events, emit = _collect()
    fim = camp.send(cid, "oi pessoal", emit)
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]           # repeticao encerra a rodada
    _coord({"proximo": "todd"}, {"proximo": "morgana"}, {"proximo": "todd"}, {"proximo": "morgana"})
    fim = camp.send(cid, "continuem", _collect()[1])
    assert len(fim["falas"]) == 3 and fim["motivo"] == "limite de seguranca"


def test_discussao_pedida_amplia_o_limite(camp):
    camp.update_settings({"coletivo_falas": 2, "coletivo_seguranca": 2, "coletivo_discussao": 5})
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "morgana", "discussao": True}, {"proximo": "todd"}, {"proximo": "morgana"},
           {"proximo": "todd"}, {"proximo": "morgana"}, {"proximo": "todd"})
    fim = camp.send(cid, "Debatam entre vocês: café coado ou expresso?", _collect()[1])
    assert len(fim["falas"]) == 5 and fim["motivo"] == "limite de seguranca"


def test_mensagem_dirigida_pela_interface_dispensa_coordenacao(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": None})
    fim = camp.send(cid, "uma pergunta", _collect()[1], para=["todd"])
    assert [f["agente"] for f in fim["falas"]] == ["todd"] and fim["coordenacao"] == 1   # so a decisao de continuar


def test_um_so_agente_responde_sem_chamada_de_coordenacao(camp):
    cid = _grupo(camp, "morgana")
    out = camp.send(cid, "Oi, tudo bem?", _collect()[1])
    assert out["meta"]["persona"]["slug"] == "morgana"
    assert not any(r["messages"][0]["content"].startswith("Voce coordena") for r in FakeOllama.requests)
    ativos = [{"agente": "morgana", "nome": "Morgana", "resumo": "", "iniciativa": 50}]
    c = Coordenador(lambda m: 1 / 0)
    assert c.proximo(ativos, [], ["morgana"], "morgana", 2, "x") is None and c.chamadas == 0


def test_espontaneo_so_fala_quem_tem_o_que_dizer(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": None})
    fim = camp.continuar(cid, _collect()[1])
    assert fim["falas"] == [] and fim["coordenacao"] == 1
    req = [r for r in FakeOllama.requests if r["messages"][0]["content"].startswith("Voce coordena")][-1]
    assert "Nao ha mensagem nova da pessoa" in req["messages"][1]["content"]


def test_coordenacao_quebrada_nao_deixa_a_pessoa_sem_resposta(camp):
    cid = _grupo(camp, "morgana", "todd")
    FakeOllama.coord = ["isto nao e json"]
    fim = camp.send(cid, "alguem?", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["morgana"]          # maior iniciativa (60 x 45)


def test_resultados_de_ferramentas_sao_reaproveitados_na_rodada(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "morgana"}, {"proximo": "todd", "funcao": "complementar"}, {"proximo": None})
    events, emit = _collect()
    camp.send(cid, "calcule 2 elevado a 10", emit)
    req_todd = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    sysp = req_todd["messages"][0]["content"]
    assert "Resultados de ferramentas ja obtidos" in sysp and "Morgana usou executar_codigo" in sysp and "1024" in sysp


def test_reflexao_grava_so_o_que_tem_evidencia(camp):
    from campanario_nucleo import reflexao
    cid = _grupo(camp, "morgana", "todd")
    uid = camp.usuarios.current_id()
    ids = [camp.db.add_message(cid, "user", "Morgana, eu adoro observar Saturno")]
    for i in range(reflexao.LIMIAR):
        ids.append(camp.db.add_message(cid, "assistant", f"fala {i}", {"persona": {"slug": "morgana"}}))
    assert reflexao.pendente(camp, cid, "morgana") and not reflexao.pendente(camp, cid, "todd")
    FakeOllama.reflexao = [json.dumps({"memorias": [
        {"tipo": "persona", "texto": "Passei a gostar de falar de Saturno", "evidencia": [ids[0], ids[1]]},
        {"tipo": "relacao", "sobre": f"usuario:{uid}", "texto": "Gosta de observar Saturno", "evidencia": [ids[0]]},
        {"tipo": "persona", "texto": "Invencao sem prova", "evidencia": [99999]},
        {"tipo": "relacao", "sobre": "usuario:999", "texto": "pessoa que nao esta aqui", "evidencia": [ids[0]]},
        {"tipo": "fato", "texto": "Saturno tem aneis", "evidencia": [ids[0]]}]})]
    feitas = reflexao.refletir(camp, cid, "morgana", camp._coord_chat)
    assert [f["texto"] for f in feitas] == ["Passei a gostar de falar de Saturno", "Gosta de observar Saturno"]
    rel = camp.memory.active("relacao", "morgana")
    assert rel[0]["about"] == f"usuario:{uid}" and rel[0]["author"] == "reflexao:morgana" and rel[0]["source_conv"] == cid
    assert not reflexao.pendente(camp, cid, "morgana")                  # marca avancou: nao reflete de novo o mesmo


def test_api_do_grupo(camp):
    from fastapi.testclient import TestClient

    from campanario_nucleo.web import create_app

    cl = TestClient(create_app(camp))
    cid = cl.post("/api/conversas", json={"participantes": []}).json()["id"]   # composicao escolhida: vazia
    assert [p["agente"] for p in cl.post(f"/api/conversas/{cid}/participantes", json={"agente": "todd"}).json()] == ["todd"]
    cl.post(f"/api/conversas/{cid}/participantes", json={"agente": "morgana"})
    assert cl.post(f"/api/conversas/{cid}/participantes", json={"agente": "nao-existe"}).status_code == 404
    ps = cl.patch(f"/api/conversas/{cid}/participantes/todd", json={"agente": "todd", "silenciado": True}).json()
    assert [p["silenciado"] for p in ps] == [True, False]
    assert len(cl.get(f"/api/conversas/{cid}").json()["participantes"]) == 2
    _coord({"proximo": "morgana"}, {"proximo": None})
    body = cl.post(f"/api/conversas/{cid}/mensagens", json={"content": "oi"}).text
    assert "event: turn_start" in body and "event: round_end" in body and '"nome": "Morgana"' in body
    _coord({"proximo": None})
    assert "event: round_end" in cl.post(f"/api/conversas/{cid}/continuar").text
    assert [p["agente"] for p in cl.delete(f"/api/conversas/{cid}/participantes/todd").json()] == ["morgana"]


# ---------------------------------------------------------------- sessao 15: convivencia
def test_quem_responde_por_ultimo_encerra_sem_nova_coordenacao(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "todd", "funcao": "responder", "ultima": True}, {"proximo": "morgana"})
    fim = camp.send(cid, "Bom dia!", _collect()[1])
    assert [f["agente"] for f in fim["falas"]] == ["todd"] and fim["coordenacao"] == 1


def test_segundo_agente_sabe_que_a_mensagem_ja_foi_respondida(camp):
    cid = _grupo(camp, "morgana", "todd")
    _coord({"proximo": "morgana"}, {"proximo": "todd", "funcao": "reagir", "foco": "o que Morgana disse"}, {"proximo": None})
    camp.send(cid, "Que dia bonito hoje", _collect()[1])
    req_todd = [r for r in FakeOllama.requests if "## Persona ativa: Todd" in r["messages"][0]["content"]][-1]
    sysp = req_todd["messages"][0]["content"]
    assert "ja foi respondida" in sysp and "Morgana" in sysp and "reagir" in sysp and "o que Morgana disse" in sysp
    coord = [r for r in FakeOllama.requests if r["messages"][0]["content"].startswith("Voce coordena")]
    assert "[Morgana]" in coord[1]["messages"][1]["content"]      # a coordenacao ve a fala real de Morgana


def test_cache_de_ferramentas_compartilhado_entre_agentes(tmp_path):
    from campanario_nucleo.db import Database
    from campanario_nucleo.tools import Toolbox
    tb = Toolbox(store=None, db=Database(tmp_path / "x.sqlite3"), files_dir=tmp_path / "arq")
    try:
        assert Toolbox.chave_cache("executar_codigo", {"codigo": "1"}) is None          # efeito/calculo: nao cacheia
        assert Toolbox.chave_cache("ler_pagina", {"url": "u", "atualizar": True}) is None  # pedido de atualizar
        import time as _t
        tb.preload_cache([{"ferramenta": "buscar_documentos", "args": {"consulta": "x"}, "saida": "TRECHO REAL",
                           "agente": "Morgana", "quando": _t.time()}])
        out = tb.call("buscar_documentos", {"consulta": "x"})
        assert out.startswith("(resultado reaproveitado: Morgana") and "TRECHO REAL" in out
        tb.preload_cache([{"ferramenta": "buscar_documentos", "args": {"consulta": "velho"}, "saida": "ANTIGO",
                           "agente": "Todd", "quando": _t.time() - 7200}])
        import pytest
        with pytest.raises(AttributeError):        # fora do prazo: consulta de novo (aqui sem base, logo falha)
            tb.call("buscar_documentos", {"consulta": "velho"})
    finally:
        tb.close()
