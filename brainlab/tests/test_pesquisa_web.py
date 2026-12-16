"""Pesquisa web (15/12/2026): provedor trocavel, higiene dos resultados, identidade do pedido e falha declarada.

DETERMINISTICOS (funcoes de web_acesso e da caixa de ferramentas, com o buscador trocado) e SIMULADOS (motor com o
backend roteirizado). Nada aqui mede a qualidade da pesquisa real: isso e da bateria
`viability/pesquisa_web_bateria.py` com modelo e internet reais.
"""
from __future__ import annotations

import pytest

from campanario_nucleo import web_acesso
from campanario_nucleo.tools import ToolError
from campanario_nucleo.v4 import evidencias as ev
from campanario_nucleo.web_acesso import Resultados, WebError

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv


class _DDGS:
    linhas: list[dict] = []
    kw: dict = {}

    def __init__(self, *a, **k):
        pass

    def text(self, query, **kw):
        _DDGS.kw = kw
        return list(_DDGS.linhas)


@pytest.fixture()
def ddgs_falso(monkeypatch):
    import ddgs
    monkeypatch.setattr(ddgs, "DDGS", _DDGS)
    return _DDGS


# ------------------------------------------------------------------ higiene e provedor (deterministicos)
def test_resultados_sem_endereco_util_nao_viram_fonte(ddgs_falso):
    ddgs_falso.linhas = [
        {"title": "Cellbit - Wikipedia", "href": "https://pt.wikipedia.org/wiki/Cellbit", "body": "streamer"},
        {"title": "Cellbit - Twitch", "href": "/go/v1/AVqudeJKkREUayGg", "body": "relativo"},          # medido 15/12
        {"title": "Anuncio", "href": "https://www.bing.com/aclick?ld=e8glTdNKSH", "body": "anuncio"},  # medido 15/12
        {"title": "Cellbit - Wikipedia (repetido)", "href": "https://pt.wikipedia.org/wiki/Cellbit/#topo", "body": ""},
        {"title": "Twitch", "href": "https://www.twitch.tv/cellbit", "body": "canal"},
    ]
    r = web_acesso.search("cellbit", 6)
    assert [x["url"] for x in r] == ["https://pt.wikipedia.org/wiki/Cellbit", "https://www.twitch.tv/cellbit"]
    assert isinstance(r, Resultados) and "ddgs" in r.provedor and r.avisos == []


def test_ddgs_usa_motores_fixos_sem_texto_gerado_por_ia(ddgs_falso):
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    web_acesso.search("x", 3)
    motores = ddgs_falso.kw["backend"].split(",")
    assert "grokipedia" not in motores and "annasarchive" not in motores and "auto" not in motores
    assert {"duckduckgo", "brave", "mojeek", "wikipedia"} <= set(motores)


def test_reserva_da_wikipedia_vem_rotulada(monkeypatch, ddgs_falso):
    ddgs_falso.linhas = []
    monkeypatch.setattr(web_acesso, "_wikipedia", lambda q, n, lang: [
        {"titulo": "W", "url": "https://pt.wikipedia.org/wiki/W", "resumo": ""}])
    r = web_acesso.search("ponte")
    assert r.provedor.startswith("Wikipedia (reserva)") and "buscador sem resultados" in r.avisos[0]


def test_provedor_novo_entra_pelo_registro_sem_mudar_o_resto(monkeypatch):
    chamadas = []

    def meu(consulta, n, cfg):
        chamadas.append((consulta, n, cfg["region"]))
        return [{"titulo": "M", "url": "https://m.org/x", "resumo": "r"}]
    monkeypatch.setitem(web_acesso.PROVEDORES, "meu", ("Meu buscador", meu))
    r = web_acesso.search("x", 2, provider="meu")
    assert r == [{"titulo": "M", "url": "https://m.org/x", "resumo": "r"}] and r.provedor == "Meu buscador"
    assert chamadas == [("x", 2, "br-pt")]


def test_searxng_sem_endereco_usa_o_padrao_e_avisa(ddgs_falso):
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    r = web_acesso.search("x", provider="searxng", searx_url="")
    assert r[0]["url"] == "https://a.org/1" and "SearXNG escolhido sem endereco" in r.avisos[0]


def test_falha_total_e_erro_com_os_motivos(monkeypatch, ddgs_falso):
    ddgs_falso.linhas = []
    monkeypatch.setattr(web_acesso, "_wikipedia", lambda *a: [])
    with pytest.raises(WebError, match="a busca falhou .*buscador sem resultados"):
        web_acesso.search("x")


# ------------------------------------------------------------------ identidade do pedido (caixa de ferramentas)
def _caixa(hibrido, monkeypatch, respostas: dict):  # noqa: F811
    camp, _r, _e = hibrido
    cid = _conv(camp, "morgana")
    tb = camp.toolbox(cid)
    tb.conv_id, tb.web = cid, camp.web_config()
    consultas = []

    def search(q, n=6, *a, **k):
        consultas.append(q)
        r = respostas.get(q)
        if isinstance(r, Exception):
            raise r
        return Resultados([dict(x) for x in (r or [])][:n], "falso")
    monkeypatch.setattr(web_acesso, "search", search)
    return camp, cid, tb, consultas


CELLBIT = [{"titulo": "Cellbit - Wikipedia", "url": "https://pt.wikipedia.org/wiki/Cellbit", "resumo": "streamer"},
           {"titulo": "Quem e Cellbit? - TechTudo", "url": "https://www.techtudo.com.br/cellbit", "resumo": "streamer"}]
