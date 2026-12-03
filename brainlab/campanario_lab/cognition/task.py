"""Compreensao e acompanhamento da tarefa (sessao 6): plano, requisitos, restricoes e entregavel por secoes.

Por que existe (registros reais da sessao 5): o sistema respondia ALGO relacionado ao assunto sem entregar o que
foi pedido (ficha completa -> recomendacoes genericas; "qual e quanto pesa" -> so o nome; estimativa + riscos ->
so a estimativa; "o que recebe" lido como salario e nunca revisado). Faltava um lugar onde o objetivo, o
entregavel e as partes pedidas ficassem explicitos e fossem acompanhados ate o fim.

Quem entende a tarefa e o MODELO: ele chama plan_task com o objetivo, o entregavel, os requisitos e as restricoes
que identificou (nao ha classificador nem lista de tipos de pergunta). Este modulo so guarda o plano, acompanha o
estado de cada requisito (pending/done/partial/not_found), guarda secoes de entregaveis longos FORA do contexto do
modelo e informa ao monitor e a verificacao o que ainda falta. Nada aqui depende de dominio.

Camadas (separadas de proposito): conhecimento armazenado (store) -> informacao recuperada (resultado das
ferramentas, compactado no contexto) -> contexto de trabalho (mensagens do motor) -> memoria de trabalho
estruturada (este plano + secoes + ids de evidencia) -> evidencias e referencias (EvidenceLedger) -> resposta
final (texto natural + secoes, com detalhes separados).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from ..core.contracts import Risk, ToolSpec

STATUSES = ("pending", "done", "partial", "not_found")
SCALES = ("short", "medium", "long")
MAX_REQUIREMENTS = 16
MAX_SECTION_CHARS = 12_000
STATUS_ALIASES = {"complete": "done", "completed": "done", "ok": "done", "found": "done", "delivered": "done",
                  "not found": "not_found", "notfound": "not_found", "missing": "not_found", "absent": "not_found",
                  "partially": "partial", "in_progress": "partial", "todo": "pending", "open": "pending"}
_ID_PREFIX = re.compile(r"^\s*(?:[RC]\d+|\d+)\s*[:.)\-–]\s+", re.I)


def as_text_list(value, limit: int = MAX_REQUIREMENTS) -> list[str]:
    """Normaliza o contrato de listas textuais (requisitos, restricoes, premissas).

    Bug real da sessao 6: o modelo passou constraints="usar apenas o documento" (string) e o codigo iterou a
    string caractere a caractere, criando C1 'u', C2 's', ... que bloquearam respostas corretas. Regras:
    None/"" -> []; string -> um item por linha nao vazia; lista/tupla -> itens (dicts viram o campo de texto,
    listas aninhadas sao achatadas); prefixos de id que o modelo repete ("R1: ...") sao removidos; itens com
    menos de 2 caracteres uteis e duplicatas sao descartados. Nunca produz itens de um caractere.
    """
    if value is None:
        return []
    if isinstance(value, str):
        txt = value.strip()
        if txt.startswith("[") and txt.endswith("]"):          # lista serializada como texto
            try:
                return as_text_list(json.loads(txt), limit)
            except (ValueError, TypeError):
                pass
        items = [ln for ln in re.split(r"[\r\n]+", txt)]
    elif isinstance(value, dict):
        items = [value.get("text") or value.get("description") or value.get("requirement")
                 or json.dumps(value, ensure_ascii=False)]
    elif isinstance(value, (list, tuple, set)):
        items = []
        for v in value:
            items.extend(as_text_list(v, limit) if isinstance(v, (list, tuple, set, dict)) else [v])
    else:
        items = [value]
    out: list[str] = []
    for it in items:
        t = _ID_PREFIX.sub("", str(it if it is not None else "")).strip(" \t-•*;")
        if len(re.sub(r"\W", "", t)) < 2 or t.lower() in (o.lower() for o in out):
            continue
        out.append(t)
    return out[:limit]


def normalize_status(status) -> str:
    s = str(status or "").strip().lower().replace("-", "_")
    s = STATUS_ALIASES.get(s, STATUS_ALIASES.get(s.replace("_", " "), s))
    if s not in STATUSES:
        raise ValueError(f"status invalido: {status!r}; use um de {STATUSES}")
    return s


@dataclass
class Requirement:
    id: str
    text: str
    kind: str = "requirement"           # requirement | constraint
    status: str = "pending"
    evidence: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        d = {"id": self.id, "text": self.text, "kind": self.kind, "status": self.status}
        if self.evidence:
            d["evidence"] = self.evidence
        if self.note:
            d["note"] = self.note
        return d


@dataclass
class TaskTracker:
    goal: str = ""
    deliverable: str = ""
    scale: str = ""                     # short | medium | long (o modelo declara o porte do entregavel)
    assumptions: list[str] = field(default_factory=list)
    requirements: list[Requirement] = field(default_factory=list)
    sections: dict[str, str] = field(default_factory=dict)     # titulo -> texto (ordem de criacao)
    revisions: int = 0
    silence_warned: int = 0             # quantas vezes a verificacao ja cobrou requisitos sem declaracao
    _changes: int = 0                   # contador de mudancas de estado (progresso por requisito)

    # ------------------------------------------------------------------ estado
    @property
    def planned(self) -> bool:
        return bool(self.requirements)

    def get(self, rid: str) -> Requirement | None:
        rid = (rid or "").strip().upper()
        return next((r for r in self.requirements if r.id == rid), None)

    def pending(self, include_constraints: bool = False) -> list[Requirement]:
        """Partes pedidas ainda abertas. Restricoes nao sao entregaveis: so entram se pedido (ou se declaradas
        como nao atendidas)."""
        return [r for r in self.requirements if r.status in ("pending", "partial")
                and (r.kind == "requirement" or include_constraints)]

    @property
    def changes(self) -> int:
        return self._changes

    def signature(self) -> str:
        raw = "|".join(f"{r.id}:{r.status}" for r in self.requirements) + "|" + "|".join(
            f"{k}:{hashlib.sha1(v.encode()).hexdigest()[:8]}" for k, v in self.sections.items())
        return hashlib.sha1(raw.encode()).hexdigest()

    # ------------------------------------------------------------------ operacoes (expostas como ferramentas)
    def plan(self, goal: str, deliverable: str, requirements: list[str], constraints: list[str] | None = None,
             assumptions: list[str] | None = None, scale: str | None = None) -> dict:
        reqs = as_text_list(requirements)
        cons = [c for c in as_text_list(constraints) if c.lower() not in {r.lower() for r in reqs}]
        if not reqs:
            raise ValueError("informe ao menos um requisito: as partes que a resposta precisa conter")
        old = {(r.kind, r.text.lower()): r for r in self.requirements}
        new: list[Requirement] = []
        for i, t in enumerate(reqs, 1):
            prev = old.get(("requirement", t.lower()))
            new.append(Requirement(f"R{i}", t, "requirement", prev.status if prev else "pending",
                                   prev.evidence if prev else [], prev.note if prev else ""))
        for i, t in enumerate(cons, 1):
            prev = old.get(("constraint", t.lower()))
            new.append(Requirement(f"C{i}", t, "constraint", prev.status if prev else "pending",
                                   prev.evidence if prev else [], prev.note if prev else ""))
        if self.requirements:
            self.revisions += 1
        self.goal, self.deliverable = str(goal or "").strip(), str(deliverable or "").strip()
        scale = str(scale or "").strip().lower()
        self.scale = scale if scale in SCALES else ("long" if len(reqs) >= 6 else "medium" if len(reqs) >= 3
                                                    else "short")
        self.assumptions = as_text_list(assumptions, 8)
        self.requirements = new
        self._changes += 1
        return self.view()

    def mark(self, rid: str, status: str, evidence: list[str] | None = None, note: str | None = None) -> dict:
        r = self.get(rid)
        if r is None:
            raise KeyError(f"requisito inexistente: {rid}; ids validos: {[x.id for x in self.requirements]} "
                           "(chame plan_task antes)")
        status = normalize_status(status)
        evidence = [str(e) for e in as_text_list(evidence, 12)] if evidence is not None else None
        changed = r.status != status or (evidence and set(evidence) - set(r.evidence))
        r.status = status
        if evidence:
            r.evidence = list(dict.fromkeys(r.evidence + [str(e) for e in evidence]))[:12]
        if note:
            r.note = str(note)[:300]
        if changed:
            self._changes += 1
        return {"id": r.id, "status": r.status, "pending": [x.id for x in self.pending()]}

    def write_section(self, title: str, text: str) -> dict:
        title, text = str(title or "").strip()[:120], str(text or "").strip()
        if not title or not text:
            raise ValueError("write_section exige titulo e texto")
        if len(text) > MAX_SECTION_CHARS:
            raise ValueError(f"secao longa demais ({len(text)} caracteres); divida em secoes menores")
        replaced = title in self.sections
        if self.sections.get(title) != text:
            self._changes += 1
        self.sections[title] = text
        return {"saved": title, "replaced": replaced, "chars": len(text), "sections": list(self.sections)}

    # ------------------------------------------------------------------ leitura
    def view(self) -> dict:
        return {"goal": self.goal, "deliverable": self.deliverable, "scale": self.scale,
                "requirements": [r.to_dict() for r in self.requirements],
                **({"assumptions": self.assumptions} if self.assumptions else {}),
                **({"sections": list(self.sections)} if self.sections else {})}

    def summary(self, max_chars: int = 1800) -> str:
        if not self.planned:
            return ""
        lines = [f"OBJETIVO: {self.goal}", f"ENTREGAVEL: {self.deliverable} (porte: {self.scale})"]
        lines += [f"- {r.id} [{r.status}] {r.text}" + (f" — {r.note}" if r.note else "") for r in self.requirements]
        if self.sections:
            lines.append("SECOES JA ESCRITAS: " + ", ".join(self.sections))
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[: max_chars - 20] + "\n[...]"

    def assembled_sections(self) -> str:
        return "\n\n".join(f"## {t}\n{x}" for t, x in self.sections.items())

    def to_dict(self) -> dict:
        return {**self.view(), "sections_text": dict(self.sections), "revisions": self.revisions}

    @classmethod
    def from_dict(cls, d: dict | None) -> TaskTracker:
        t = cls()
        if not d:
            return t
        t.goal, t.deliverable, t.scale = d.get("goal", ""), d.get("deliverable", ""), d.get("scale", "")
        t.assumptions = as_text_list(d.get("assumptions"), 8)
        # registros antigos podem conter o plano corrompido da sessao 6 (restricoes de 1 caractere): descartados
        t.requirements = [Requirement(r["id"], r["text"], r.get("kind", "requirement"),
                                      r.get("status") if r.get("status") in STATUSES else "pending",
                                      list(r.get("evidence") or []), r.get("note", ""))
                          for r in d.get("requirements") or []
                          if isinstance(r, dict) and r.get("id") and len(re.sub(r"\W", "", str(r.get("text", "")))) >= 2]
        t.sections = dict(d.get("sections_text") or {})
        t.revisions = int(d.get("revisions") or 0)
        return t


def budget_for(tracker: TaskTracker, base_steps: int, extra_steps: int) -> tuple[int, int]:
    """Orcamento de passos (base, teto) proporcional ao que a tarefa pede, decidido pelo PLANO do modelo.
    Pergunta curta com 1 requisito nao precisa de 12 passos para vagar; entregavel longo precisa de espaco para
    investigar E escrever secoes. Nao e um aumento geral de passos: o teto so e usado com progresso."""
    if not tracker.planned:
        return base_steps, base_steps + extra_steps
    n = len([r for r in tracker.requirements if r.kind == "requirement"])
    if tracker.scale == "long":
        soft = base_steps + min(n, 6)
        return soft, soft + extra_steps * 2
    soft = max(6, min(base_steps, 3 + 2 * n))
    return soft, soft + extra_steps


def build_task_tools(tracker: TaskTracker) -> list[ToolSpec]:
    def plan_task(goal: str, deliverable: str, requirements: list, constraints: list | None = None,
                  assumptions: list | None = None, scale: str | None = None):
        return tracker.plan(goal, deliverable, requirements, constraints, assumptions, scale)

    def mark_requirement(id: str, status: str, evidence: list | None = None, note: str | None = None):  # noqa: A002
        return tracker.mark(id, status, evidence, note)

    def write_section(title: str, text: str):
        return tracker.write_section(title, text)

    opt = {"nullable": True}
    return [
        ToolSpec("plan_task",
                 "Registra sua compreensao da tarefa ANTES de investigar: goal (o que o usuario quer), deliverable "
                 "(o que deve ser entregue: fato curto, lista, comparacao, calculo, plano, ficha/documento...), "
                 "requirements (lista das PARTES que a resposta precisa conter, uma por item), constraints "
                 "(restricoes explicitas ou que as fontes impoem), assumptions (premissas/interpretacao escolhida) "
                 "e scale ('short' | 'medium' | 'long': porte do entregavel). Pode ser chamado de novo para revisar "
                 "a interpretacao. Devolve os requisitos com ids (R1.., C1..).",
                 {"goal": {"type": "string", "description": "objetivo do usuario"},
                  "deliverable": {"type": "string", "description": "o que deve ser entregue"},
                  "requirements": {"type": "array", "description": "lista de strings: partes obrigatorias da resposta"},
                  "constraints": {"type": "array", "description": "lista de strings: restricoes (opcional)", **opt},
                  "assumptions": {"type": "array", "description": "lista de strings: premissas (opcional)", **opt},
                  "scale": {"type": "string", "description": "short | medium | long", **opt}},
                 "object", plan_task, Risk.COMPUTE, "task"),
        ToolSpec("mark_requirement",
                 "Atualiza um requisito: status 'done' (obtido, com evidencia), 'partial', 'not_found' (procurado "
                 "e inexistente nas fontes) ou 'pending'; evidence = ids (chunk_id/table_id) que o sustentam. Pode "
                 "ser chamado no mesmo bloco de codigo de outras acoes.",
                 {"id": {"type": "string", "description": "id do requisito, ex. 'R2'"},
                  "status": {"type": "string", "description": "done | partial | not_found | pending"},
                  "evidence": {"type": "array", "description": "ids das evidencias (opcional)", **opt},
                  "note": {"type": "string", "description": "observacao curta (opcional)", **opt}},
                 "object", mark_requirement, Risk.COMPUTE, "task"),
        ToolSpec("write_section",
                 "Para entregaveis longos (fichas, relatorios, planos com varias partes): grava uma secao da "
                 "resposta FORA do contexto (nao ocupa a janela). Reescrever o mesmo titulo substitui a secao "
                 "(sem duplicar). As secoes sao anexadas a resposta final na ordem em que foram criadas.",
                 {"title": {"type": "string", "description": "titulo da secao"},
                  "text": {"type": "string", "description": "conteudo da secao"}},
                 "object", write_section, Risk.COMPUTE, "task"),
    ]
