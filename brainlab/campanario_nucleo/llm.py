"""Clientes de inferencia com tool-calling NATIVO e streaming.

- OllamaBackend (padrao): /api/chat. Para o gpt-oss, o Ollama converte as mensagens e ferramentas para o formato
  harmony do modelo (canais analysis/commentary/final; ferramentas no namespace `functions`). Pontos tratados:
  * nenhuma ferramenta se chama `python` ou `browser`: esses nomes pertencem as ferramentas EMBUTIDAS do harmony
    (codigo cru, nao JSON) e foram a causa provavel dos HTTP 500 no piloto real;
  * `think` aceita "low" | "medium" | "high" no gpt-oss (esforco de raciocinio); nos demais modelos e booleano;
  * o raciocinio das etapas com chamada de ferramenta volta ao modelo no campo `thinking` (o harmony pede que o
    raciocinio do turno atual seja mantido ate a resposta final; o de turnos anteriores e descartado);
  * quando o servidor nao consegue interpretar a chamada de ferramenta, levanta ServerFormatError (o laco tenta
    de novo, com contagem).
- OpenAIBackend: servidores compativeis com OpenAI (llama.cpp `llama-server --jinja`, LM Studio, vLLM).
"""
from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

Delta = Callable[[str, str], None]          # (tipo: "thinking" | "text", trecho)


class LLMError(RuntimeError):
    pass


class ServerFormatError(LLMError):
    """O servidor rejeitou a geracao por formato invalido de chamada de ferramenta."""


class Cancelled(Exception):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    done_reason: str = ""


def _args(a) -> dict:
    if isinstance(a, dict):
        return a
    if isinstance(a, str):
        try:
            v = json.loads(a or "{}")
            return v if isinstance(v, dict) else {"valor": v}
        except ValueError:
            return {"_json_invalido": a}
    return {}


def _error(status: int, body: str) -> LLMError:
    low = body.lower()
    # Fase 0: o Qwen 3.5 escreve as chamadas de ferramenta em XML; o parser do Ollama devolve "XML syntax error ...
    # unexpected EOF" (indep4, 10/12: a fala da Morgana ficou vazia, status error). E formato da chamada, nao falha
    # do servidor: entra na mesma nova tentativa orientada.
    if "tool call" in low or "parsing tool" in low or "xml syntax error" in low:
        return ServerFormatError(f"HTTP {status}: {body[:500]}")
    return LLMError(f"HTTP {status}: {body[:500]}")


def _keep_alive(v):
    """Ollama aceita duracao ("10m") ou segundos (numero; negativo = sempre carregado)."""
    if v is None or str(v).strip() == "":
        return None
    t = str(v).strip()
    try:
        return int(t)
    except ValueError:
        return t


def is_gpt_oss(model: str) -> bool:
    return "gpt-oss" in (model or "").lower()


