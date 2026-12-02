"""Adaptadores de modelo para o motor de agentes (smolagents).

`OllamaModel` usa a API nativa /api/chat do Ollama (e nao a compativel com OpenAI) porque so
ela aceita `options.num_ctx`. Com o endpoint OpenAI o Ollama usa a janela padrao e descarta o
inicio do prompt sem erro -- uma causa plausivel de respostas que "ignoram" as evidencias.

`ScriptedModel` devolve respostas pre-escritas: serve APENAS para testar a mecanica do laco
(ferramentas, sandbox, validacao). Nao mede inteligencia.
"""
from __future__ import annotations

import logging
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
        r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        if r.status_code == 400 and "think" in r.text:
            payload.pop("think")  # modelo sem suporte a "think"
            r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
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
