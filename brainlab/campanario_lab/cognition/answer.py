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
                   (sessao 7: numeros usados so para fundamentar NAO precisam aparecer na resposta)
  restricoes     - restricoes (C1..) declaradas como nao atendidas reprovam; nao marcadas = nao confirmadas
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
from ..shared.numbers import MISSING, to_number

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


EXAMPLE = ('final_answer({"answer": "texto para o usuario", "claims": [{"text": "...", "kind": "documented", '
           '"sources": ["d1:c4"], "quote": "trecho exato"}, {"text": "media = 52.5", "kind": "computed", '
           '"sources": ["t2"]}], "gaps": [], "coverage": [{"requirement": "R1", "status": "done", "claims": [0]}]})')


def _list(v) -> list:
    if v is None or v == "":
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


def _ints(v) -> list[int]:
    out = []
    for x in _list(v):
        try:
            out.append(int(str(x).strip().lstrip("#")))
        except (TypeError, ValueError):
            continue
    return out


def normalize_answer(raw: Any) -> Any:
    """Normaliza o contrato do final_answer antes da validacao (sessao 7). Erros reais: final_answer("Besta pesada")
    (string), sources como string, basis como "0", gaps como texto, coverage como {"R1": "done"}. A normalizacao so
    corrige a FORMA; o conteudo continua sujeito a todas as verificacoes."""
    import json as _json
    if isinstance(raw, str):
        txt = raw.strip()
        if txt.startswith("{"):
            try:
                raw = _json.loads(txt)
            except ValueError:
                try:                                # repr de dict do Python (aspas simples, True/None)
                    import ast
                    raw = ast.literal_eval(txt)
                except (ValueError, SyntaxError, MemoryError, RecursionError):
                    pass
    if not isinstance(raw, dict):
        return raw
    d = dict(raw)
    claims = d.get("claims")
    if isinstance(claims, dict):
        claims = [claims]
    norm_claims = []
    for c in _list(claims):
        if isinstance(c, str):
            c = {"text": c, "kind": ""}             # tipo vazio -> bloqueio explicito "tipo invalido"
        if not isinstance(c, dict):
            continue
        c = dict(c)
        c["kind"] = str(c.get("kind") or "").strip().lower()
        c["sources"] = [str(x).strip() for x in _list(c.get("sources")) if str(x).strip()]
        c["basis"] = _ints(c.get("basis"))
        for k in ("quote", "reasoning"):
            if c.get(k) is not None and not isinstance(c.get(k), str):
                c[k] = str(c[k])
        norm_claims.append(c)
    if claims is not None:
        d["claims"] = norm_claims
    d["gaps"] = [str(g) for g in _list(d.get("gaps")) if str(g).strip()]
    cov = d.get("coverage")
    if isinstance(cov, dict):
        cov = [{"requirement": k, **(v if isinstance(v, dict) else {"status": v})} for k, v in cov.items()]
    norm_cov = []
    for cv in _list(cov):
        if isinstance(cv, dict) and cv.get("requirement") is not None:
            st = str(cv.get("status") or "done").strip().lower()
            try:
                from .task import normalize_status
                st = normalize_status(st)
            except ValueError:
                st = "partial"
            norm_cov.append({"requirement": str(cv["requirement"]).strip().upper(), "status": st,
                             "claims": _ints(cv.get("claims"))})
    d["coverage"] = norm_cov
    if d.get("method") is not None and not isinstance(d["method"], str):
        d["method"] = str(d["method"])
    return d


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


def _part_ok(p: str, row: list[str], words: set[str]) -> bool:
    if p in row or p in words or any(p == c or (len(p) > 3 and p in c) for c in row):
        return True
    v = to_number(p)                    # sessao 7b: "1.0" (impressao do pandas) == "1,0" (texto do documento)
    if v is not None:
        return any((w := to_number(c)) is not None and abs(w - v) <= 1e-9 * max(1.0, abs(v)) for c in row)
    return p in ("nan", "none", "<na>") and any(c in MISSING for c in row)   # celula vazia impressa pelo pandas


def _line_match(parts: list[str], rows: list[list[str]]) -> bool:
    for row in rows:
        words = {w for c in row for w in c.split(" ")}
        if all(_part_ok(p, row, words) for p in parts):
            return True
    return False


ROW_REF = re.compile(r"^\s*(t\d+)\s*[:#]\s*(?:r|row|linha)?\s*(\d+)(?:\s*-\s*(\d+))?\s*$", re.I)


