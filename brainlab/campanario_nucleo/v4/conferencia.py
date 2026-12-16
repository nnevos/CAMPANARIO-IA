"""Conferencia semantica experimental (autorizada pela pessoa em 11/12/2026, rc7).

DESLIGADA por padrao (`Settings.conferencia_semantica`). Complementa a verificacao deterministica
(`verificacao.verificar`), nunca a substitui, e NAO corrige: so registra, por afirmacao, a fonte usada, o
julgamento e a confianca em `meta.v4.conferencia_semantica`. A regra da M16.5 (sem verificador semantico na
producao) continua valendo ate a pessoa avaliar os resultados.

Afirmacoes: os paragrafos da resposta que citam uma fonte desta resposta (link markdown de uma saida de
ferramenta, ou um id `dN:cM` lido). Paragrafo sem fonte logo depois de um titulo com fonte herda a do titulo.
Nada aqui decide por palavras: so os links e ids que o proprio sistema trouxe.
"""
from __future__ import annotations

import re
import time

from ..prompts import prompt
from . import estruturado
from .verificacao import _ID, _LINK_MD, _segmentos

JULGAMENTOS = ("sustentada", "inferencia", "acrescimo", "contradita")
SCHEMA = {"type": "object", "properties": {
    "julgamento": {"type": "string", "enum": list(JULGAMENTOS)},
    "confianca": {"type": "string", "enum": ["alta", "media", "baixa"], "default": "baixa"},
    "trecho": {"type": "string"}},
    "required": ["julgamento", "confianca", "trecho"]}
MAX_AFIRMACOES = 10
MAX_FONTE = 6000
_BLOCO = re.compile(r"\n\s*\n|\n-{3,}\n")


def julgar(backend, afirmacao: str, fonte: str, cancel=None) -> dict:
    """Uma chamada: {julgamento, confianca, trecho, ok, segundos}. Falha = julgamento vazio (nunca inventado)."""
    usuario = f"FONTE:\n<<<\n{fonte[:MAX_FONTE]}\n>>>\n\nAFIRMACAO:\n{afirmacao}"
    dados, info = estruturado.chamar(backend, prompt("conferencia"), usuario, SCHEMA, cancel=cancel)
    return {"julgamento": dados.get("julgamento") or "", "confianca": dados.get("confianca") or "",
            "trecho": (dados.get("trecho") or "")[:300], "ok": info["ok"] and bool(dados.get("julgamento")),
            "segundos": info["segundos"], "erro": info["erro"]}


def _limpa(texto: str) -> str:
    texto = _LINK_MD.sub(lambda m: m.group(1), texto)
    return re.sub(r"[#*_>`]+", "", texto).strip()


def afirmacoes_com_fonte(resposta: str, saidas: list[str], texto_de=None, seen=()) -> list[dict]:
    """[{afirmacao, fonte (rotulo/id), texto_fonte}] — deterministico."""
    segs = _segmentos(saidas)
    out, herdada = [], None
    for bloco in _BLOCO.split(resposta or ""):
        if not bloco.strip():
            continue
        fontes = []
        for m in _LINK_MD.finditer(bloco):
            seus = [s for s in segs if m.group(2) in s]
            if seus:
                fontes.append((m.group(1) or m.group(2), "\n".join(seus)))
        for i in dict.fromkeys(_ID.findall(bloco)):
            if texto_de and i in seen:
                t = texto_de(i)
                if t:
                    fontes.append((i, t))
        linhas = [l for l in bloco.strip().splitlines() if l.strip()]
        so_titulo = len(linhas) == 1 and len(_limpa(linhas[0])) < 120 and linhas[0].lstrip().startswith(("#", "**"))
        if fontes and so_titulo:
            herdada = fontes
            continue
        usar = fontes or herdada
        herdada = None
        texto = _limpa(bloco)
        if usar and len(texto) >= 20:
            out.append({"afirmacao": texto[:600], "fonte": "; ".join(f for f, _ in usar)[:200],
                        "texto_fonte": "\n\n".join(t for _, t in usar)})
    return out[:MAX_AFIRMACOES]


def conferir(backend, resposta: str, saidas: list[str], texto_de=None, seen=(), cancel=None) -> dict:
    t0 = time.monotonic()
    itens = []
    for a in afirmacoes_com_fonte(resposta, saidas, texto_de, seen):
        if cancel is not None and cancel.is_set():
            break
        j = julgar(backend, a["afirmacao"], a["texto_fonte"], cancel)
        itens.append({"afirmacao": a["afirmacao"], "fonte": a["fonte"], "julgamento": j["julgamento"],
                      "confianca": j["confianca"], "trecho_da_fonte": j["trecho"], "ok": j["ok"]})
    return {"experimental": True, "corrige": False, "itens": itens,
            "contestadas": [x for x in itens if x["julgamento"] in ("acrescimo", "contradita")],
            "segundos": round(time.monotonic() - t0, 2)}