class OllamaBackend:
    kind = "ollama"

    def __init__(self, model: str, url: str = "http://127.0.0.1:11434", num_ctx: int = 32768,
                 reasoning: str = "medio", temperature: float | None = None, timeout: float = 900.0,
                 keep_alive: str | int | None = None):
        self.model, self.url, self.num_ctx = model, url.rstrip("/"), num_ctx
        self.reasoning, self.temperature, self.timeout = reasoning, temperature, timeout
        self.keep_alive = _keep_alive(keep_alive)
        self._no_think = False   # o modelo recusou o parametro think (nao suporta raciocinio)

    # ---------------------------------------------------------------- utilidades
    def ping(self) -> str | None:
        try:
            r = httpx.get(f"{self.url}/api/version", timeout=3)
            return r.json().get("version", "?") if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return None

    def models(self) -> list[str]:
        r = httpx.get(f"{self.url}/api/tags", timeout=10)
        r.raise_for_status()
        return sorted(m["name"] for m in r.json().get("models", []))

    def has_model(self) -> bool:
        try:
            names = self.models()
        except httpx.HTTPError:
            return False
        base = self.model if ":" in self.model else self.model + ":latest"
        return self.model in names or base in names

    def _think(self):
        if self._no_think:
            return None
        level = {"baixo": "low", "medio": "medium", "alto": "high"}.get(self.reasoning)
        if is_gpt_oss(self.model):
            return level or "medium"          # o gpt-oss sempre raciocina; o nivel controla o esforco
        # Demais modelos (Qwen etc.): raciocinio e liga/desliga, sem nivel de esforco. "baixo" (chamadas auxiliares,
        # estudo de documento) desliga: ligado, o Qwen raciocina sem limite e uma unidade de estudo levava 2-4 min.
        if self.reasoning in ("desligado", "baixo"):
            return False
        return True if level else None

    # ---------------------------------------------------------------- mensagens
    def assistant_message(self, reply: Reply) -> dict:
        m: dict = {"role": "assistant", "content": reply.content}
        if reply.thinking:
            m["thinking"] = reply.thinking
        if reply.tool_calls:
            m["tool_calls"] = [{"function": {"name": c.name, "arguments": c.arguments}} for c in reply.tool_calls]
        return m

    def tool_message(self, call: ToolCall, result: str) -> dict:
        return {"role": "tool", "content": result, "tool_name": call.name}

    # ---------------------------------------------------------------- inferencia
    def chat(self, messages: list[dict], tools: list[dict] | None = None, on_delta: Delta | None = None,
             cancel=None, formato: dict | None = None, max_saida: int | None = None) -> Reply:
        payload: dict = {"model": self.model, "messages": messages, "stream": True,
                         "options": {"num_ctx": self.num_ctx}}
        if self.keep_alive is not None:      # quanto tempo o modelo fica carregado (perfil rapido x especialista)
            payload["keep_alive"] = self.keep_alive
        if formato:                          # M17: saida estruturada (JSON Schema) para chamadas auxiliares do motor v4
            payload["format"] = formato
        if max_saida:                        # rc10: teto de saida (JSON que se repete gerou 81920 tokens em 15 min)
            payload["options"]["num_predict"] = int(max_saida)
        if self.temperature is not None:
            payload["options"]["temperature"] = self.temperature
        if getattr(self, "seed", None) is not None:      # so a validacao repetivel define (M16.8); o produto nao
            payload["options"]["seed"] = self.seed
        if tools:
            payload["tools"] = tools
        think = self._think()
        if think is not None:
            payload["think"] = think
        t0 = time.monotonic()
        rep = Reply()
        try:
            with httpx.stream("POST", f"{self.url}/api/chat", json=payload,
                              timeout=httpx.Timeout(self.timeout, connect=10)) as r:
                if r.status_code >= 400:
                    body = r.read().decode("utf-8", "replace")
                    if "does not support thinking" in body and "think" in payload:
                        self._no_think = True
                        return self.chat(messages, tools, on_delta, cancel, formato)
                    if "does not support tools" in body:
                        raise LLMError(f"O modelo {self.model} nao suporta ferramentas no Ollama. Escolha outro "
                                       "modelo nas configuracoes (ex.: gpt-oss:20b, qwen3).")
                    raise _error(r.status_code, body)
                for line in r.iter_lines():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    if d.get("error"):
                        raise _error(500, str(d["error"]))
                    msg = d.get("message") or {}
                    if msg.get("thinking"):
                        rep.thinking += msg["thinking"]
                        if on_delta:
                            on_delta("thinking", msg["thinking"])
                    if msg.get("content"):
                        rep.content += msg["content"]
                        if on_delta:
                            on_delta("text", msg["content"])
                    for c in msg.get("tool_calls") or []:
                        fn = c.get("function") or {}
                        rep.tool_calls.append(ToolCall(c.get("id") or uuid.uuid4().hex[:8], fn.get("name", ""),
                                                       _args(fn.get("arguments"))))
                    if d.get("done"):
                        rep.tokens_in = d.get("prompt_eval_count", 0) or 0
                        rep.tokens_out = d.get("eval_count", 0) or 0
                        rep.done_reason = d.get("done_reason", "")
        except httpx.ConnectError as exc:
            raise LLMError(f"Nao foi possivel conectar ao Ollama em {self.url}. Ele esta aberto?") from exc
        except httpx.ReadTimeout as exc:
            raise LLMError(f"O modelo nao respondeu em {self.timeout:.0f}s.") from exc
        rep.seconds = time.monotonic() - t0
        return rep


