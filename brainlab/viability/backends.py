"""Clientes de inferencia com tool-calling NATIVO (o formato em que os modelos atuais foram treinados).

- OllamaBackend: API nativa /api/chat (unica que aceita num_ctx; o endpoint /v1 do Ollama usa a janela padrao).
- OpenAIBackend: qualquer servidor compativel com OpenAI (/v1/chat/completions): llama.cpp `llama-server`,
  LM Studio, vLLM. Permite testar o mesmo modelo fora do Ollama (ex.: MoE com --n-cpu-moe no llama.cpp).
A resposta e normalizada em Reply(content, tool_calls, usage); as mensagens de volta ficam no formato de cada API.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field

import httpx


class ServerFormatError(RuntimeError):
    """O servidor de modelos rejeitou a geracao por formato de chamada de ferramenta invalido."""


def _raise_for(r: httpx.Response) -> None:
    """Como raise_for_status, mas preserva a MENSAGEM do servidor (antes so aparecia 'HTTP 500')."""
    if r.status_code < 400:
        return
    body = (r.text or "")[:600]
    if "tool call" in body.lower() or "parsing tool" in body.lower():
        raise ServerFormatError(f"HTTP {r.status_code}: {body}")
    raise RuntimeError(f"HTTP {r.status_code}: {body}")


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    thinking: str = ""
    raw_message: dict = field(default_factory=dict)


def _args(a) -> dict:
    if isinstance(a, dict):
        return a
    if isinstance(a, str):
        try:
            v = json.loads(a or "{}")
            return v if isinstance(v, dict) else {"value": v}
        except ValueError:
            return {"_invalid_json": a}
    return {}


class OllamaBackend:
    def __init__(self, model: str, url: str = "http://127.0.0.1:11434", num_ctx: int = 32768,
                 temperature: float = 0.2, think: bool | None = None, timeout: float = 600.0):
        self.model, self.url, self.num_ctx = model, url.rstrip("/"), num_ctx
        self.temperature, self.think, self.timeout = temperature, think, timeout

    def installed(self) -> list[str]:
        r = httpx.get(f"{self.url}/api/tags", timeout=10)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        payload = {"model": self.model, "messages": messages, "stream": False,
                   "options": {"num_ctx": self.num_ctx, "temperature": self.temperature}}
        if tools:
            payload["tools"] = tools
        if self.think is not None:
            payload["think"] = self.think
        t0 = time.monotonic()
        r = httpx.post(f"{self.url}/api/chat", json=payload, timeout=self.timeout)
        _raise_for(r)
        d = r.json()
        msg = d.get("message") or {}
        calls = [ToolCall(id=c.get("id") or uuid.uuid4().hex[:8], name=(c.get("function") or {}).get("name", ""),
                          arguments=_args((c.get("function") or {}).get("arguments")))
                 for c in msg.get("tool_calls") or []]
        return Reply(content=msg.get("content") or "", tool_calls=calls, tokens_in=d.get("prompt_eval_count", 0),
                     tokens_out=d.get("eval_count", 0), seconds=time.monotonic() - t0,
                     thinking=msg.get("thinking") or "", raw_message=msg)

    def assistant_message(self, reply: Reply) -> dict:
        m = {"role": "assistant", "content": reply.content}
        if reply.tool_calls:
            m["tool_calls"] = [{"function": {"name": c.name, "arguments": c.arguments}} for c in reply.tool_calls]
        return m

    def tool_message(self, call: ToolCall, result: str) -> dict:
        return {"role": "tool", "content": result, "tool_name": call.name}


class OpenAIBackend:
    def __init__(self, model: str, url: str = "http://127.0.0.1:8080", temperature: float = 0.2,
                 max_tokens: int = 4096, timeout: float = 600.0, api_key: str = "local"):
        self.model, self.url = model, url.rstrip("/")
        self.temperature, self.max_tokens, self.timeout, self.api_key = temperature, max_tokens, timeout, api_key

    def installed(self) -> list[str]:
        r = httpx.get(f"{self.url}/v1/models", timeout=10, headers={"Authorization": f"Bearer {self.api_key}"})
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        payload = {"model": self.model, "messages": messages, "temperature": self.temperature,
                   "max_tokens": self.max_tokens}
        if tools:
            payload["tools"] = tools
        t0 = time.monotonic()
        r = httpx.post(f"{self.url}/v1/chat/completions", json=payload, timeout=self.timeout,
                       headers={"Authorization": f"Bearer {self.api_key}"})
        _raise_for(r)
        d = r.json()
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        calls = [ToolCall(id=c.get("id") or uuid.uuid4().hex[:8], name=(c.get("function") or {}).get("name", ""),
                          arguments=_args((c.get("function") or {}).get("arguments")))
                 for c in msg.get("tool_calls") or []]
        u = d.get("usage") or {}
        return Reply(content=msg.get("content") or "", tool_calls=calls, tokens_in=u.get("prompt_tokens", 0),
                     tokens_out=u.get("completion_tokens", 0), seconds=time.monotonic() - t0,
                     thinking=msg.get("reasoning_content") or "", raw_message=msg)

    def assistant_message(self, reply: Reply) -> dict:
        m: dict = {"role": "assistant", "content": reply.content}
        if reply.tool_calls:
            m["tool_calls"] = [{"id": c.id, "type": "function",
                                "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)}}
                               for c in reply.tool_calls]
        return m

    def tool_message(self, call: ToolCall, result: str) -> dict:
        return {"role": "tool", "tool_call_id": call.id, "content": result}


def make_backend(kind: str, model: str, url: str | None, num_ctx: int, temperature: float,
                 think: bool | None = None):
    if kind == "ollama":
        return OllamaBackend(model, url or "http://127.0.0.1:11434", num_ctx, temperature, think)
    if kind == "openai":
        return OpenAIBackend(model, url or "http://127.0.0.1:8080", temperature)
    raise ValueError(f"backend desconhecido: {kind}")
