"""4.0.0-rc9: integridade e proveniencia das evidencias.

DETERMINISTICOS (funcoes puras e banco) e SIMULADOS (motor com o backend roteirizado `Roteiro`; web trocada por paginas
ficticias). Nada aqui mede a qualidade do modelo: isso e da bateria `viability/rc9_bateria.py` com modelos reais.
"""
from __future__ import annotations

import time

import pytest

from campanario_nucleo import service
from campanario_nucleo.v4 import evidencias as ev
from campanario_nucleo.v4 import verificacao as vf

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv

PAGINAS = {
    "https://camara.rioclaro.test/pl-12-2026": (
        "PL 12/2026 - Camara de Rio Claro",
        "# PL 12/2026\nAutoria: vereador Tomas Leal.\n\n## Votacoes\n\n"
        "| Item | A favor | Contra |\n|---|---|---|\n| Emenda 3 | 14 | 9 |\n| Emenda 4 | 9 | 14 |\n| Emenda 5 | 11 | 12 |\n\n"
        "- 10/03/2026\n  Plenario\n- Acao:\n  Votacao do destaque do artigo 17, sobre a taxa de coleta.\n\n"
        "- 10/03/2026\n  Plenario\n- Acao:\n  Rejeitado o destaque. Sim: 21; Nao: 33.\n\n"
        "- 10/03/2026\n  Plenario\n- Acao:\n  Votacao do destaque do artigo 40, sobre a frota.\n\n"
        "- 10/03/2026\n  Plenario\n- Acao:\n  Aprovado o destaque. Sim: 37; Nao: 18.\n"),
    "https://jornal.rioclaro.test/custo": (
        "Custo da coleta - Jornal de Rio Claro",
        "Segundo a prefeitura, a nova coleta custara R$ 4,2 milhoes por ano.\n\n"
        "O contrato inclui caminhoes novos e coleta seletiva nos bairros da zona norte, com pontos de entrega.\n\n"
        "A reportagem ouviu moradores que pedem horarios fixos e mais informacao sobre a separacao do lixo reciclavel."),
    "https://radio.rioclaro.test/custo": (
        "Secretaria preve custo maior - Radio Rio Claro",
        "A Secretaria de Obras estima que a coleta custara R$ 6,8 milhoes por ano.\n\n"
        "A estimativa considera a ampliacao da frota e o atendimento dos distritos rurais do municipio.\n\n"
        "Segundo a secretaria, o edital deve sair ainda neste semestre, depois da analise do tribunal de contas local."),
}
BUSCA = [{"titulo": t, "url": u, "resumo": "resumo curto"} for u, (t, _x) in PAGINAS.items()] + [
    {"titulo": "Coleta comeca em maio, diz blog", "url": "https://blog.rioclaro.test/maio", "resumo": "comeca em 05/05"}]


@pytest.fixture()
def web(monkeypatch):
    from campanario_nucleo import web_acesso
    from campanario_nucleo.web_acesso import Page, WebError

    def fetch(url, allow_private=False):
        if url in PAGINAS:
            t, x = PAGINAS[url]
            return Page(url=url, final_url=url, title=t, text=x, meta={"site": url.split("/")[2]}, fetched_at=time.time())
        raise WebError("404")
    monkeypatch.setattr(web_acesso, "fetch", fetch)
    monkeypatch.setattr(web_acesso, "search", lambda q, n=6, *a, **k: BUSCA[:n])


def _prompt(rap, esp, desde: tuple[int, int]) -> str:
    """Mensagem da pessoa como chegou ao modelo na primeira chamada do laco deste turno (com a evidencia anexada).
    A rota de conversa usa o perfil rapido; as demais, o especialista."""
    for b, n in ((esp, desde[1]), (rap, desde[0])):
        laco = [c for c in b.chamadas[n:] if c["formato"] is None]
        if laco:
            return laco[0]["messages"][-1]["content"]
    return ""


def _c(**k):
    base = _comp(k.pop("estrategias", ["atualidade"]), pergunta=k.pop("pergunta", "x"))
    base.update(fonte_pedida="", continua_pesquisa=k.pop("continua_pesquisa", False), fontes=k.pop("fontes", []))
    base.update(k)
    return base


