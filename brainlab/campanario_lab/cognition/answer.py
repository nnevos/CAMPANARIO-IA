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

Sessao 6 — verificacao da ENTREGA, nao so das afirmacoes (review_delivery). Dimensoes separadas:
  fundamentacao  - os valores que o TEXTO da resposta afirma aparecem nas afirmacoes, nas evidencias lidas ou nas
                   saidas executadas? (antes so as afirmacoes eram conferidas; o texto podia dizer outra coisa)
  matematica     - afirmacoes computed com valores realmente impressos (bloqueante, acima) + parecer do critico
  completude     - cada requisito do plano do proprio agente foi entregue, ou declarado como lacuna?
                   valores das afirmacoes que sustentam um requisito aparecem no texto entregue?
  restricoes     - requisitos do tipo restricao (C1..) atendidos
  incerteza      - quantas afirmacoes sao estimativa/hipotese/desconhecido (informativo)
Resultado: "ok" (tudo atendido), "partial" (entrega util, mas incompleta ou com valor sem sustentacao: o que falta
e listado) ou "unverified" (bloqueio objetivo). Parcial NAO e recusa: a resposta e entregue com as pendencias.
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


class Coverage(BaseModel):
    requirement: str                    # id do requisito do plano (R1, C1...)
    status: str = "done"                # done | partial | not_found | pending
    claims: list[int] = Field(default_factory=list)


class Answer(BaseModel):
    answer: str = Field(min_length=1)
    claims: list[Claim] = Field(min_length=1)
    method: str | None = None
    gaps: list[str] = Field(default_factory=list)
    coverage: list[Coverage] = Field(default_factory=list)   # sessao 6: requisito -> status + afirmacoes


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


def context_numbers(ledger: EvidenceLedger, question: str = "") -> set[float]:
    """Numeros que o agente pode legitimamente repetir sem calcular: os da pergunta e os de nomes/titulos das
    fontes (ex.: o ano em "vendas_2025.xlsx"). Corrige o bloqueio real em que "2025" impedia a resposta certa."""
    meta = " ".join(f"{m.get('doc') or ''} {m.get('section') or ''}" for m in ledger.meta.values())
    return numbers(question) | numbers(meta)


def assess(raw: Any, ledger: EvidenceLedger, observations: list[str], question: str = "",
           tracker=None) -> tuple[Answer, list[str], list[str]]:
    """Retorna (resposta, bloqueios, alertas). Levanta AnswerCheckError so se o formato for invalido.
    tracker (TaskTracker, opcional): requisitos sem status nem cobertura bloqueiam ate serem entregues OU
    declarados (pending/partial/not_found) — declarar e barato, entao isso nao vira recusa."""
    try:
        ans = Answer.model_validate(raw)
    except ValidationError as exc:
        raise AnswerCheckError(
            "final_answer deve receber um dict {answer, claims:[{text, kind, sources, quote, basis, reasoning}], "
            f"method, gaps}}. Erro de formato: {exc.errors()[:3]}") from exc
    blocks: list[str] = []
    warns: list[str] = []
    obs_numbers = set().union(*(numbers(o) for o in observations)) if observations else set()
    ctx_numbers = context_numbers(ledger, question)
    for i, c in enumerate(ans.claims):
        tag = f"afirmacao {i} ({c.kind})"
        if c.kind not in KINDS:
            blocks.append(f"{tag}: tipo invalido; use um de {KINDS}")
            continue
        unseen = [s for s in c.sources if s not in ledger.texts]
        if unseen and c.kind in ("unknown", "hypothesis"):   # nada a sustentar: referencia invalida so e removida
            warns.append(f"{tag}: referencias {unseen} ignoradas (nao sao ids lidos)")
            c.sources = [s for s in c.sources if s in ledger.texts]
        elif unseen:
            blocks.append(f"{tag}: fontes {unseen} nao foram lidas nesta investigacao (cite apenas ids devolvidos "
                          "pelas ferramentas)")
        bad_basis = [b for b in c.basis if not (0 <= b < len(ans.claims)) or b == i]
        if bad_basis and c.sources and not unseen:   # tem fonte lida: indice errado vira alerta, nao bloqueio
            warns.append(f"{tag}: basis {bad_basis} ignorado (nao aponta para outra afirmacao)")
            c.basis = [b for b in c.basis if b not in bad_basis]
        elif bad_basis:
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
                           if not _seen_number(n, obs_numbers) and not _seen_number(n, numbers(src_text))
                           and not _seen_number(n, ctx_numbers)]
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
    bad_cov = [cv.requirement for cv in ans.coverage if any(not (0 <= b < len(ans.claims)) for b in cv.claims)]
    if bad_cov:
        warns.append(f"cobertura de {bad_cov} aponta para afirmacoes inexistentes")
    if tracker is not None and getattr(tracker, "planned", False):
        covered = {cv.requirement.strip().upper() for cv in ans.coverage}
        silent = [r for r in tracker.requirements if r.status == "pending" and r.id not in covered]
        if silent:
            blocks.append("requisitos do seu plano sem entrega nem declaracao: "
                          + ", ".join(f"{r.id} ({r.text[:60]})" for r in silent)
                          + ". Entregue-os, ou informe em 'coverage' [{requirement, status: partial|not_found|"
                          "pending, claims}] e explique em 'gaps'. Resposta parcial e permitida.")
    return ans, blocks, warns


