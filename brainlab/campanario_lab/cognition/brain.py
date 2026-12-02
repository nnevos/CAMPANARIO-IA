"""Cognition Brain: investigacao autonoma sobre a base local, com resposta verificada.

Motor: smolagents CodeAgent (Apache-2.0). O modelo pensa e age escrevendo Python que chama as
ferramentas e manipula os dados (pandas) num interpretador restrito; ve as observacoes reais e
decide o proximo passo. Nao ha roteamento por palavra-chave: a escolha do que buscar, ler,
calcular e quando parar e do modelo; o sistema so garante ferramentas reais e verificacao.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smolagents import CodeAgent
from smolagents.memory import ActionStep
from smolagents.models import Model

from ..shared.config import LabConfig
from .answer import Answer, AnswerCheckError, render, validate_answer
from .store import KnowledgeStore
from .tools import EvidenceLedger, build_tools

INSTRUCTIONS = """Voce e o Cognition Brain do Campanario: um analista que TRABALHA com documentos e dados locais.
Nao ha persona: seja claro e objetivo, no idioma do usuario.

METODO
1. Entenda o que a pergunta exige: fato literal, consulta numa tabela, comparacao/ranking, calculo, sintese
   de varias partes, ou plano/avaliacao. Uma pergunta como "qual o melhor/maior/mais forte X" normalmente NAO tem
   frase pronta na fonte: ela exige reunir os dados, definir um criterio explicito, calcular e concluir.
2. Investigue com as ferramentas. Comece por list_documents()/list_tables() quando nao souber onde esta a
   informacao. Faca varias buscas curtas com termos que aparecem NO DOCUMENTO (nomes proprios, sinonimos,
   cabecalhos de tabela). Leia o contexto dos achados (read_context/read_page): tabelas costumam ser
   explicadas no texto vizinho. Se uma estrategia falhar, mude de estrategia.
3. Dados tabulares: carregue com load_table(id) e analise com pandas. As celulas vem como texto; converta e
   interprete valores (numeros, intervalos, notacoes) com codigo. Imprima o que precisar ver.
4. Conclua com o que as evidencias permitem. Nao confunda "nao existe uma frase pronta" com "nao da para
   responder". Declare criterio, premissas e limites. Use "unknown" apenas para o que realmente nao foi
   possivel determinar apos investigar, e diga o que foi procurado.
5. Seu conhecimento previo NAO e fonte sobre o conteudo dos documentos. Se usar conhecimento geral, marque
   como "inferred" (com as fontes em que se apoia) ou "hypothesis".

RESPOSTA FINAL: chame final_answer com um dict:
final_answer({
  "answer": "resposta direta e completa a pergunta",
  "claims": [
    {"text": "...", "kind": "documented", "sources": ["d1:c4"], "quote": "trecho copiado literalmente da fonte"},
    {"text": "...", "kind": "computed", "sources": ["t2"]},
    {"text": "...", "kind": "inferred", "sources": ["t2", "d1:c5"]},
    {"text": "...", "kind": "hypothesis", "sources": []},
    {"text": "...", "kind": "unknown", "sources": []}
  ],
  "method": "como chegou a resposta (buscas, tabelas, criterio, calculo)",
  "gaps": ["o que falta ou e incerto"]
})
kind: documented (escrito na fonte, com quote literal) | computed (resultado do seu codigo) |
inferred (conclusao fundamentada) | hypothesis | unknown. Cite apenas chunk_id/table_id retornados pelas
ferramentas nesta investigacao. Se a verificacao rejeitar a resposta, corrija e chame final_answer de novo.
"""

AUTHORIZED_IMPORTS = ["pandas", "numpy", "re", "math", "statistics", "collections", "itertools", "json",
                      "unicodedata", "fractions", "decimal"]


@dataclass
class BrainResult:
    question: str
    status: str                       # "ok" | "unverified" | "error"
    text: str
    answer: Answer | None = None
    steps: int = 0
    seconds: float = 0.0
    tool_calls: list[dict] = field(default_factory=list)
    run_file: str | None = None
    error: str | None = None


def _executed_code_steps(memory) -> int:
    return sum(1 for s in memory.steps if isinstance(s, ActionStep) and s.code_action and not s.error)


class CognitionBrain:
    def __init__(self, store: KnowledgeStore, model: Model, config: LabConfig | None = None,
                 max_steps: int | None = None, verbosity: int = 0):
        self.store, self.model = store, model
        self.config = config or LabConfig()
        self.max_steps = max_steps or self.config.max_steps
        self.verbosity = verbosity

    def ask(self, question: str) -> BrainResult:
        ledger = EvidenceLedger()
        t0 = time.time()

        def check(final_answer: Any, memory, agent=None) -> bool:
            validate_answer(final_answer, ledger, _executed_code_steps(memory))
            return True

        agent = CodeAgent(tools=build_tools(self.store, ledger), model=self.model,
                          instructions=INSTRUCTIONS, additional_authorized_imports=AUTHORIZED_IMPORTS,
                          max_steps=self.max_steps, final_answer_checks=[check],
                          verbosity_level=self.verbosity)
        try:
            raw = agent.run(question)
        except Exception as exc:  # falha real do motor/modelo: reportada, nunca mascarada
            return self._finish(BrainResult(question, "error", f"Falha na execucao: {exc}", error=repr(exc),
                                            seconds=time.time() - t0, tool_calls=ledger.tool_calls), agent, ledger)
        steps = sum(1 for s in agent.memory.steps if isinstance(s, ActionStep))
        try:
            ans = validate_answer(raw, ledger, _executed_code_steps(agent.memory))
            res = BrainResult(question, "ok", render(ans, ledger), ans, steps, time.time() - t0, ledger.tool_calls)
        except AnswerCheckError as exc:
            # Ex.: limite de passos atingido e o motor forcou uma resposta livre. Entregue, mas marcada.
            res = BrainResult(question, "unverified", "[NAO VERIFICADO] " + str(raw), None, steps,
                              time.time() - t0, ledger.tool_calls, error=str(exc))
        return self._finish(res, agent, ledger)

    def _finish(self, res: BrainResult, agent: CodeAgent, ledger: EvidenceLedger) -> BrainResult:
        runs = self.config.runs_dir
        runs.mkdir(parents=True, exist_ok=True)
        path = runs / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.json"
        steps = []
        for s in agent.memory.steps:
            if isinstance(s, ActionStep):
                steps.append({"step": s.step_number, "model_output": s.model_output, "code": s.code_action,
                              "observations": (s.observations or "")[:4000],
                              "error": str(s.error) if s.error else None})
        path.write_text(json.dumps({
            "question": res.question, "status": res.status, "model": getattr(self.model, "model_id", None),
            "seconds": round(res.seconds, 2), "answer": res.answer.model_dump() if res.answer else None,
            "text": res.text, "error": res.error, "tool_calls": ledger.tool_calls, "searches": ledger.searches,
            "steps": steps}, ensure_ascii=False, indent=2), encoding="utf-8")
        res.run_file = str(path)
        return res
