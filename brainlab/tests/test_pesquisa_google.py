"""Provedor Google (Custom Search JSON API) na pesquisa web (15/12/2026).

DETERMINISTICOS (web_acesso com a API do Google SIMULADA por um httpx.get falso) e SIMULADOS (motor com o backend
roteirizado). Nada aqui prova que a API real do Google responde: isso exige a chave da pessoa
(`viability/pesquisa_google_real.py`). As credenciais vem do ambiente; o `.env` real nunca e lido nos testes.
"""
from __future__ import annotations

import json
import time

import httpx
import pytest

from campanario_nucleo import web_acesso
from campanario_nucleo.config import Settings
from campanario_nucleo.v4 import evidencias as ev
from campanario_nucleo.web_acesso import Page, WebError

from test_hibrido import hibrido  # noqa: F401  (fixture)
from test_m17_v4 import _comp, _conv
from test_pesquisa_web import ddgs_falso  # noqa: F401  (fixture)

CHAVE, CX = "CHAVE-DE-TESTE-123", "cx-teste"

ITENS = [
    {"title": "Cellbit – Wikipédia, a enciclopédia livre", "link": "https://pt.wikipedia.org/wiki/Cellbit",
     "displayLink": "pt.wikipedia.org", "snippet": "Rafael Lange, conhecido como Cellbit,\n é um streamer brasileiro.",
     "pagemap": {"metatags": [{"article:published_time": "2026-11-02T10:00:00Z"}]}},
    {"title": "Cellbit (repetido)", "link": "https://pt.wikipedia.org/wiki/Cellbit#Carreira",
     "displayLink": "pt.wikipedia.org", "snippet": "repetido"},
    {"title": "Pesquisa Google", "link": "https://www.google.com/search?q=cellbit", "snippet": "pagina do buscador"},
    {"title": "Ajuda do Google", "link": "https://support.google.com/websearch/answer/1", "snippet": "fonte real"},
    {"title": "Sem link", "snippet": "nada"},
]


class _Resp:
    def __init__(self, status=200, corpo=None):
        self.status_code, self._corpo = status, corpo if corpo is not None else {}

    def json(self):
        if isinstance(self._corpo, Exception):
            raise self._corpo
        return self._corpo


@pytest.fixture()
def google(monkeypatch, tmp_path):
    """API do Google simulada: grava cada chamada; `resposta` e (status, corpo) ou uma excecao."""
    monkeypatch.setattr(web_acesso, "ENV_FILE", tmp_path / "sem.env")
    monkeypatch.setenv("CAMPANARIO_GOOGLE_API_KEY", CHAVE)
    monkeypatch.setenv("CAMPANARIO_GOOGLE_CSE_ID", CX)
    web_acesso._uso_memoria.clear()
    estado = {"chamadas": [], "resposta": (200, {"items": ITENS})}

    def get(url, params=None, **kw):
        if url != web_acesso.GOOGLE_URL:
            raise AssertionError(f"chamada inesperada: {url}")
        estado["chamadas"].append(dict(params or {}))
        r = estado["resposta"]
        if isinstance(r, Exception):
            raise r
        return _Resp(*r)
    monkeypatch.setattr(web_acesso.httpx, "get", get)
    return estado


# ------------------------------------------------------------------ provedor (deterministicos, API simulada)
def test_google_devolve_titulo_link_resumo_site_e_data_sem_repetir(google):
    r = web_acesso.search("quem é cellbit?", 6, "google")
    assert [x["url"] for x in r] == ["https://pt.wikipedia.org/wiki/Cellbit",
                                     "https://support.google.com/websearch/answer/1"]   # pagina de busca fora
    assert r[0]["titulo"].startswith("Cellbit") and r[0]["site"] == "pt.wikipedia.org"
    assert r[0]["resumo"] == "Rafael Lange, conhecido como Cellbit, é um streamer brasileiro."
    assert r[0]["data"] == "2026-11-02" and "data" not in r[1]
    assert r.provedor.startswith("Google (Custom Search JSON API") and r.avisos == []


def test_ao_google_vai_so_a_consulta(google):
    web_acesso.search("quem é cellbit?", 12, "google", region="br-pt")
    (p,) = google["chamadas"]
    assert set(p) == {"key", "cx", "q", "num", "safe", "gl", "hl"}
    assert p["q"] == "quem é cellbit?" and p["num"] == 10 and p["gl"] == "br" and p["hl"] == "pt-BR"