def _pesquisa(camp, rap, esp, cid, resposta="ok", revisao=None):
    """Turno simulado: pesquisa e le as tres paginas (ferramentas reais, web ficticia). `revisao`: o que o modelo
    escreve se o sistema pedir a correcao (padrao: repete a resposta)."""
    rap.estruturadas = [_c(pergunta="pesquise a coleta de lixo de Rio Claro")]
    esp.respostas = [[("pesquisar_web", {"consulta": "coleta Rio Claro"})],
                     [("ler_pagina", {"url": u}) for u in PAGINAS], resposta, revisao or resposta,
                     revisao or resposta]
    return camp.send(cid, "pesquise a coleta de lixo de Rio Claro", lambda *a: None)


# ================================================================== Grupo 1 — proveniencia
def test_mesmo_endereco_tem_o_mesmo_id_e_cada_conversa_tem_o_seu(hibrido):  # noqa: F811
    camp, _r, _e = hibrido
    c = camp.db.db
    a = ev.registrar(c, 1, "https://x.test/a", titulo="A")
    b = ev.registrar(c, 1, "https://x.test/b/", titulo="B")
    assert ev.registrar(c, 1, "http://www.x.test/a#topo") == a          # mesma fonte, mesmo id
    assert ev.registrar(c, 2, "https://x.test/b") == 1                   # outra conversa, numeracao propria
    assert (a, b) == (1, 2) and not ev.fonte(c, 1, 1)["lida"]
    ev.registrar(c, 1, "https://x.test/a", texto="Paragrafo um.\n\nParagrafo dois com 42 itens.")
    assert ev.fonte(c, 1, 1)["lida"] and "42 itens" in ev.texto_de(c, 1, "w1:p2")
    assert ev.texto_de(c, 1, "w1:p9") is None and ev.texto_de(c, 1, "w2:p1") is None   # nao existe / nao lida


