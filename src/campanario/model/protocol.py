from enum import StrEnum
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"



@dataclass(frozen=True, slots=True)
class ModelMessage:
    role: MessageRole
    content: str


@dataclass(frozen=True, slots=True)
class ModelRequest:
    model: str
    messages: tuple[ModelMessage, ...]
    # Optional generation hints. Providers that do not support them may ignore them.
    response_format: str | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None
    context_window: int | None = None


@dataclass(frozen=True, slots=True)
class ModelChunk:
    text: str
    done: bool = False


class ModelProviderError(RuntimeError):
    """Base error exposed by model-provider adapters to the Campanario core."""


class ModelUnavailableError(ModelProviderError):
    """The configured model runtime cannot currently be reached."""


class ModelTimeoutError(ModelProviderError):
    """The model runtime exceeded the configured timeout."""


class ModelResponseError(ModelProviderError):
    """The model runtime responded, but the response could not be accepted."""


class ModelProvider(Protocol):
    async def health(self) -> bool: ...
    def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]: ...


class FakeModelProvider:
    def __init__(self, response: str = "Olá do Campanario.") -> None:
        self.response = response

    async def health(self) -> bool:
        return True

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelChunk]:
        yield ModelChunk(text=self.response)
        yield ModelChunk(text="", done=True)