class OpenAIBackend:
    kind = "openai"

    def __init__(self, model: str, url: str = "http://127.0.0.1:8080", temperature: float | None = None,
                 reasoning: str = "medio", timeout: float = 900.0, api_key: str = "local", num_ctx: int = 32768):
        self.model, self.url, self.temperature = model, url.rstrip("/"), temperature
        self.reasoning, self.timeout, self.api_key, self.num_ctx = reasoning, timeout, api_key, num_ctx

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"}

    def ping(self) -> str | None:
        try:
            r = httpx.get(f"{self.url}/v1/models", timeout=3, headers=self._h())
            return "openai" if r.status_code == 200 else None
        except httpx.HTTPError:
            return None

    def models(self) -> list[str]:
        r = httpx.get(f"{self.url}/v1/models", timeout=10, headers=self._h())
        r.raise_for_status()
        return sorted(m["id"] for m in r.json().get("data", []))

    def has_model(self) -> bool:
        try:
            names = self.models()
        except httpx.HTTPError:
            return False
        return not names or self.model in names or len(names) == 1   # llama-server serve um modelo so

    def assistant_message(self, reply: Reply) -> dict:
        m: dict = {"role": "assistant", "content": reply.content or ""}
        if reply.thinking:
            m["reasoning_content"] = reply.thinking
        if reply.tool_calls:
            m["tool_calls"] = [{"id": c.id, "type": "function",
                                "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)}}
                               for c in reply.tool_calls]
        return m

    def tool_message(self, call: ToolCall, result: str) -> dict:
        return {"role": "tool", "tool_call_id": call.id, "content": result}

    def chat(self, messages: list[dict], tools: list[dict] | None = None, on_delta: Delta | None = None,
             cancel=None, formato: dict | None = None, max_saida: int | None = None) -> Reply:
        msgs = [{k: v for k, v in m.items() if k not in ("thinking", "tool_name")} for m in messages]
        payload: dict = {"model": self.model, "messages": msgs, "stream": True,
                         "stream_options": {"include_usage": True}}
        if formato:                          # M17: saida estruturada (servidores compativeis com json_schema)
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "saida", "schema": formato}}
        if max_saida:
            payload["max_tokens"] = int(max_saida)
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if getattr(self, "seed", None) is not None:
            payload["seed"] = self.seed
        if is_gpt_oss(self.model):
            payload["reasoning_effort"] = {"baixo": "low", "alto": "high"}.get(self.reasoning, "medium")
        if tools:
            payload["tools"] = tools
        t0 = time.monotonic()
        rep, parts = Reply(), {}
        try:
            with httpx.stream("POST", f"{self.url}/v1/chat/completions", json=payload, headers=self._h(),
                              timeout=httpx.Timeout(self.timeout, connect=10)) as r:
                if r.status_code >= 400:
                    raise _error(r.status_code, r.read().decode("utf-8", "replace"))
                for line in r.iter_lines():
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    d = json.loads(data)
                    if d.get("error"):
                        raise _error(500, json.dumps(d["error"]))
                    if d.get("usage"):
                        rep.tokens_in = d["usage"].get("prompt_tokens", 0) or 0
                        rep.tokens_out = d["usage"].get("completion_tokens", 0) or 0
                    for ch in d.get("choices") or []:
                        delta = ch.get("delta") or {}
                        th = delta.get("reasoning_content") or delta.get("reasoning")
                        if th:
                            rep.thinking += th
                            if on_delta:
                                on_delta("thinking", th)
                        if delta.get("content"):
                            rep.content += delta["content"]
                            if on_delta:
                                on_delta("text", delta["content"])
                        for tc in delta.get("tool_calls") or []:
                            p = parts.setdefault(tc.get("index", 0), {"id": "", "name": "", "args": ""})
                            p["id"] = tc.get("id") or p["id"]
                            fn = tc.get("function") or {}
                            p["name"] += fn.get("name") or ""
                            p["args"] += fn.get("arguments") or ""
                        if ch.get("finish_reason"):
                            rep.done_reason = ch["finish_reason"]
        except httpx.ConnectError as exc:
            raise LLMError(f"Nao foi possivel conectar ao servidor em {self.url}.") from exc
        rep.tool_calls = [ToolCall(p["id"] or uuid.uuid4().hex[:8], p["name"], _args(p["args"]))
                          for _, p in sorted(parts.items())]
        rep.seconds = time.monotonic() - t0
        return rep


def make_backend(settings) -> OllamaBackend | OpenAIBackend:
    if settings.backend == "openai":
        return OpenAIBackend(settings.model, settings.url or "http://127.0.0.1:8080", settings.temperature,
                             settings.reasoning, num_ctx=settings.num_ctx)
    return OllamaBackend(settings.model, settings.url or "http://127.0.0.1:11434", settings.num_ctx,
                         settings.reasoning, settings.temperature, keep_alive=getattr(settings, "keep_alive", None))