def test_pagina_lida_vira_passagens_com_id_e_busca_so_fonte(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    out = _pesquisa(camp, rap, esp, cid)
    passos = [st for st in out["meta"]["steps"] if st.get("type") == "tool"]
    busca, pagina = passos[0]["output"], passos[1]["output"]
    assert "1. [w1] PL 12/2026" in busca and "[w4] Coleta comeca em maio" in busca
    assert pagina.startswith("Fonte: [w1]") and "[w1:p" in pagina
    assert "(tabela; colunas: | Item | A favor | Contra |)" in pagina and "| Emenda 3 | 14 | 9 |" in pagina
    # a linha curta de resultado leva o item que vem antes dela
    assert "Rejeitado o destaque. Sim: 21; Nao: 33.  (logo depois de:" in pagina
    fs = {f["n"]: f for f in ev.fontes(camp.db.db, cid)}
    assert fs[1]["lida"] and not fs[4]["lida"]
    assert out["meta"]["v4"]["fontes_usadas"] == [1, 2, 3]


def test_citacao_de_passagem_e_conferida_como_a_da_biblioteca(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    ps = ev.passagens(PAGINAS["https://camara.rioclaro.test/pl-12-2026"][1])
    rejeitado = next(p["p"] for p in ps if "Rejeitado" in p["texto"])
    errada = f"O destaque do artigo 17 foi rejeitado por 21 a 33 [w1:p1]."      # p1 e a autoria
    out = _pesquisa(camp, rap, esp, cid, resposta=errada)
    v = out["meta"]["v4"]["verificacao"]
    item = next(p for p in v["problemas"] if p["tipo"] == "sem_sustentacao")["itens"][0]
    assert item["ids"] == ["w1:p1"] and f"w1:p{rejeitado}" in item["sugestao"]     # aponta o trecho certo
    assert out["meta"]["v4"]["afirmacoes"][0]["status"] == "sem_sustentacao"
    camp2 = hibrido[0]
    cid2 = _conv(camp2, "morgana")
    camp2.db.set_web(cid2, True)
    certa = f"O destaque do artigo 17 foi rejeitado por 21 a 33 [w1:p{rejeitado}]."
    out2 = _pesquisa(camp2, rap, esp, cid2, resposta=certa)
    tipos = [p["tipo"] for p in out2["meta"]["v4"]["verificacao"]["problemas"]]
    assert "sem_sustentacao" not in tipos and "citacao_sem_leitura" not in tipos and "relacao_numerica" not in tipos


def test_fonte_so_vista_na_busca_e_pista(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    out = _pesquisa(camp, rap, esp, cid, resposta="A coleta comeca em 05/05 [w4].")
    v = out["meta"]["v4"]
    assert v["correcao"]["problemas_antes"] == ["fonte_nao_lida"]
    assert [a["status"] for a in v["afirmacoes"]] == ["pista"]     # a revisao repetiu: fica registrada como pista


def test_numero_sem_fonte_e_atribuicao_trocada_entre_fontes(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    out = _pesquisa(camp, rap, esp, cid, resposta="A Secretaria de Obras calcula R$ 4,2 milhoes por ano.")
    antes = (out["meta"]["v4"]["correcao"] or {}).get("problemas_antes") or \
        [p["tipo"] for p in out["meta"]["v4"]["verificacao"]["problemas"]]
    assert "atribuicao" in antes
    # a mesma frase com o nome certo nao e marcada; e duas fontes divergentes, cada uma com o seu numero, tambem nao
    fontes = {"w2": "Custo da coleta Segundo a prefeitura, a nova coleta custara R$ 4,2 milhoes por ano.",
              "w3": "A Secretaria de Obras estima que a coleta custara R$ 6,8 milhoes por ano."}
    assert not vf.atribuicoes("A prefeitura fala em R$ 4,2 milhoes; a Secretaria de Obras, em R$ 6,8 milhoes.", fontes)
    assert vf.atribuicoes("Para a Secretaria de Obras, o custo e de R$ 4,2 milhoes.", fontes)


# ================================================================== Grupo 2 — tabelas e relacoes
def _segs():
    t, x = PAGINAS["https://camara.rioclaro.test/pl-12-2026"]
    return vf.segmentos([{"src": "w1", "prefixo": "w1", "titulo": t, "passagens": ev.passagens(x)}])


@pytest.mark.parametrize("frase,tipo", [
    ("A Emenda 3 teve 14 votos a favor e 9 contra.", None),                          # linha certa
    ("A Emenda 5 teve 14 votos a favor.", "numero_de_outra_linha"),                 # numero de outra linha
    ("A Emenda 3 teve 14 votos contra.", "coluna_trocada"),                         # cabecalhos parecidos
    ("A Emenda 3 teve 14 a favor e a Emenda 5 teve 12 contra.", None),             # dois fatos, cada um na sua linha
    ("O destaque do artigo 17 foi rejeitado por 21 a 33.", None),                   # resultado depois do assunto
    ("O destaque do artigo 40 foi rejeitado por 21 a 33.", "relacao_invertida"),    # resultado ligado ao item seguinte
    ("O artigo 40 foi aprovado por 37 a 18.", None),
])
def test_numeros_ficam_ligados_a_linha_coluna_e_item(frase, tipo):
    r = vf.relacoes_numericas(frase, _segs())
    assert [x["tipo"] for x in r] == ([tipo] if tipo else [])


def test_mensagem_de_correcao_mostra_onde_cada_numero_esta():
    r = vf.relacoes_numericas("O destaque do artigo 40 foi rejeitado por 21 a 33.", _segs())
    msg = vf.mensagem_de_correcao([{"tipo": "relacao_numerica", "itens": r}])
    assert "artigo 17" in msg and "artigo 40" in msg and "vem antes dele" in msg


def test_numero_do_titulo_identifica_a_pagina_nao_uma_linha():
    segs = vf.segmentos([{"src": "w1", "prefixo": "w1", "titulo": "Proposta n 26, de 2026",
                          "passagens": ev.passagens("Primeiro turno: Sim 68; Nao 7.\n\nSegundo turno: Sim 66; Nao 8.")}])
    assert not vf.relacoes_numericas("A PEC 26/2026 teve 68 a 7 no primeiro turno e 66 a 8 no segundo.", segs)


# ================================================================== Grupo 3 — continuidade
def test_resumo_depois_da_pesquisa_recebe_as_passagens_com_os_mesmos_ids(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    _pesquisa(camp, rap, esp, cid, resposta="Pesquisei.")
    rap.estruturadas = [_c(estrategias=["conversa"], pergunta="resuma a votacao do PL 12/2026", fontes=["w1", "w9"])]
    n0 = (len(rap.chamadas), len(esp.chamadas))
    esp.respostas = ["O destaque do artigo 17 foi rejeitado [w1:p8]."]
    out = camp.send(cid, "resuma isso", lambda *a: None)
    v4 = out["meta"]["v4"]
    ultima = _prompt(rap, esp, n0)
    assert "Fonte [w1] (pagina lida)" in ultima and "[w1:p" in ultima
    assert "Fonte [w2]" not in ultima                                   # so a fonte pedida (w9 nao existe)
    assert v4["compreensao"]["fontes"] == ["w1"]
    tipos = [p["tipo"] for p in v4["verificacao"]["problemas"]]
    assert "citacao_sem_leitura" not in tipos and "citacao_invalida" not in tipos


def test_todd_depois_da_morgana_usa_as_fontes_que_ela_usou(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana", "todd")
    camp.db.set_web(cid, True)
    _pesquisa(camp, rap, esp, cid, resposta="O custo e de R$ 4,2 milhoes segundo a prefeitura [w2:p1].")
    rap.estruturadas = [_c(estrategias=["conversa"], pergunta="Todd, o que acha?", destinatarios=["todd"],
                           continua_pesquisa=True)]
    n0 = (len(rap.chamadas), len(esp.chamadas))
    esp.respostas = ["Acho caro."]
    out = camp.send(cid, "Todd, o que acha?", lambda *a: None)
    v4 = out["meta"]["v4"]
    assert out["author"] == "agente:todd"
    assert any(s.startswith("continuacao: fontes da resposta anterior") for s in v4["compreensao"]["sinais"])
    ultima = _prompt(rap, esp, n0)
    assert "Fonte [w2] (pagina lida)" in ultima and "Fonte [w1]" not in ultima   # so o que ela usou


def test_mudanca_de_assunto_nao_traz_evidencia_antiga(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    _pesquisa(camp, rap, esp, cid, resposta="Pesquisei.")
    rap.estruturadas = [_c(estrategias=["conversa"], pergunta="qual receita de bolo de fuba voce indica?",
                           assunto_novo=True)]
    esp.respostas = ["Um bolo simples."]
    out = camp.send(cid, "e uma receita de bolo de fuba?", lambda *a: None)
    assert "evidencia_anterior" not in out["meta"]["v4"]


def test_correcao_da_pessoa_e_pergunta_sobre_numero_anterior_trazem_a_fonte(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    _pesquisa(camp, rap, esp, cid, resposta="A Secretaria de Obras calcula R$ 4,2 milhoes.")
    # sem a compreensao apontar nada: a sobreposicao POR FONTE acha so a que fala da Secretaria
    rap.estruturadas = [_c(estrategias=["conversa"], pergunta="a Secretaria de Obras estimou mesmo esse custo?")]
    n0 = (len(rap.chamadas), len(esp.chamadas))
    esp.respostas = ["Conferindo."]
    out = camp.send(cid, "a Secretaria estimou mesmo isso?", lambda *a: None)
    ultima = _prompt(rap, esp, n0)
    assert "Fonte [w3] (pagina lida)" in ultima and "6,8" in ultima


def test_registro_do_historico_marca_afirmacoes_sem_fonte():
    meta = {"steps": [{"type": "tool", "name": "ler_pagina", "args": {"url": "u"}, "output": "Fonte: [w1] ..."}],
            "v4": {"afirmacoes": [{"frase": "A promulgacao ocorre em 30 dias.", "ids": [], "status": "sem_origem"},
                                  {"frase": "Aprovado por 21 a 33.", "ids": ["w1:p8"], "status": "sustentada"}]}}
    reg = service.registro_de_fontes(meta, "x")
    assert "SEM fonte conferida" in reg and "30 dias" in reg and "21 a 33" not in reg


# ================================================================== Grupo 4 — fidelidade e citacoes
def test_marcas_com_forma_de_id_que_nao_sao_do_sistema_sao_invalidas():
    r = "A [d1] B [w1:c2] C [d1:p2] D [p3] E [d1:43] F [w2:p4] G [d3:c9] H [w5]"
    assert vf.citacoes_invalidas(r) == ["[d1:43]", "[d1:p2]", "[d1]", "[p3]", "[w1:c2]"]


def test_fonte_inexistente_na_conversa_e_citacao_invalida():
    so_busca, inex = vf.fontes_nao_lidas("Dado [w9:p2] e [w1] e [w2:p1].", {1: {"lida": False}, 2: {"lida": True}})
    assert so_busca == ["w1"] and inex == ["w9:p2"]


def test_reparo_troca_a_marca_pelo_unico_trecho_lido_que_sustenta_ou_a_retira():
    textos = {"w1:p2": "Rejeitado o destaque do artigo 17. Sim: 21; Nao: 33.", "w1:p3": "Autoria: vereador Tomas Leal.",
              "d1:c4": "Regulamento sem relacao."}
    r = "O destaque do artigo 17 foi rejeitado por 21 a 33 [d1:43]. O autor e um vereador [w1:c9]."
    novo, alt = vf.reparar_citacoes(r, ["[d1:43]", "[w1:c9]"], textos.get, sorted(textos))
    assert "[w1:p2]" in novo and "[d1:43]" not in novo and "[w1:c9]" not in novo
    assert {a["de"]: a["para"] for a in alt} == {"[d1:43]": "w1:p2", "[w1:c9]": "w1:p3"}   # "Autoria: vereador..."
    novo, alt = vf.reparar_citacoes("O prefeito viajou em maio [w7:p1].", ["[w7:p1]"], textos.get, sorted(textos))
    assert novo == "O prefeito viajou em maio." and alt == [{"de": "[w7:p1]", "para": None}]


def test_mapa_de_afirmacoes_separa_sustentada_sem_fonte_e_sem_origem():
    v = {"problemas": [{"tipo": "numero_sem_origem", "numeros": ["30"]}]}
    r = ("O destaque foi rejeitado por 21 a 33 [w1:p2].\nA promulgacao acontece em 30 dias.\n"
         "A votacao teve 54 presentes.")
    m = {a["frase"][:20]: a["status"] for a in vf.mapa_afirmacoes(r, v, consultou=True)}
    assert m == {"O destaque foi rejei": "sustentada", "A promulgacao aconte": "sem_origem",
                 "A votacao teve 54 pr": "sem_fonte"}


def test_compreensao_so_aceita_fontes_que_existem():
    from campanario_nucleo.v4.compreensao import _fontes_validas
    assert _fontes_validas(["w2", "3", 5, "w9", "x"], {2, 3, 5}) == [2, 3, 5]


def test_ids_grudados_sao_separados():
    assert vf.normalizar_ids("custo [w2:p1:w2:p2] e [w3:p1:w3:p2:w3:p3]; doc [d1:c2] e [w1]") == \
        "custo [w2:p1, w2:p2] e [w3:p1, w3:p2, w3:p3]; doc [d1:c2] e [w1]"


def test_sem_assunto_novo_a_mensagem_curta_recebe_as_fontes_da_resposta_anterior(hibrido, web):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    _pesquisa(camp, rap, esp, cid, resposta="O custo e de R$ 6,8 milhoes segundo a Secretaria de Obras [w3:p1].")
    rap.estruturadas = [_c(estrategias=["conversa"], pergunta="Resuma isso em tres frases.",  # sem fontes/continua
                           assunto_novo=False)]
    n0 = (len(rap.chamadas), len(esp.chamadas))
    esp.respostas = ["Resumo."]
    rap.respostas = ["Resumo."]
    out = camp.send(cid, "Resuma isso em tres frases.", lambda *a: None)
    assert "Fonte [w3] (pagina lida)" in _prompt(rap, esp, n0)
    assert out["meta"]["v4"]["evidencia_anterior"] == ["w3 https://radio.rioclaro.test/custo"]