def test_sem_credenciais_usa_o_padrao_avisa_e_nao_chama_o_google(google, ddgs_falso, monkeypatch):
    monkeypatch.delenv("CAMPANARIO_GOOGLE_API_KEY")
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    r = web_acesso.search("x", 3, "google")
    assert google["chamadas"] == [] and "ddgs" in r.provedor
    assert "sem credenciais" in r.avisos[0] and "CAMPANARIO_GOOGLE_API_KEY" in r.avisos[0]


def test_credenciais_lidas_do_env_da_raiz_sem_mexer_no_ambiente(google, monkeypatch, tmp_path):
    monkeypatch.delenv("CAMPANARIO_GOOGLE_API_KEY")
    monkeypatch.delenv("CAMPANARIO_GOOGLE_CSE_ID")
    env = tmp_path / ".env"
    env.write_text(f"CAMPANARIO_GOOGLE_API_KEY={CHAVE}\nCAMPANARIO_GOOGLE_CSE_ID={CX}\n", encoding="utf-8")
    monkeypatch.setattr(web_acesso, "ENV_FILE", env)
    assert web_acesso.google_configurado()
    import os
    assert "CAMPANARIO_GOOGLE_API_KEY" not in os.environ


@pytest.mark.parametrize("resposta, trecho", [
    ((429, {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED",
                      "errors": [{"reason": "rateLimitExceeded"}]}}), "cota esgotada"),
    ((403, {"error": {"code": 403, "message": f"API key {CHAVE} not valid", "status": "PERMISSION_DENIED"}}),
     "HTTP 403"),
    (httpx.ConnectError(f"falhou {web_acesso.GOOGLE_URL}?key={CHAVE}"), "falha de conexao"),
    ((200, ValueError("html")), "resposta invalida"),
])
def test_falha_do_google_cai_no_ddgs_rotulado_sem_vazar_a_chave(google, ddgs_falso, resposta, trecho):
    google["resposta"] = resposta
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    r = web_acesso.search("x", 3, "google")
    assert r.provedor.endswith("(reserva)") and "ddgs" in r.provedor
    assert trecho in r.avisos[0] and "o Google falhou" in r.avisos[0]
    assert CHAVE not in r.avisos[0]


def test_google_e_ddgs_falhando_vai_a_wikipedia_e_depois_erro_sem_chave(google, monkeypatch):
    google["resposta"] = (500, {"error": {"message": "backend"}})
    monkeypatch.setitem(web_acesso.PROVEDORES, "duckduckgo", ("ddgs", lambda *a: []))
    monkeypatch.setattr(web_acesso, "_wikipedia", lambda *a: [{"titulo": "W", "url": "https://pt.wikipedia.org/wiki/W"}])
    r = web_acesso.search("x", 3, "google")
    assert r.provedor == "Wikipedia (reserva)" and "HTTP 500" in r.avisos[0]
    monkeypatch.setattr(web_acesso, "_wikipedia", lambda *a: (_ for _ in ()).throw(RuntimeError("fora")))
    with pytest.raises(WebError) as e:
        web_acesso.search("x", 3, "google")
    assert "HTTP 500" in str(e.value) and CHAVE not in str(e.value)


def test_limite_diario_local_impede_cobranca(google, ddgs_falso, tmp_path):
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    uso = tmp_path / "uso.json"
    for _ in range(2):
        assert web_acesso.search("x", 3, "google", google_limite_dia=2, uso_google=str(uso)).provedor.startswith("Google")
    r = web_acesso.search("x", 3, "google", google_limite_dia=2, uso_google=str(uso))
    assert len(google["chamadas"]) == 2 and "limite diario" in r.avisos[0]
    assert json.loads(uso.read_text(encoding="utf-8"))["consultas"] == 2
    assert web_acesso.google_uso({"uso_google": str(uso), "google_limite_dia": 2})["consultas"] == 2


def test_depois_do_encerramento_da_api_nao_chama_e_cai_no_padrao(google, ddgs_falso, monkeypatch):
    monkeypatch.setattr(web_acesso, "GOOGLE_ENCERRAMENTO", "2000-01-01")
    ddgs_falso.linhas = [{"title": "A", "href": "https://a.org/1", "body": "resumo"}]
    r = web_acesso.search("x", 3, "google")
    assert google["chamadas"] == [] and "encerrada em 2000-01-01" in r.avisos[0]


def test_configuracao_aceita_google_e_nunca_guarda_a_chave(tmp_path):
    s = Settings(search_provider="google", google_limite_dia=0).normalized()
    assert s.search_provider == "google" and s.google_limite_dia == 100
    assert Settings(google_limite_dia=99999).normalized().google_limite_dia == 10000
    from dataclasses import asdict
    assert not any("key" in k or "chave" in k for k in asdict(s))


