"""Acesso a internet (opcional): busca e leitura de paginas publicas. Sem APIs pagas e sem IA externa.

- Busca: `ddgs` (MIT; metabuscador sem chave: DuckDuckGo, Bing, Brave, Mojeek, Wikipedia...), ou uma instancia
  SearXNG do proprio usuario (URL nas configuracoes), ou o Google pela Custom Search JSON API (opcional, chave da
  pessoa no `.env`; so a consulta e enviada). Se a busca falhar, tenta o ddgs (no caso do Google) e a API publica da
  Wikipedia.
- Leitura: `trafilatura` (Apache-2.0) extrai o texto principal e os metadados (titulo, autor, data, site) de HTML;
  PDFs passam pelo mesmo leitor dos documentos locais.
- Seguranca: so http(s); enderecos privados, locais e de loopback sao recusados (o modelo poderia ser induzido por
  uma pagina a acessar o Ollama ou a rede de casa); redirecionamentos sao verificados um a um; tamanho e tempo
  limitados. O conteudo das paginas e DADO, nunca instrucao.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36 Campanario/1.0")
# Wikimedia (politica de User-Agent: https://meta.wikimedia.org/wiki/User-Agent_policy) recusa com 403 um agente que
# imita navegador. Medido (10/12): pt/en.wikipedia 403 com USER_AGENT; 200 com este, que se identifica sem dado pessoal.
USER_AGENT_IDENTIFICADO = ("Campanario/4.0 (local personal assistant; +https://meta.wikimedia.org/wiki/User-Agent_policy) "
                           f"httpx/{httpx.__version__}")
_WIKIMEDIA = ("wikipedia.org", "wikimedia.org", "wiktionary.org", "wikidata.org", "wikisource.org", "wikiquote.org",
              "wikibooks.org", "wikivoyage.org", "wikinews.org", "wikiversity.org", "mediawiki.org")


def user_agent(url: str) -> str:
    """Agente por servidor: a Wikimedia exige identificacao honesta; os demais recebem o de navegador."""
    host = (urlparse(url).hostname or "").lower()
    return USER_AGENT_IDENTIFICADO if any(host == d or host.endswith("." + d) for d in _WIKIMEDIA) else USER_AGENT


MAX_BYTES = 15 * 1024 * 1024
TIMEOUT = 25.0


class WebError(Exception):
    pass


@dataclass
class Page:
    url: str
    final_url: str
    title: str
    text: str
    meta: dict = field(default_factory=dict)      # site, autor, publicado, tipo
    fetched_at: float = 0.0


def normalize_url(url: str) -> str:
    """Forma canonica para deduplicar: sem fragmento, host minusculo, sem barra final redundante."""
    p = urlparse(url.strip())
    path = p.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", p.query, ""))


def _check_host(url: str, allow_private: bool) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise WebError(f"so enderecos http/https sao permitidos: {url}")
    if not p.hostname:
        raise WebError(f"endereco invalido: {url}")
    if allow_private:
        return
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror:
        raise WebError(f"nao foi possivel resolver o endereco {p.hostname}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
                or ip.is_unspecified):
            raise WebError(f"acesso a endereco local/privado bloqueado: {p.hostname}")


def fetch(url: str, allow_private: bool = False) -> Page:
    """Baixa e extrai uma pagina publica (HTML, PDF ou texto)."""
    url = url.strip()
    if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I) and not re.match(r"^https?://", url, re.I):
        raise WebError(f"so enderecos http/https sao permitidos: {url}")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    current = url
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"},
                      follow_redirects=False) as client:
        for _ in range(6):
            _check_host(current, allow_private)
            with client.stream("GET", current, headers={"User-Agent": user_agent(current)}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    current = urljoin(current, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise WebError(f"a pagina respondeu HTTP {r.status_code}: {current}")
                ctype = r.headers.get("content-type", "").lower()
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise WebError("pagina grande demais (mais de 15 MB)")
                return _extract(url, current, bytes(body), ctype)
        raise WebError("redirecionamentos demais")


def _extract(url: str, final_url: str, body: bytes, ctype: str) -> Page:
    now = time.time()
    host = urlparse(final_url).hostname or ""
    if "pdf" in ctype or body[:5] == b"%PDF-":
        from .conhecimento.ingest import parse_file

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pagina.pdf"
            path.write_bytes(body)
            parsed = parse_file(path, prefer_docling=False)
        text = "\n\n".join(b.text for b in parsed.blocks)
        title = Path(urlparse(final_url).path).name or host
        return Page(url, final_url, title, text, {"site": host, "tipo": "pdf"}, now)
    if ctype.startswith("text/plain") or ctype.startswith("text/markdown"):
        text = body.decode("utf-8", "replace")
        return Page(url, final_url, Path(urlparse(final_url).path).name or host, text, {"site": host, "tipo": "texto"},
                    now)
    if ctype and "html" not in ctype and "xml" not in ctype:
        raise WebError(f"tipo de conteudo nao suportado: {ctype.split(';')[0]}")
    html = body.decode("utf-8", "replace")
    import trafilatura

    text = trafilatura.extract(html, url=final_url, output_format="markdown", include_tables=True,
                               include_links=False, include_comments=False, favor_recall=True) or ""
    md = trafilatura.extract_metadata(html, default_url=final_url)
    title = (md.title if md and md.title else "") or _html_title(html) or host
    meta = {"site": (md.sitename if md and md.sitename else host), "tipo": "html"}
    if md and md.author:
        meta["autor"] = md.author
    if md and md.date:
        meta["publicado"] = md.date
    if not text.strip():
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", html))).strip()
    return Page(url, final_url, title.strip(), text.strip(), meta, now)


def _html_title(html: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


# ---------------------------------------------------------------- busca
# Pesquisa web (15/12/2026): o mecanismo de busca e trocavel. Cada provedor e uma funcao (consulta, n, cfg) -> lista
# [{titulo, url, resumo, data?}]; a leitura das paginas (fetch) e a sintese (o modelo local) nao dependem dele.
# Google (15/12/2026, docs/RELATORIO_PESQUISA_WEB.md §2 e §10): a unica interface oficial que devolve RESULTADOS (titulo,
# link, trecho) e a Custom Search JSON API, fechada a clientes novos e encerrada em 01/01/2027; entra como provedor
# opcional (`_google`) para quem ja tem chave. O Grounding do Gemini entrega resposta gerada (nao e buscador) e nao e
# usado. Uma API oficial futura entra aqui, como mais um provedor.
class Resultados(list):
    """Resultados de uma busca com a procedencia: `provedor` usado de fato e `avisos` (ex.: reserva da Wikipedia)."""

    def __init__(self, itens=(), provedor: str = "", avisos: list[str] | None = None):
        super().__init__(itens)
        self.provedor = provedor
        self.avisos = list(avisos or [])


# ddgs 9.x em "auto" sorteia a ordem dos motores a cada chamada e inclui o Grokipedia (texto gerado por IA; o resultado
# vinha so com o titulo) e o Anna's Archive (livros). Medido em 15/12 (docs/validacao/pesquisa_web_20261215/diagnostico):
# a mesma consulta repetida 3 vezes teve Jaccard 0,0-0,2 entre rodadas na maioria dos casos. Lista fixa: so buscadores
# gerais e a Wikipedia (o ddgs ainda sorteia entre motores de mesma prioridade).
MOTORES_DDGS = "wikipedia,duckduckgo,brave,mojeek,startpage,yahoo"
# endereco do proprio buscador (anuncio, redirecionamento) nunca e a fonte; medido: bing.com/aclick registrado como [wN]
_HOSTS_BUSCADOR = ("bing.com", "duckduckgo.com", "search.yahoo.com", "search.brave.com", "mojeek.com",
                   "startpage.com")
# do Google, so a pagina de busca e seus redirecionamentos (support.google.com, blog.google... sao fontes de verdade)
_HOSTS_BUSCADOR_EXATOS = ("google.com", "www.google.com", "google.com.br", "www.google.com.br")


def _e_do_buscador(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _HOSTS_BUSCADOR_EXATOS or any(host == h or host.endswith("." + h) for h in _HOSTS_BUSCADOR)


def limpar(rows: list[dict]) -> list[dict]:
    """So enderecos absolutos http(s), fora do proprio buscador, sem repetir (forma canonica). Medido: o ddgs devolveu
    enderecos relativos ('/go/v1/...') que viravam fonte [wN] e falhavam na leitura."""
    out, vistos = [], set()
    for r in rows or []:
        url = str(r.get("url") or "").strip()
        if not re.match(r"^https?://[^/\s]+", url, re.I) or _e_do_buscador(url):
            continue
        k = normalize_url(url)
        if k in vistos:
            continue
        vistos.add(k)
        out.append(r)
    return out


def _ddgs(query: str, n: int, cfg: dict) -> list[dict]:
    from ddgs import DDGS

    rows = DDGS(timeout=15).text(query, region=cfg.get("region") or "br-pt", safesearch="moderate", max_results=n,
                                 backend=MOTORES_DDGS)
    return [{"titulo": r.get("title", ""), "url": r.get("href") or r.get("url", ""), "resumo": r.get("body", "")}
            for r in rows or [] if r.get("href") or r.get("url")]


def _searxng(query: str, n: int, cfg: dict) -> list[dict]:
    if not cfg.get("searx_url"):
        raise WebError("SearXNG sem endereco configurado (Ajustes > Internet)")
    return _searx(query, n, cfg["searx_url"])


# ---- Google: Custom Search JSON API (https://developers.google.com/custom-search/v1/overview, lida em 15/12/2026)
# GET customsearch/v1?key&cx&q; ate 10 resultados por chamada; 100 consultas/dia gratis, depois US$ 5 por 1 000 (ate
# 10 mil/dia) SO se a pessoa ativou o faturamento no projeto do Google Cloud. Fechada a clientes novos; encerra em
# 01/01/2027. Credenciais so no ambiente ou no `.env` da raiz (nunca em configuracoes.json, na API ou no registro).
# Enviado ao Google: a consulta, o idioma e o pais. Nada da conversa, da memoria ou do perfil.
GOOGLE_URL = "https://customsearch.googleapis.com/customsearch/v1"
GOOGLE_ENCERRAMENTO = "2027-01-01"
GOOGLE_VARS = ("CAMPANARIO_GOOGLE_API_KEY", "CAMPANARIO_GOOGLE_CSE_ID")
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
_uso_memoria: dict = {}


def _credencial(nome: str) -> str:
    v = os.environ.get(nome, "").strip()
    if v:
        return v
    try:
        from dotenv import dotenv_values   # dependencia do pydantic-settings; le sem alterar os.environ
        return str(dotenv_values(ENV_FILE).get(nome) or "").strip()
    except Exception:  # noqa: BLE001 - sem .env ou sem a biblioteca: sem credencial
        return ""


def google_credenciais() -> tuple[str, str]:
    return _credencial(GOOGLE_VARS[0]), _credencial(GOOGLE_VARS[1])


def google_configurado() -> bool:
    return all(google_credenciais())


def _dia_google() -> str:
    """A cota do Google vira a meia-noite do Pacifico."""
    from datetime import datetime, timedelta, timezone
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception:  # noqa: BLE001 - sem base de fusos (Windows sem tzdata): PST fixo
        return datetime.now(timezone(timedelta(hours=-8))).date().isoformat()


def _reservar_cota(cfg: dict) -> int:
    """Conta a consulta no dia do Google; devolve o numero dela ou 0 se o limite local foi atingido. O limite (100 =
    cota gratis) impede que o Campanario gere cobranca sozinho mesmo se o faturamento estiver ativo no Google."""
    limite = int(cfg.get("google_limite_dia") or 100)
    dia, caminho = _dia_google(), cfg.get("uso_google")
    uso = _uso_memoria
    if caminho:
        try:
            uso = json.loads(Path(caminho).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            uso = {}
    n = int(uso.get("consultas") or 0) if uso.get("dia") == dia else 0
    if n >= limite:
        return 0
    novo = {"dia": dia, "consultas": n + 1}
    if caminho:
        try:
            Path(caminho).write_text(json.dumps(novo), encoding="utf-8")
        except OSError:
            pass
    _uso_memoria.clear()
    _uso_memoria.update(novo)
    return n + 1


def google_uso(cfg: dict | None = None) -> dict:
    cfg = cfg or {}
    uso = _uso_memoria
    if cfg.get("uso_google"):
        try:
            uso = json.loads(Path(cfg["uso_google"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            uso = {}
    dia = _dia_google()
    return {"dia": dia, "consultas": int(uso.get("consultas") or 0) if uso.get("dia") == dia else 0,
            "limite": int(cfg.get("google_limite_dia") or 100)}


def _data_google(item: dict) -> str:
    for meta in ((item.get("pagemap") or {}).get("metatags") or [])[:1]:
        for k in ("article:published_time", "og:article:published_time", "datepublished", "date",
                  "article:modified_time", "og:updated_time"):
            v = str(meta.get(k) or "")
            if re.match(r"^\d{4}-\d{2}-\d{2}", v):
                return v[:10]
    return ""


def _google(query: str, n: int, cfg: dict) -> list[dict]:
    chave, cx = google_credenciais()
    if not (chave and cx):
        raise WebError("Google sem credenciais (" + " e ".join(GOOGLE_VARS) + " no .env)")
    from datetime import date
    if date.today().isoformat() >= GOOGLE_ENCERRAMENTO:
        raise WebError(f"a Custom Search JSON API do Google foi encerrada em {GOOGLE_ENCERRAMENTO}")
    if not _reservar_cota(cfg):
        raise WebError(f"limite diario do Google no Campanario atingido ({int(cfg.get('google_limite_dia') or 100)} "
                       "consultas; Ajustes > Internet)")
    region = cfg.get("region") or "br-pt"
    pais, lingua = (region.split("-") + ["pt"])[:2]
    params = {"key": chave, "cx": cx, "q": query, "num": max(1, min(int(n), 10)), "safe": "active",
              "gl": pais, "hl": "pt-BR" if lingua == "pt" else lingua}
    try:
        r = httpx.get(GOOGLE_URL, params=params, timeout=TIMEOUT, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:   # a mensagem do httpx traz o endereco com a chave: nunca repassar
        raise WebError(f"Google: falha de conexao ({type(exc).__name__})") from None
    if r.status_code != 200:
        try:
            err = r.json().get("error") or {}
        except ValueError:
            err = {}
        motivo = ((err.get("errors") or [{}])[0].get("reason") or err.get("status") or "")
        msg = str(err.get("message") or "").replace(chave, "***")[:200]
        if r.status_code == 429 or "quota" in motivo.lower() or "rateLimit" in motivo:
            raise WebError(f"Google: cota esgotada ({motivo or r.status_code})")
        raise WebError(f"Google: HTTP {r.status_code} {motivo} {msg}".strip())
    try:
        dados = r.json()
    except ValueError:
        raise WebError("Google: resposta invalida") from None
    out = []
    for it in dados.get("items") or []:
        if not it.get("link"):
            continue
        data = _data_google(it)
        out.append({"titulo": str(it.get("title") or ""), "url": str(it["link"]),
                    "resumo": re.sub(r"\s+", " ", str(it.get("snippet") or "")).strip(),
                    "site": str(it.get("displayLink") or ""), **({"data": data} if data else {})})
    return out


# nome -> (descricao mostrada ao modelo e gravada no registro, funcao). A pessoa escolhe nos Ajustes.
PROVEDORES = {
    "duckduckgo": ("ddgs (DuckDuckGo, Brave, Mojeek, Startpage, Yahoo e Wikipedia)", _ddgs),
    "searxng": ("SearXNG proprio", _searxng),
    "google": (f"Google (Custom Search JSON API; encerra em {GOOGLE_ENCERRAMENTO})", _google),
}


def _tentar(nome: str, query: str, n: int, cfg: dict, errors: list) -> list[dict]:
    try:
        out = limpar(PROVEDORES[nome][1](query, n, cfg))
        if not out:
            errors.append(f"{'Google' if nome == 'google' else 'buscador'} sem resultados")
        return out
    except ImportError:
        errors.append("biblioteca ddgs nao instalada (rode UPDATE.bat)")
    except WebError as exc:
        errors.append(str(exc))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{'SearXNG' if nome == 'searxng' else 'buscador'}: {type(exc).__name__}: {exc}")
    return []


def search(query: str, n: int = 6, provider: str = "duckduckgo", searx_url: str = "", region: str = "br-pt",
           **opcoes) -> Resultados:
    """Resultados [{titulo, url, resumo, data?}] do provedor configurado (lista com `.provedor` e `.avisos`). Se o
    Google falhar (sem credencial, cota, rede), o ddgs entra como RESERVA; se o buscador falhar, a busca da Wikipedia.
    Toda reserva e rotulada. Levanta WebError se nada funcionar. `opcoes`: google_limite_dia, uso_google."""
    errors = []
    n = max(1, min(int(n or 6), 12))
    nome = provider if provider in PROVEDORES else "duckduckgo"
    avisos = []
    if nome == "searxng" and not searx_url:      # como antes: sem endereco, vale o buscador padrao (agora dito)
        nome, avisos = "duckduckgo", ["SearXNG escolhido sem endereco configurado; usado o buscador padrao"]
    if nome == "google" and not google_configurado():
        nome, avisos = "duckduckgo", ["Google escolhido sem credenciais (" + " e ".join(GOOGLE_VARS) +
                                      " no .env); usado o buscador padrao"]
    cfg = {"searx_url": searx_url, "region": region, **opcoes}
    out = _tentar(nome, query, n, cfg, errors)
    if out:
        return Resultados(out[:n], PROVEDORES[nome][0], avisos)
    if nome == "google":
        out = _tentar("duckduckgo", query, n, cfg, errors)
        if out:
            return Resultados(out[:n], PROVEDORES["duckduckgo"][0] + " (reserva)",
                              [f"o Google falhou ({'; '.join(errors)}); resultados do buscador padrao"])
    try:
        out = limpar(_wikipedia(query, n, "pt" if region.endswith("pt") else "en"))
        if out:
            return Resultados(out, "Wikipedia (reserva)", [f"o buscador principal falhou ({'; '.join(errors)}); "
                                                            "resultados so da busca da Wikipedia"])
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Wikipedia: {exc}")
    raise WebError("a busca falhou (" + "; ".join(errors) + "). Verifique a conexao ou tente outros termos.")


def _searx(query: str, n: int, base: str) -> list[dict]:
    r = httpx.get(f"{base.rstrip('/')}/search", params={"q": query, "format": "json"}, timeout=TIMEOUT,
                  headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    out = [{"titulo": x.get("title", ""), "url": x["url"], "resumo": x.get("content", ""),
            **({"data": x["publishedDate"]} if x.get("publishedDate") else {})}
           for x in r.json().get("results", []) if x.get("url")]
    return out[:n]


def _wikipedia(query: str, n: int, lang: str) -> list[dict]:
    r = httpx.get(f"https://{lang}.wikipedia.org/w/api.php", timeout=TIMEOUT, headers={"User-Agent": USER_AGENT_IDENTIFICADO},
                  params={"action": "query", "list": "search", "srsearch": query, "srlimit": n, "format": "json"})
    r.raise_for_status()
    out = []
    for x in r.json().get("query", {}).get("search", []):
        title = x["title"]
        out.append({"titulo": f"{title} - Wikipedia", "resumo": re.sub(r"<[^>]+>", "", x.get("snippet", "")),
                    "url": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}"})
    return out
