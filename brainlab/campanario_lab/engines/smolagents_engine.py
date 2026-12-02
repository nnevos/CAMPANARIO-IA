"""Implementacao do ReasoningEngine com smolagents.CodeAgent (Apache-2.0).

Unico modulo que importa smolagents para o laco. Trocar de motor = escrever outro modulo com o mesmo `run`.
O codigo do modelo roda em SubprocessExecutor (processo separado); ferramentas rodam aqui, no pai.
"""
from __future__ import annotations

import time
from typing import Any

from smolagents import CodeAgent, Tool
from smolagents.memory import ActionStep
from smolagents.models import Model

from ..core.contracts import AnswerCheck, CancelToken, EngineOutput, EventSink, OperationCancelled, RunEvent, ToolSpec
from ..sandbox.executor import SubprocessExecutor

AUTHORIZED_IMPORTS = ["pandas", "re", "math", "statistics", "collections", "itertools", "json",
                      "unicodedata", "fractions", "decimal", "datetime"]


class _ObservedModel(Model):
    """Delegacao transparente ao modelo real que emite inicio/fim de cada chamada e respeita cancelamento.
    Nao altera prompts nem respostas."""

    def __init__(self, inner: Model, on_event: EventSink | None, cancel: CancelToken | None):
        super().__init__(model_id=getattr(inner, "model_id", None))
        self.inner, self.on_event, self.cancel = inner, on_event, cancel
        self.calls = 0

    def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kw):
        if self.cancel is not None and self.cancel.is_set():
            raise OperationCancelled("cancelado pelo usuario")
        self.calls += 1
        t0 = time.time()
        if self.on_event:
            self.on_event(RunEvent("model", {"phase": "start", "call": self.calls,
                                             "model": getattr(self.inner, "model_id", None)}))
        hooks = hasattr(self.inner, "cancel")
        if hooks:   # modelos que aceitam ganchos (OllamaModel): streaming cancelavel com contagem de tokens
            self.inner.cancel = self.cancel
            self.inner.on_progress = (lambda n: self.on_event(RunEvent("model", {"phase": "tokens", "tokens": n}))
                                      ) if self.on_event else None
        try:
            msg = self.inner.generate(messages, stop_sequences=stop_sequences, response_format=response_format,
                                      tools_to_call_from=tools_to_call_from, **kw)
        except Exception as exc:
            if self.on_event:
                self.on_event(RunEvent("model", {"phase": "end", "seconds": round(time.time() - t0, 2),
                                                 "error": str(exc)[:300]}))
            raise
        finally:
            if hooks:
                self.inner.cancel = self.inner.on_progress = None
        if self.cancel is not None and self.cancel.is_set():
            raise OperationCancelled("cancelado pelo usuario")
        tu = getattr(msg, "token_usage", None)
        if self.on_event:
            self.on_event(RunEvent("model", {"phase": "end", "seconds": round(time.time() - t0, 2),
                                             "tokens_in": getattr(tu, "input_tokens", 0) if tu else 0,
                                             "tokens_out": getattr(tu, "output_tokens", 0) if tu else 0}))
        return msg


def to_smol_tool(spec: ToolSpec, on_event: EventSink | None, cancel: CancelToken | None = None) -> Tool:
    class _T(Tool):
        name = spec.name
        description = spec.description
        inputs = spec.params
        output_type = spec.output_type
        skip_forward_signature_validation = True

        def forward(self, *args, **kwargs):
            names = list(spec.params)
            kwargs.update({names[i]: a for i, a in enumerate(args)})
            if cancel is not None and cancel.is_set():
                raise OperationCancelled("cancelado pelo usuario")
            try:
                result = spec.fn(**kwargs)
            except Exception as exc:
                if on_event:
                    on_event(RunEvent("tool", {"tool": spec.name, "args": kwargs, "error": str(exc)}))
                raise
            if on_event:
                size = len(result) if hasattr(result, "__len__") else None
                on_event(RunEvent("tool", {"tool": spec.name, "args": kwargs, "results": size}))
            return result

    return _T()


class SmolagentsEngine:
    name = "smolagents-code"

    def __init__(self, model: Model, sandbox_timeout: float = 30.0, sandbox_memory_mb: int = 2048,
                 verbosity: int = 0, use_subprocess: bool = True):
        self.model = model
        self.sandbox_timeout, self.sandbox_memory_mb = sandbox_timeout, sandbox_memory_mb
        self.verbosity, self.use_subprocess = verbosity, use_subprocess

    def run(self, task: str, instructions: str, tools: list[ToolSpec], check: AnswerCheck,
            on_event: EventSink | None = None, max_steps: int = 12,
            cancel: CancelToken | None = None) -> EngineOutput:
        observations: list[str] = []
        executor = SubprocessExecutor(AUTHORIZED_IMPORTS, timeout_seconds=self.sandbox_timeout,
                                      memory_mb=self.sandbox_memory_mb) if self.use_subprocess else None
        if executor is not None:
            executor.cancel = cancel
            if on_event:
                executor.on_event = lambda kind, data: on_event(RunEvent(kind, data))
        seen = executor.history if executor is not None else observations
        holder: dict[str, Any] = {}

        def on_step(step: Any, agent: Any = None) -> None:
            if isinstance(step, ActionStep):
                if executor is None and step.observations and not step.error:
                    observations.append(step.observations)
                if on_event:
                    on_event(RunEvent("step", _step_dict(step)))
            if cancel is not None and cancel.is_set() and "agent" in holder:
                holder["agent"].interrupt()

        def smol_check(final_answer: Any, memory: Any, agent: Any = None) -> bool:
            # o passo final ainda nao passou pelo callback: inclui suas observacoes
            try:
                check(final_answer, seen)
                if on_event:
                    on_event(RunEvent("check", {"ok": True}))
            except Exception as exc:
                if on_event:
                    on_event(RunEvent("check", {"ok": False, "error": str(exc)}))
                raise
            return True

        model = _ObservedModel(self.model, on_event, cancel) if (on_event or cancel) else self.model
        agent = CodeAgent(tools=[to_smol_tool(t, on_event, cancel) for t in tools], model=model,
                          instructions=instructions, additional_authorized_imports=AUTHORIZED_IMPORTS,
                          max_steps=max_steps, final_answer_checks=[smol_check], step_callbacks=[on_step],
                          verbosity_level=self.verbosity, executor=executor)
        holder["agent"] = agent
        try:
            raw = agent.run(task)
        except Exception as exc:
            if cancel is not None and cancel.is_set():
                raise OperationCancelled("cancelado pelo usuario") from exc
            raise
        finally:
            if executor is not None:
                executor.cleanup()
        steps = [_step_dict(s) for s in agent.memory.steps if isinstance(s, ActionStep)]
        reached = bool(steps) and steps[-1].get("error") is not None and "max steps" in str(steps[-1]["error"]).lower()
        usage = {"input": 0, "output": 0}
        for s in agent.memory.steps:
            tu = getattr(s, "token_usage", None)
            if tu:
                usage["input"] += tu.input_tokens or 0
                usage["output"] += tu.output_tokens or 0
        return EngineOutput(raw=raw, steps=steps, observations=list(seen), reached_limit=reached,
                            token_usage=usage)


def _step_dict(s: ActionStep) -> dict:
    return {"step": s.step_number, "model_output": s.model_output, "code": s.code_action,
            "observations": (s.observations or "")[:6000], "error": str(s.error) if s.error else None,
            "seconds": round((s.timing.end_time or s.timing.start_time) - s.timing.start_time, 2)
            if s.timing and s.timing.start_time else None}
