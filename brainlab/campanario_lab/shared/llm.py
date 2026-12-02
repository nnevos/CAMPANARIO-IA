"""Adaptadores de modelo para o motor de agentes (smolagents).

`OllamaModel` usa a API nativa /api/chat do Ollama (e nao a compativel com OpenAI) porque so
ela aceita `options.num_ctx`. Com o endpoint OpenAI o Ollama usa a janela padrao e descarta o
inicio do prompt sem erro -- uma causa plausivel de respostas que "ignoram" as evidencias.

`ScriptedModel` devolve respostas pre-escritas: serve APENAS para testar a mecanica do laco
(ferramentas, sandbox, validacao). Nao mede inteligencia.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Sequence

import httpx
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage

log = logging.getLogger(__name__)


class OllamaModel(Model):
    def __init__(self, model_id: str, base_url: str, num_ctx: int = 16384,
                 temperature: float = 0.2, timeout: float = 600.0, **kwargs):
        super().__init__(flatten_messages_as_text=True, model_id=model_id, **kwargs)
        self.base_url = base_url.rstrip("/")
        self.num_ctx = num_ctx
        self.temperature = temperature
        self.timeout = timeout
        # ganchos opcionais (preenchidos pelo motor durante uma chamada): com eles a resposta vem em streaming,
        # o que permite mostrar tokens gerados e cancelar no meio da geracao.
        self.cancel = None
        self.on_progress = None

    def _post(self, payload: dict) -> dict:
        r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        if r.status_code == 400 and "think" in r.text:
            payload.pop("think")  # modelo sem suporte a "think"
            r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def _stream(self, payload: dict) -> dict:
        from ..core.contracts import OperationCancelled

        payload = {**payload, "stream": True}
        timeout = httpx.Timeout(self.timeout, connect=10.0)
        for attempt in range(2):
            parts: list[str] = []
            final: dict = {}
            with httpx.stream("POST", f"{self.base_url}/api/chat", json=payload, timeout=timeout) as r:
                if r.status_code == 400 and attempt == 0:
                    body = r.read().decode(errors="replace")
                    if "think" in body:
                        payload.pop("think", None)
                        continue
                    raise httpx.HTTPStatusError(body, request=r.request, response=r)
                r.raise_for_status()
                last = time.monotonic()
                for line in r.iter_lines():
                    if self.cancel is not None and self.cancel.is_set():
                        raise OperationCancelled("geracao cancelada pelo usuario")
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise RuntimeError(f"Ollama: {chunk['error']}")
                    parts.append(chunk.get("message", {}).get("content", ""))
                    if chunk.get("done"):
                        final = chunk
                        break
                    if self.on_progress and time.monotonic() - last > 1.0:
                        last = time.monotonic()
                        self.on_progress(len(parts))
            final.setdefault("message", {})["content"] = "".join(parts)
            return final
        raise RuntimeError("Ollama recusou a requisicao")

    def generate(self, messages, stop_sequences=None, response_format=None,
                 tools_to_call_from=None, **kwargs) -> ChatMessage:
        prepared = self._prepare_completion_kwargs(
            messages=messages, stop_sequences=stop_sequences,
            custom_role_conversions={"tool-call": "assistant", "tool-response": "user"})
        msgs = [{"role": m["role"], "content": m["content"] if isinstance(m["content"], str)
                 else "\n".join(p.get("text", "") for p in m["content"])}
                for m in prepared["messages"]]
        payload = {
            "model": self.model_id, "messages": msgs, "stream": False,
            # think=False: o raciocinio acontece no laco Thought/Code; evita gastar a janela.
            "think": False,
            "options": {"num_ctx": self.num_ctx, "temperature": self.temperature,
                        **({"stop": list(stop_sequences)} if stop_sequences else {})},
        }
        data = self._stream(payload) if (self.cancel is not None or self.on_progress) else self._post(payload)
        prompt_tokens = int(data.get("prompt_eval_count") or 0)
        if prompt_tokens >= self.num_ctx * 0.95:
            log.warning("prompt perto/acima de num_ctx (%d/%d): risco de truncamento",
                        prompt_tokens, self.num_ctx)
        content = data.get("message", {}).get("content", "")
        return ChatMessage(role=MessageRole.ASSISTANT, content=content, raw=data,
                           token_usage=TokenUsage(input_tokens=prompt_tokens,
                                                  output_tokens=int(data.get("eval_count") or 0)))


class ScriptedModel(Model):
    """Responde com uma sequencia fixa de mensagens (testes de mecanica)."""

    def __init__(self, replies: Sequence[str]):
        super().__init__(model_id="scripted")
        self.replies = list(replies)
        self.calls: list[list] = []

    def generate(self, messages, stop_sequences=None, response_format=None,
                 tools_to_call_from=None, **kwargs) -> ChatMessage:
        self.calls.append(messages)
        if not self.replies:
            raise RuntimeError("ScriptedModel sem respostas restantes")
        return ChatMessage(role=MessageRole.ASSISTANT, content=self.replies.pop(0),
                           token_usage=TokenUsage(input_tokens=0, output_tokens=0))


def ollama_available(base_url: str) -> bool:
    try:
        return httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def ollama_embed(base_url: str, model: str, texts: list[str]) -> list[list[float]]:
    r = httpx.post(f"{base_url.rstrip('/')}/api/embed", json={"model": model, "input": texts},
                   timeout=300)
    r.raise_for_status()
    return r.json()["embeddings"]
