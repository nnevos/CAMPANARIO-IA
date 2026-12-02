"""Implementacao do ReasoningEngine com smolagents.CodeAgent (Apache-2.0).

Unico modulo que importa smolagents para o laco. Trocar de motor = escrever outro modulo com o mesmo `run`.
O codigo do modelo roda em SubprocessExecutor (processo separado); ferramentas rodam aqui, no pai.
"""
from __future__ import annotations

from typing import Any

from smolagents import CodeAgent, Tool
from smolagents.memory import ActionStep
from smolagents.models import Model

from ..core.contracts import AnswerCheck, EngineOutput, EventSink, RunEvent, ToolSpec
from ..sandbox.executor import SubprocessExecutor

AUTHORIZED_IMPORTS = ["pandas", "re", "math", "statistics", "collections", "itertools", "json",
                      "unicodedata", "fractions", "decimal", "datetime"]


def to_smol_tool(spec: ToolSpec, on_event: EventSink | None) -> Tool:
    class _T(Tool):
        name = spec.name
        description = spec.description
        inputs = spec.params
        output_type = spec.output_type
        skip_forward_signature_validation = True

        def forward(self, *args, **kwargs):
            names = list(spec.params)
            kwargs.update({names[i]: a for i, a in enumerate(args)})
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
            on_event: EventSink | None = None, max_steps: int = 12) -> EngineOutput:
        observations: list[str] = []
        executor = SubprocessExecutor(AUTHORIZED_IMPORTS, timeout_seconds=self.sandbox_timeout,
                                      memory_mb=self.sandbox_memory_mb) if self.use_subprocess else None
        seen = executor.history if executor is not None else observations

        def on_step(step: Any, agent: Any = None) -> None:
            if isinstance(step, ActionStep):
                if executor is None and step.observations and not step.error:
                    observations.append(step.observations)
                if on_event:
                    on_event(RunEvent("step", _step_dict(step)))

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

        agent = CodeAgent(tools=[to_smol_tool(t, on_event) for t in tools], model=self.model,
                          instructions=instructions, additional_authorized_imports=AUTHORIZED_IMPORTS,
                          max_steps=max_steps, final_answer_checks=[smol_check], step_callbacks=[on_step],
                          verbosity_level=self.verbosity, executor=executor)
        try:
            raw = agent.run(task)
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
