"""rc9: proveniencia estruturada das evidencias da internet, por conversa.

O que a biblioteca ja tinha (id estavel [dN:cM], trecho recuperavel, conferencia da citacao) passa a valer para a
internet, no MESMO banco (tabela aditiva v4_evidencias) e pelas MESMAS conferencias do laco e da verificacao:
- cada endereco usado numa conversa (resultado de busca, noticia de feed ou pagina lida) e uma FONTE com id estavel
  wN; o mesmo endereco na mesma conversa e sempre o mesmo wN, para qualquer habitante;
- o texto de uma pagina e guardado como foi lido (nao muda se a pagina mudar depois) e dividido em PASSAGENS wN:pM:
  paragrafo, item de lista ou linha de tabela, cada uma com o seu contexto (titulo da secao, cabecalho da tabela e o
  que vem logo antes). Assim um numero continua ligado a linha, a coluna e ao item de onde veio;
- resultado de busca so tem wN: titulo e resumo sao pista. Passagem so existe para pagina lida.

A divisao usa so a estrutura do texto (linhas em branco, marcadores de lista, linhas de tabela, titulos Markdown) e
ids gerados pelo sistema; nada aqui le o conteudo para decidir.

Motivo (uso real, conversa 116 / RC8): os resultados de uma pagina de tramitacao vinham em itens separados do item que
dizia o que estava sendo votado ("Suprimido o texto. Sim: 212; Nao: 174" depois de "Votacao do destaque ... § 10 do
art. 17"); a resposta ligou o numero ao item SEGUINTE (art. 165-A). E as respostas seguintes so tinham as respostas
anteriores, nao a pagina, para reler.
"""
from __future__ import annotations

import re
import time

_LISTA = re.compile(r"^\s*(?:[-*+•]|\d{1,3}[.)])\s+")
_TABELA = re.compile(r"^\s*\|")
_SEP_TABELA = re.compile(r"^[\s|:\-]+$")
_TITULO = re.compile(r"^\s{0,3}#{1,6}\s+(.*\S)")
_FRASES = re.compile(r"(?<=[.!?;])\s+")
MAX_PASSAGEM = 700          # caracteres; paragrafo maior e dividido em frases
ITEM_CABECALHO = 90         # item de lista curto (data, orgao) colado ao item seguinte do mesmo bloco vira o cabecalho dele
CURTA = 140                 # passagem curta com numero: mostra o que vem antes dela (o resultado se liga ao assunto)
JANELA = 8000               # caracteres de pagina por leitura (como antes)

ID_FONTE = re.compile(r"\[(w\d+)\]")
ID_PASSAGEM = re.compile(r"\bw(\d+):p(\d+)\b")


def migrate(c) -> None:
    # o id da conexao nao basta (conexoes novas reaproveitam o mesmo id): confere a tabela, que e barato
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='v4_evidencias'").fetchone():
        return
    c.executescript("""
CREATE TABLE IF NOT EXISTS v4_evidencias(conv_id INTEGER, n INTEGER, chave TEXT, url TEXT, titulo TEXT, site TEXT,
  publicado TEXT, resumo TEXT, texto TEXT, lida INTEGER DEFAULT 0, ferramenta TEXT, criado REAL, lido_em REAL,
  PRIMARY KEY(conv_id, n));
CREATE UNIQUE INDEX IF NOT EXISTS v4_evidencias_chave ON v4_evidencias(conv_id, chave);
""")
    c.commit()


def chave(url: str) -> str:
    u = (url or "").strip().split("#", 1)[0]
    u = re.sub(r"^https?://(www\.)?", "", u, flags=re.I)
    return u.rstrip("/").lower()


def registrar(c, conv_id: int, url: str, *, titulo: str = "", site: str = "", publicado: str = "", resumo: str = "",
              texto: str | None = None, ferramenta: str = "") -> int:
    """Devolve o n de wN (o mesmo para o mesmo endereco nesta conversa). Texto dado = pagina lida (guarda o texto)."""
    migrate(c)
    k = chave(url)
    r = c.execute("SELECT n, titulo, site, publicado, resumo FROM v4_evidencias WHERE conv_id=? AND chave=?",
                  (conv_id, k)).fetchone()
    agora = time.time()
    if r:
        n = r[0]
        c.execute("UPDATE v4_evidencias SET titulo=?, site=?, publicado=?, resumo=? WHERE conv_id=? AND n=?",
                  (titulo or r[1] or "", site or r[2] or "", publicado or r[3] or "", r[4] or resumo or "", conv_id, n))
        if texto is not None:
            c.execute("UPDATE v4_evidencias SET texto=?, lida=1, lido_em=?, ferramenta=? WHERE conv_id=? AND n=?",
                      (texto, agora, ferramenta, conv_id, n))
    else:
        n = (c.execute("SELECT COALESCE(MAX(n), 0) FROM v4_evidencias WHERE conv_id=?", (conv_id,)).fetchone()[0]) + 1
        c.execute("INSERT INTO v4_evidencias(conv_id, n, chave, url, titulo, site, publicado, resumo, texto, lida, "
                  "ferramenta, criado, lido_em) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (conv_id, n, k, url, titulo or "", site or "", publicado or "", resumo or "", texto,
                   1 if texto is not None else 0, ferramenta, agora, agora if texto is not None else None))
    c.commit()
    return n


