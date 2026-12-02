"""Executor do smolagents que roda o codigo num processo-filho descartavel.

As ferramentas continuam no processo pai (que detem dados, permissoes e o ledger de evidencias);
o filho so as chama por RPC. Assim o codigo gerado nunca toca a base nem o sistema de arquivos diretamente.
"""
from __future__ import annotations

import ast
import json
import multiprocessing as mp
import pickle
import time
from typing import Any

from smolagents.local_python_executor import CodeOutput, PythonExecutor

from . import child


class SandboxError(Exception):
    pass


class SubprocessExecutor(PythonExecutor):
    def __init__(self, authorized_imports: list[str], timeout_seconds: float = 30.0,
                 memory_mb: int = 2048, cpu_seconds: int = 120, max_output_chars: int = 4000):
        self.authorized_imports = authorized_imports
        self.timeout = timeout_seconds
        self.memory_mb, self.cpu_seconds = memory_mb, cpu_seconds
        self.tools: dict[str, Any] = {}
        self.state: dict[str, Any] = {}
        self._variables: dict[str, Any] = {}
        self.proc = None
        self.conn = None
        self.restarts = 0
        self.history: list[str] = []   # saidas de execucoes bem-sucedidas (base para verificar calculos)
        self.cancel = None             # objeto com is_set(): cancelamento pedido pelo usuario
        self.on_event = None           # callback(kind, data): progresso da execucao
        self.names: list[str] = []     # variaveis existentes no processo-filho (ultima execucao)
        # O modelo ve no maximo max_output_chars da saida de cada execucao (protege a janela de contexto);
        # a verificacao de calculos usa a saida COMPLETA (history).
        self.max_output_chars = max_output_chars

    # ---------------------------------------------------------------- ciclo de vida do filho
    def _start(self) -> None:
        ctx = mp.get_context("spawn")  # igual no Windows e no Linux; filho nao herda estado do pai
        parent, kid = ctx.Pipe()
        self.proc = ctx.Process(target=child.main, daemon=True,
                                args=(kid, self.authorized_imports, self.memory_mb, self.cpu_seconds))
        self.proc.start()
        kid.close()
        self.conn = parent
        self._send({"type": "tools", "names": list(self.tools)})
        if self._variables:
            self._send({"type": "variables", "pickle": pickle.dumps(self._variables).hex()})

    def _send(self, obj: dict) -> None:
        self.conn.send_bytes(json.dumps(obj).encode())

    def _ensure(self) -> None:
        if self.proc is None or not self.proc.is_alive():
            self._start()

    def cleanup(self) -> None:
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
        self.restarts += 1

    # ---------------------------------------------------------------- interface PythonExecutor
    def send_tools(self, tools: dict[str, Any]) -> None:
        self.tools = dict(tools)
        if self.proc is not None and self.proc.is_alive():
            self._send({"type": "tools", "names": list(self.tools)})

    def send_variables(self, variables: dict[str, Any]) -> None:
        self._variables.update(variables)
        if self.proc is not None and self.proc.is_alive():
            self._send({"type": "variables", "pickle": pickle.dumps(variables).hex()})

    def _wait(self) -> bool:
        """Espera mensagem do filho por ate `timeout` (o tempo das ferramentas no pai nao conta), checando cancelamento."""
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if self.cancel is not None and self.cancel.is_set():
                self._kill()
                raise SandboxError("Execucao cancelada pelo usuario.")
            if self.conn.poll(min(0.25, max(0.0, deadline - time.monotonic()))):
                return True
        return False

    def __call__(self, code_action: str) -> CodeOutput:
        t0 = time.monotonic()
        if self.on_event:
            self.on_event("exec", {"phase": "start", "lines": code_action.count("\n") + 1})
        try:
            out = self._run(code_action)
        except Exception as exc:
            if self.on_event:
                self.on_event("exec", {"phase": "end", "seconds": round(time.monotonic() - t0, 2),
                                       "error": str(exc)[:300]})
            raise
        if self.on_event:
            self.on_event("exec", {"phase": "end", "seconds": round(time.monotonic() - t0, 2)})
        return out

    def _shown(self, logs: str) -> str:
        if len(logs) <= self.max_output_chars:
            return logs
        head = logs[: int(self.max_output_chars * 0.75)]
        tail = logs[-int(self.max_output_chars * 0.2):]
        return (f"{head}\n[... saida truncada: {len(logs) - len(head) - len(tail)} caracteres omitidos para preservar a "
                f"janela de contexto. Imprima so o necessario: colunas especificas, df.head(), filtros, contagens ...]\n"
                f"{tail}")

    def _run(self, code_action: str) -> CodeOutput:
        if self.cancel is not None and self.cancel.is_set():
            raise SandboxError("Execucao cancelada pelo usuario.")
        try:  # validacao antes de executar: erro de sintaxe explicado sem gastar o processo-filho
            ast.parse(code_action)
        except SyntaxError as exc:
            hint = (" O codigo parece cortado no meio (resposta interrompida): escreva um bloco menor e completo."
                    if exc.lineno and exc.lineno >= code_action.count("\n") and "never closed" in str(exc.msg)
                    or "EOF" in str(exc.msg) else "")
            raise SandboxError(f"Erro de sintaxe na linha {exc.lineno}: {exc.msg}.{hint}") from None
        self._ensure()
        self._send({"type": "code", "code": code_action})
        while True:
            if not self._wait():
                self._kill()
                raise SandboxError(f"Execucao excedeu {self.timeout:.0f}s e o processo foi encerrado; as variaveis "
                                 "anteriores foram perdidas. Use operacoes menores.")
            try:
                msg = json.loads(self.conn.recv_bytes())
            except (EOFError, OSError):
                self._kill()
                raise SandboxError("O processo de execucao terminou abruptamente (limite de memoria/CPU?). "
                                 "Variaveis anteriores foram perdidas.")
            if msg["type"] == "call":
                tool = self.tools.get(msg["tool"])
                try:
                    if tool is None:
                        raise SandboxError(f"ferramenta desconhecida: {msg['tool']}")
                    value = tool(*msg["args"], **msg["kwargs"])
                    reply = {"value": value}
                except Exception as exc:  # erro da ferramenta volta ao codigo como excecao
                    reply = {"error": f"{type(exc).__name__}: {exc}"}
                self.conn.send_bytes(pickle.dumps(reply))
            elif msg["type"] == "result":
                self.names = msg.get("names", self.names)
                self.state["_print_outputs"] = msg["logs"]
                self.history.append(msg["logs"] + ("" if msg["is_final_answer"] else "\n" + str(msg["output"])))
                shown_out = msg["output"]
                if not msg["is_final_answer"] and isinstance(shown_out, str):
                    shown_out = self._shown(shown_out)
                return CodeOutput(output=shown_out, logs=self._shown(msg["logs"]),
                                  is_final_answer=msg["is_final_answer"])
            else:
                self.names = msg.get("names", self.names)
                self.state["_print_outputs"] = msg.get("logs", "")
                raise SandboxError(f"{msg['message']}\nSaida impressa antes do erro:\n{self._shown(msg.get('logs', ''))}"
                                   f"\nVariaveis existentes agora: {', '.join(self.names) or '(nenhuma)'}")
