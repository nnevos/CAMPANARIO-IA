"""Monitor da investigacao: orcamento adaptativo, deteccao de estagnacao, recuperacao de erros e memoria de trabalho.

Por que existe (sessao 5, registros reais com qwen3.5:9b): as investigacoes nao verificadas terminavam todas no
limite de passos, repetindo buscas e leituras sem evidencia nova, ate a janela de contexto encher. O monitor nao
decide o conteudo da resposta nem o que procurar: ele mede o PROCESSO (evidencia nova? saida nova? erro repetido?
consulta repetida? quanto orcamento e contexto restam?) e devolve uma nota curta que o modelo le no proximo passo,
ou pede ao motor que sintetize a resposta com o que ja foi obtido.

Nada aqui depende de dominio, pergunta ou documento. Os sinais sao estruturais (ids de evidencia, mensagens de erro
do interpretador, contagem de resultados), nao palavras-chave do conteudo.

Sessao 6: progresso passa a ser medido tambem pelos REQUISITOS da tarefa (TaskTracker), nao so por evidencia nova.
No registro real "criatura mais poderosa" houve 60 chamadas de ferramenta e 65 compactacoes: cada busca trazia
ids novos, entao o monitor contava progresso e concedia a extensao, embora nenhuma parte da resposta avancasse.
Agora a extensao do orcamento exige avanco de requisito, o orcamento base vem do plano (tamanho da tarefa) e lotes
de chamadas sem informacao nova geram aviso.
"""
from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from ..core.contracts import Advice
from ..core.evidence import EvidenceLedger
from .task import TaskTracker, budget_for


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").lower()) if not unicodedata.combining(c))


def _terms(q: str) -> frozenset[str]:
    return frozenset(t for t in "".join(c if c.isalnum() else " " for c in _fold(q)).split() if len(t) > 1)