def fonte(c, conv_id: int, n: int) -> dict | None:
    migrate(c)
    r = c.execute("SELECT n, url, titulo, site, publicado, resumo, texto, lida, ferramenta FROM v4_evidencias "
                  "WHERE conv_id=? AND n=?", (conv_id, int(n))).fetchone()
    if not r:
        return None
    return {"n": r[0], "url": r[1], "titulo": r[2], "site": r[3], "publicado": r[4], "resumo": r[5], "texto": r[6],
            "lida": bool(r[7]), "ferramenta": r[8]}


def fontes(c, conv_id: int) -> list[dict]:
    """Fontes da conversa, sem o texto (catalogo)."""
    migrate(c)
    return [{"n": r[0], "url": r[1], "titulo": r[2], "site": r[3], "publicado": r[4], "resumo": r[5], "lida": bool(r[6])}
            for r in c.execute("SELECT n, url, titulo, site, publicado, resumo, lida FROM v4_evidencias "
                               "WHERE conv_id=? ORDER BY n", (conv_id,))]


# ---------------------------------------------------------------- passagens
_cache_pass: dict[tuple, list[dict]] = {}


def passagens(texto: str) -> list[dict]:
    """[{p, ini, texto, cab, antes, tabela, colunas}] na ordem do texto. `cab`: titulo da secao; `colunas`: linha de
    cabecalho da tabela (linhas de tabela); `antes`: a passagem anterior (inicio dela)."""
    chave_c = (len(texto or ""), hash(texto or ""))
    if chave_c in _cache_pass:
        return _cache_pass[chave_c]
    brutos: list[dict] = []
    secao, colunas, atual, bloco, off = "", None, None, 0, 0

    def fecha():
        nonlocal atual
        if atual and " ".join(atual["linhas"]).strip():
            brutos.append(atual)
        atual = None

    for ln in (texto or "").split("\n"):
        ini, off = off, off + len(ln) + 1
        if not ln.strip():
            fecha()
            colunas = None
            bloco += 1
            continue
        m = _TITULO.match(ln)
        if m:
            fecha()
            secao = m.group(1).strip("# ").strip()
            colunas = None
            continue
        if _TABELA.match(ln):
            fecha()
            if _SEP_TABELA.match(ln):
                continue
            if colunas is None:
                colunas = ln.strip()
                continue
            brutos.append({"ini": ini, "linhas": [ln.strip()], "secao": secao, "colunas": colunas, "bloco": bloco,
                           "lista": False})
            continue
        colunas = None
        if _LISTA.match(ln):
            fecha()
            atual = {"ini": ini, "linhas": [_LISTA.sub("", ln).strip()], "secao": secao, "colunas": None,
                     "bloco": bloco, "lista": True}
        elif atual is None:
            atual = {"ini": ini, "linhas": [ln.strip()], "secao": secao, "colunas": None, "bloco": bloco, "lista": False}
        else:
            atual["linhas"].append(ln.strip())
    fecha()
    # item curto de lista colado ao seguinte do mesmo bloco (ex.: "08/12/2026 / Secretaria" + "Acao: ...") vira o
    # cabecalho dele: sozinho nao diz nada, e o seguinte perderia a data e o orgao
    juntos: list[dict] = []
    pendente = None
    for b in brutos:
        txt = " ".join(b["linhas"]).strip()
        if pendente is not None:
            if b["lista"] and b["bloco"] == pendente["bloco"]:
                b = dict(b, ini=pendente["ini"], linhas=[" ".join(pendente["linhas"]) + " ·"] + b["linhas"])
                txt = " ".join(b["linhas"]).strip()
            else:
                juntos.append(pendente)
            pendente = None
        if b["lista"] and len(txt) < ITEM_CABECALHO:
            pendente = b
            continue
        juntos.append(b)
    if pendente is not None:
        juntos.append(pendente)
    out: list[dict] = []
    for b in juntos:
        txt = " ".join(" ".join(b["linhas"]).split())
        pedacos = [txt]
        if len(txt) > MAX_PASSAGEM and not b["colunas"]:
            pedacos, cur = [], ""
            for f in _FRASES.split(txt):
                if cur and len(cur) + len(f) > MAX_PASSAGEM - 100:
                    pedacos.append(cur)
                    cur = ""
                cur = (cur + " " + f).strip()
            if cur:
                pedacos.append(cur)
        for i, pd in enumerate(pedacos):
            out.append({"p": len(out) + 1, "ini": b["ini"] + (txt.find(pd) if i else 0), "texto": pd,
                        "cab": b["secao"], "colunas": b["colunas"], "tabela": bool(b["colunas"]),
                        "antes": _antes(out)})
    if len(_cache_pass) > 64:
        _cache_pass.clear()
    _cache_pass[chave_c] = out
    return out