def coverage_status(ans: Answer, tracker) -> dict[str, str]:
    """Status final de cada requisito: o declarado na resposta prevalece; senao, o marcado durante a investigacao."""
    out = {r.id: r.status for r in getattr(tracker, "requirements", [])} if tracker is not None else {}
    for cv in ans.coverage:
        out[cv.requirement.strip().upper()] = cv.status if cv.status in ("done", "partial", "not_found",
                                                                         "pending") else "partial"
    return out


def review_delivery(ans: Answer, ledger: EvidenceLedger, observations: list[str], question: str = "",
                    tracker=None, delivered: str | None = None, critic: list[dict] | None = None) -> dict:
    """Avalia a ENTREGA em dimensoes separadas (ver docstring do modulo). Nao bloqueia: decide entre ok e parcial
    e lista o que falta. `delivered` = texto final entregue (resposta + secoes)."""
    text = delivered if delivered is not None else ans.answer
    issues: list[str] = []
    dims: dict[str, str] = {}

    # fundamentacao do texto: valores afirmados na resposta precisam ter origem verificavel
    pool = set().union(*(numbers(c.text) for c in ans.claims)) if ans.claims else set()
    pool |= set().union(*(numbers(o) for o in observations)) if observations else set()
    pool |= set().union(*(numbers(t) for t in ledger.texts.values())) if ledger.texts else set()
    pool |= context_numbers(ledger, question)
    material = [n for n in numbers(text) if not (float(n).is_integer() and 0 <= n <= 10)]  # enumeracoes/listas
    ungrounded = sorted({n for n in material if not _seen_number(n, pool)})
    if ungrounded:
        issues.append(f"a resposta afirma valores sem origem nas afirmacoes, evidencias ou calculos: {ungrounded[:8]}")
    dims["fundamentacao"] = "parcial" if ungrounded else "ok"

    # matematica: bloqueios ja garantem valores impressos; o critico avalia formula/premissa
    crit = critic or []
    bad_math = [c for c in crit if isinstance(c.get("index"), int) and 0 <= c["index"] < len(ans.claims)
                and ans.claims[c["index"]].kind == "computed" and c.get("verdict") == "unsupported"]
    if bad_math:
        issues.append("o critico apontou calculo sem premissa/formula valida: "
                      + "; ".join(f"#{c['index']}: {c.get('why', '')[:120]}" for c in bad_math))
    has_computed = any(c.kind == "computed" for c in ans.claims)
    dims["matematica"] = ("parcial" if bad_math else "ok") if has_computed else "n/a"

    # completude: requisitos do plano + valores das afirmacoes que sustentam requisitos entregues
    status = coverage_status(ans, tracker)
    reqs = [r for r in getattr(tracker, "requirements", [])] if tracker is not None else []
    open_reqs = [r for r in reqs if r.kind == "requirement" and status.get(r.id) in ("pending", "partial")]
    if open_reqs:
        issues.append("partes pedidas nao entregues por completo: "
                      + ", ".join(f"{r.id} ({r.text[:60]}: {status.get(r.id)})" for r in open_reqs))
    omitted = []
    for cv in ans.coverage:
        if status.get(cv.requirement.strip().upper()) != "done":
            continue
        for b in cv.claims:
            if 0 <= b < len(ans.claims) and ans.claims[b].kind in ("documented", "computed", "estimate"):
                miss = [n for n in numbers(ans.claims[b].text) - numbers(question)
                        if not _seen_number(n, numbers(text))]
                if miss:
                    omitted.append(f"{cv.requirement}: {sorted(miss)[:4]} (afirmacao #{b})")
    if omitted:
        issues.append("a resposta omite valores que sustentam requisitos dados como entregues: " + "; ".join(omitted))
    delivery = next((c for c in crit if c.get("index") == "delivery"), None)
    if delivery and delivery.get("verdict") in ("partial", "off_target"):
        what = "; ".join(delivery.get("missing") or []) or delivery.get("why", "")
        issues.append(("o critico considerou a entrega fora do pedido: " if delivery["verdict"] == "off_target"
                       else "o critico apontou partes faltando: ") + what[:300])
        if delivery.get("unsupported_in_answer"):
            issues.append("o critico apontou afirmacoes da resposta sem suporte: "
                          + "; ".join(delivery["unsupported_in_answer"])[:300])
    dims["completude"] = "parcial" if (open_reqs or omitted or (delivery and delivery.get("verdict")
                                                                    in ("partial", "off_target"))) else "ok"
    if not reqs and not delivery:
        dims["completude"] = "nao_avaliada" if dims["completude"] == "ok" else dims["completude"]

    # restricoes
    cons = [r for r in reqs if r.kind == "constraint"]
    open_cons = [r for r in cons if status.get(r.id) not in ("done",)]
    if open_cons:
        issues.append("restricoes nao confirmadas: " + ", ".join(f"{r.id} ({r.text[:60]})" for r in open_cons))
    dims["restricoes"] = ("parcial" if open_cons else "ok") if cons else "n/a"

    # afirmacoes sem sustentacao segundo o critico (fatos relevantes)
    unsup = [c for c in crit if isinstance(c.get("index"), int) and 0 <= c["index"] < len(ans.claims)
             and c.get("verdict") == "unsupported" and ans.claims[c["index"]].kind in ("documented", "inferred")]
    if unsup:
        issues.append("afirmacoes que o critico considerou nao sustentadas: "
                      + "; ".join(f"#{c['index']}: {c.get('why', '')[:120]}" for c in unsup))
        dims["fundamentacao"] = "parcial"

    # incerteza (informativo)
    unc = [c.kind for c in ans.claims if c.kind in ("estimate", "hypothesis", "unknown")]
    dims["incerteza"] = f"{len(unc)} de {len(ans.claims)} afirmacoes" if unc else "nenhuma"
    return {"dimensions": dims, "issues": issues, "requirements": status,
            "complete": not issues}


