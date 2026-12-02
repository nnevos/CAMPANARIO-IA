"""Implementacao do ReasoningEngine com smolagents.CodeAgent (Apache-2.0).

Unico modulo que importa smolagents para o laco. Trocar de motor = escrever outro modulo com o mesmo `run`.
O codigo do modelo roda em SubprocessExecutor (processo separado); ferramentas rodam aqui, no pai.

Sessao 5 (causas confirmadas nos registros reais do Windows):
- o prompt crescia ate o limite da janela (16.296 de 16.384 tokens): o Ollama corta o INICIO do prompt (instrucoes
  e formato da resposta) e a geracao parava no limite -> codigo cortado ("'(' was never closed") e respostas
  truncadas. Agora cada chamada passa por um ajuste de contexto (`_ObservedModel.fit`) que compacta observacoes
  antigas para manter uma reserva para a resposta, e o consumo por chamada e registrado.
- no limite de passos o smolagents pedia uma resposta LIVRE (`provide_final_answer`), sem o formato verificavel.
  Agora a conclusao e uma sintese estruturada (`_finalize`) com a memoria de trabalho, executada pelo mesmo
  executor e verificada pela mesma regra; resposta parcial e permitida, invencao nao.
- um monitor neutro (contrato RunMonitor) anota cada passo com sinais de processo (estagnacao, repeticao, erro,
  orcamento) e pode pedir a sintese antecipada.
"""
from __future__ import annotations

import re
import time
from typing import Any

from smolagents import CodeAgent, Tool
from smolagents.memory import ActionStep
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage
from smolagents.utils import parse_code_blobs

from ..core.contracts import (AnswerCheck, CancelToken, EngineOutput, EventSink, OperationCancelled, RunEvent,
                              RunMonitor, ToolSpec)
from ..sandbox.executor import SubprocessExecutor

AUTHORIZED_IMPORTS = ["pandas", "re", "math", "statistics", "collections", "itertools", "json",
                      "unicodedata", "fractions", "decimal", "datetime", "random"]
_IDS = re.compile(r"\b(?:d\d+:c\d+|t\d+)\b")   # ids de evidencia (mecanico: preservar referencias citaveis)


def _text_of(m: ChatMessage) -> str:
    c = m.content
    if isinstance(c, str):
        return c
    return "\n".join(p.get("text", "") for p in (c or []) if isinstance(p, dict))


def _with_text(m: ChatMessage, text: str) -> ChatMessage:
    return ChatMessage(role=m.role, content=[{"type": "text", "text": text}])


def _digest(text: str, keep: int) -> str:
    if len(text) <= keep + 200:
        return text
    ids = list(dict.fromkeys(_IDS.findall(text)))[:30]
    return (text[:keep] + f"\n[... observacao compactada para caber na janela de contexto ({len(text)} caracteres)."
            + (f" Ids vistos aqui (continuam citaveis; releia com read_context/load_table): {', '.join(ids)}" if ids
               else "") + "]")


