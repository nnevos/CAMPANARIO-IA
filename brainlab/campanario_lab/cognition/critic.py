"""Critico semantico opcional: a evidencia citada SUSTENTA a afirmacao?

Regras mecanicas (answer.py) detectam fraude objetiva (citar o que nao leu, numero que nunca saiu do codigo).
Elas nao sabem se a conclusao segue das evidencias. Isso exige compreensao, entao usamos um modelo -- possivelmente
outro, menor ou maior -- como revisor. O critico ANOTA; nao apaga respostas. Custo: 1 chamada por resposta.
"""
from __future__ import annotations

import json
import re

from smolagents.models import ChatMessage, MessageRole, Model

from ..core.evidence import EvidenceLedger
from .answer import Answer

VERDICTS = ("supported", "partial", "unsupported")
PROMPT = """Voce revisa se cada afirmacao e sustentada pelas evidencias fornecidas. Nao use conhecimento proprio.
Para cada afirmacao responda: "supported" (as evidencias/calculos sustentam), "partial" (sustenta em parte ou o
criterio e discutivel) ou "unsupported" (nao decorre das evidencias). Hipoteses e desconhecidos nao precisam de
suporte: responda "supported" se estiverem honestamente rotuladas.
Para afirmacoes "computed": confira no CODIGO se o metodo/formula calcula de fato a grandeza afirmada (premissas,
unidades, formula matematica, filtros). Formula errada ou premissa nao declarada = "unsupported", explicando o erro.
Responda SOMENTE JSON: {"reviews": [{"index": 0, "verdict": "...", "why": "frase curta"}]}

EVIDENCIAS LIDAS:
%s

CODIGO EXECUTADO (ultimos passos):
%s

SAIDAS DE CODIGO EXECUTADO:
%s

AFIRMACOES:
%s
"""


def review(model: Model, ans: Answer, ledger: EvidenceLedger, observations: list[str],
           max_chars: int = 12000, code: list[str] | None = None) -> list[dict]:
    used = {s for c in ans.claims for s in c.sources}
    ev = "\n\n".join(f"[{s}] {ledger.texts[s][:2500]}" for s in used if s in ledger.texts)[:max_chars]
    obs = "\n---\n".join(observations[-6:])[-4000:]
    claims = "\n".join(f"{i}. ({c.kind}) {c.text}" + (f" | raciocinio: {c.reasoning}" if c.reasoning else "")
                       + (f" | apoia-se em {c.basis}" if c.basis else "") for i, c in enumerate(ans.claims))
    code_txt = "\n---\n".join(c for c in (code or []) if c)[-5000:] or "(nenhum)"
    msg = ChatMessage(role=MessageRole.USER, content=[{"type": "text",
                                                       "text": PROMPT % (ev, code_txt, obs, claims)}])
    try:
        text = model.generate([msg]).content or ""
        m = re.search(r"\{.*\}", text, re.S)
        reviews = json.loads(m.group(0))["reviews"] if m else []
        out = []
        for r in reviews:
            if not isinstance(r, dict) or "index" not in r:
                continue
            v = str(r.get("verdict") or "").strip().lower()
            r["verdict"] = v if v in VERDICTS else "sem_veredito"   # nunca "None" na resposta
            r["why"] = str(r.get("why") or "")[:300]
            out.append(r)
        if not out:
            return [{"index": -1, "verdict": "sem_veredito", "why": "o critico nao devolveu revisoes legiveis"}]
        return out
    except Exception as exc:  # o critico e auxiliar: falha dele nao derruba a resposta
        return [{"index": -1, "verdict": "error", "why": str(exc)[:200]}]