CELLEBRITE = [{"titulo": "Cellebrite - forense digital", "url": "https://cellebrite.com/pt", "resumo": "empresa"},
              {"titulo": "Cellbit - Wikipedia", "url": "https://pt.wikipedia.org/wiki/Cellbit", "resumo": ""}]


def test_palavras_da_pessoa_entram_na_busca_mesmo_com_o_palpite_do_modelo(hibrido, monkeypatch):  # noqa: F811
    _camp, _cid, tb, consultas = _caixa(hibrido, monkeypatch, {"quem é cellbit?": CELLBIT,
                                                                "Cellbit empresa tecnologia segurança": CELLEBRITE})
    tb.pedido = "quem é cellbit?"
    saida = tb.call("pesquisar_web", {"consulta": "Cellbit empresa tecnologia segurança"})
    assert consultas == ["quem é cellbit?", "Cellbit empresa tecnologia segurança"]
    assert saida.index("TechTudo") < saida.index("Cellebrite")              # o pedido da pessoa vem primeiro
    assert saida.count("pt.wikipedia.org/wiki/Cellbit") == 1                 # mesmo endereco, uma vez so
    item = saida.split("Cellebrite - forense digital", 1)[1].split("\n4. ", 1)[0]
    assert "nao contem os termos do pedido: cellbit" in item                     # entidade diferente fica marcada
    # segunda busca do mesmo turno: so a do modelo (a da pessoa ja foi mostrada)
    tb.call("pesquisar_web", {"consulta": "Cellbit Ordem Paranormal"})
    assert consultas[-1] == "Cellbit Ordem Paranormal" and consultas.count("quem é cellbit?") == 1


def test_consulta_igual_ao_pedido_busca_uma_vez(hibrido, monkeypatch):  # noqa: F811
    _camp, _cid, tb, consultas = _caixa(hibrido, monkeypatch, {"Quem é Cellbit?": CELLBIT})
    tb.pedido = "quem é cellbit?"
    tb.call("pesquisar_web", {"consulta": "Quem é Cellbit?"})
    assert consultas == ["Quem é Cellbit?"]


def test_sem_pedido_continua_como_antes(hibrido, monkeypatch):  # noqa: F811
    _camp, _cid, tb, consultas = _caixa(hibrido, monkeypatch, {"x": CELLBIT})
    tb.pedido = ""
    saida = tb.call("pesquisar_web", {"consulta": "x"})
    assert consultas == ["x"] and "1. [w1] Cellbit - Wikipedia" in saida and "nao contem" not in saida


def test_falha_da_busca_e_declarada_e_nao_registra_fonte(hibrido, monkeypatch):  # noqa: F811
    camp, cid, tb, _c = _caixa(hibrido, monkeypatch, {
        "quem é cellbit?": WebError("a busca falhou (buscador: ConnectError). Verifique a conexao ou tente outros termos."),
        "cellbit": WebError("a busca falhou (buscador: ConnectError). Verifique a conexao ou tente outros termos.")})
    tb.pedido = "quem é cellbit?"
    with pytest.raises(ToolError, match="a busca falhou"):
        tb.call("pesquisar_web", {"consulta": "cellbit"})
    assert ev.fontes(camp.db.db, cid) == []


def test_so_a_busca_do_modelo_falha_e_a_da_pessoa_vale(hibrido, monkeypatch):  # noqa: F811
    _camp, _cid, tb, _c = _caixa(hibrido, monkeypatch, {"quem é cellbit?": CELLBIT, "cellbit ordem": WebError("HTTP 503")})
    tb.pedido = "quem é cellbit?"
    saida = tb.call("pesquisar_web", {"consulta": "cellbit ordem"})
    assert "TechTudo" in saida and "HTTP 503" in saida


def test_reserva_e_provedor_aparecem_para_o_modelo(hibrido, monkeypatch):  # noqa: F811
    _camp, _cid, tb, _c = _caixa(hibrido, monkeypatch, {})
    monkeypatch.setattr(web_acesso, "search", lambda q, n=6, *a, **k: Resultados(
        CELLBIT, "Wikipedia (reserva)", ["o buscador principal falhou (buscador: HTTP 503)"]))
    tb.pedido = ""
    saida = tb.call("pesquisar_web", {"consulta": "cellbit"})
    assert "Wikipedia (reserva)" in saida and "HTTP 503" in saida


# ------------------------------------------------------------------ motor: o pedido chega a caixa (simulado)
def test_motor_entrega_a_pergunta_da_pessoa_a_busca(hibrido, monkeypatch):  # noqa: F811
    camp, rap, esp = hibrido
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    consultas = []
    monkeypatch.setattr(web_acesso, "search", lambda q, n=6, *a, **k: consultas.append(q) or Resultados(CELLBIT, "f"))
    rap.estruturadas = [_comp(["atualidade"], pergunta="quem é cellbit?")]
    esp.respostas = [[("pesquisar_web", {"consulta": "Cellbit empresa forense"})], "Cellbit e um streamer [w1].",
                     "Cellbit e um streamer [w1].", "Cellbit e um streamer [w1]."]
    out = camp.send(cid, "quem é cellbit?", lambda *a: None)
    assert consultas[:2] == ["quem é cellbit?", "Cellbit empresa forense"]
    assert out["meta"]["v4"]["pesquisa"]["pedido"] == "quem é cellbit?"
