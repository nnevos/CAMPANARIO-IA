"""Contratos centrais do Campanario, independentes de biblioteca de agentes.

- ToolSpec: uma capacidade deterministica (funcao Python + esquema + permissao). Todos os "cerebros"
  publicam capacidades neste formato; o motor de raciocinio so as enxerga por aqui.
- ReasoningEngine: o laco cognitivo (entender -> agir -> observar -> corrigir -> concluir). A implementacao
  atual e smolagents (engines/smolagents_engine.py); pode ser trocada sem tocar ferramentas, evidencias,
  verificacao, memoria ou interface.
- RunEvent: tudo o que acontece numa execucao (para UI, diagnostico, avaliacao e Auto Forge).
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class Risk(str, Enum):
    READ = "read"            # le dados locais autorizados
    COMPUTE = "compute"      # calcula sem efeitos externos
    WRITE = "write"          # altera arquivos/estado do usuario -> exige aprovacao (futuro)
    EXTERNAL = "external"    # rede/dispositivos/terceiros -> exige permissao explicita (futuro)


@dataclass
class ToolSpec:
    name: str
    description: str
    params: dict[str, dict]          # {"query": {"type": "string", "description": "...", "nullable": False}}
    output_type: str                 # "string" | "array" | "object" | "integer" | "number" | "boolean"
    fn: Callable[..., Any]
    risk: Risk = Risk.READ
    capability: str = "cognition"    # cerebro/familia que publica a ferramenta


@dataclass
class RunEvent:
    kind: str                        # step | tool | error | check | final | info
    data: dict[str, Any]
    t: float = field(default_factory=time.time)


EventSink = Callable[[RunEvent], None]
AnswerCheck = Callable[[Any, list[str]], None]   # (resposta_bruta, observacoes_executadas) -> levanta erro


@dataclass
class EngineOutput:
    raw: Any                         # o que o modelo entregou em final_answer (ou texto forcado)
    steps: list[dict]                # passos: pensamento, codigo, observacao, erro
    observations: list[str]          # observacoes de passos executados SEM erro
    reached_limit: bool
    token_usage: dict[str, int]
    finalization: str | None = None  # None (o modelo concluiu) | "max_steps" | "stagnation" | "context" | "monitor"
    context: dict[str, Any] = field(default_factory=dict)   # janela, pico de prompt, compactacoes, truncamento


class CancelToken(Protocol):
    """Qualquer objeto com is_set() (ex.: threading.Event). Pedido de cancelamento cooperativo."""

    def is_set(self) -> bool: ...


@dataclass
class Advice:
    """Orientacao do monitor apos um passo. `note` e anexada a observacao que o modelo le no proximo passo;
    `finalize=True` pede ao motor que pare de investigar e sintetize a resposta com o que ja foi obtido."""
    note: str | None = None
    finalize: bool = False
    reason: str | None = None


class RunMonitor(Protocol):
    """Acompanhamento da investigacao, independente do motor (implementacao: cognition/monitor.py)."""

    def after_step(self, info: dict[str, Any]) -> Advice: ...

    def working_memory(self) -> str: ...


class OperationCancelled(Exception):
    """A operacao foi cancelada pelo usuario."""


class ReasoningEngine(Protocol):
    name: str

    def run(self, task: str, instructions: str, tools: list[ToolSpec], check: AnswerCheck,
            on_event: EventSink | None = None, max_steps: int = 12,
            cancel: CancelToken | None = None, monitor: RunMonitor | None = None) -> EngineOutput: ...
