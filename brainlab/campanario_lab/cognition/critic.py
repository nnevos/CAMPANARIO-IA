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
DELIVERY = ("complete", "partial", "off_target")
PROMPT = """Voce revisa se cada afirmacao e sustentada pelas evidencias fornecidas. Nao use conhecimento proprio.
Para cada afirmacao responda: "supported" (as evidencias/calculos sustentam), "partial" (sustenta em parte ou o
criterio e discutivel) ou "unsupported" (nao decorre das evidencias). Hipoteses e desconhecidos nao precisam de
suporte: responda "supported" se estiverem honestamente rotuladas.
Para afirmacoes "computed": confira no CODIGO se o metodo/formula calcula de fato a grandeza afirmada (premissas,
unidades, formula matematica, filtros). Formula errada ou premissa nao declarada = "unsupported", explicando o erro.
CONCLUSOES COMPARATIVAS (melhor, maior, mais forte, mais poderoso...): fundamentar cada candidata NAO fundamenta
a conclusao. Ela so e "supported" se: o criterio esta explicito; o conjunto de candidatas foi identificado e
coberto (ou as exclusoes foram justificadas); os dados comparados sao comparaveis (mesma grandeza/fonte); e a
escolha decorre desses dados pelo criterio. Avaliacao subjetiva apresentada como fato = "partial".
Depois avalie a RESPOSTA ENTREGUE em relacao ao PEDIDO (sessao 6: responder nao e cumprir a tarefa):
- "complete": entrega o que foi pedido (todas as partes);
- "partial": falta alguma parte pedida (inclusive o calculo ou a comparacao, quando pedidos), ou a resposta afirma
  algo relevante que nao esta nas afirmacoes/evidencias; numeros usados so para fundamentar nao precisam aparecer;
- "off_target": responde outra coisa, ou entrega recomendacao generica no lugar do entregavel pedido.
Liste em "missing" as partes pedidas que faltam e em "unsupported_in_answer" o que a resposta afirma sem suporte.
Uma lacuna declarada honestamente (nao encontrado nas fontes) nao conta como falta.
Responda SOMENTE JSON: {"reviews": [{"index": 0, "verdict": "...", "why": "frase curta"}],
 "delivery": {"verdict": "complete|partial|off_target", "missing": [], "unsupported_in_answer": [], "why": "..."}}

PEDIDO DO USUARIO:
%s

REQUISITOS QUE O PROPRIO AGENTE IDENTIFICOU:
%s

RESPOSTA ENTREGUE:
%s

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
           max_chars: int = 12000, code: list[str] | None = None, question: str = "",
           requirements: str = "", delivered: str | None = None) -> list[dict]:
    """Revisoes por afirmacao (index inteiro) + uma revisao da entrega (index "delivery")."""
    used = {s for c in ans.claims for s in c.sources}
    ev = "\n\n".join(f"[{s}] {ledger.texts[s][:2500]}" for s in used if s in ledger.texts)[:max_chars]
    obs = "\n---\n".join(observations[-6:])[-4000:]
    claims = "\n".join(f"{i}. ({c.kind}) {c.text}" + (f" | raciocinio: {c.reasoning}" if c.reasoning else "")
                       + (f" | apoia-se em {c.basis}" if c.basis else "") for i, c in enumerate(ans.claims))
    code_txt = "\n---\n".join(c for c in (code or []) if c)[-5000:] or "(nenhum)"
    msg = ChatMessage(role=MessageRole.USER, content=[{"type": "text",
                                                       "text": PROMPT % (
        question or "(nao informado)", requirements or "(nenhum plano registrado)",
        (delivered if delivered is not None else ans.answer)[:6000], ev, code_txt, obs, claims)}])
    try:
        text = model.generate([msg]).content or ""
        m = re.search(r"\{.*\}", text, re.S)
        data = json.loads(m.group(0)) if m else {}
        reviews = data.get("reviews") or []
        out = []
        for r in reviews:
            if not isinstance(r, dict) or "index" not in r:
                continue
            v = str(r.get("verdict") or "").strip().lower()
            r["verdict"] = v if v in VERDICTS else "sem_veredito"   # nunca "None" na resposta
            r["why"] = str(r.get("why") or "")[:300]
            out.append(r)
        d = data.get("delivery")
        if isinstance(d, dict):
            v = str(d.get("verdict") or "").strip().lower()
            out.append({"index": "delivery", "verdict": v if v in DELIVERY else "sem_veredito",
                        "missing": [str(x)[:200] for x in (d.get("missing") or [])][:8],
                        "unsupported_in_answer": [str(x)[:200] for x in (d.get("unsupported_in_answer") or [])][:8],
                        "why": str(d.get("why") or "")[:300]})
        if not out:
            return [{"index": -1, "verdict": "sem_veredito", "why": "o critico nao devolveu revisoes legiveis"}]
        return out
    except Exception as exc:  # o critico e auxiliar: falha dele nao derruba a resposta
        return [{"index": -1, "verdict": "error", "why": str(exc)[:200]}]