def _antes(anteriores: list[dict]) -> str:
    """A passagem substantiva mais proxima antes desta (ate 3 atras): numa sequencia de registros, a linha curta de
    resultado costuma seguir o item que diz o assunto, as vezes com uma linha curta no meio."""
    for p in reversed(anteriores[-3:]):
        if len(p["texto"]) >= CURTA:
            return p["texto"][:600]
        if _tem_numero(p["texto"]):
            break              # linha curta com numero (outro item ou outro resultado): nao pula por cima dela
    return anteriores[-1]["texto"][:600] if anteriores else ""


def _resumo_antes(a: str) -> str:
    """Comeco e fim do item anterior: o assunto pode estar no fim dele (ex.: "... constante do § 10 do art. 17")."""
    return a if len(a) <= 230 else a[:90] + " \u2026 " + a[-130:]


_DATA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}:\d{2}\b")


def _tem_numero(t: str) -> bool:
    return bool(re.search(r"\d\d", _DATA.sub(" ", t or "")))


def formatar_pagina(n: int, texto: str, inicio: int = 0, limite: int = JANELA) -> tuple[str, int]:
    """Passagens a partir de `inicio` (caracteres do texto), com ids [wN:pM], ate `limite` caracteres exibidos.
    Devolve (texto exibido, proximo inicio ou -1 no fim). Linha de tabela leva o cabecalho quando a tabela comeca (ou
    a janela comeca no meio dela); passagem curta com numero leva o que vem antes."""
    ps = [p for p in passagens(texto) if p["ini"] >= inicio] or []
    linhas, total, sec, cols = [], 0, None, None
    prox = -1
    for p in ps:
        partes = []
        if p["cab"] and p["cab"] != sec:
            partes.append(f"## {p['cab']}")
            sec = p["cab"]
        if p["tabela"] and p["colunas"] != cols:
            partes.append(f"(tabela; colunas: {p['colunas']})")
        cols = p["colunas"] if p["tabela"] else None
        linha = f"[w{n}:p{p['p']}] {p['texto']}"
        if not p["tabela"] and len(p["texto"]) < CURTA and _tem_numero(p["texto"]) and p["antes"]:
            linha += f"  (logo depois de: «{_resumo_antes(p['antes'])}»)"
        partes.append(linha)
        bloco = "\n".join(partes)
        if linhas and total + len(bloco) > limite:
            prox = p["ini"]
            break
        linhas.append(bloco)
        total += len(bloco) + 1
    return "\n".join(linhas), prox


def texto_de(c, conv_id: int, eid: str) -> str | None:
    """Texto de uma passagem (com o contexto dela) ou de uma fonte inteira ("wN": texto lido ou, sem leitura, titulo e
    resumo da busca), para a conferencia da citacao."""
    m = re.fullmatch(r"w(\d+)(?::p(\d+))?", eid or "")
    if not m or conv_id is None:
        return None
    f = fonte(c, conv_id, int(m.group(1)))
    if not f:
        return None
    if m.group(2) is None:
        return f"{f['titulo']}\n{f['site']}\n" + (f["texto"] if f["lida"] and f["texto"] else (f["resumo"] or ""))
    if not f["lida"] or not f["texto"]:
        return None
    ps = passagens(f["texto"])
    i = int(m.group(2))
    if not 1 <= i <= len(ps):
        return None
    p = ps[i - 1]
    ctx = " | ".join(x for x in (f["titulo"], p["cab"], f"colunas: {p['colunas']}" if p["colunas"] else "") if x)
    return f"{ctx}\n(antes: {p['antes']})\n{p['texto']}" if p["antes"] else f"{ctx}\n{p['texto']}"


def passagens_de(c, conv_id: int, n: int) -> list[dict]:
    f = fonte(c, conv_id, n)
    if not f or not f["lida"] or not f["texto"]:
        return []
    return passagens(f["texto"])


def catalogo(c, conv_id: int, limite: int = 15) -> str:
    """Lista curta das fontes da conversa para a compreensao (ids e titulos; sem conteudo)."""
    fs = fontes(c, conv_id)[-limite:]
    if not fs:
        return ""
    linhas = [f"- w{f['n']} ({'pagina lida' if f['lida'] else 'so resultado de busca'}): {f['titulo'][:90]}"
              + (f" — {f['site']}" if f["site"] else "") for f in fs]
    return "Fontes da internet ja obtidas nesta conversa (ids do sistema):\n" + "\n".join(linhas)
