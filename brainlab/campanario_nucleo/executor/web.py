"""Capacidade 4 — Pesquisa e Navegacao Web (M17).

Nao ha infraestrutura nova: as operacoes chamam as ferramentas que ja existem na caixa da conversa
(`pesquisar_web`, `ler_pagina`), que usam os buscadores configurados e gravam cada fonte no registro de evidencias
(ids `wN`/`wN:pM`, rc9). O que o executor acrescenta e o DOSSIE: varias consultas, leitura das paginas, e um arquivo
com o que cada fonte disse (com id e endereco), as fontes que nao puderam ser lidas e o espaco das conclusoes
SEPARADO do material (as conclusoes sao do modelo, nao das fontes). Tudo exige a internet ligada na conversa.
"""
from __future__ import annotations

import re
import time

from .arquivos import _registrar_arquivo, _sem_colisao, nivel_caminhos, resolver
from .registro import Ctx, Falha, arg, operacao, resultado

_URLS = re.compile(r"https?://[^\s)\]>\"']+")
_HOSTS_FORA = ("google.com/search", "bing.com/search", "duckduckgo.com", "news.google.com/rss")


def _caixa(ctx: Ctx):
    tb = ctx.toolbox
    if tb is None or not ctx.web:
        raise Falha("a internet esta desligada nesta conversa: ligue pelo botao 🌐 para pesquisar")
    tb.web = ctx.web
    return tb


@operacao("web.pesquisar", "Pesquisa na internet (buscador configurado); registra os resultados como fontes.",
          nivel=0, precisa_web=True)
def pesquisar(ctx: Ctx, a: dict) -> dict:
    tb = _caixa(ctx)
    out = tb.call("pesquisar_web", {"consulta": str(arg(a, "consulta", obrigatorio=True)),
                                    "quantidade": int(a.get("quantidade") or 6)}, ctx.conv_id)
    return resultado(True, out, True, "resultados reais do buscador (so resultado: a pagina nao foi lida)")


@operacao("web.ler", "Le uma pagina da internet; registra o texto lido como fonte.", nivel=0, precisa_web=True)
def ler(ctx: Ctx, a: dict) -> dict:
    tb = _caixa(ctx)
    out = tb.call("ler_pagina", {"url": str(arg(a, "url", obrigatorio=True))}, ctx.conv_id)
    return resultado(True, out, True, "texto real da pagina")


@operacao("web.dossie", "Pesquisa varias consultas, le ate N paginas e grava um dossie (markdown) com o que cada "
          "fonte trouxe, as fontes inacessiveis e um espaco separado para conclusoes.",
          nivel=lambda c, a: nivel_caminhos(c, 1, a.get("saida") or "dossie.md"), precisa_web=True)
def dossie(ctx: Ctx, a: dict) -> dict:
    tb = _caixa(ctx)
    tema = str(arg(a, "tema", obrigatorio=True))
    consultas = a.get("consultas") or [tema]
    if isinstance(consultas, str):
        consultas = [consultas]
    max_paginas = max(1, min(int(a.get("max_paginas") or 4), 8))
    vistos, lidas, falhas, buscas = [], [], [], []
    for q in consultas[:5]:
        if ctx.cancel.is_set():
            break
        try:
            r = tb.call("pesquisar_web", {"consulta": q, "quantidade": 6}, ctx.conv_id)
            buscas.append(f"- \"{q}\"")
        except Exception as exc:  # noqa: BLE001
            falhas.append(f"busca \"{q}\": {exc}")
            continue
        for u in _URLS.findall(r):
            u = u.rstrip(".,;")
            if u not in vistos and not any(h in u for h in _HOSTS_FORA):
                vistos.append(u)
    for u in vistos:
        if len(lidas) >= max_paginas or ctx.cancel.is_set():
            break
        try:
            texto = tb.call("ler_pagina", {"url": u}, ctx.conv_id)
        except Exception as exc:  # noqa: BLE001
            falhas.append(f"{u}: {exc}")
            continue
        if texto.startswith("ERRO") or len(texto) < 300:
            falhas.append(f"{u}: pagina sem texto utilizavel")
            continue
        lidas.append((u, texto))
    partes = [f"# Dossie: {tema}", f"_Gerado em {time.strftime('%d/%m/%Y %H:%M')} pelo Campanario. O material abaixo "
              "e copiado das fontes; conclusoes ficam na ultima secao e nao sao das fontes._", "", "## Buscas feitas",
              *buscas, "", "## O que cada fonte trouxe"]
    for u, t in lidas:
        corpo = "\n".join(x for x in t.splitlines() if x.strip())[:2500]
        partes += [f"### {u}", corpo, ""]
    partes += ["## Fontes que nao puderam ser lidas", *([f"- {f}" for f in falhas] or ["- nenhuma"]), "",
               "## Resultados encontrados e nao lidos", *([f"- {u}" for u in vistos if u not in dict(lidas)][:15]
                                                         or ["- nenhum"]), "",
               "## Conclusoes (do assistente, a conferir)", a.get("conclusoes") or "_(a preencher)_"]
    saida = _sem_colisao(resolver(ctx, a.get("saida") or f"dossie_{re.sub(r'[^0-9A-Za-z]+', '_', tema)[:40]}.md"))
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text("\n".join(partes), encoding="utf-8")
    ok = bool(lidas) and saida.is_file()
    return resultado(ok, f"dossie em {saida}: {len(lidas)} paginas lidas, {len(falhas)} falhas, "
                     f"{len(vistos)} resultados.\n" + "\n".join(f"- lida: {u}" for u, _ in lidas) +
                     ("\nFalhas: " + "; ".join(falhas[:6]) if falhas else ""), ok,
                     "paginas lidas de fato e arquivo gravado" if ok else "nenhuma pagina foi lida",
                     {"caminho": str(saida), "lidas": [u for u, _ in lidas], "falhas": falhas},
                     _registrar_arquivo(ctx, saida))
