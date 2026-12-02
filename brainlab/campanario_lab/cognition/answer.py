"""Contrato epistemico da resposta e verificacao (revisao da sessao 2).

Tipos de afirmacao:
  documented - escrito na fonte. Exige fonte lida + `quote` literal presente nela.
  computed   - resultado de operacao executada. Exige fonte dos dados + os numeros afirmados precisam ter
               aparecido nas saidas REAIS do codigo (nao basta "algum codigo rodou").
  inferred   - conclusao por analise. NAO exige citacao literal. Exige base: fontes lidas e/ou afirmacoes
               anteriores (`basis`) + `reasoning` (criterio/raciocinio explicito).
  estimate   - valor aproximado. Exige `reasoning` com premissas/metodo.
  hypothesis - possibilidade nao confirmada. Livre, mas rotulada.
  unknown    - nao determinado apos investigar. Exige investigacao minima (contra a recusa preguicosa).

Duas classes de problema:
  - BLOQUEANTE: volta ao agente para corrigir (fonte nao lida, quote inexistente, numero calculado que nunca
    apareceu nas saidas, inferencia sem base, desistencia sem investigar). Sao falhas objetivas.
  - ALERTA: nao bloqueia; aparece na resposta (ex.: inferencia que depende de hipotese, numero documentado
    ausente do trecho citado). Evita que a verificacao impeça o raciocinio.
Se o limite de passos acabar com bloqueios pendentes, a resposta e entregue marcada, nunca descartada.
O exame semantico de suporte (a evidencia sustenta mesmo a conclusao?) e feito pelo critico opcional
(critic.py), porque exige compreensao e nao pode ser feito por regra.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from ..core.evidence import EvidenceLedger

KINDS = ("documented", "computed", "inferred", "estimate", "hypothesis", "unknown")
LABEL = {"documented": "FATO DOCUMENTADO", "computed": "CÁLCULO", "inferred": "INFERÊNCIA",
         "estimate": "ESTIMATIVA", "hypothesis": "HIPÓTESE", "unknown": "DESCONHECIDO"}
MIN_ACTIONS_BEFORE_UNKNOWN = 2


class Claim(BaseModel):
    text: str = Field(min_length=1)
    kind: str
    sources: list[str] = Field(default_factory=list)
    quote: str | None = None
    basis: list[int] = Field(default_factory=list)     # indices de outras afirmacoes em que se apoia
    reasoning: str | None = None


class Answer(BaseModel):
    answer: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)
    method: str | None = None
    gaps: list[str] = Field(default_factory=list)


class AnswerCheckError(ValueError):
    pass


def _norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[\s|*_`]+", " ", s).strip()


_NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?")


def numbers(text: str) -> set[float]:
    """Numeros de um texto, tolerando virgula decimal. Ferramenta auxiliar de verificacao, nao de decisao."""
    out = set()
    for m in _NUM.findall(text or ""):
        try:
            out.add(round(float(m.replace(",", ".")), 4))
        except ValueError:
            pass
    return out


def _rows(text: str) -> list[list[str]]:
    """Linhas de tabela Markdown (como as tabelas sao registradas no ledger) -> celulas normalizadas."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("|") and not set(line) <= set("|-: "):
            out.append([_norm(c) for c in line.strip("|").split("|")])
    return out


def _cells_match(quote: str, text: str) -> bool:
    """Evidencia tabular: a quote e o conteudo de celulas de UMA mesma linha ("a | b | c" ou "a b c").
    Cada parte precisa coincidir com uma celula (ou palavra de celula) dessa linha. Nao exige frase literal,
    mas exige que os valores estejam juntos na mesma linha da tabela lida."""
    parts = [_norm(p) for p in quote.split("|")] if "|" in quote else _norm(quote).split(" ")
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return False
    for row in _rows(text):
        words = {w for c in row for w in c.split(" ")}
        if all(p in row or p in words or any(p == c or (len(p) > 3 and p in c) for c in row) for p in parts):
            return True
    return False


def _seen_number(n: float, pool: set[float]) -> bool:
    return any(abs(n - p) <= max(1e-6, abs(p) * 0.005) for p in pool)   # tolera arredondamento de 0,5%


