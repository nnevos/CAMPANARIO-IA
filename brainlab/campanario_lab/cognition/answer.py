"""Contrato da resposta do Cognition Brain e sua verificacao.

Cada afirmacao (claim) declara seu tipo epistemico:
  documented  - fato escrito na fonte: exige `sources` lidas e `quote` literal presente nelas
  computed    - resultado de operacao real (codigo executado) sobre dados citados
  inferred    - conclusao fundamentada a partir de fontes citadas + criterio explicito
  hypothesis  - possibilidade plausivel ainda nao confirmada
  unknown     - o que nao foi possivel determinar (e por que)

A verificacao e mecanica (nao usa LLM): impede citar o que nao foi lido, impede citacao "inventada"
e impede desistir ("unknown") sem investigar. Falhas voltam ao agente como erro para correcao.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from .tools import EvidenceLedger

KINDS = ("documented", "computed", "inferred", "hypothesis", "unknown")
LABEL = {"documented": "FATO DOCUMENTADO", "computed": "CÁLCULO", "inferred": "INFERÊNCIA",
         "hypothesis": "HIPÓTESE", "unknown": "DESCONHECIDO"}
MIN_SEARCHES_BEFORE_UNKNOWN = 2


class Claim(BaseModel):
    text: str = Field(min_length=1)
    kind: str
    sources: list[str] = Field(default_factory=list)
    quote: str | None = None


class Answer(BaseModel):
    answer: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)
    method: str | None = None
    gaps: list[str] = Field(default_factory=list)


def _norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[\s|*_`]+", " ", s).strip()


class AnswerCheckError(ValueError):
    pass


def validate_answer(raw: Any, ledger: EvidenceLedger, executed_code_steps: int) -> Answer:
    try:
        ans = Answer.model_validate(raw)
    except ValidationError as exc:
        raise AnswerCheckError(
            "final_answer deve receber um dict {answer, claims:[{text, kind, sources, quote}], method, gaps}. "
            f"Erro de formato: {exc.errors()[:3]}") from exc
    problems: list[str] = []
    for i, c in enumerate(ans.claims):
        if c.kind not in KINDS:
            problems.append(f"claim {i}: kind '{c.kind}' invalido; use um de {KINDS}")
            continue
        unseen = [s for s in c.sources if s not in ledger.texts]
        if unseen:
            problems.append(f"claim {i}: fontes {unseen} nao foram lidas nesta investigacao "
                            "(cite somente chunk_id/table_id retornados pelas ferramentas)")
        if c.kind in ("documented", "computed", "inferred") and not c.sources:
            problems.append(f"claim {i} ({c.kind}): informe as fontes (sources)")
        if c.kind == "documented":
            if not c.quote:
                problems.append(f"claim {i}: fato documentado exige 'quote' literal copiado da fonte")
            elif c.sources and not any(_norm(c.quote) in _norm(ledger.texts.get(s, "")) for s in c.sources):
                problems.append(f"claim {i}: a quote '{c.quote[:80]}' nao aparece nas fontes citadas; copie o "
                                "texto exato ou reclassifique como 'inferred'")
        if c.kind == "computed" and executed_code_steps == 0:
            problems.append(f"claim {i}: 'computed' exige calculo executado em codigo nesta investigacao")
    if all(c.kind == "unknown" for c in ans.claims) and len(ledger.searches) < MIN_SEARCHES_BEFORE_UNKNOWN \
            and not ledger.tool_calls_of("load_table"):
        problems.append("voce declarou desconhecido sem investigar: faca outras buscas (sinonimos, cabecalhos de "
                        "tabela, list_tables) antes de concluir que a informacao nao existe")
    if problems:
        raise AnswerCheckError("Resposta rejeitada pela verificacao:\n- " + "\n- ".join(problems))
    return ans


def render(ans: Answer, ledger: EvidenceLedger) -> str:
    out = [ans.answer.strip(), ""]
    for c in ans.claims:
        refs = []
        for s in c.sources:
            m = ledger.meta.get(s, {})
            where = f"{m.get('doc')}" + (f", p.{m['page']}" if m.get("page") else "")
            refs.append(f"{s} ({where})")
        out.append(f"- [{LABEL[c.kind]}] {c.text}" + (f"  ← {'; '.join(refs)}" if refs else ""))
    if ans.method:
        out += ["", f"Método: {ans.method}"]
    if ans.gaps:
        out += ["", "Lacunas: " + "; ".join(ans.gaps)]
    return "\n".join(out)
