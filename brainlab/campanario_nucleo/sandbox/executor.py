"""Execucao isolada do codigo escrito pelo modelo (reaproveitado do Brain Lab, sem a camada de agente).

O codigo roda num processo-filho descartavel (`child.py`): interpretador AST restrito do smolagents (imports
autorizados, sem open/eval/exec, sem dunders), sem rede, sem arquivos, com limites de memoria/CPU no Linux e
timeout real (o pai mata o filho). Funcoes do pai (ex.: salvar_arquivo) sao chamadas por RPC e so trocam JSON.
As variaveis persistem entre execucoes enquanto o processo vive (uma sessao por conversa).
"""
from __future__ import annotations

import ast
import json
import multiprocessing as mp
import pickle
import time
from collections.abc import Callable
from typing import Any

from . import child

AUTHORIZED_IMPORTS = ["pandas", "re", "math", "statistics", "collections", "itertools", "json", "unicodedata",
                      "fractions", "decimal", "datetime", "random", "string", "textwrap", "calendar", "functools",
                      "operator", "heapq", "bisect", "matplotlib.pyplot"]


class SandboxError(Exception):
    pass


class Sandbox:
    def __init__(self, timeout_seconds: float = 60.0, memory_mb: int = 2048, cpu_seconds: int = 120,
                 max_output_chars: int = 8000, authorized_imports: list[str] | None = None):
        self.authorized_imports = authorized_imports or AUTHORIZED_IMPORTS
        self.timeout, self.memory_mb, self.cpu_seconds = timeout_seconds, memory_mb, cpu_seconds
        self.max_output_chars = max_output_chars
        self.functions: dict[str, Callable[..., Any]] = {}
        self._variables: dict[str, Any] = {}
        self.proc = None
        self.conn = None
        self.cancel = None             # objeto com is_set()
        self.last_used = time.monotonic()

    # ---------------------------------------------------------------- ciclo de vida
    def _start(self) -> None:
        ctx = mp.get_context("spawn")  # igual no Windows e no Linux; o filho nao herda estado do pai
        parent, kid = ctx.Pipe()
        self.proc = ctx.Process(target=child.main, daemon=True,
                                args=(kid, self.authorized_imports, self.memory_mb, self.cpu_seconds))
        self.proc.start()
        kid.close()
        self.conn = parent
        self._send({"type": "tools", "names": list(self.functions)})
        if self._variables:
            self._send({"type": "variables", "pickle": pickle.dumps(self._variables).hex()})

    def _send(self, obj: dict) -> None:
        self.conn.send_bytes(json.dumps(obj).encode())

    def close(self) -> None:
        if self.proc is not None:
            try:
                if self.proc.is_alive():
                    self._send({"type": "stop"})
                    self.proc.join(2)
            except (OSError, ValueError):
                pass
            if self.proc.is_alive():
                self.proc.kill()
            self.proc = None

    def _kill(self) -> None:
        if self.proc is not None and self.proc.is_alive():
            self.proc.kill()
            self.proc.join(2)
        self.proc = None

    def set_functions(self, functions: dict[str, Callable[..., Any]]) -> None:
        self.functions = dict(functions)
        if self.proc is not None and self.proc.is_alive():
            self._send({"type": "tools", "names": list(self.functions)})

    def set_variables(self, variables: dict[str, Any]) -> None:
        self._variables.update(variables)
        if self.proc is not None and self.proc.is_alive():
            self._send({"type": "variables", "pickle": pickle.dumps(variables).hex()})

    # ---------------------------------------------------------------- execucao
    def _wait(self) -> bool:
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if self.cancel is not None and self.cancel.is_set():
                self._kill()
                raise SandboxError("Execucao cancelada pelo usuario.")
            if self.conn.poll(min(0.25, max(0.0, deadline - time.monotonic()))):
                return True
        return False

    def _shown(self, text: str) -> str:
        if len(text) <= self.max_output_chars:
            return text
        head, tail = text[: int(self.max_output_chars * 0.75)], text[-int(self.max_output_chars * 0.2):]
        return (f"{head}\n[... saida truncada: {len(text) - len(head) - len(tail)} caracteres omitidos. Imprima so o "
                f"necessario ...]\n{tail}")

    def run(self, code: str) -> str:
        """Executa e devolve a saida (prints + valor da ultima expressao). Erros viram SandboxError."""
        self.last_used = time.monotonic()
        try:
            ast.parse(code)
        except SyntaxError as exc:
            raise SandboxError(f"Erro de sintaxe na linha {exc.lineno}: {exc.msg}.") from None
        if self.proc is None or not self.proc.is_alive():
            self._start()
        self._send({"type": "code", "code": code})
        while True:
            if not self._wait():
                self._kill()
                raise SandboxError(f"A execucao excedeu {self.timeout:.0f}s e foi interrompida; as variaveis "
                                   "anteriores foram perdidas.")
            try:
                msg = json.loads(self.conn.recv_bytes())
            except (EOFError, OSError):
                self._kill()
                raise SandboxError("O processo de execucao terminou abruptamente (limite de memoria/CPU?). "
                                   "As variaveis anteriores foram perdidas.") from None
            if msg["type"] == "call":
                fn = self.functions.get(msg["tool"])
                try:
                    if fn is None:
                        raise SandboxError(f"funcao desconhecida: {msg['tool']}")
                    reply = {"value": fn(*msg["args"], **msg["kwargs"])}
                except Exception as exc:  # o erro volta ao codigo como excecao
                    reply = {"error": f"{type(exc).__name__}: {exc}"}
                self.conn.send_bytes(pickle.dumps(reply))
            elif msg["type"] == "result":
                logs = str(msg.get("logs") or "")
                out = msg.get("output")
                text = logs
                if out is not None and str(out).strip() and str(out).strip() not in logs:
                    text = (text + ("\n" if text and not text.endswith("\n") else "") + str(out))
                self.last_used = time.monotonic()
                return self._shown(text.strip() or "(executado sem saida; use print() para ver valores)")
            else:
                logs = msg.get("logs", "")
                raise SandboxError(msg["message"] + (f"\nSaida antes do erro:\n{self._shown(logs)}" if logs else ""))