def gate(raw: Any, ledger: EvidenceLedger, observations: list[str], question: str = "", tracker=None) -> None:
    """Usado dentro do laco: falha -> o agente recebe o erro e corrige."""
    _, blocks, _ = assess(raw, ledger, observations, question, tracker)
    if blocks:
        raise AnswerCheckError("Resposta rejeitada pela verificacao:\n- " + "\n- ".join(blocks))


REQ_LABEL = {"done": "✔ entregue", "partial": "◐ parcial", "not_found": "∅ não encontrado nas fontes",
             "pending": "… pendente"}


def render(ans: Answer, ledger: EvidenceLedger, warns: list[str] | None = None,
           blocks: list[str] | None = None, critic: list[dict] | None = None, delivered: str | None = None,
           tracker=None, delivery: dict | None = None) -> str:
    """Texto completo (resposta + detalhes): registro e diagnostico. A AVALIACAO usa so a resposta entregue."""
    return ((delivered if delivered is not None else ans.answer).strip() + "\n\n"
            + render_details(ans, ledger, warns, blocks, critic, tracker, delivery))


def render_details(ans: Answer, ledger: EvidenceLedger, warns: list[str] | None = None,
                   blocks: list[str] | None = None, critic: list[dict] | None = None, tracker=None,
                   delivery: dict | None = None) -> str:
    """Requisitos, afirmacoes tipadas, fontes e alertas: mostrados separadamente da resposta natural."""
    out: list[str] = []
    if tracker is not None and getattr(tracker, "planned", False):
        st = (delivery or {}).get("requirements") or coverage_status(ans, tracker)
        out.append(f"Pedido entendido como: {tracker.goal} — entregável: {tracker.deliverable}")
        for r in tracker.requirements:
            out.append(f"  {r.id} {REQ_LABEL.get(st.get(r.id, r.status), st.get(r.id, r.status))}: {r.text}")
        if tracker.assumptions:
            out.append("  Premissas: " + "; ".join(tracker.assumptions))
        out.append("")
    if delivery:
        dims = delivery.get("dimensions") or {}
        if dims:
            out.append("Avaliação da entrega: " + " · ".join(f"{k}: {v}" for k, v in dims.items()))
        if delivery.get("issues"):
            out += ["Pendências da entrega: " + " | ".join(delivery["issues"])]
        out.append("")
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