def assess(raw: Any, ledger: EvidenceLedger, observations: list[str]) -> tuple[Answer, list[str], list[str]]:
    """Retorna (resposta, bloqueios, alertas). Levanta AnswerCheckError so se o formato for invalido."""
    try:
        ans = Answer.model_validate(raw)
    except ValidationError as exc:
        raise AnswerCheckError(
            "final_answer deve receber um dict {answer, claims:[{text, kind, sources, quote, basis, reasoning}], "
            f"method, gaps}}. Erro de formato: {exc.errors()[:3]}") from exc
    blocks: list[str] = []
    warns: list[str] = []
    obs_numbers = set().union(*(numbers(o) for o in observations)) if observations else set()
    for i, c in enumerate(ans.claims):
        tag = f"afirmacao {i} ({c.kind})"
        if c.kind not in KINDS:
            blocks.append(f"{tag}: tipo invalido; use um de {KINDS}")
            continue
        unseen = [s for s in c.sources if s not in ledger.texts]
        if unseen:
            blocks.append(f"{tag}: fontes {unseen} nao foram lidas nesta investigacao (cite apenas ids devolvidos "
                          "pelas ferramentas)")
        bad_basis = [b for b in c.basis if not (0 <= b < len(ans.claims)) or b == i]
        if bad_basis:
            blocks.append(f"{tag}: basis {bad_basis} nao corresponde a outras afirmacoes da lista")
        src_text = " ".join(ledger.texts.get(s, "") for s in c.sources)
        if c.kind == "documented":
            if not c.sources or not c.quote:
                blocks.append(f"{tag}: fato documentado exige sources e quote literal; se for conclusao sua, use "
                              "'inferred'")
            elif not any(_norm(c.quote) in _norm(ledger.texts.get(s, "")) or
                         (ledger.meta.get(s, {}).get("kind") == "table" and _cells_match(c.quote, ledger.texts[s]))
                         for s in c.sources if s in ledger.texts):
                is_table = any(ledger.meta.get(s, {}).get("kind") == "table" for s in c.sources)
                blocks.append(f"{tag}: a quote '{c.quote[:80]}' nao aparece nas fontes citadas; " + (
                    "para tabela, cite celulas de UMA linha no formato 'celula | celula' exatamente como estao "
                    "na tabela, ou reclassifique como 'inferred'" if is_table else
                    "copie o texto exato ou reclassifique como 'inferred'"))
            else:
                missing = [n for n in numbers(c.text) if not _seen_number(n, numbers(src_text))]
                if missing:
                    warns.append(f"{tag}: os numeros {sorted(missing)} nao aparecem nas fontes citadas")
        elif c.kind == "computed":
            if not c.sources and not c.basis:
                blocks.append(f"{tag}: informe as fontes dos dados usados no calculo")
            if not observations:
                blocks.append(f"{tag}: nenhum codigo foi executado com sucesso nesta investigacao")
            else:
                missing = [n for n in numbers(c.text)
                           if not _seen_number(n, obs_numbers) and not _seen_number(n, numbers(src_text))]
                if missing:
                    blocks.append(f"{tag}: os valores {sorted(missing)} nao aparecem em nenhuma saida executada nem "
                                  "nos dados; imprima o calculo (print) e use o valor obtido")
        elif c.kind == "inferred":
            if not c.sources and not c.basis:
                blocks.append(f"{tag}: inferencia precisa de base: sources lidas e/ou basis (indices de afirmacoes)")
            if not c.reasoning:
                warns.append(f"{tag}: inferencia sem 'reasoning' explicito")
            if any(0 <= b < len(ans.claims) and ans.claims[b].kind in ("hypothesis", "unknown") for b in c.basis):
                warns.append(f"{tag}: depende de hipotese/desconhecido; a conclusao herda essa incerteza")
        elif c.kind == "estimate" and not c.reasoning:
            blocks.append(f"{tag}: estimativa exige 'reasoning' com premissas e metodo")
    if all(c.kind == "unknown" for c in ans.claims) and ledger.retrieval_actions < MIN_ACTIONS_BEFORE_UNKNOWN:
        blocks.append("declarou desconhecido sem investigar: tente outras buscas (sinonimos, cabecalhos de tabela, "
                      "list_tables, read_context) antes de concluir que a informacao nao existe")
    return ans, blocks, warns


def gate(raw: Any, ledger: EvidenceLedger, observations: list[str]) -> None:
    """Usado dentro do laco: falha -> o agente recebe o erro e corrige."""
    _, blocks, _ = assess(raw, ledger, observations)
    if blocks:
        raise AnswerCheckError("Resposta rejeitada pela verificacao:\n- " + "\n- ".join(blocks))


def render(ans: Answer, ledger: EvidenceLedger, warns: list[str] | None = None,
           blocks: list[str] | None = None, critic: list[dict] | None = None) -> str:
    """Texto completo (resposta + detalhes): registro, relatorios e avaliacao."""
    return ans.answer.strip() + "\n\n" + render_details(ans, ledger, warns, blocks, critic)


def render_details(ans: Answer, ledger: EvidenceLedger, warns: list[str] | None = None,
                   blocks: list[str] | None = None, critic: list[dict] | None = None) -> str:
    """Afirmacoes tipadas, fontes e alertas: mostrados separadamente da resposta natural."""
    out: list[str] = []
    crit = {c["index"]: c for c in (critic or [])}
    for i, c in enumerate(ans.claims):
        refs = []
        for s in c.sources:
            m = ledger.meta.get(s, {})
            refs.append(f"{s} ({m.get('doc')}" + (f", p.{m['page']}" if m.get("page") else "") + ")")
        if c.basis:
            refs.append("apoia-se em " + ", ".join(f"#{b}" for b in c.basis))
        line = f"{i}. [{LABEL.get(c.kind, c.kind)}] {c.text}" + (f"  ← {'; '.join(refs)}" if refs else "")
        if c.reasoning:
            line += f"\n   raciocínio: {c.reasoning}"
        verdict = crit.get(i, {}).get("verdict")
        if verdict in ("partial", "unsupported"):
            label = {"partial": "sustentação parcial", "unsupported": "não sustentada pelas evidências"}[verdict]
            line += f"\n   ⚠ crítico: {label} — {crit[i].get('why', '')}"
        out.append(line)
    if ans.method:
        out += ["", f"Método: {ans.method}"]
    if ans.gaps:
        out += ["", "Lacunas: " + "; ".join(ans.gaps)]
    if warns:
        out += ["", "Alertas da verificação: " + " | ".join(warns)]
    if blocks:
        out += ["", "⚠ NÃO VERIFICADO (pendências da verificação): " + " | ".join(blocks)]
    return "\n".join(out).strip()