def split_row_ref(ref: str) -> tuple[str, list[int]] | None:
    """'t2:r3' / 't2#3' / 't2:r1-3' -> ('t2', [3]) — referencia estruturada a linhas (indice do DataFrame de
    load_table). Sessao 7: o modelo copiava tabelas inteiras como quote (varias linhas) e era rejeitado; a
    referencia a linha preserva a rastreabilidade sem exigir copia literal."""
    m = ROW_REF.match(ref or "")
    if not m:
        return None
    a = int(m.group(2))
    b = int(m.group(3)) if m.group(3) else a
    return m.group(1).lower(), list(range(min(a, b), min(max(a, b), min(a, b) + 50) + 1))


def table_rows(text: str, idx: list[int]) -> list[list[str]] | None:
    rows = _rows(text)[1:]                      # [0] = cabecalho
    if not idx or any(i < 0 or i >= len(rows) for i in idx):
        return None
    return [rows[i] for i in idx]


_PANDAS_GAP = re.compile(r"\S\s{2,}\S")


def _quote_parts(line: str) -> list[str]:
    if "|" in line:
        parts = line.split("|")
    elif _PANDAS_GAP.search(line):          # linha copiada do print(df): colunas separadas por 2+ espacos
        parts = re.split(r"\s{2,}", line.strip())
    else:
        parts = _norm(line).split(" ")
    return [q for q in (_norm(x) for x in parts) if q]


def _cells_match(quote: str, text: str) -> bool:
    """Evidencia tabular: a quote e o conteudo de celulas de UMA mesma linha ("a | b | c" ou "a b c").
    Cada parte precisa coincidir com uma celula (ou palavra de celula) dessa linha. Nao exige frase literal,
    mas exige que os valores estejam juntos na mesma linha da tabela lida.
    Sessao 7: varias linhas tambem sao aceitas se CADA linha corresponder a uma linha da tabela (o cabecalho conta
    como linha). Linhas de valores misturados entre linhas diferentes continuam rejeitadas.
    Sessao 7b (experimento real): linhas copiadas do print do pandas (colunas separadas por espacos, numero
    convertido "1.0" em vez de "1,0", indice da linha no inicio) sao comparadas celula a celula."""
    rows = _rows(text)
    lines = [ln for ln in quote.splitlines() if ln.strip().strip("|-: ")]
    if not lines:
        return False
    for ln in lines:
        parts = _quote_parts(ln)
        if len(parts) < 2 and len(lines) == 1:
            return False
        if _line_match(parts, rows):
            continue
        if len(parts) > 2 and parts[0].isdigit() and _line_match(parts[1:], rows):   # indice do DataFrame
            continue
        return False
    return True


def _token_in_row(tok: str, row: list[str]) -> bool:
    v = to_number(tok)
    if v is not None and any((w := to_number(c)) is not None and abs(w - v) <= 1e-9 * max(1.0, abs(v)) for c in row):
        return True
    return any(tok in c.split(" ") or (len(tok) > 3 and tok in c) for c in row)


def locate_rows(claim: str, text: str) -> list[int]:
    """Indice (do DataFrame) da linha da tabela que sustenta a afirmacao, ou [] se nao houver uma so.
    Criterio generico (nada de dominio): (1) a afirmacao nomeia o item por uma celula de texto que e UNICA na sua
    coluna (ex.: o nome do item; valores repetidos como 'Longo' nao identificam linha); (2) todas as celulas que
    identificam linhas apontam para a MESMA linha; (3) todo token com digitos da afirmacao ('45', '1,0', '1d8+2')
    esta nessa linha; sem numeros, exige mais uma celula da linha citada."""
    rows = _rows(text)[1:]
    if not rows:
        return []
    ct = " " + " ".join(t.strip(".,;:!?()[]{}\"'") for t in _norm(claim).split()) + " "
    width = max(len(r) for r in rows)
    named = set()
    for j in range(width):
        col = [r[j] if j < len(r) else "" for r in rows]
        for i, c in enumerate(col):
            if len(c) >= 3 and to_number(c) is None and c not in MISSING and col.count(c) == 1 and f" {c} " in ct:
                named.add(i)
    if len(named) != 1:
        return []
    i = named.pop()
    row = rows[i]
    toks = [t for t in ct.split() if any(ch.isdigit() for ch in t)]
    if not all(_token_in_row(t, row) for t in toks):
        return []
    if not toks and sum(1 for c in row if len(c) >= 3 and f" {c} " in ct) < 2:
        return []
    return [i]


_DOC_PREFIX = re.compile(r"^\s*d\d+\s*[:#/]\s*(t\d+.*)$", re.I)