@dataclass
class InvestigationMonitor:
    ledger: EvidenceLedger
    soft_steps: int                      # orcamento base (configurado)
    hard_steps: int                      # teto absoluto (orcamento base + extensao por progresso)
    stagnation_limit: int = 3            # passos seguidos sem progresso -> sintetizar
    tracker: TaskTracker | None = None   # plano/requisitos da tarefa (sessao 6)
    extra_steps: int | None = None       # extensao maxima por progresso (para recalcular pelo plano)
    req_stall_limit: int = 5             # passos seguidos sem avanco de requisito -> aviso; 2x -> sintetizar
    history: list[dict] = field(default_factory=list)
    _seen_ids: int = 0
    _outputs: set[str] = field(default_factory=set)
    _queries: list[frozenset[str]] = field(default_factory=list)
    _pages: set[tuple] = field(default_factory=set)
    _calls_seen: int = 0
    _stale: int = 0
    _errors: list[str] = field(default_factory=list)
    _last_outputs: list[str] = field(default_factory=list)
    _req_sig: str = ""
    _req_stale: int = 0
    _base: int = 0
    _budget_from_plan: bool = False

    def __post_init__(self):
        self._base = self.soft_steps
        if self.extra_steps is None:
            self.extra_steps = max(0, self.hard_steps - self.soft_steps)

    # ------------------------------------------------------------------ apos cada passo
    def after_step(self, info: dict[str, Any]) -> Advice:
        step = int(info.get("step") or len(self.history) + 1)
        err = str(info.get("error") or "")
        notes: list[str] = []

        new_ids = len(self.ledger.texts) - self._seen_ids
        self._seen_ids = len(self.ledger.texts)
        out = (info.get("observations") or "").strip()
        new_output = False
        if out and not err:
            h = hashlib.sha1(out.encode("utf-8", "replace")).hexdigest()
            new_output = h not in self._outputs
            self._outputs.add(h)
            if new_output:
                self._last_outputs = (self._last_outputs + [out[:700]])[-3:]
        progress = new_ids > 0 or new_output
        self._stale = 0 if progress else self._stale + 1
        n_calls = len(self.ledger.tool_calls) - self._calls_seen

        # requisitos da tarefa: o plano define o orcamento; avanco de requisito e o progresso que importa
        req_progress = None
        if self.tracker is not None:
            if self.tracker.planned and not self._budget_from_plan:
                self.soft_steps, self.hard_steps = budget_for(self.tracker, self._base, self.extra_steps)
                self._budget_from_plan = True
                notes.append(f"Plano registrado: orcamento de {self.soft_steps} passos (ate {self.hard_steps} se "
                             "os requisitos continuarem avancando).")
            sig = self.tracker.signature() if self.tracker.planned else ""
            req_progress = bool(sig) and sig != self._req_sig
            self._req_sig = sig
            self._req_stale = 0 if req_progress else self._req_stale + 1
            # sessao 7: o lembrete fixo no passo 2 obrigava plano ate em pergunta de um fato (burocracia) e o
            # modelo planejava tarde (passo 3-6). Agora o plano e proporcional (instrucoes) e o lembrete so vem
            # quando a investigacao ja passou do porte de uma pergunta simples sem concluir.
            if not self.tracker.planned and step == 4:
                notes.append("A investigacao ja passou de 3 passos. Se o pedido tem varias partes, registre-as com "
                             "plan_task(goal, deliverable, requirements=[...]) para acompanhar o que falta; se e um "
                             "fato so, conclua com o que ja tem.")
            elif self.tracker.planned and self._req_stale == self.req_stall_limit:
                pend = ", ".join(f"{r.id} ({r.text[:40]})" for r in self.tracker.pending()[:6]) or "nenhum"
                notes.append(f"Nenhum requisito avancou nos ultimos {self._req_stale} passos (pendentes: {pend}). "
                             "Evidencia nova so conta se aproxima a resposta: marque o que ja foi obtido "
                             "(mark_requirement), revise a interpretacao (plan_task) se as fontes usam outro "
                             "sentido, ou conclua declarando o que falta.")
        if n_calls >= 6 and new_ids <= 1:
            notes.append(f"Este passo fez {n_calls} chamadas de ferramenta e quase nada novo apareceu. Pare de "
                         "varrer: resuma o que ja sabe e decida o proximo dado que falta.")

        notes += self._tool_notes()
        notes += self._error_notes(err, info.get("variables") or [])
        self.history.append({"step": step, "new_evidence": new_ids, "new_output": new_output, "error": bool(err),
                             "tool_calls": n_calls, "requirement_progress": req_progress})

        # verificacao rejeitou a resposta: corrigir sem recomecar a investigacao
        if "verificacao" in err.lower() or "rejeitada" in err.lower():
            notes.append("A verificacao apontou problemas especificos. Corrija SO as afirmacoes indicadas (troque o "
                         "tipo, a fonte ou o trecho citado) e chame final_answer de novo; nao recomece a busca se os "
                         "ids ja foram lidos.")

        # contexto
        win, used = info.get("context_window"), info.get("prompt_tokens")
        if win and used and used >= 0.9 * win:
            return Advice(self._join(notes + [self._final_call(step)]), finalize=True, reason="context")

        # orcamento adaptativo
        remaining_soft = self.soft_steps - step
        if self._stale >= self.stagnation_limit:
            return Advice(self._join(notes), finalize=True, reason="stagnation")
        if self.tracker is not None and self.tracker.planned and self._req_stale >= 2 * self.req_stall_limit:
            return Advice(self._join(notes), finalize=True, reason="no_requirement_progress")
        if step >= self.hard_steps:
            return Advice(self._join(notes), finalize=True, reason="max_steps")
        # extensao do orcamento: so com progresso real (requisito avancou, quando ha plano; senao evidencia nova)
        advancing = (self._req_stale <= 1) if (self.tracker is not None and self.tracker.planned) else self._stale == 0
        if remaining_soft <= 0 and not advancing:
            return Advice(self._join(notes), finalize=True, reason="max_steps")
        if step >= self.hard_steps - 1:
            notes.append(self._final_call(step))
        elif remaining_soft <= 0:
            notes.append(f"Orcamento base esgotado; extensao concedida porque a tarefa continua avancando. "
                         f"Conclua em ate {self.hard_steps - step} passo(s): chame final_answer assim que puder.")
        elif remaining_soft <= 2:
            notes.append(f"Restam {remaining_soft} passo(s) do orcamento. Se as evidencias ja bastam, chame "
                         "final_answer agora; senao, faca so a acao que mais falta.")
        if self._stale == self.stagnation_limit - 1:
            notes.append(f"Os ultimos {self._stale} passos nao trouxeram evidencia nem resultado novo. Mude de "
                         "estrategia (outline(), read_context de um id promissor, list_tables, outra formulacao) "
                         "ou conclua com o que ja tem, declarando as lacunas.")
        return Advice(self._join(notes))

    def _final_call(self, step: int) -> str:
        return ("ULTIMO PASSO: chame final_answer agora com o que ja foi obtido. Resposta parcial e permitida: "
                "diga o que foi encontrado, o que nao foi e use gaps/unknown; nao invente.")

    def _tool_notes(self) -> list[str]:
        notes = []
        calls = self.ledger.tool_calls[self._calls_seen:]
        self._calls_seen = len(self.ledger.tool_calls)
        for c in calls:
            args = c.get("args") or {}
            if c["tool"] == "search_documents":
                q = _terms(args.get("query", ""))
                if q and q in self._queries:
                    notes.append(f"A busca '{args.get('query')}' repete uma consulta anterior (mesmos termos): "
                                 "o resultado sera o mesmo. Use outros termos, leia o contexto de um resultado "
                                 "ou conclua.")
                self._queries.append(q)
                if c.get("results") == 0:
                    notes.append(f"A busca '{args.get('query')}' nao retornou nada. Reformule com termos que "
                                 "aparecem no documento (sinonimos, singular, titulos de secao) ou use outline(). "
                                 "Ausencia so pode ser concluida apos estrategias diferentes.")
            elif c["tool"] == "read_page":
                key = (args.get("doc_id"), args.get("page"))
                if key in self._pages:
                    notes.append(f"A pagina {key[1]} ja foi lida nesta investigacao.")
                self._pages.add(key)
            if c["tool"] != "search_documents" and c.get("results") == 0:
                notes.append(f"{c['tool']}({', '.join(f'{k}={v!r}' for k, v in args.items() if v is not None)}) "
                             "devolveu 0 resultados. Isso NAO prova que o conteudo nao existe (ids ou filtros "
                             "podem estar errados): confira com list_documents/list_tables ou use search_documents.")
        return notes

    def _error_notes(self, err: str, variables: list[str]) -> list[str]:
        if not err:
            return []
        notes = []
        low = err.lower()
        sig = low[:120]
        if sig in self._errors:
            notes.append("O mesmo erro se repetiu: troque de abordagem em vez de repetir o codigo.")
        self._errors.append(sig)
        if "is not defined" in low or "nao esta definid" in low:
            notes.append("Variaveis criadas num passo que falhou nao existem. Variaveis disponiveis agora: "
                         + (", ".join(variables) if variables else "(nenhuma)") + ". Recrie o que faltar.")
        if "index" in low and ("out of range" in low or "could not index" in low):
            notes.append("Uma lista/selecao estava vazia. Antes de indexar, imprima o tamanho e alguns valores "
                         "(ex.: len(x), x[:5], df.columns) e ajuste o filtro.")
        if "keyerror" in low:
            notes.append("Chave/coluna inexistente: imprima as colunas ou chaves reais antes de acessa-las.")
        if "sintaxe" in low or "syntaxerror" in low:
            notes.append("Escreva um bloco de codigo menor e completo.")
        return notes

    @staticmethod
    def _join(notes: list[str]) -> str | None:
        notes = list(dict.fromkeys(n for n in notes if n))
        return ("[monitor] " + " ".join(notes)) if notes else None

    # ------------------------------------------------------------------ memoria de trabalho (sintese final)
    def working_memory(self, max_chars: int = 7000) -> str:
        """Resumo do que a investigacao obteve, com ids citaveis, para a sintese final caber no contexto."""
        lines = []
        if self.tracker is not None and self.tracker.planned:
            lines += ["PLANO DA TAREFA (cubra cada requisito; o que nao foi obtido vai em gaps):",
                      self.tracker.summary(), ""]
        lines += ["EVIDENCIAS LIDAS (id | origem | inicio do texto):"]
        for ref in list(self.ledger.texts)[-40:]:
            m = self.ledger.meta.get(ref, {})
            where = f"p.{m.get('page')}" if m.get("page") else ""
            if m.get("section"):
                where += f" {m['section'][:50]}"
            txt = " ".join(self.ledger.texts[ref].split())[:220]
            lines.append(f"- {ref} | {where} | {txt}")
        if self.ledger.searches:
            lines.append("BUSCAS FEITAS: " + "; ".join(self.ledger.searches[-12:]))
        if self._last_outputs:
            lines.append("ULTIMAS SAIDAS DE CODIGO:")
            lines += [f"---\n{o}" for o in self._last_outputs]
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[: max_chars - 40] + "\n[... memoria truncada]"
