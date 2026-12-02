"""Processo-filho que executa o codigo gerado pelo modelo.

Camadas de defesa (nenhuma e suficiente sozinha; juntas reduzem muito o risco):
1. Interpretador AST do smolagents (imports autorizados, sem dunders, sem open/eval/exec).
2. Processo separado: o pai pode MATAR o filho (timeout real) e o filho nao compartilha memoria com a base.
3. Diretorio de trabalho vazio e temporario; ambiente minimo.
4. E/S de arquivos e rede bloqueadas nas bibliotecas autorizadas (pandas.get_handle, socket).
5. Linux: limites de SO (memoria, CPU, tamanho de arquivo = 0).
6. Protocolo: filho -> pai so envia JSON (o pai nunca desserializa pickle vindo do codigo nao confiavel).
Isolamento forte (sistema de arquivos/rede no nivel do SO) exige container/VM: ver ARCHITECTURE.md.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile


class SandboxViolation(PermissionError):
    pass


def _deny(*_a, **_k):
    raise SandboxViolation("operacao bloqueada pelo sandbox (arquivos/rede). Dados chegam apenas pelas ferramentas.")


def harden(memory_mb: int, cpu_seconds: int) -> None:
    os.chdir(tempfile.mkdtemp(prefix="brainlab-sbx-"))
    if sys.platform.startswith("linux"):
        import resource

        lim = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    import socket

    socket.socket.connect = _deny  # type: ignore[method-assign]
    socket.create_connection = _deny  # type: ignore[assignment]
    try:
        import pandas.io.common as pio

        original = pio.get_handle

        def guarded(path_or_buf, *a, **k):
            if isinstance(path_or_buf, (str, bytes, os.PathLike)):
                _deny()
            return original(path_or_buf, *a, **k)

        pio.get_handle = guarded
        for mod in list(sys.modules.values()):  # modulos que importaram get_handle por nome
            if getattr(mod, "get_handle", None) is original:
                mod.get_handle = guarded
    except ImportError:
        pass


def _jsonable(x):
    try:
        json.dumps(x)
        return x
    except (TypeError, ValueError):
        if isinstance(x, dict):
            return {str(k): _jsonable(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [_jsonable(v) for v in x]
        return repr(x)[:20000]


def _names(ex, tools) -> list[str]:
    """Variaveis do usuario existentes apos a execucao (para orientar a recuperacao de erros)."""
    try:
        return sorted(k for k in getattr(ex, "state", {}) if not k.startswith("_") and k not in tools)[:60]
    except Exception:  # noqa: BLE001
        return []


def main(conn, authorized_imports: list[str], memory_mb: int, cpu_seconds: int) -> None:
    import pandas  # noqa: F401  (carregado antes do endurecimento para que o patch o alcance)
    harden(memory_mb, cpu_seconds)
    from smolagents.local_python_executor import LocalPythonExecutor

    ex = LocalPythonExecutor(additional_authorized_imports=authorized_imports, timeout_seconds=None)

    def make_proxy(name: str):
        def proxy(*args, **kwargs):
            conn.send_bytes(json.dumps({"type": "call", "tool": name, "args": _jsonable(list(args)),
                                        "kwargs": _jsonable(kwargs)}).encode())
            reply = pickle.loads(conn.recv_bytes())  # pai -> filho: confiavel
            if reply.get("error"):
                raise RuntimeError(reply["error"])
            return reply["value"]
        proxy.__name__ = name
        return proxy

    tools: dict = {}
    while True:
        msg = json.loads(conn.recv_bytes())
        if msg["type"] == "tools":
            tools = {n: make_proxy(n) for n in msg["names"] if n != "final_answer"}
            tools["final_answer"] = lambda *a, **k: (a[0] if a else (k.get("answer", k)))
            ex.send_tools(tools)
        elif msg["type"] == "variables":
            ex.send_variables(pickle.loads(bytes.fromhex(msg["pickle"])))
        elif msg["type"] == "code":
            try:
                out = ex(msg["code"])
                conn.send_bytes(json.dumps({"type": "result", "output": _jsonable(out.output),
                                            "logs": str(out.logs), "is_final_answer": out.is_final_answer,
                                            "names": _names(ex, tools)}).encode())
            except BaseException as exc:  # noqa: BLE001  - inclui erros do interpretador
                logs = str(ex.state.get("_print_outputs", "")) if hasattr(ex, "state") else ""
                conn.send_bytes(json.dumps({"type": "error", "message": f"{type(exc).__name__}: {exc}",
                                            "logs": logs, "names": _names(ex, tools)}).encode())
        elif msg["type"] == "stop":
            return
