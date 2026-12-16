"""Capacidade 7 — Controle de Midia e Entretenimento (M17; Windows).

Mecanismos (medidos nesta maquina, 16/12/2026; nada pago, nada instalado):
- O QUE TOCA e o controle (pausar, continuar, proxima, anterior, posicao): sessoes de midia do Windows (SMTC, via
  `win_helper.ps1`). Spotify e navegadores registram titulo, artista, estado e posicao. E a CONFIRMACAO: nada e dito
  como "tocando" sem a sessao dizer Playing com o titulo esperado.
- SPOTIFY sem API paga: `spotify:search:<busca>` abre a busca no app e os resultados sao lidos pela automacao de
  interface (UI Automation): resultado principal (botao Play) e musicas ("Tocar <titulo>", titulo, artistas). O
  botao escolhido e acionado e a sessao confirma. Limites: depende do texto da interface do app (pt/en) e do app
  instalado; a API Web oficial exige credenciais de desenvolvedor (nao usadas).
- YOUTUBE: a busca le a pagina publica de resultados (id, titulo, canal, duracao, ao vivo) com a internet LIGADA na
  conversa; o video abre no navegador padrao (`watch?v=`, com `t=` opcional). Avancar/voltar usam a posicao da
  sessao quando o navegador aceita, senao as teclas do player (j/l/setas) na janela; tela cheia = tecla f, conferida
  pelo tamanho da janela.
- LIVES: Twitch (`twitch.tv/<canal>`: og:title e `isLiveBroadcast`) e YouTube (`youtube.com/@<canal>/live`: canonical
  `watch?v=` + `isLiveNow`). Canal sem correspondencia com o nome pedido nao e aberto: as opcoes voltam.
- CONTEXTO: o executor guarda a ultima midia controlada (app, servico, titulo). "pausa" age na unica sessao tocando;
  com duas tocando pergunta qual; "continua" volta a ultima controlada.
Abrir e controlar midia e nivel 2 (sem confirmacao). Sem a internet da conversa, a busca do YouTube e a checagem de
live nao rodam: abre-se a pagina de busca no navegador e isso e dito.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.parse

from . import win
from .registro import Ctx, Falha, arg, operacao, resultado

NAVEGADORES = ("opera", "chrome", "msedge", "edge", "firefox", "brave", "vivaldi", "browser")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}
ROTULOS_TOCAR = ("Tocar ", "Play ")
ROTULOS_MAIS = ("Mais opções para ", "More options for ")


def _fold(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", (t or "").lower()) if not unicodedata.combining(ch))


def _termos(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", _fold(t)) if len(w) > 1}


# --------------------------------------------------------------------------- sessoes e contexto
def categoria(app_id: str) -> str:
    a = (app_id or "").lower()
    if "spotify" in a:
        return "spotify"
    if any(n in a for n in NAVEGADORES):
        return "navegador"
    return "outro"


def sessoes() -> list[dict]:
    out = win.lista(win.PONTE.chamar("sessoes"))
    for s in out:
        s["categoria"] = categoria(s["app"])
        s["tocando"] = s["estado"] == "Playing"
    return out


def _estado(ctx: Ctx) -> dict:
    ex = ctx.executor
    return (ex.estado_get("midia") if ex else None) or {}


def _lembrar(ctx: Ctx, **d) -> None:
    if ctx.executor:
        ctx.executor.estado_set("midia", {**_estado(ctx), **d, "quando": time.time(), "conv": ctx.conv_id})


def _desc(s: dict) -> str:
    quem = {"spotify": "Spotify", "navegador": "navegador"}.get(s["categoria"], s["app"].split("!")[0][:30])
    t = " - ".join(x for x in (s.get("artista"), s.get("titulo")) if x)
    return f"{quem}: {t or '(sem titulo)'} [{ {'Playing': 'tocando', 'Paused': 'pausado'}.get(s['estado'], s['estado'])}]"


def alvo_sessao(ctx: Ctx, alvo: str, acao: str) -> dict:
    ss = sessoes()
    if not ss:
        raise Falha("nada esta tocando nem pausado no computador (nenhuma sessao de midia aberta)")
    a = _fold(alvo or "")
    if a:
        cat = "spotify" if "spotify" in a else "navegador" if a in ("youtube", "twitch", "navegador", "video", "live") \
            or any(n in a for n in NAVEGADORES) else ""
        cands = [s for s in ss if s["categoria"] == cat] if cat else [s for s in ss if a in _fold(s["titulo"] + s["app"])]
        if len(cands) == 1:
            return cands[0]
        if cands:
            tocando = [s for s in cands if s["tocando"]]
            if len(tocando) == 1:
                return tocando[0]
        if not cands:
            raise Falha(f"nenhuma midia de '{alvo}' aberta. Abertas: " + "; ".join(_desc(s) for s in ss))
        ss = cands
    tocando = [s for s in ss if s["tocando"]]
    ultima = _estado(ctx).get("app")
    if acao == "continuar":
        pausadas = [s for s in ss if not s["tocando"]]
        u = next((s for s in pausadas if s["app"] == ultima), None)
        if u:
            return u
        if len(pausadas) == 1:
            return pausadas[0]
        if not pausadas:
            raise Falha("ja esta tocando: " + "; ".join(_desc(s) for s in ss))
        raise Falha("qual retomar? " + "; ".join(_desc(s) for s in pausadas))
    if len(tocando) == 1:
        return tocando[0]
    if len(tocando) > 1:
        # o contexto resolve: a que o Campanario controlou por ultimo, se estiver entre as que tocam (uso real: "passa
        # pra proxima" depois de "toca Get Lucky no Spotify", com um video da pessoa tocando no navegador)
        u = next((s for s in tocando if s["app"] == ultima), None)
        if u:
            return u
        raise Falha("ha mais de uma midia tocando; diga qual: " + "; ".join(_desc(s) for s in tocando))
    u = next((s for s in ss if s["app"] == ultima), None)
    if u:
        return u
    if len(ss) == 1:
        return ss[0]
    raise Falha("nenhuma midia tocando; abertas: " + "; ".join(_desc(s) for s in ss))


def esperar_sessao(cond, tempo: float = 10.0) -> dict | None:
    fim = time.monotonic() + tempo
    while time.monotonic() < fim:
        try:
            for s in sessoes():
                if cond(s):
                    return s
        except win.PonteFalhou:
            pass
        time.sleep(0.5)
    return None


def _parecido(a: str, b: str) -> bool:
    ta, tb = _termos(a), _termos(b)
    return bool(ta and tb) and len(ta & tb) >= max(1, min(len(ta), len(tb)) // 2)


# --------------------------------------------------------------------------- Spotify
def _janela_spotify(tempo: float = 15.0) -> dict | None:
    fim = time.monotonic() + tempo
    while time.monotonic() < fim:
        js = [j for j in win.janelas() if j["processo"].lower() == "spotify.exe" and j["titulo"]]
        if js:
            return js[0]
        time.sleep(0.4)
    return None


GRADE = ("Search results", "Resultados da busca")


def _assinatura(els: list[dict]) -> tuple:
    i0 = next((k for k, e in enumerate(els) if e["tipo"] == "DataGrid" and e["nome"] in GRADE), None)
    return tuple(e["nome"] for e in els[i0:i0 + 12]) if i0 is not None else ()


def _ler_spotify(hwnd: int) -> list[dict]:
    return win.lista(win.PONTE.chamar("elementos", hwnd=hwnd, tipos=["Button", "Hyperlink", "DataGrid", "CheckBox"],
                                      busca="", max=900, depois=""))


def resultados_spotify(hwnd: int, tempo: float = 12.0, busca: str = "",
                       antes: tuple = ()) -> tuple[dict | None, list[dict], list[dict]]:
    """(principal, musicas, todos_botoes). principal/musica = {titulo, artistas, botao, indice}.
    M17 (uso real, 16/12): a pagina de busca anterior continua na tela por um instante; sem esperar a troca, foi
    tocada a musica da busca ANTERIOR. Espera a grade mudar (`antes`) e ter relacao com a busca."""
    fim = time.monotonic() + tempo
    els: list[dict] = []
    q = _termos(busca)
    while time.monotonic() < fim:
        els = _ler_spotify(hwnd)
        sig = _assinatura(els)
        if sig and sig != antes and (not q or q & _termos(" ".join(sig))):
            break
        time.sleep(0.6)
    else:
        if not q or not (q & _termos(" ".join(_assinatura(els)))):
            return None, [], els
    i0 = next((k for k, e in enumerate(els) if e["tipo"] == "DataGrid" and e["nome"] in GRADE), None)
    if i0 is None:
        return None, [], els

    def ocorrencia(k: int) -> int:        # indice entre os botoes de MESMO nome na janela (para acionar o certo)
        return sum(1 for e in els[:k] if e["tipo"] == "Button" and e["nome"] == els[k]["nome"])
    principal, musicas = None, []
    k = i0 + 1
    links = []
    while k < len(els) and els[k]["tipo"] == "Hyperlink":
        links.append(els[k]["nome"])
        k += 1
    for j in range(k, min(k + 6, len(els))):
        if els[j]["tipo"] == "Button" and els[j]["nome"] == "Play":
            principal = {"titulo": links[0] if links else "", "artistas": links[1:], "botao": "Play",
                         "indice": ocorrencia(j)}
            break
    for j in range(i0 + 1, len(els)):
        e = els[j]
        if e["tipo"] == "DataGrid" and j > i0 + 1:
            break
        if e["tipo"] == "Button" and e["nome"].startswith(ROTULOS_TOCAR):
            titulo = next((e["nome"][len(r):] for r in ROTULOS_TOCAR if e["nome"].startswith(r)), "")
            artistas = []
            for x in els[j + 2:j + 8]:
                if x["tipo"] != "Hyperlink":
                    break
                artistas.append(x["nome"])
            musicas.append({"titulo": titulo, "artistas": artistas, "botao": e["nome"], "indice": ocorrencia(j)})
    return principal, musicas, els


def tocar_spotify(ctx: Ctx, busca: str, tipo: str, indice) -> dict:
    ja = _janela_spotify(0.5)
    antes = _assinatura(_ler_spotify(ja["hwnd"])) if ja else ()
    win.abrir("spotify:search:" + urllib.parse.quote(busca))
    j = _janela_spotify()
    if not j:
        win.abrir("https://open.spotify.com/search/" + urllib.parse.quote(busca))
        return resultado(False, "o aplicativo do Spotify nao abriu; abri a busca no navegador (pela web o sistema nao "
                         "consegue dar play)", False, "sem janela do Spotify")
    time.sleep(1.0)
    principal, musicas, _ = resultados_spotify(j["hwnd"], busca=busca, antes=antes)
    if not principal and not musicas:
        return resultado(False, f"abri a busca \"{busca}\" no Spotify, mas nao consegui ler resultados dessa busca na "
                         "tela; nada foi tocado", False, "resultados da busca nao lidos (nao carregou ou a interface mudou)")
    if tipo in ("artista", "playlist", "album", "podcast") or (not musicas and principal):
        escolha = principal or musicas[0]
    elif indice not in (None, ""):
        k = int(indice)
        if not 0 <= k < len(musicas):
            raise Falha(f"indice fora da lista (0 a {len(musicas) - 1})")
        escolha = musicas[k]
    else:
        q = _termos(busca)
        escolha = max(musicas, key=lambda m: (len(q & _termos(m["titulo"] + " " + " ".join(m["artistas"]))),
                                              -musicas.index(m)))
        if not q & _termos(escolha["titulo"] + " " + " ".join(escolha["artistas"])):
            raise Falha(f"nenhum resultado da busca \"{busca}\" no Spotify parece ser o pedido; opcoes: " +
                        "; ".join(f"{m['titulo']} — {', '.join(m['artistas'])}" for m in musicas[:6]))
    antes = next((s for s in sessoes() if s["categoria"] == "spotify"), None)
    win.PONTE.chamar("acionar", hwnd=j["hwnd"], nome=escolha["botao"], tipo="Button", indice=escolha["indice"])
    titulo_esperado = escolha["titulo"]

    def tocando(s):
        if s["categoria"] != "spotify" or not s["tocando"]:
            return False
        if escolha["botao"] == "Play":          # artista/playlist: qualquer faixa nova tocando
            return not antes or s["titulo"] != antes.get("titulo") or not antes.get("tocando")
        return _parecido(s["titulo"], titulo_esperado) or _fold(titulo_esperado) in _fold(s["titulo"])
    s = esperar_sessao(tocando, 10)
    cands = [f"{i}: {m['titulo']} — {', '.join(m['artistas'])}" for i, m in enumerate(musicas[:6])]
    extra = ("\nOutras opcoes da busca:\n" + "\n".join(cands)) if cands else ""
    if s:
        _lembrar(ctx, app=s["app"], servico="spotify", titulo=s["titulo"], artista=s["artista"])
        return resultado(True, f"tocando no Spotify: {s['artista']} - {s['titulo']}" +
                         (f" (resultado principal: {principal['titulo']})" if escolha is principal and principal else "")
                         + extra, True, "sessao de midia do Spotify: Playing com esse titulo",
                         {"tocando": s, "escolha": escolha, "opcoes": musicas[:6]})
    agora = next((x for x in sessoes() if x["categoria"] == "spotify"), None)
    return resultado(False, f"acionei \"{escolha['botao']}\" no Spotify, mas a sessao nao confirmou "
                     f"(agora: {_desc(agora) if agora else 'sem sessao'})" + extra, False,
                     "sessao de midia nao mostrou a faixa tocando")


# --------------------------------------------------------------------------- YouTube
def _cliente():
    import httpx
    return httpx.Client(headers=UA, follow_redirects=True, timeout=15, cookies={"CONSENT": "YES+1"})


def _walk(o, chave):
    if isinstance(o, dict):
        if chave in o:
            yield o[chave]
        for v in o.values():
            yield from _walk(v, chave)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, chave)


def buscar_youtube(busca: str, n: int = 8) -> list[dict]:
    with _cliente() as c:
        r = c.get("https://www.youtube.com/results", params={"search_query": busca})
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", r.text, re.S)
    if not m:
        raise Falha("o YouTube nao devolveu a pagina de resultados esperada")
    d = json.loads(m.group(1))
    out = []
    for v in _walk(d, "videoRenderer"):
        if not v.get("videoId"):
            continue
        badges = json.dumps(v.get("badges") or []) + json.dumps(v.get("thumbnailOverlays") or [])
        out.append({"id": v["videoId"], "titulo": "".join(x.get("text", "") for x in v.get("title", {}).get("runs", [])),
                    "canal": "".join(x.get("text", "") for x in (v.get("ownerText") or {}).get("runs", [])),
                    "duracao": (v.get("lengthText") or {}).get("simpleText", ""),
                    "ao_vivo": "LIVE" in badges or "BADGE_STYLE_TYPE_LIVE_NOW" in badges})
        if len(out) >= n:
            break
    return out


def abrir_e_confirmar(ctx: Ctx, url: str, titulo: str, servico: str, tempo: float = 14.0) -> dict | None:
    win.abrir(url)

    def ok(s):
        return s["categoria"] == "navegador" and s["tocando"] and (_parecido(s["titulo"], titulo) or
                                                                  _fold(titulo)[:25] in _fold(s["titulo"]))
    s = esperar_sessao(ok, tempo)
    if s:
        _lembrar(ctx, app=s["app"], servico=servico, titulo=s["titulo"], url=url)
    return s


def tocar_youtube(ctx: Ctx, busca: str, indice, inicio) -> dict:
    if not ctx.web:
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca)
        win.abrir(url)
        _lembrar(ctx, servico="youtube", titulo="", url=url)
        return resultado(True, f"abri a busca \"{busca}\" no YouTube no navegador. Nao escolhi o video porque a internet "
                         "do Campanario esta desligada nesta conversa (ligue pelo botao 🌐 para eu escolher e conferir).",
                         False, "so a pagina de busca foi aberta; nada foi conferido tocando", {"url": url})
    vids = buscar_youtube(busca)
    if not vids:
        raise Falha(f"nenhum video encontrado para \"{busca}\"")
    if indice not in (None, ""):
        k = int(indice)
        if not 0 <= k < len(vids):
            raise Falha(f"indice fora da lista (0 a {len(vids) - 1})")
        v = vids[k]
    else:
        v = next((x for x in vids if not x["ao_vivo"]), vids[0])
    url = f"https://www.youtube.com/watch?v={v['id']}" + (f"&t={int(inicio)}s" if inicio else "")
    s = abrir_e_confirmar(ctx, url, v["titulo"], "youtube")
    opcoes = "\n".join(f"{i}: {x['titulo']} — {x['canal']} ({'AO VIVO' if x['ao_vivo'] else x['duracao']})"
                       for i, x in enumerate(vids[:6]))
    if s:
        return resultado(True, f"tocando no YouTube: \"{v['titulo']}\" — {v['canal']} ({v['duracao'] or 'ao vivo'})\n"
                         f"{url}\nOutras opcoes:\n{opcoes}", True, "sessao de midia do navegador: Playing com esse titulo",
                         {"video": v, "url": url, "opcoes": vids})
    _lembrar(ctx, servico="youtube", titulo=v["titulo"], url=url)
    return resultado(True, f"abri \"{v['titulo']}\" — {v['canal']} no navegador ({url}), mas nao vi o video tocando "
                     "(o navegador pode ter bloqueado a reproducao automatica: basta clicar no video).\n"
                     f"Outras opcoes:\n{opcoes}", False, "a sessao de midia do navegador nao confirmou a reproducao",
                     {"video": v, "url": url, "opcoes": vids})


# --------------------------------------------------------------------------- lives
def _twitch(c, canal: str) -> dict | None:
    r = c.get(f"https://www.twitch.tv/{canal}")
    m = re.search(r'<meta property="og:title" content="([^"]*)"', r.text)
    if r.status_code != 200 or not m or m.group(1).strip() in ("Twitch", ""):
        return None
    nome = m.group(1).split(" - ")[0].strip()
    desc = re.search(r'<meta property="og:description" content="([^"]*)"', r.text)
    return {"plataforma": "twitch", "canal": canal, "nome": nome, "ao_vivo": "isLiveBroadcast" in r.text,
            "url": f"https://www.twitch.tv/{canal}", "descricao": (desc.group(1) if desc else "")[:160]}


def _youtube_canal(c, canal: str) -> dict | None:
    r = c.get(f"https://www.youtube.com/@{canal}/live")
    can = re.search(r'<link rel="canonical" href="([^"]+)"', r.text)
    if r.status_code != 200 or not can:
        return None
    nome = re.search(r'<meta property="og:title" content="([^"]*)"', r.text) or \
        re.search(r'"channelMetadataRenderer":\{"title":"([^"]+)"', r.text)
    ao_vivo = "watch?v=" in can.group(1) and ('"isLiveNow":true' in r.text or '"isLive":true' in r.text)
    titulo_live = ""
    if ao_vivo:
        t = re.search(r'<meta name="title" content="([^"]*)"', r.text)
        titulo_live = t.group(1) if t else ""
        canal_nome = re.search(r'"ownerChannelName":"([^"]+)"', r.text)
        nome_canal = canal_nome.group(1) if canal_nome else ""
    else:
        nome_canal = nome.group(1) if nome else ""
    return {"plataforma": "youtube", "canal": canal, "nome": nome_canal, "ao_vivo": ao_vivo,
            "url": can.group(1) if ao_vivo else f"https://www.youtube.com/@{canal}", "titulo_live": titulo_live}


def _handles(nome: str) -> list[str]:
    base = re.sub(r"[^a-z0-9_]", "", _fold(nome).replace(" ", ""))
    return [base] if base else []


@operacao("midia.live", "Procura o canal de um criador na Twitch e no YouTube, diz se esta AO VIVO e (abrir=true) "
          "abre a live, ou o canal quando nao ha live e abrir_canal=true.", nivel=lambda c, a: 2 if a.get("abrir", False)
          else 0, precisa_web=True, idempotente=True)
def live(ctx: Ctx, a: dict) -> dict:
    nome = str(arg(a, "nome", obrigatorio=True))
    if not ctx.web:
        raise Falha("para ver se alguem esta ao vivo preciso da internet desta conversa (botao 🌐). Sem ela posso so "
                    "abrir um endereco que a pessoa disser.")
    plat = (a.get("plataforma") or "").lower()
    plat = plat if plat in ("twitch", "youtube") else ""      # "twitch|youtube", "ambas"...: as duas (uso real)
    handles = [a["canal"]] if a.get("canal") else _handles(nome)
    achados = []
    with _cliente() as c:
        for h in handles:
            if plat in ("", "twitch"):
                t = _twitch(c, h)
                if t:
                    achados.append(t)
            if plat in ("", "youtube"):
                y = _youtube_canal(c, h)
                if y:
                    achados.append(y)
        if not achados:                       # nome com outro identificador: busca o canal na web
            from .. import web_acesso
            try:
                rs = web_acesso.search(f"{nome} {plat or 'twitch youtube'} canal", 8,
                                       provider=(ctx.web or {}).get("provider", "duckduckgo"))
            except Exception:  # noqa: BLE001
                rs = []
            vistos = set()
            for r in rs:
                m = re.search(r"twitch\.tv/([A-Za-z0-9_]{3,25})", r["url"]) or \
                    re.search(r"youtube\.com/@([A-Za-z0-9_.-]{3,30})", r["url"])
                if m and m.group(1).lower() not in vistos:
                    vistos.add(m.group(1).lower())
                    x = (_twitch if "twitch" in r["url"] else _youtube_canal)(c, m.group(1))
                    if x:
                        achados.append(x)
    alvo = _termos(nome)
    # M17 (uso real): o identificador @cellbit no YouTube e de outra pessoa ("Ellen Sagi"). A identidade e conferida
    # pelo NOME exibido pelo canal, nunca pelo endereco montado a partir do pedido; nome ilegivel = nao confirmado.
    junto = "".join(sorted(alvo, key=_fold(nome).find))
    certos = [x for x in achados if alvo and x["nome"] and (alvo <= _termos(x["nome"]) or
                                                            junto in _fold(x["nome"]).replace(" ", ""))]
    for x in achados:
        x["nome"] = x["nome"] or f"(nome nao lido; endereco {x['url']})"
    if not certos:
        if achados:
            return resultado(False, f"nao achei um canal que seja claramente de \"{nome}\". Parecidos: " +
                             "; ".join(f"{x['nome']} ({x['plataforma']}: {x['url']})" for x in achados) +
                             ". Diga qual e o certo.", True, "nomes dos canais conferidos", {"canais": achados})
        return resultado(False, f"nao encontrei canal de \"{nome}\" na Twitch nem no YouTube", True,
                         "paginas dos canais consultadas", {"canais": []})
    vivos = [x for x in certos if x["ao_vivo"]]
    if plat:
        vivos = [x for x in vivos if x["plataforma"] == plat] or vivos
    resumo = "; ".join(f"{x['plataforma']}: {x['nome']} — {'AO VIVO' if x['ao_vivo'] else 'nao esta ao vivo'}"
                       f" ({x['url']})" for x in certos)
    if not a.get("abrir", False):       # so ver se esta ao vivo nao abre nada (uso real: "o Gaules esta ao vivo?" abria a live)
        return resultado(True, resumo, True, "status lido das paginas dos canais agora", {"canais": certos})
    if vivos:
        v = vivos[0]
        s = abrir_e_confirmar(ctx, v["url"], v.get("titulo_live") or v["nome"], f"live-{v['plataforma']}", 15)
        if not s:          # a sessao da Twitch costuma ter o titulo da transmissao; confere pela janela
            time.sleep(1)
            jan = next((j for j in win.janelas() if _fold(v["nome"]) in _fold(j["titulo"])), None)
            if jan:
                _lembrar(ctx, servico=f"live-{v['plataforma']}", titulo=v["nome"], url=v["url"])
            return resultado(True, f"{resumo}\nAbri a live de {v['nome']} ({v['plataforma']}): {v['url']}", bool(jan),
                             "janela do navegador com o nome do canal" if jan else
                             "aberta, mas nao vi a reproducao comecar (clique no player se o navegador bloquear)",
                             {"canais": certos, "aberta": v})
        return resultado(True, f"{resumo}\nTocando a live de {v['nome']} ({v['plataforma']}): {v['url']}", True,
                         "sessao de midia do navegador: Playing", {"canais": certos, "aberta": v})
    if a.get("abrir_canal"):
        v = next((x for x in certos if x["plataforma"] == plat), certos[0])
        win.abrir(v["url"])
        _lembrar(ctx, servico=v["plataforma"], titulo=v["nome"], url=v["url"])
        return resultado(True, f"{resumo}\nNinguem ao vivo agora; abri o canal: {v['url']}", False,
                         "canal aberto no navegador (nao ha reproducao para conferir)", {"canais": certos})
    return resultado(True, f"{resumo}\nNinguem ao vivo agora; nada foi aberto.", True, "status lido agora",
                     {"canais": certos})


# --------------------------------------------------------------------------- operacoes
@operacao("midia.estado", "O que esta tocando ou pausado no computador (Spotify, navegador...).", nivel=0)
def estado(ctx: Ctx, a: dict) -> dict:
    ss = sessoes()
    ult = _estado(ctx)
    txt = "\n".join(f"- {_desc(s)}" + (f" {int(s['posicao'])}s/{int(s['duracao'])}s" if s.get("duracao") else "")
                    for s in ss) or "nenhuma midia aberta"
    if ult.get("servico"):
        txt += f"\nUltima controlada pelo Campanario: {ult.get('servico')} — {ult.get('titulo') or ult.get('url', '')}"
    return resultado(True, txt, True, "sessoes de midia do Windows", {"sessoes": ss, "ultima": ult})


@operacao("midia.tocar", "Toca algo: servico spotify (musica, artista, playlist, album) ou youtube (video); "
          "busca = o que a pessoa pediu; indice opcional para escolher outra opcao; inicio (s) opcional no YouTube.",
          nivel=2, idempotente=False, efeitos="abre o app ou o navegador e comeca a tocar")
def tocar(ctx: Ctx, a: dict) -> dict:
    busca = str(arg(a, "busca", obrigatorio=True))
    servico = (a.get("servico") or "").lower()
    tipo = (a.get("tipo") or "musica").lower()
    if servico not in ("spotify", "youtube"):
        servico = "youtube" if tipo in ("video", "live") else "spotify"
    if servico == "spotify":
        return tocar_spotify(ctx, busca, tipo, a.get("indice"))
    return tocar_youtube(ctx, busca, a.get("indice"), a.get("inicio"))


@operacao("midia.abrir", "Abre um servico (youtube, spotify, twitch) ou um link de video/musica.", nivel=2,
          idempotente=False)
def abrir(ctx: Ctx, a: dict) -> dict:
    url = (a.get("url") or "").strip()
    servico = (a.get("servico") or "").lower()
    if not url:
        url = {"youtube": "https://www.youtube.com", "twitch": "https://www.twitch.tv", "spotify": "spotify:"}.get(servico)
        if not url:
            raise Falha("diga o servico (youtube, spotify, twitch) ou o link")
    if url == "spotify:":
        win.abrir(url)
        j = _janela_spotify()
        _lembrar(ctx, servico="spotify")
        return resultado(bool(j), "Spotify aberto" if j else "pedi para abrir o Spotify, mas a janela nao apareceu",
                         bool(j), "janela do Spotify" if j else "sem janela")
    if url.startswith("spotify:") or "open.spotify.com" in url:
        m = re.search(r"(track|album|playlist|artist|episode)[/:]([A-Za-z0-9]+)", url)
        uri = f"spotify:{m.group(1)}:{m.group(2)}" if m else url
        antes = next((s for s in sessoes() if s["categoria"] == "spotify"), None)
        win.abrir(uri)
        s = esperar_sessao(lambda x: x["categoria"] == "spotify" and x["tocando"] and
                           (not antes or x["titulo"] != antes["titulo"] or not antes["tocando"]), 10)
        if s:
            _lembrar(ctx, app=s["app"], servico="spotify", titulo=s["titulo"])
        return resultado(True, f"aberto no Spotify: {uri}" + (f"; tocando {s['artista']} - {s['titulo']}" if s else ""),
                         bool(s), "sessao do Spotify tocando" if s else "aberto; a reproducao nao foi confirmada")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    titulo = ""
    if "youtube.com/watch" in url or "youtu.be/" in url:
        win.abrir(url)
        s = esperar_sessao(lambda x: x["categoria"] == "navegador" and x["tocando"], 14)
        if s:
            _lembrar(ctx, app=s["app"], servico="youtube", titulo=s["titulo"], url=url)
            return resultado(True, f"tocando: {s['titulo']} ({url})", True, "sessao do navegador: Playing")
        _lembrar(ctx, servico="youtube", url=url)
        return resultado(True, f"aberto: {url} (nao vi a reproducao comecar)", False, "sem sessao tocando")
    win.abrir(url)
    _lembrar(ctx, servico=servico or "navegador", titulo=titulo, url=url)
    return resultado(True, f"aberto no navegador: {url}", False, "pagina aberta; nao ha reproducao para conferir")


def _repeticao() -> dict | None:
    j = _janela_spotify(0.5)
    if not j:
        return None
    for _ in range(2):          # a primeira leitura da interface do Spotify (Chromium) vem incompleta
        els = [e for e in _ler_spotify(j["hwnd"]) if e["tipo"] in ("CheckBox", "Button") and
               any(k in _fold(e["nome"]) for k in ("repet", "repeat"))]
        if els:
            return {**els[0], "hwnd": j["hwnd"]}
    return None


def repetir(ctx: Ctx, s: dict, valor: str) -> dict:
    """Liga/desliga a repeticao no Spotify pelo botao do proprio app, conferindo o estado depois de cada clique."""
    if s["categoria"] != "spotify":
        raise Falha("repeticao so e controlada no Spotify")
    quer_ligado = _fold(valor) in ("ligar", "ligado", "on", "sim", "faixa", "uma")
    r = _repeticao()
    if not r:
        raise Falha("nao achei o botao de repeticao no Spotify")
    inicial = f"{r['nome']} = {r['marcado']}"
    for _ in range(3):        # Spotify: desligado -> tudo -> uma faixa -> desligado
        # tres estados no Spotify: Off = sem repeticao; Indeterminate e On = repetindo (contexto ou uma faixa)
        ok = (r["marcado"] == "On" and any(k in _fold(r["nome"]) for k in ("uma", "one"))) if quer_ligado \
            else r["marcado"] == "Off"
        if ok:
            return resultado(True, f"repeticao {'ligada (uma faixa)' if quer_ligado else 'desligada'} "
                             f"(antes: {inicial}; agora: {r['nome']} = {r['marcado']})", True, "estado do botao relido")
        win.PONTE.chamar("acionar", hwnd=r["hwnd"], nome=r["nome"], tipo=r["tipo"], indice=0)
        time.sleep(0.8)
        r = _repeticao()
        if not r:
            break
    return resultado(False, f"nao consegui deixar a repeticao como pedido (antes: {inicial}; agora: "
                     f"{(r or {}).get('nome')} = {(r or {}).get('marcado')})", False, "estado do botao relido")


def _janela_do_navegador(s: dict) -> dict:
    js = [j for j in win.janelas() if any(n in j["processo"].lower() for n in NAVEGADORES)]
    t = _fold(s.get("titulo") or "")
    pr = next((j for j in js if t and t[:30] in _fold(j["titulo"])), None)
    if not pr:
        pr = next((j for j in js if any(x in _fold(j["titulo"]) for x in ("youtube", "twitch"))), None)
    if not pr:
        raise Falha("nao achei a janela do navegador com o video (a aba precisa estar na frente da janela)")
    return pr


def _tela_cheia(hwnd: int) -> bool:
    import win32api
    import win32gui
    r = win32gui.GetWindowRect(hwnd)
    m = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd))["Monitor"]
    return tuple(r) == tuple(m)


@operacao("midia.controlar", "Controla a midia atual: pausar, continuar, alternar, proxima, anterior, avancar, "
          "voltar (segundos), posicao (segundos), tela_cheia, sair_tela_cheia, fechar, aumentar_volume, "
          "diminuir_volume, volume (valor 0-100). alvo opcional: spotify, youtube, twitch, navegador.",
          nivel=2, idempotente=False)
def controlar(ctx: Ctx, a: dict) -> dict:
    acao = str(arg(a, "acao", obrigatorio=True)).lower()
    if acao in ("aumentar_volume", "diminuir_volume", "volume", "mudo"):
        from .computador import volume
        sub = {"aumentar_volume": "aumentar", "diminuir_volume": "diminuir", "volume": "definir", "mudo": "mudo"}[acao]
        return volume(ctx, {"acao": sub, "valor": a.get("valor") or (10 if sub != "definir" else None)})
    s = alvo_sessao(ctx, a.get("alvo") or a.get("servico") or "", acao)   # o 9b manda servico=youtube
    antes = dict(s)
    if acao in ("pausar", "continuar", "alternar"):
        win.PONTE.chamar("controlar", app=s["app"], acao=acao)
        quer = {"pausar": False, "continuar": True, "alternar": not s["tocando"]}[acao]
        d = esperar_sessao(lambda x: x["app"] == s["app"] and x["tocando"] == quer, 4)
        _lembrar(ctx, app=s["app"], servico=_estado(ctx).get("servico") or s["categoria"], titulo=s["titulo"])
        return resultado(bool(d), f"{'tocando' if quer else 'pausado'}: {_desc(d or s)}", bool(d),
                         "estado da sessao relido" if d else "a sessao nao mudou de estado")
    if acao == "repetir":
        return repetir(ctx, s, str(a.get("valor") or "desligar"))
    if acao in ("proxima", "anterior"):
        if s["categoria"] == "navegador" and not s["pode"].get("proxima" if acao == "proxima" else "anterior"):
            j = _janela_do_navegador(s)
            win.focar(j["hwnd"])
            win.combinacao("shift+n" if acao == "proxima" else "alt+left")
        else:
            win.PONTE.chamar("controlar", app=s["app"], acao=acao)
        d = esperar_sessao(lambda x: x["app"] == s["app"] and x["titulo"] != antes["titulo"], 5)
        if not d and acao == "anterior" and s["categoria"] == "spotify":
            # o Spotify volta ao inicio da faixa quando ela ja passou dos primeiros segundos; o segundo pedido troca
            win.PONTE.chamar("controlar", app=s["app"], acao="anterior")
            d = esperar_sessao(lambda x: x["app"] == s["app"] and x["titulo"] != antes["titulo"], 5)
        if d:
            _lembrar(ctx, app=d["app"], titulo=d["titulo"])
            return resultado(True, f"agora: {_desc(d)}", True, "titulo da sessao mudou")
        motivo = ""
        if s["categoria"] == "spotify":
            rep_ = _repeticao()
            if rep_ and rep_["marcado"] == "On" and any(k in _fold(rep_["nome"]) for k in ("uma", "one")):
                motivo = (" O Spotify esta com \"Repetir uma faixa\" ligado: por isso a mesma musica recomeca. Para "
                          "passar de faixa, a repeticao precisa ser desligada (acao_midia repetir, valor desligar); "
                          "pergunte a pessoa antes, e uma preferencia dela.")
        return resultado(False, f"pedi {acao}, mas o titulo continua \"{s['titulo']}\".{motivo}", False,
                         "titulo da sessao nao mudou", {"repetir_uma": bool(motivo)})
    if acao in ("avancar", "voltar", "posicao"):
        seg = float(a.get("segundos") or a.get("valor") or (10 if acao != "posicao" else 0))
        alvo_pos = seg if acao == "posicao" else s["posicao"] + (seg if acao == "avancar" else -seg)
        alvo_pos = max(0.0, min(alvo_pos, (s["duracao"] or alvo_pos + 1) - 1))
        if s["pode"].get("posicao") and s.get("duracao"):
            win.PONTE.chamar("controlar", app=s["app"], acao="posicao", segundos=alvo_pos)
        elif s["categoria"] == "navegador":
            j = _janela_do_navegador(s)
            if not win.focar(j["hwnd"]):
                raise Falha("nao consegui trazer o navegador para a frente")
            delta = alvo_pos - s["posicao"]
            tecla = "l" if delta > 0 else "j"
            for _ in range(max(1, round(abs(delta) / 10))):
                win.combinacao(tecla)
                time.sleep(0.08)
        else:
            raise Falha("este app nao aceita mudar a posicao")
        time.sleep(1.2)
        d = next((x for x in sessoes() if x["app"] == s["app"]), None)
        moveu = d is not None and abs(d["posicao"] - antes["posicao"]) >= min(abs(alvo_pos - antes["posicao"]), 5) - 3
        return resultado(True, f"{acao} {seg:g}s: posicao {antes['posicao']:.0f}s -> {d['posicao']:.0f}s" if d else
                         f"{acao} {seg:g}s enviado", bool(moveu),
                         "posicao da sessao relida" if moveu else "a posicao informada pelo app nao confirmou o salto "
                         "(alguns sites so atualizam a posicao depois)")
    if acao in ("tela_cheia", "sair_tela_cheia"):
        if s["categoria"] != "navegador":
            raise Falha("tela cheia so para video no navegador")
        j = _janela_do_navegador(s)
        if not win.focar(j["hwnd"]):
            raise Falha("nao consegui trazer o navegador para a frente")
        ja = _tela_cheia(j["hwnd"])
        if ja == (acao == "tela_cheia"):
            return resultado(True, "ja estava " + ("em tela cheia" if ja else "fora da tela cheia"), True,
                             "tamanho da janela conferido")
        win.combinacao("f")
        time.sleep(1.0)
        agora = _tela_cheia(j["hwnd"])
        ok = agora == (acao == "tela_cheia")
        return resultado(ok, ("em tela cheia" if agora else "fora da tela cheia"), ok, "tamanho da janela conferido")
    if acao == "fechar":
        if s["categoria"] == "navegador":
            j = _janela_do_navegador(s)
            if not win.focar(j["hwnd"]):
                raise Falha("nao consegui trazer o navegador para a frente")
            titulo_antes = j["titulo"]
            marca = _fold(s["titulo"])[:30]      # o titulo da aba muda sozinho (contador "(2)" do YouTube)
            if marca not in _fold(win.titulo(j["hwnd"])):
                raise Falha("a aba da frente nao e a do video; nada foi fechado")
            win.combinacao("ctrl+w")
            ok = False
            for _ in range(12):        # a sessao de midia do navegador demora a sumir; o titulo da janela, nao
                time.sleep(0.4)
                if not win.existe(j["hwnd"]) or marca not in _fold(win.titulo(j["hwnd"])):
                    ok = True
                    break
            return resultado(ok, f"fechei a aba \"{titulo_antes}\"", ok, "a aba saiu da janela" if ok else
                             "a midia continua aberta")
        win.PONTE.chamar("controlar", app=s["app"], acao="pausar")
        return resultado(True, f"pausei {_desc(s)} (o app continua aberto)", True, "pausado pela sessao")
    raise Falha(f"acao desconhecida: {acao}")