# ------------------------------------------------------------------ fluxo: busca -> fonte -> leitura -> modelo
def _pagina(monkeypatch):
    texto = ("Rafael Lange, conhecido como Cellbit, é um streamer e youtuber brasileiro, nascido em 1998 em Curitiba. "
             "Ficou conhecido por vídeos de investigação e pela série Ordem Paranormal. ") * 4
    lidas = []

    def fetch(url, allow_private=False):
        lidas.append(url)
        return Page(url=url, final_url=url, title="Cellbit – Wikipédia", text=texto,
                    meta={"site": url.split("/")[2]}, fetched_at=time.time())
    monkeypatch.setattr(web_acesso, "fetch", fetch)
    return lidas


def test_motor_usa_o_google_le_a_pagina_e_entrega_as_passagens_ao_modelo(hibrido, google, monkeypatch, tmp_path):  # noqa: F811
    camp, rap, esp = hibrido
    camp.update_settings({"search_provider": "google"})
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    lidas = _pagina(monkeypatch)
    rap.estruturadas = [_comp(["atualidade"], pergunta="quem é cellbit?")]
    resposta = "Cellbit é um streamer brasileiro nascido em 1998 [w1:p1]."
    esp.respostas = [[("pesquisar_web", {"consulta": "Cellbit streamer"})],
                     [("ler_pagina", {"url": "https://pt.wikipedia.org/wiki/Cellbit"})],
                     resposta, resposta, resposta]
    out = camp.send(cid, "quem é cellbit?", lambda *a: None)
    # ao Google foram so as consultas: a pergunta da pessoa e a do modelo
    assert [c["q"] for c in google["chamadas"]] == ["quem é cellbit?", "Cellbit streamer"]
    assert lidas == ["https://pt.wikipedia.org/wiki/Cellbit"]
    passos = out["meta"]["steps"]
    busca = next(p for p in passos if p.get("name") == "pesquisar_web")["output"]
    assert "Buscador: Google (Custom Search JSON API" in busca and "[w1]" in busca
    leitura = next(p for p in passos if p.get("name") == "ler_pagina")["output"]
    assert "[w1:p1]" in leitura and "Curitiba" in leitura
    # o texto lido chegou ao modelo local na chamada seguinte
    assert any("Curitiba" in str(m.get("content", "")) for m in esp.chamadas[-1]["messages"])
    pesquisa = out["meta"]["v4"]["pesquisa"]
    assert pesquisa["provedor"] == "google" and pesquisa["buscadores"][0].startswith("Google")
    fonte = ev.fonte(camp.db.db, cid, 1)
    assert fonte["url"] == "https://pt.wikipedia.org/wiki/Cellbit" and fonte["lida"] and "Curitiba" in fonte["texto"]
    assert fonte["site"] == "pt.wikipedia.org" and fonte["publicado"] == "2026-11-02"   # metadados do Google
    assert "[w1:p1]" in out["content"]
    uso = json.loads((camp.root / "busca_google_uso.json").read_text(encoding="utf-8"))
    assert uso["consultas"] == 2


def test_motor_sem_credenciais_pesquisa_pelo_padrao_e_registra(hibrido, google, ddgs_falso, monkeypatch):  # noqa: F811
    camp, rap, esp = hibrido
    monkeypatch.delenv("CAMPANARIO_GOOGLE_CSE_ID")
    camp.update_settings({"search_provider": "google"})
    cid = _conv(camp, "morgana")
    camp.db.set_web(cid, True)
    ddgs_falso.linhas = [{"title": "Cellbit", "href": "https://pt.wikipedia.org/wiki/Cellbit", "body": "streamer"}]
    rap.estruturadas = [_comp(["atualidade"], pergunta="quem é cellbit?")]
    resposta = "Não li a página; a busca aponta a Wikipédia [w1]."
    esp.respostas = [[("pesquisar_web", {"consulta": "quem é cellbit?"})], resposta, resposta, resposta]
    out = camp.send(cid, "quem é cellbit?", lambda *a: None)
    assert google["chamadas"] == []
    busca = next(p for p in out["meta"]["steps"] if p.get("name") == "pesquisar_web")["output"]
    assert "Aviso: Google escolhido sem credenciais" in busca
    assert "sem credenciais" in out["meta"]["v4"]["pesquisa"]["buscadores"][0]
