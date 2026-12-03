"""O laco do Campanario: um so, minimo, com tool-calling nativo.

modelo -> (chamadas de ferramenta -> resultados -> modelo)* -> resposta em texto natural.

O que NAO existe aqui, de proposito (ARCHITECTURE_REVIEW.md, causas C2, C3, C6): plano obrigatorio, monitor de
requisitos, portao de verificacao, resposta em codigo, autoanotacao epistemica. O modelo decide quando usar
ferramentas e quando responder. Protecoes que ficam: limite de etapas (contra laco infinito), nova tentativa
quando o servidor rejeita o formato da chamada (contada), ajuste do contexto dentro do turno, cancelamento.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .llm import Cancelled, Reply, ServerFormatError

Emit = Callable[[str, dict], None]
FORMAT_RETRIES = 2
CHARS_PER_TOKEN = 3.2          # estimativa conservadora (portugues, tokenizadores modernos)


def est_tokens(text: str) -> int:
    return int(len(text or "") / CHARS_PER_TOKEN) + 1


def messages_tokens(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        total += est_tokens(m.get("content") or "") + est_tokens(m.get("thinking") or "") + 4
        for c in m.get("tool_calls") or []:
            total += est_tokens(str(c)) + 4
    return total


@dataclass
class TurnResult:
    answer: str = ""
    status: str = "ok"                      # ok | limit | cancelled | error
    error: str = ""
    thinking: str = ""                      # raciocinio da ultima etapa (exibido recolhido)
    steps: list[dict] = field(default_factory=list)   # registro do processo para a interface
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    format_errors: int = 0
    partial: str = ""                       # texto da etapa atual (preservado se o usuario interromper)


def _fit(messages: list[dict], turn_start: int, num_ctx: int) -> None:
    """Dentro do turno: se o contexto passar de 80% da janela, encurta os resultados de ferramenta mais antigos
    (mantendo o inicio, onde costumam estar ids e cabecalhos). Nunca toca no historico nem nas instrucoes."""
    limit = int(num_ctx * 0.8)
    if messages_tokens(messages) <= limit:
        return
    for m in messages[turn_start:-2]:
        if m.get("role") == "tool" and len(m.get("content") or "") > 700:
            m["content"] = m["content"][:600] + "\n[... resultado antigo encurtado para caber no contexto]"
            if messages_tokens(messages) <= limit:
                return


def run_turn(backend, messages: list[dict], toolbox, tools: list[dict], emit: Emit, cancel=None,
             max_steps: int = 24, num_ctx: int = 32768, conv_id: int | None = None) -> TurnResult:
    """Executa um turno. `messages` ja contem sistema + historico + mensagem do usuario; e estendida no lugar."""
    res = TurnResult()
    t0 = time.monotonic()
    turn_start = len(messages)
    nudged = False
    try:
        step = 0
        while True:
            # esforco adaptativo: a ferramenta `aprofundar` pode ampliar o limite de etapas DENTRO do turno
            limite = max_steps + int(getattr(toolbox, "passos_extras", 0) or 0)
            if step >= limite:
                break
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            last = step == limite - 1
            step += 1
            if last:
                messages.append({"role": "user", "content": "(sistema) Limite de etapas desta resposta atingido. "
                                 "Responda agora ao usuario com o que ja obteve, dizendo o que ficou faltando."})
            _fit(messages, turn_start, num_ctx)
            reply = _chat(backend, messages, None if last else (tools or None), emit, cancel, res)
            res.calls += 1
            res.tokens_in += reply.tokens_in
            res.tokens_out += reply.tokens_out
            if reply.tool_calls and not last:
                res.steps.append({"type": "think", "text": reply.thinking, "note": reply.content})
                emit("step", {"thinking": reply.thinking, "text": reply.content})
                messages.append(backend.assistant_message(reply))
                for call in reply.tool_calls:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    emit("tool_start", {"id": call.id, "name": call.name, "args": call.arguments})
                    t1 = time.monotonic()
                    error = ""
                    try:
                        out = toolbox.call(call.name, call.arguments, conv_id)
                    except Exception as exc:          # erro de ferramenta volta ao modelo; ele decide o que fazer
                        error = str(exc)
                        out = f"ERRO: {error}"
                    sec = round(time.monotonic() - t1, 2)
                    res.steps.append({"type": "tool", "name": call.name, "args": call.arguments,
                                      "output": out[:4000], "error": bool(error), "seconds": sec})
                    emit("tool_end", {"id": call.id, "name": call.name, "output": out[:4000], "error": bool(error),
                                      "seconds": sec})
                    messages.append(backend.tool_message(call, out))
                continue
            answer = (reply.content or "").strip()
            if not answer and not nudged:
                # gpt-oss as vezes encerra so com raciocinio (sem canal final): pede a resposta uma vez
                nudged = True
                messages.append(backend.assistant_message(Reply(content="", thinking=reply.thinking)))
                messages.append({"role": "user", "content": "(sistema) Escreva agora a resposta final ao usuario."})
                emit("retry", {"reason": "resposta vazia"})
                continue
            res.answer = answer or "(o modelo nao produziu resposta)"
            res.thinking = reply.thinking
            res.status = "limit" if last else "ok"
            break
    except Cancelled:
        res.status, res.error = "cancelled", "interrompido pelo usuario"
        res.answer = res.partial.strip()
    except Exception as exc:  # noqa: BLE001 - a interface mostra o erro; a conversa continua utilizavel
        res.status, res.error = "error", f"{exc}"
    res.seconds = round(time.monotonic() - t0, 1)
    return res


def _chat(backend, messages, tools, emit: Emit, cancel, res: TurnResult) -> Reply:
    def on_delta(kind: str, text: str) -> None:
        if kind == "text":
            res.partial += text
        emit(kind, {"delta": text})

    for attempt in range(FORMAT_RETRIES + 1):
        res.partial = ""
        try:
            return backend.chat(messages, tools, on_delta=on_delta, cancel=cancel)
        except ServerFormatError as exc:
            res.format_errors += 1
            if attempt == FORMAT_RETRIES:
                raise
            emit("retry", {"reason": "formato de chamada de ferramenta rejeitado pelo servidor", "detail": str(exc)})
            messages.append({"role": "user", "content": "(sistema) A ultima chamada de ferramenta veio em formato "
                             "invalido e foi descartada. Se precisar de uma ferramenta, chame-a de novo com argumentos "
                             "JSON validos conforme o esquema (ex.: executar_codigo com {\"codigo\": \"...\"}); "
                             "senao, responda."})
    raise RuntimeError("inalcancavel")