def canon_source(ref: str, ledger: EvidenceLedger) -> str:
    """Corrige so a FORMA do id: 'd1:t2:r3' -> 't2:r3', 'd1:t2' -> 't2', 'T2' -> 't2' (erros reais do experimento
    da sessao 7). Ids de trecho validos ('d1:c12') ficam intactos; um id nunca lido continua nao lido."""
    r = str(ref).strip()
    if r in ledger.texts:
        return r
    m = _DOC_PREFIX.match(r)
    if m:
        r = m.group(1)
    if r.lower() in ledger.texts or (split_row_ref(r) and split_row_ref(r)[0] in ledger.texts):
        return r.lower()
    return r


def _seen_number(n: float, pool: set[float]) -> bool:
    return any(abs(n - p) <= max(1e-6, abs(p) * 0.005) for p in pool)   # tolera arredondamento de 0,5%


def context_numbers(ledger: EvidenceLedger, question: str = "") -> set[float]:
    """Numeros que o agente pode legitimamente repetir sem calcular: os da pergunta e os de nomes/titulos das
    fontes (ex.: o ano em "vendas_2025.xlsx"). Corrige o bloqueio real em que "2025" impedia a resposta certa."""
    meta = " ".join(f"{m.get('doc') or ''} {m.get('section') or ''}" for m in ledger.meta.values())
    return numbers(question) | numbers(meta)


def _quote_in(quote: str, sources: list[str], ledger: EvidenceLedger) -> bool:
    return any(_norm(quote) in _norm(ledger.texts.get(s, "")) or
               (ledger.meta.get(s, {}).get("kind") == "table" and _cells_match(quote, ledger.texts[s]))
               for s in sources)


def _relocate(claim: str, tables: list[str], ledger: EvidenceLedger) -> str:
    """Primeira linha das tabelas citadas que sustenta a afirmacao (ex.: 't2:r2'), ou ''."""
    for t in tables:
        idx = locate_rows(claim, ledger.texts.get(t, ""))
        if idx:
            return f"{t}:r{idx[0]}"
    return ""