class _ObservedModel(Model):
    """Delegacao ao modelo real que (1) emite inicio/tokens/fim de cada chamada, (2) respeita cancelamento e
    (3) ajusta as mensagens a janela de contexto, reservando espaco para a resposta. Nao altera o conteudo das
    mensagens recentes nem as instrucoes; so resume observacoes antigas quando necessario."""

    def __init__(self, inner: Model, on_event: EventSink | None, cancel: CancelToken | None,
                 window: int | None = None, reserve: int = 2048):
        super().__init__(model_id=getattr(inner, "model_id", None))
        self.inner, self.on_event, self.cancel = inner, on_event, cancel
        self.window = window or getattr(inner, "num_ctx", None)
        self.reserve = min(reserve, int(self.window * 0.25)) if self.window else reserve
        self.calls = 0
        self.chars_per_token = 3.2          # calibrado a cada resposta (prompt_eval_count real)
        self.last_prompt_tokens = 0
        self.usage: list[tuple[int, int]] = []
        self.compactions = 0
        self.truncated_calls = 0

    # ---------------------------------------------------------------- janela de contexto
    def _est(self, msgs: list[ChatMessage]) -> int:
        return int(sum(len(_text_of(m)) for m in msgs) / self.chars_per_token)

    def fit(self, messages: list[ChatMessage]) -> tuple[list[ChatMessage], int, int]:
        """Devolve (mensagens, tokens estimados, observacoes compactadas)."""
        msgs = list(messages)
        est = self._est(msgs)
        if not self.window:
            return msgs, est, 0
        target = int((self.window - self.reserve) * 0.92)
        if est <= target:
            return msgs, est, 0
        obs = [i for i, m in enumerate(msgs) if m.role == MessageRole.TOOL_RESPONSE]
        olds, recent = obs[:-2], obs[-2:]
        changed = 0
        for keep, pool in ((400, olds), (160, olds), (1500, recent), (600, recent)):
            for i in pool:
                if est <= target:
                    break
                t = _text_of(msgs[i])
                d = _digest(t, keep)
                if len(d) < len(t):
                    msgs[i] = _with_text(msgs[i], d)
                    est = self._est(msgs)
                    changed += 1
        if est > target:   # ultimo recurso: pensamentos antigos do modelo (o codigo fica no inicio do texto)
            for i, m in enumerate(msgs[:-3]):
                if m.role == MessageRole.ASSISTANT and est > target:
                    t = _text_of(m)
                    if len(t) > 900:
                        msgs[i] = _with_text(m, t[:900] + "\n[... compactado]")
                        est = self._est(msgs)
                        changed += 1
        return msgs, est, changed

    # ---------------------------------------------------------------- chamada
    def generate(self, messages, stop_sequences=None, response_format=None, tools_to_call_from=None, **kw):
        if self.cancel is not None and self.cancel.is_set():
            raise OperationCancelled("cancelado pelo usuario")
        self.calls += 1
        msgs, est, changed = self.fit(messages)
        self.compactions += changed
        t0 = time.time()
        if self.on_event:
            self.on_event(RunEvent("model", {"phase": "start", "call": self.calls, "estimated_tokens": est,
                                             "window": self.window, "compacted": changed,
                                             "model": getattr(self.inner, "model_id", None)}))
        hooks = hasattr(self.inner, "cancel")
        if hooks:   # modelos que aceitam ganchos (OllamaModel): streaming cancelavel com contagem de tokens
            self.inner.cancel = self.cancel
            self.inner.on_progress = (lambda n: self.on_event(RunEvent("model", {"phase": "tokens", "tokens": n}))
                                      ) if self.on_event else None
        try:
            msg = self.inner.generate(msgs, stop_sequences=stop_sequences, response_format=response_format,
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
        tin = int(getattr(tu, "input_tokens", 0) or 0) if tu else 0
        tout = int(getattr(tu, "output_tokens", 0) or 0) if tu else 0
        self.usage.append((tin, tout))
        truncated = False
        if tin:
            self.last_prompt_tokens = tin
            chars = sum(len(_text_of(m)) for m in msgs)
            self.chars_per_token = max(2.0, min(5.0, chars / tin))
            if self.window and tin + tout >= self.window - 8:
                truncated = True           # o Ollama cortou o prompt ou a geracao parou no limite da janela
                self.truncated_calls += 1
        if self.on_event:
            self.on_event(RunEvent("model", {"phase": "end", "seconds": round(time.time() - t0, 2),
                                             "tokens_in": tin, "tokens_out": tout, "window": self.window,
                                             "truncated": truncated}))
        return msg

    def report(self) -> dict:
        return {"window": self.window, "reserve": self.reserve, "calls": len(self.usage),
                "per_call": self.usage, "peak_prompt_tokens": max([u[0] for u in self.usage] or [0]),
                "input_tokens_total": sum(u[0] for u in self.usage),
                "output_tokens_total": sum(u[1] for u in self.usage),
                "compactions": self.compactions, "truncated_calls": self.truncated_calls}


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


class _Agent(CodeAgent):
    """CodeAgent cuja conclusao no limite de passos e a sintese estruturada do motor, nao texto livre."""

    finalizer = None

    def _handle_max_steps_reached(self, task: str) -> Any:
        if self.finalizer is None:
            return super()._handle_max_steps_reached(task)
        return self.finalizer("max_steps")


FINALIZE_NOTE = """
CONCLUSAO DA INVESTIGACAO ({reason}). Nao ha mais passos de investigacao. Com base SOMENTE no que ja foi obtido
(memoria de trabalho abaixo), escreva UM unico bloco de codigo que chama final_answer(...) no formato exigido acima.
- Use apenas ids que aparecem na memoria de trabalho. Nao chame outras ferramentas.
- Se a investigacao nao terminou, entregue uma resposta PARCIAL util: o que foi encontrado (com fontes), o que nao
  foi (claims "unknown" dizendo o que foi procurado) e as lacunas em "gaps". Nao invente para completar.
- Valores calculados so como "computed" se aparecem nas saidas de codigo abaixo; senao use "inferred" ou "unknown".
- Se houver PLANO DA TAREFA na memoria, preencha "coverage" com um item por requisito (done | partial | not_found |
  pending): o que ficou pendente fica explicito para o usuario poder pedir a continuacao.
- Secoes ja gravadas com write_section sao anexadas automaticamente: nao as repita em "answer".
"""


class SmolagentsEngine:
    name = "smolagents-code"

    def __init__(self, model: Model, sandbox_timeout: float = 30.0, sandbox_memory_mb: int = 2048,
                 verbosity: int = 0, use_subprocess: bool = True, context_window: int | None = None,
                 output_reserve: int = 2048, max_output_chars: int = 4000):
        self.model = model
        self.sandbox_timeout, self.sandbox_memory_mb = sandbox_timeout, sandbox_memory_mb
        self.verbosity, self.use_subprocess = verbosity, use_subprocess
        self.context_window, self.output_reserve = context_window, output_reserve
        self.max_output_chars = max_output_chars

    def run(self, task: str, instructions: str, tools: list[ToolSpec], check: AnswerCheck,
            on_event: EventSink | None = None, max_steps: int = 12,
            cancel: CancelToken | None = None, monitor: RunMonitor | None = None) -> EngineOutput:
        observations: list[str] = []
        executor = SubprocessExecutor(AUTHORIZED_IMPORTS, timeout_seconds=self.sandbox_timeout,
                                      memory_mb=self.sandbox_memory_mb,
                                      max_output_chars=self.max_output_chars) if self.use_subprocess else None
        if executor is not None:
            executor.cancel = cancel
            if on_event:
                executor.on_event = lambda kind, data: on_event(RunEvent(kind, data))
        seen = executor.history if executor is not None else observations
        model = _ObservedModel(self.model, on_event, cancel, self.context_window, self.output_reserve)
        state: dict[str, Any] = {"finalize": None}

        def on_step(step: Any, agent: Any = None) -> None:
            if not isinstance(step, ActionStep):
                return
            if executor is None and step.observations and not step.error:
                observations.append(step.observations)
            if monitor is not None and not getattr(step, "is_final_answer", False):
                advice = monitor.after_step({
                    "step": step.step_number, "max_steps": max_steps, "error": str(step.error) if step.error else None,
                    "observations": step.observations or "", "code": step.code_action,
                    "variables": executor.names if executor is not None else [],
                    "prompt_tokens": model.last_prompt_tokens, "context_window": model.window})
                if advice.note:
                    step.observations = ((step.observations or "") + "\n" + advice.note).strip()
                if advice.note or advice.finalize:
                    if on_event:
                        on_event(RunEvent("monitor", {"note": advice.note, "finalize": advice.finalize,
                                                      "reason": advice.reason}))
                if advice.finalize and "agent" in state:
                    state["finalize"] = advice.reason or "monitor"
                    state["agent"].interrupt()
            if on_event:
                on_event(RunEvent("step", _step_dict(step)))
            if cancel is not None and cancel.is_set() and "agent" in state:
                state["agent"].interrupt()

        def smol_check(final_answer: Any, memory: Any, agent: Any = None) -> bool:
            try:
                check(final_answer, seen)
                if on_event:
                    on_event(RunEvent("check", {"ok": True}))
            except Exception as exc:
                if on_event:
                    on_event(RunEvent("check", {"ok": False, "error": str(exc)}))
                raise
            return True

        agent = _Agent(tools=[to_smol_tool(t, on_event, cancel) for t in tools], model=model,
                       instructions=instructions, additional_authorized_imports=AUTHORIZED_IMPORTS,
                       max_steps=max_steps, final_answer_checks=[smol_check], step_callbacks=[on_step],
                       verbosity_level=self.verbosity, executor=executor)
        state["agent"] = agent

        def finalize(reason: str) -> Any:
            state["finalize"] = reason
            return self._finalize(agent, model, executor, task, instructions, reason, check, seen, monitor,
                                  on_event, cancel)
        agent.finalizer = finalize
        try:
            try:
                raw = agent.run(task)
            except Exception as exc:
                if cancel is not None and cancel.is_set():
                    raise OperationCancelled("cancelado pelo usuario") from exc
                if state["finalize"] and "interrupt" in str(exc).lower():
                    raw = finalize(state["finalize"])
                else:
                    raise
        finally:
            if executor is not None:
                executor.cleanup()
        steps = [_step_dict(s) for s in agent.memory.steps if isinstance(s, ActionStep)]
        rep = model.report()
        return EngineOutput(raw=raw, steps=steps, observations=list(seen), reached_limit=bool(state["finalize"]),
                            token_usage={"input": rep["input_tokens_total"], "output": rep["output_tokens_total"]},
                            finalization=state["finalize"], context=rep)

    # ---------------------------------------------------------------- sintese final estruturada
    def _finalize(self, agent, model: _ObservedModel, executor, task: str, instructions: str, reason: str,
                  check: AnswerCheck, seen: list[str], monitor: RunMonitor | None, on_event: EventSink | None,
                  cancel: CancelToken | None) -> Any:
        if cancel is not None and cancel.is_set():
            raise OperationCancelled("cancelado pelo usuario")
        if on_event:
            on_event(RunEvent("finalize", {"reason": reason}))
        memory = monitor.working_memory() if monitor is not None else ""
        recent = [s for s in agent.memory.steps if isinstance(s, ActionStep) and s.observations][-2:]
        recent_txt = "\n---\n".join(_digest(s.observations, 1500) for s in recent)
        system = instructions + "\n" + FINALIZE_NOTE.format(reason=reason)
        user = (f"TAREFA: {task}\n\nMEMORIA DE TRABALHO:\n{memory}\n\nOBSERVACOES RECENTES:\n{recent_txt}\n\n"
                f"Escreva agora o bloco {agent.code_block_tags[0]} ... {agent.code_block_tags[1]} com final_answer.")
        feedback = ""
        last_text, raw = "", None
        for _attempt in range(2):
            msgs = [ChatMessage(role=MessageRole.SYSTEM, content=[{"type": "text", "text": system}]),
                    ChatMessage(role=MessageRole.USER, content=[{"type": "text", "text": user + feedback}])]
            try:
                out = model.generate(msgs)
            except OperationCancelled:
                raise
            except Exception as exc:   # modelo indisponivel: devolve o que houver (o cerebro marca como nao verificado)
                if on_event:
                    on_event(RunEvent("finalize", {"reason": reason, "error": str(exc)[:300]}))
                return raw if raw is not None else (last_text or None)
            last_text = out.content if isinstance(out.content, str) else _text_of(out)
            try:
                code = parse_code_blobs(last_text, agent.code_block_tags)
                res = executor(code) if executor is not None else None
                if res is None or not res.is_final_answer:
                    raise ValueError("o bloco nao chamou final_answer")
                raw = res.output
            except Exception as exc:
                feedback = f"\n\nTENTATIVA ANTERIOR FALHOU: {str(exc)[:500]}\nCorrija e escreva o bloco de novo."
                continue
            try:
                check(raw, seen)
                if on_event:
                    on_event(RunEvent("check", {"ok": True, "phase": "finalize"}))
                return raw
            except Exception as exc:
                if on_event:
                    on_event(RunEvent("check", {"ok": False, "error": str(exc), "phase": "finalize"}))
                feedback = (f"\n\nA VERIFICACAO REJEITOU:\n{str(exc)[:1500]}\nCorrija apenas essas afirmacoes "
                            "(tipo, fonte ou trecho) e escreva o bloco de novo.")
        if on_event:   # agente pode ter devolvido algo nao verificavel; o cerebro marca e explica
            on_event(RunEvent("info", {"msg": "sintese final sem aprovacao da verificacao"}))
        return raw if raw is not None else last_text


def _step_dict(s: ActionStep) -> dict:
    return {"step": s.step_number, "model_output": s.model_output, "code": s.code_action,
            "observations": (s.observations or "")[:6000], "error": str(s.error) if s.error else None,
            "tokens_in": getattr(s.token_usage, "input_tokens", None) if s.token_usage else None,
            "seconds": round((s.timing.end_time or s.timing.start_time) - s.timing.start_time, 2)
            if s.timing and s.timing.start_time else None}


__all__ = ["AUTHORIZED_IMPORTS", "SmolagentsEngine", "TokenUsage", "to_smol_tool"]
