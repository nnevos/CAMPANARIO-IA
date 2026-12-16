"""M16.11 — aprendizado entre conversas (testes DETERMINISTICOS e SIMULADOS).

Provam o mecanismo: captura com citacao literal, consolidacao por atividade (sem duplicar, com recorrencia, correcao
com historico, excecao pontual que nao vira regra, regras por sistema, projeto e perfil), persistencia apos reiniciar
e a recuperacao no prompt de uma conversa independente (Roteiro = modelo roteirizado). NAO provam que o modelo real
classifica bem nem que a resposta muda: isso e medido em `viability/aprendizado_real.py` (modelo real).
"""
from __future__ import annotations

import pytest

from campanario_nucleo.service import Campanario
from campanario_nucleo.v4 import compreensao as comp_mod

from test_m17_v4 import Roteiro, _comp

ATV = "criar ficha de personagem de RPG"


@pytest.fixture()
def ap(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rot = Roteiro()
    c = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    c.update_settings({"embed_model": "off", "pdf_engine": "pdfplumber", "motor": "v4", "auto_titles": False,
                       "reflexao": False, "memoria_automatica": True, "aprendizado": True})
    c.rotinas.candidatas_conversa = lambda: []
    yield c, rot
    c.close()


def _conv(camp, uid, *agentes, projeto=None):
    conv = camp.db.create_conversation(user_id=uid)
    for a in agentes or ("morgana",):
        camp.participantes.add(conv["id"], a)
    if projeto is not None:
        camp.db.db.execute("UPDATE conversations SET projeto=? WHERE id=?", (projeto, conv["id"]))
        camp.db.db.commit()
    return camp.db.conversation(conv["id"])


def _cap(aprendizados=(), atual=ATV, formas=("montar personagem de jogo de mesa",), memorias=()):
    return {"memorias": list(memorias), "aprendizados": list(aprendizados), "atividade_atual": atual,
            "outras_formas": list(formas)}


VALE = {"geral": "sempre", "sistema": "so_neste_sistema", "projeto": "so_neste_projeto",
        "so_esta_vez": "so_neste_pedido"}


def _item(texto, citacao, tipo="estrutura", aplica_a="geral", contexto="", natureza="instrucao", corrige="",
          atividade=ATV, classe=None):
    d = {"atividade": atividade, "tipo": tipo, "texto": texto, "vale_para": VALE[aplica_a], "sistema": contexto,
         "natureza": natureza, "corrige": corrige, "citacao": citacao}
    if classe:
        d["_classe"] = classe
    return d


def _sim(n=1):
    return [{"a_resultado_do_pedido": "uma ficha de personagem", "b_e_essa_atividade": "sim"}] * n


def _rev(*itens):
    return {"itens": [{"n": i + 1, "classe": c, "substitui": sub} for i, (c, sub) in enumerate(itens)]}


ENSINA = {"a_o_que_a_mensagem_faz": "ensina", "b_resposta": "ensina"}


def test_mensagem_que_so_pede_nao_grava_nada(ap):
    """O portao da revisao: a captura listou o proprio pedido como instrucao; a mensagem so pede -> nada e gravado."""
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    a = camp.motor_v4.aprendizado
    msg = "Cria uma ficha de uma ladina em Pathfinder."
    dados = _cap([_item("Criar uma ficha de ladina em Pathfinder", "Cria uma ficha de uma ladina em Pathfinder")])
    rot.estruturadas = [{"a_o_que_a_mensagem_faz": "pede uma ficha", "b_resposta": "so_pede"}]
    info = a.revisar_captura(conv, msg, dados, rot)
    assert info["portao"] == "so_pede" and info["chamadas"] == 1
    rel = a.consolidar(conv, dados, None, msg)
    assert rel["pedidos"] and not rel["novos"] and a.procedimentos() == []


def _procs(camp):
    return camp.motor_v4.aprendizado.procedimentos()


MSG_A = ("Toda ficha minha tem que ter uma secao Ganchos de historia com tres ganchos. E nao invente poderes: o que "
         "nao estiver no livro marque como a conferir.")


def _ensinar(camp, uid):
    conv = _conv(camp, uid)
    dados = _cap([_item("A ficha tem uma secao 'Ganchos de historia' com tres ganchos",
                        "tem que ter uma secao Ganchos de historia com tres ganchos"),
                  _item("Nao inventar poderes; o que nao estiver no livro fica marcado como 'a conferir'",
                        "nao invente poderes", tipo="erro", natureza="correcao")])
    rel = camp.motor_v4.aprendizado.consolidar(conv, dados, None, MSG_A)
    return conv, rel


# ------------------------------------------------------------------ consolidacao (deterministico)
def test_captura_exige_citacao_literal_e_cria_procedimento(ap):
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    dados = _cap([_item("A ficha tem Ganchos de historia", "tem que ter uma secao Ganchos de historia"),
                  _item("Use sempre D&D", "use sempre D&D")])          # a 2a nao esta na mensagem
    rel = camp.motor_v4.aprendizado.consolidar(conv, dados, None, MSG_A)
    assert len(rel["novos"]) == 1 and rel["descartados"][0]["motivo"].startswith("sem citacao")
    procs = camp.motor_v4.aprendizado.procedimentos()
    assert [p["dados"]["atividade"] for p in procs] == [ATV]
    it = procs[0]["dados"]["itens"][0]
    assert it["user_id"] == uid and it["origens"][0]["conv"] == conv["id"] and it["estado"] == "ativo"
    # o texto indexado (visivel em buscas de qualquer perfil) nao carrega os itens da pessoa
    assert "Ganchos" not in procs[0]["text"] and ATV in procs[0]["text"]


def test_repeticao_reforca_sem_duplicar_e_vira_recorrente(ap):
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    _ensinar(camp, uid)
    conv2 = _conv(camp, uid)
    msg = "lembra: secao Ganchos de historia com tres ganchos, sempre"
    rel = camp.motor_v4.aprendizado.consolidar(conv2, _cap([_item(
        "A ficha tem uma secao 'Ganchos de historia' com tres ganchos", "secao Ganchos de historia com tres ganchos")]),
        None, msg)
    assert rel["repetidos"] and not rel["novos"]
    p = camp.motor_v4.aprendizado.procedimentos()[0]
    ativos = [i for i in p["dados"]["itens"] if i["estado"] == "ativo"]
    assert len(ativos) == 2
    assert len({o["conv"] for o in ativos[0]["origens"]}) == 2
    txt, _ = camp.motor_v4.aprendizado.bloco(conv2, "ficha", _procs(camp))
    assert "repetido em 2 conversas" in txt


def test_correcao_substitui_com_historico_e_excecao_nao_vira_regra(ap):
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv, _ = _ensinar(camp, uid)
    a = camp.motor_v4.aprendizado
    p = a.procedimentos()[0]
    convc = _conv(camp, uid)
    msg = ("Mudei de ideia: a partir de agora sao dois ganchos, nao tres. E so nesta ficha pode deixar sem "
           "equipamentos.")
    rel = a.consolidar(convc, _cap([
        _item("A ficha tem uma secao 'Ganchos de historia' com dois ganchos", "a partir de agora sao dois ganchos",
              natureza="correcao", corrige=f"p{p['id']}.1"),
        _item("Ficha sem equipamentos", "so nesta ficha pode deixar sem equipamentos", aplica_a="so_esta_vez")]),
        None, msg)
    assert rel["substituidos"] == [{"antes": f"p{p['id']}.1", "depois": f"p{p['id']}.3"}]
    assert rel["excecoes"] == ["Ficha sem equipamentos"]
    p = a.procedimentos()[0]
    d = p["dados"]
    assert d["versao"] == 2
    velho = next(i for i in d["itens"] if i["id"] == 1)
    assert velho["estado"] == "substituido" and velho["substituido_por"] == 3      # nao apagado
    assert any(h["antes"].endswith("tres ganchos") and h["depois"].endswith("dois ganchos") for h in d["historico"])
    assert not any("equipamentos" in i["texto"] for i in d["itens"])              # excecao pontual nao e regra
    ep = next(e for e in d["episodios"] if e["conv"] == convc["id"])
    assert ep["excecoes"] == ["Ficha sem equipamentos"]
    txt, info = a.bloco(_conv(camp, uid), "nova ficha", a.procedimentos())
    assert "dois ganchos" in txt and "tres ganchos" not in txt and "equipamentos" not in txt
    # o item valido anterior (nao inventar poderes) continua
    assert "Nao inventar poderes" in txt and len(info["itens"]) == 2


def test_correcao_de_item_composto_preserva_o_resto(ap):
    """O modelo junta duas instrucoes num item; a correcao de uma parte usa o item inteiro reescrito pela revisao."""
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    a = camp.motor_v4.aprendizado
    msg = "toda ficha comeca com a linha Sistema e termina com Ganchos de historia com tres ganchos"
    a.consolidar(_conv(camp, uid), _cap([_item("Comecar com a linha Sistema e terminar com tres Ganchos de historia",
                                               "toda ficha comeca com a linha Sistema")]), None, msg)
    pid = a.procedimentos()[0]["id"]
    novo = _item("Dois ganchos de historia", "agora sao dois ganchos", natureza="correcao", classe="regra")
    novo.update(_substitui=f"p{pid}.1", _corrigido="Comecar com a linha Sistema e terminar com dois Ganchos de historia")
    rel = a.consolidar(_conv(camp, uid), _cap([novo]), None, "a partir de agora sao dois ganchos")
    assert rel["substituidos"]
    ativo = [i for i in a.procedimentos()[0]["dados"]["itens"] if i["estado"] == "ativo"]
    assert [i["texto"] for i in ativo] == ["Comecar com a linha Sistema e terminar com dois Ganchos de historia"]


def test_repetido_na_mesma_mensagem_e_corrigido_com_seta(ap):
    from campanario_nucleo.v4.aprendizado import _contem_literal, _so_texto
    assert _contem_literal("o que voce nao conferiu no livro, marque com a conferir",
                           "E nao invente: o que você não conferiu no livro marque com (a conferir).")
    assert not _contem_literal("marque com a conferir sempre", "marque com (a conferir).")
    assert not _contem_literal("conferir", "nao confere")
    assert _so_texto("p2.1: tres ganchos -> dois ganchos") == "dois ganchos"
    assert _so_texto("p12.3: Use a tabela") == "Use a tabela"
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    a = camp.motor_v4.aprendizado
    msg = "toda ficha comeca com a linha Sistema e termina com Ganchos de historia"
    rel = a.consolidar(_conv(camp, uid), _cap([
        _item("Comecar com a linha Sistema e terminar com Ganchos de historia", "toda ficha comeca com a linha Sistema",
              classe="regra"),
        dict(_item("Comecar com a linha Sistema", "comeca com a linha Sistema", classe="repetido"), _repete="n1")]),
        None, msg)
    assert len(rel["novos"]) == 1 and rel["duplicados"][0].startswith("n1:") and not rel["repetidos"]
    pid = a.procedimentos()[0]["id"]
    rel = a.consolidar(_conv(camp, uid), _cap([dict(_item("Linha Sistema no topo", "linha Sistema no topo",
                                                          classe="repetido"), _repete=f"p{pid}.1")]),
                       None, "linha Sistema no topo, como sempre")
    assert rel["repetidos"] == [f"p{pid}.1"] and not rel["novos"]
    it = a.procedimentos()[0]["dados"]["itens"][0]
    assert len({o["conv"] for o in it["origens"]}) == 2                       # recorrencia registrada


def test_regras_por_sistema_e_identificacao_do_sistema(ap):
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    msg = "Em Ordem Paranormal o NEX define os poderes; consulte o livro de regras antes de escolher poderes."
    a = camp.motor_v4.aprendizado
    a.consolidar(conv, _cap([
        _item("O NEX define os poderes disponiveis", "o NEX define os poderes", tipo="regra", aplica_a="sistema",
              contexto="Ordem Paranormal"),
        _item("Consulte o livro de regras do sistema antes de escolher poderes", "consulte o livro de regras",
              tipo="passo")]), None, msg)
    com, _ = a.bloco(_conv(camp, uid), "ficha de ocultista em Ordem Paranormal", a.procedimentos())
    assert "Regras especificas de Ordem Paranormal" in com and "NEX define" in com
    sem, _ = a.bloco(_conv(camp, uid), "ficha de mago para D&D 5e", a.procedimentos())
    assert "NEX define" not in sem and "Ha tambem regras proprias de: Ordem Paranormal" in sem
    assert "nao valem para outros sistemas" in sem and "pergunte qual e" in sem and "Consulte o livro" in sem


def test_perfis_nao_se_contaminam_e_projeto_fica_no_projeto(ap):
    camp, _ = ap
    neves = camp.usuarios.create("Neves")["id"]
    ana = camp.usuarios.create("Ana")["id"]
    _ensinar(camp, neves)
    a = camp.motor_v4.aprendizado
    conv_p = _conv(camp, neves, projeto=7)
    a.consolidar(conv_p, _cap([_item("Usar o brasao da Ordem no cabecalho", "use o brasao da Ordem",
                                     aplica_a="projeto")]), None, "neste projeto use o brasao da Ordem no topo")
    a.consolidar(conv_p, _cap([_item("Agilidade e o atributo de reflexos", "Agilidade e reflexos", tipo="regra",
                                     aplica_a="sistema", contexto="Ordem Paranormal")]), None,
                 "Em Ordem Paranormal: Agilidade e reflexos, lembre")
    txt_ana, _ = a.bloco(_conv(camp, ana), "ficha Ordem Paranormal", a.procedimentos())
    assert "Ganchos" not in txt_ana and "brasao" not in txt_ana             # preferencias de outro perfil: nao
    assert "Agilidade" in txt_ana and "informado por outra pessoa" in txt_ana   # regra de sistema: sim, rotulada
    assert [p["dados"]["atividade"] for p in a.visiveis(_conv(camp, ana))] == [ATV]
    fora, _ = a.bloco(_conv(camp, neves), "ficha", a.procedimentos())
    dentro, _ = a.bloco(_conv(camp, neves, projeto=7), "ficha", a.procedimentos())
    assert "brasao" not in fora and "brasao" in dentro and "so neste projeto" in dentro
    anon = camp.db.create_conversation(anonima=True)
    assert len(a.visiveis(anon)) == 1                                      # anonimo: so a regra de sistema
    so_regra, _ = a.bloco(anon, "ficha Ordem Paranormal", a.procedimentos())
    assert "Agilidade" in so_regra and "Ganchos" not in so_regra


def test_candidatas_e_reconhecimento_focado(ap):
    """A pre-selecao so decide QUEM perguntar; a pergunta focada (uma por candidata) decide. 'nao' = nada no prompt."""
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    _ensinar(camp, uid)
    a = camp.motor_v4.aprendizado
    conv = _conv(camp, uid)
    assert a.candidatas(conv, "preciso criar uma ficha de personagem")
    rot.estruturadas = [{"a_resultado_do_pedido": "uma descricao de personagem de livro", "b_e_essa_atividade": "nao"}]
    procs, reg = a.reconhecer(conv, "crie um personagem para meu livro", rot)
    assert procs == [] and reg["candidatas"][0]["resposta"] == "nao"
    rot.estruturadas = _sim()
    procs, reg = a.reconhecer(conv, "faz uma ficha de mago", rot)
    assert [p["dados"]["atividade"] for p in procs] == [ATV] and reg["confirmadas"]
    rot.estruturadas = ["isto nao e json"]                 # falha do modelo: nada entra (nao chuta)
    assert a.reconhecer(conv, "faz uma ficha", rot)[0] == []
    assert a.bloco(conv, "qualquer", [])[0] == ""
    outra = _conv(camp, camp.usuarios.create("Ana")["id"])
    assert a.candidatas(outra, "faz uma ficha de personagem") == []     # nada visivel para Ana


def test_pedido_nao_vira_regra_e_sistema_so_quando_a_pessoa_o_escreveu(ap):
    camp, _ = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    a = camp.motor_v4.aprendizado
    msg = "Faz um mago elfo nivel 3. Sempre comece com a linha Sistema."
    rel = a.consolidar(conv, _cap([
        _item("Criar um mago elfo de nivel 3", "Faz um mago elfo nivel 3", classe="pedido"),
        _item("Comecar a ficha com a linha Sistema", "Sempre comece com a linha Sistema", aplica_a="sistema",
              contexto="D&D 5e", classe="regra")]), None, msg)
    assert rel["pedidos"] == ["Criar um mago elfo de nivel 3"] and len(rel["novos"]) == 1
    it = a.procedimentos()[0]["dados"]["itens"][0]
    assert it["aplica_a"] == "geral" and it["contexto"] == ""         # "D&D 5e" nao foi escrito pela pessoa
    rel = a.consolidar(conv, _cap([_item("Pular a tabela", "agora pode pular a tabela", classe="excecao")]), None,
                       "agora pode pular a tabela")
    assert rel["excecoes"] == ["Pular a tabela"] and not rel["novos"]
    outra = _conv(camp, uid)
    rel = a.consolidar(outra, _cap([_item("E-mail curto", "curto desta vez", classe="excecao", atividade="e-mail")],
                                   atual="escrever e-mail"), None, "faz curto desta vez")
    assert rel["excecoes"] and len(a.procedimentos()) == 1              # excecao sozinha nao cria atividade


def test_procedimento_global_da_ferramenta_nao_entra_com_aprendizado(ap):
    """r7: a Morgana gravou por `lembrar` um procedimento global ("toda ficha comeca com Sistema"); ele entrava no
    texto de um livro, num e-mail e na ficha de outro perfil. Com o aprendizado ligado, so o bloco do aprendizado."""
    camp, _ = ap
    camp.memory.add("A partir de agora todas as fichas comecam com a linha Sistema", "procedimento",
                    author="agente:morgana")
    com, _ = camp.memory.context_block("fichas com a linha Sistema", procedimentos=True)
    sem, _ = camp.memory.context_block("fichas com a linha Sistema", procedimentos=False)
    assert "linha Sistema" in com and "linha Sistema" not in sem


def test_persiste_apos_reiniciar_o_servico(ap, tmp_path):
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    _ensinar(camp, uid)
    camp.close()
    novo = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    try:
        txt, _ = novo.motor_v4.aprendizado.bloco(_conv(novo, uid), "ficha", _procs(novo))
        assert "Ganchos de historia" in txt
    finally:
        novo.close()


def test_revisao_pela_pessoa_e_api(ap):
    from fastapi.testclient import TestClient
    from campanario_nucleo.web import API_VERSION, create_app
    camp, _ = ap
    assert API_VERSION >= 20
    uid = camp.usuarios.create("Neves")["id"]
    camp.usuarios.set_current(uid)
    _ensinar(camp, uid)
    cl = TestClient(create_app(camp))
    procs = cl.get("/api/aprendizado").json()["procedimentos"]
    assert procs[0]["atividade"] == ATV and len(procs[0]["itens"]) == 2
    pid = procs[0]["id"]
    r = cl.put(f"/api/aprendizado/{pid}/itens/2", json={"estado": "revogado"})
    assert r.status_code == 200 and r.json()["estado"] == "revogado"
    txt, _ = camp.motor_v4.aprendizado.bloco(_conv(camp, uid), "ficha", _procs(camp))
    assert "Nao inventar poderes" not in txt
    outro = camp.usuarios.create("Ana")["id"]
    camp.usuarios.set_current(outro)
    assert cl.put(f"/api/aprendizado/{pid}/itens/1", json={"estado": "revogado"}).status_code == 403
    assert cl.put(f"/api/aprendizado/{pid}/itens/99", json={"estado": "revogado"}).status_code == 404


# ------------------------------------------------------------------ compreensao
def test_compreensao_nao_muda():
    hab = [{"agente": "morgana", "nome": "Morgana"}]
    assert "atividades" not in comp_mod.schema_para(hab)["properties"]
    assert "atividades" not in comp_mod.SCHEMA["properties"]


# ------------------------------------------------------------------ fluxo completo simulado (A -> B -> C)
def _laco(rot):
    return [c for c in rot.chamadas if c["formato"] is None]


def test_fluxo_a_b_c_simulado(ap):
    """Conversa A ensina; B (independente) recebe o procedimento no prompt sem a pessoa repetir; C corrige; D ve a
    versao nova. Morgana e Todd usam a mesma infraestrutura. SIMULADO: prova o caminho dos dados ate o prompt."""
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    a = _conv(camp, uid)
    # A: pedido + ensino (compreensao, resposta, captura)
    rot.estruturadas = [_comp(["tarefa"], pergunta="Faca uma ficha de ocultista"),
                        _cap([_item("A ficha tem uma secao 'Ganchos de historia' com tres ganchos",
                                    "tem que ter uma secao Ganchos de historia com tres ganchos")]),
                        ENSINA, {"tipo": "como_fazer_sempre"}, {"e": "regra"},   # revisao: portao, tipo, pedido
                        {"a_trabalho_pedido": "ficha", "b_nome_geral": ATV,      # atividade nova: nome geral
                         "c_outras_formas": ["montar personagem de jogo de mesa"]}]
    rot.respostas = ["Aqui esta a ficha."]
    out = camp.send(a["id"], "Faca uma ficha de ocultista. " + MSG_A, lambda *x: None)
    cap = camp.db.messages(a["id"])[-1]["meta"]["v4"]["aprendizado_capturado"]
    assert cap["novos"] and out["author"] == "agente:morgana"
    # nada aprendido antes: compreensao + captura + 3 perguntas da revisao + nome da atividade (sem reconhecimento)
    assert len([c for c in rot.chamadas if c["formato"] is not None]) == 6
    # B: conversa nova, outras palavras; a compreensao reconhece a atividade da lista
    b = _conv(camp, uid)
    rot.chamadas.clear()
    rot.estruturadas = [_comp(["tarefa"], pergunta="monte um personagem combatente"), *_sim(),
                        _cap(atual=ATV, formas=())]
    rot.respostas = ["Ficha do combatente com Ganchos de historia."]
    out = camp.send(b["id"], "monte um personagem combatente pra mim", lambda *x: None)
    assert ATV in rot.chamadas[1]["messages"][1]["content"]                # pergunta focada sobre a atividade
    assert out["meta"]["v4"]["aprendizado_reconhecimento"]["confirmadas"]
    sistema = _laco(rot)[0]["messages"][0]["content"]
    assert "Aprendido com a pessoa em conversas anteriores" in sistema and "Ganchos de historia" in sistema
    assert out["meta"]["v4"]["aprendizado"]["procedimentos"]
    ep = camp.motor_v4.aprendizado.procedimentos()[0]["dados"]["episodios"]
    assert {e["conv"] for e in ep} == {a["id"], b["id"]}                    # a atividade aconteceu em 2 conversas
    # C: correcao (a captura ve os itens conhecidos com id)
    c = _conv(camp, uid, "todd")
    pid = camp.motor_v4.aprendizado.procedimentos()[0]["id"]
    rot.chamadas.clear()
    rot.estruturadas = [_comp(["tarefa"], pergunta="ficha de especialista"), *_sim(),
                        _cap([_item("A ficha tem 'Ganchos de historia' com dois ganchos", "agora sao dois ganchos",
                                    natureza="correcao")]),
                        ENSINA, {"tipo": "como_fazer_sempre"}, {"e": "regra"},
                        {"a_parte": "ganchos", "b_mesmo_ponto_que": f"p{pid}.1", "c_relacao": "muda"},
                        {"texto": "A ficha tem uma secao 'Ganchos de historia' com dois ganchos"}]
    rot.respostas = ["Certo, dois ganchos."]
    out = camp.send(c["id"], "Todd, faz uma de especialista; agora sao dois ganchos", lambda *x: None)
    assert out["author"] == "agente:todd"
    assert f"[p{pid}.1]" in rot.chamadas[-6]["messages"][1]["content"]       # captura recebeu o item com id
    assert f"p{pid}.1" in str(rot.chamadas[-2]["formato"])                    # comparacao: ids reais em enum
    assert "Mensagem da pessoa" not in rot.chamadas[-1]["messages"][1]["content"]   # reescrita sem o pedido
    cap = camp.db.messages(c["id"])[-1]["meta"]["v4"]["aprendizado_capturado"]
    assert cap["substituidos"] and cap["revisao"]["chamadas"] == 5
    assert "Ganchos de historia" in _laco(rot)[0]["messages"][0]["content"]   # Todd recebeu o mesmo aprendizado
    # D: outra conversa independente ve so a versao nova
    d = _conv(camp, uid)
    rot.chamadas.clear()
    rot.estruturadas = [_comp(["tarefa"], pergunta="ficha"), *_sim(), _cap(atual="", formas=())]
    rot.respostas = ["ok"]
    camp.send(d["id"], "faz outra ficha", lambda *x: None)
    sistema = _laco(rot)[0]["messages"][0]["content"]
    assert "dois ganchos" in sistema and "tres ganchos" not in sistema


def test_sem_nada_aprendido_o_prompt_e_o_esquema_nao_mudam(ap):
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    rot.estruturadas = [_comp(["conversa"], pergunta="oi"), _cap(atual="", formas=())]
    rot.respostas = ["oi!"]
    out = camp.send(conv["id"], "oi", lambda *x: None)
    assert len([c for c in rot.chamadas if c["formato"] is not None]) == 2   # compreensao + captura, nada mais
    assert "Aprendido com a pessoa" not in _laco(rot)[0]["messages"][0]["content"]
    assert "aprendizado" not in out["meta"]["v4"]
    assert camp.motor_v4.aprendizado.procedimentos() == []


def test_falha_da_captura_nao_derruba_a_resposta(ap):
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    rot.estruturadas = [_comp(["conversa"], pergunta="oi"), "isto nao e json"]
    rot.respostas = ["oi!"]
    out = camp.send(conv["id"], "oi", lambda *x: None)
    assert out["content"] == "oi!"


def test_memoria_pessoal_continua_a_confirmar_na_mesma_chamada(ap):
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    conv = _conv(camp, uid)
    rot.estruturadas = [_comp(["conversa"], pergunta="oi"),
                        _cap(atual="", formas=(), memorias=[{"texto": "A pessoa prefere ser chamada de Neves",
                                                            "tipo": "usuario", "citacao": "me chame de Neves"}])]
    rot.respostas = ["Combinado!"]
    ev = []
    camp.send(conv["id"], "oi, me chame de Neves", lambda k, d: ev.append(k))
    assert "memorias_propostas" in ev
    m = [x for x in camp.memory.active("usuario") if "Neves" in x["text"]][0]
    assert m["author"] == "extraido"


def test_correcao_alcanca_o_item_composto_do_mesmo_ponto(ap):
    """r7: o item composto ("Sistema... e tres ganchos") ficava ativo ao lado da correcao de "tres ganchos"."""
    camp, rot = ap
    uid = camp.usuarios.create("Neves")["id"]
    a = camp.motor_v4.aprendizado
    msg = "toda ficha comeca com a linha Sistema e termina com tres ganchos de historia"
    a.consolidar(_conv(camp, uid), _cap([
        _item("Comecar com a linha Sistema e terminar com tres ganchos", "toda ficha comeca com a linha Sistema"),
        _item("Terminar com tres ganchos de historia", "termina com tres ganchos de historia")]), None, msg)
    pid = a.procedimentos()[0]["id"]
    conv = _conv(camp, uid)
    msg2 = "a partir de agora sao dois ganchos"
    dados = _cap([_item("Usar dois ganchos", "a partir de agora sao dois ganchos")])
    dados["_candidatos"] = [pid]
    rot.estruturadas = [ENSINA, {"tipo": "como_fazer_sempre"}, {"e": "regra"},
                        {"a_parte": "ganchos", "b_mesmo_ponto_que": f"p{pid}.2", "c_relacao": "muda"},
                        {"texto": "Terminar com dois ganchos de historia"},
                        {"a_parte": "ganchos", "b_mesmo_ponto_que": f"p{pid}.1", "c_relacao": "muda"},
                        {"texto": "Comecar com a linha Sistema e terminar com dois ganchos"}]
    a.revisar_captura(conv, msg2, dados, rot)
    rel = a.consolidar(conv, dados, None, msg2, [pid])
    assert {s["antes"] for s in rel["substituidos"]} == {f"p{pid}.1", f"p{pid}.2"}
    ativos = [i["texto"] for i in a.procedimentos()[0]["dados"]["itens"] if i["estado"] == "ativo"]
    assert sorted(ativos) == ["Comecar com a linha Sistema e terminar com dois ganchos",
                              "Terminar com dois ganchos de historia"]