def assess(raw: Any, ledger: EvidenceLedger, observations: list[str], question: str = "",
           tracker=None) -> tuple[Answer, list[str], list[str]]:
    """Retorna (resposta, bloqueios, alertas). Levanta AnswerCheckError so se o formato for invalido.
    tracker (TaskTracker, opcional): requisitos sem status nem cobertura bloqueiam ate serem entregues OU
    declarados (pending/partial/not_found) — declarar e barato, entao isso nao vira recusa."""
    raw = normalize_answer(raw)
    if not isinstance(raw, dict):
        raise AnswerCheckError("final_answer recebeu " + type(raw).__name__ + " em vez de um dict. Formato minimo: "
                               + EXAMPLE)
    try:
        ans = Answer.model_validate(raw)
    except ValidationError as exc:
        where = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg')}" for e in exc.errors()[:3])
        raise AnswerCheckError(f"final_answer com formato invalido ({where}). Formato minimo: {EXAMPLE}") from exc
    blocks: list[str] = []
    warns: list[str] = []
    obs_numbers = set().union(*(numbers(o) for o in observations)) if observations else set()
    ctx_numbers = context_numbers(ledger, question)
    for i, c in enumerate(ans.claims):
        tag = f"afirmacao {i} ({c.kind})"
        c.kind = str(c.kind or "").strip().lower()
        row_text, plain, bad_refs = [], [], []
        for s0 in c.sources:                        # referencias estruturadas a linhas de tabela (t2:r3)
            s_ = canon_source(s0, ledger)
            if s_ != s0:
                warns.append(f"{tag}: fonte '{s0}' lida como '{s_}'")
            ref = split_row_ref(s_)
            if ref and ref[0] in ledger.texts:
                rows = table_rows(ledger.texts[ref[0]], ref[1])
                if rows is None:
                    bad_refs.append(s_)
                else:
                    row_text += [" | ".join(r) for r in rows]
                plain.append(ref[0])
            else:
                plain.append(s_)
        c.sources = list(dict.fromkeys(plain))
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
        tables = [s for s in c.sources if ledger.meta.get(s, {}).get("kind") == "table" and s in ledger.texts]
        if bad_refs and not (c.kind == "documented" and not c.quote):
            blocks.append(f"{tag}: a referencia {', '.join(bad_refs)} aponta para linha inexistente (use o indice "
                          "do DataFrame devolvido por load_table, contado a partir de 0)")
        if c.kind == "documented" and (row_text or bad_refs) and not c.quote:
            # linha referenciada substitui a quote: os numeros afirmados precisam estar nessas linhas
            missing = [n for n in numbers(c.text) if not _seen_number(n, numbers(" ".join(row_text)))]
            if missing or bad_refs:
                found = _relocate(c.text, tables, ledger)
                if found:      # sessao 7b: referencia deslocada (contagem a partir de 1) -> corrigida e avisada
                    warns.append(f"{tag}: referencia {', '.join(bad_refs) or 'de linha'} corrigida para {found}")
                elif bad_refs:
                    blocks.append(f"{tag}: a referencia {', '.join(bad_refs)} aponta para linha inexistente e "
                                  "nenhuma linha das tabelas citadas contem os valores afirmados (indice do "
                                  "DataFrame de load_table, a partir de 0)")
                else:
                    blocks.append(f"{tag}: os valores {sorted(missing)} nao estao nas linhas referenciadas "
                                  f"({'; '.join(row_text)[:160]})")
        elif c.kind == "documented" and not c.quote and tables:
            found = _relocate(c.text, tables, ledger)
            if found:          # sessao 7b: tabela citada sem quote nem linha -> linha localizada pelo conteudo
                warns.append(f"{tag}: sem quote; valores localizados em {found}")
            else:
                blocks.append(f"{tag}: fato de tabela sem quote nem linha: use sources=['tN:rK'] (K = indice da "
                              "linha no DataFrame de load_table) ou cite as celulas da linha")
        elif c.kind == "documented":
            if not c.sources or not c.quote:
                blocks.append(f"{tag}: fato documentado exige sources e quote literal; se for conclusao sua, use "
                              "'inferred'")
            elif not _quote_in(c.quote, [s for s in c.sources if s in ledger.texts], ledger):
                other = [s for s in ledger.texts if s not in c.sources and _quote_in(c.quote, [s], ledger)]
                found = _relocate(c.text, tables, ledger) if tables else ""
                if other:      # a quote existe, mas em outra evidencia lida: fonte corrigida e avisada
                    warns.append(f"{tag}: a quote esta em {other[0]}, nao em {c.sources}; fonte corrigida")
                    c.sources = [other[0]] + c.sources
                elif found:
                    warns.append(f"{tag}: quote nao confere literalmente, mas os valores estao em {found}")
                else:
                    blocks.append(f"{tag}: a quote '{c.quote[:80]}' nao aparece nas fontes citadas; " + (
                        "para tabela, nao copie a tabela: use sources=['tN:rK'] (K = indice da linha no DataFrame "
                        "de load_table, a partir de 0) sem quote, ou cite celulas de linhas da tabela no formato "
                        "'celula | celula'" if tables or any(ledger.meta.get(s, {}).get("kind") == "table"
                                                             for s in c.sources) else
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
        silent = [r for r in tracker.requirements if r.kind == "requirement" and r.status == "pending"
                  and r.id not in covered]
        if silent and getattr(tracker, "silence_warned", 0) >= 1:
            warns.append("requisitos sem declaracao na resposta: " + ", ".join(r.id for r in silent))
        elif silent:
            tracker.silence_warned = getattr(tracker, "silence_warned", 0) + 1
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
    # Sessao 7: NAO se exige que os numeros usados para fundamentar (evidencias, premissas, calculos internos)
    # aparecam na resposta. Falso negativo real: "Arco longo, 1,0 kg" reprovado porque o peso da Besta (usado na
    # comparacao) nao estava no texto. A resposta precisa cumprir os REQUISITOS pedidos; se o usuario pede a
    # comparacao completa ou o calculo, isso e um requisito explicito do plano (ou do gabarito).
    omitted: list[str] = []
    alerts: list[str] = []
    for cv in ans.coverage:
        if status.get(cv.requirement) != "done":
            continue
        nums = set().union(*(numbers(ans.claims[b].text) for b in cv.claims if 0 <= b < len(ans.claims)
                             and ans.claims[b].kind in ("documented", "computed", "estimate"))) if cv.claims else set()
        nums -= numbers(question)
        if nums and not any(_seen_number(n, numbers(text)) for n in nums):
            alerts.append(f"{cv.requirement} foi dado como entregue, mas nenhum valor das afirmacoes ligadas a ele "
                          "aparece na resposta: confira se a parte pedida foi de fato entregue")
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
    # restricao so reprova quando declarada como NAO atendida (partial/not_found); nao marcada = nao avaliada
    broken = [r for r in cons if status.get(r.id) in ("partial", "not_found")]
    if broken:
        issues.append("restricoes declaradas como nao atendidas: "
                      + ", ".join(f"{r.id} ({r.text[:60]})" for r in broken))
    unmarked = [r for r in cons if status.get(r.id) == "pending"]
    dims["restricoes"] = ("parcial" if broken else "nao_confirmadas" if unmarked else "ok") if cons else "n/a"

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
    return {"dimensions": dims, "issues": issues, "alerts": alerts, "requirements": status,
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
        if delivery.get("alerts"):
            out += ["Alertas da entrega: " + " | ".join(delivery["alerts"])]
        if delivery.get("level"):
            out.append("Nível de verificação: " + delivery["level"])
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
