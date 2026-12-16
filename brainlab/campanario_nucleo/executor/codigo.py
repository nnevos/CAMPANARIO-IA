"""Capacidade 2 — Executor de Codigo (M17).

Processos de verdade (scripts, testes, git) em processo-filho com: pasta de trabalho dentro das pastas permitidas,
tempo-limite, cancelamento que derruba a ARVORE inteira (psutil; sem orfaos), saida e erros capturados num log,
codigo de retorno e duracao. Calculo e analise curtos continuam no sandbox de `executar_codigo` (AST restrito).

Niveis: ler/git status/diff/log = 0; rodar script ou testes de uma pasta permitida, criar ambiente virtual,
`git add` = 2; instalar dependencias, qualquer comando livre, commit = 3; push = 4. Nunca ha commit ou push
automatico: so com a aprovacao da pessoa para aquele comando exato.
"""
from __future__ import annotations

import atexit
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .arquivos import _registrar_arquivo, nivel_caminhos, resolver
from .registro import Ctx, Falha, arg, operacao, resultado

TEMPO_PADRAO = 120
TEMPO_MAX = 1800
SAIDA_MAX = 8000

_VIVOS: dict[int, subprocess.Popen] = {}
_LOCK = threading.Lock()


def _matar_arvore(pid: int) -> None:
    try:
        import psutil
        pai = psutil.Process(pid)
        filhos = pai.children(recursive=True)
        for f in filhos:
            try:
                f.kill()
            except psutil.Error:
                pass
        pai.kill()
        psutil.wait_procs(filhos + [pai], timeout=5)
    except Exception:  # noqa: BLE001 - ja terminou
        pass


def encerrar_todos() -> None:
    with _LOCK:
        pids = list(_VIVOS)
    for pid in pids:
        _matar_arvore(pid)


atexit.register(encerrar_todos)


def python_do_projeto(pasta: Path) -> str:
    """O Python do ambiente do projeto (.venv/venv), senao o do Campanario."""
    for nome in (".venv", "venv", "env"):
        exe = pasta / nome / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if exe.exists():
            return str(exe)
    return sys.executable


def rodar(ctx: Ctx, cmd: list[str], pasta: Path, tempo: float, rotulo: str, env: dict | None = None) -> dict:
    """Executa e devolve {codigo, saida, segundos, log, cancelado, estourou}. A saida inteira fica no log."""
    tempo = max(1.0, min(float(tempo or TEMPO_PADRAO), TEMPO_MAX))
    logs = (ctx.dados or pasta) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{time.strftime('%Y%m%d-%H%M%S')}_{rotulo[:40].replace(' ', '_').replace('/', '_')}.log"
    t0 = time.monotonic()
    e = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", **(env or {}))
    with open(log, "wb") as f:
        try:
            p = subprocess.Popen(cmd, cwd=str(pasta), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 env=e, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except FileNotFoundError:
            raise Falha(f"programa nao encontrado: {cmd[0]}") from None
        with _LOCK:
            _VIVOS[p.pid] = p
        cancelado = estourou = False
        try:
            while p.poll() is None:
                if ctx.cancel.is_set():
                    cancelado = True
                    break
                if time.monotonic() - t0 > tempo:
                    estourou = True
                    break
                time.sleep(0.1)
            if cancelado or estourou:
                _matar_arvore(p.pid)
            p.wait(timeout=10)
        finally:
            with _LOCK:
                _VIVOS.pop(p.pid, None)
    saida = log.read_bytes().decode("utf-8", "replace")
    if len(saida) > SAIDA_MAX:
        saida = saida[:2000] + f"\n... ({len(saida) - SAIDA_MAX} caracteres omitidos; log completo em {log}) ...\n" + \
            saida[-(SAIDA_MAX - 2000):]
    return {"codigo": p.returncode, "saida": saida, "segundos": round(time.monotonic() - t0, 2), "log": str(log),
            "cancelado": cancelado, "estourou": estourou}


def _relato(r: dict, o_que: str) -> tuple[bool, str]:
    if r["cancelado"]:
        return False, f"{o_que}: CANCELADO depois de {r['segundos']} s (processo e filhos encerrados)"
    if r["estourou"]:
        return False, f"{o_que}: passou do tempo-limite ({r['segundos']} s); processo e filhos encerrados"
    return r["codigo"] == 0, f"{o_que}: codigo de retorno {r['codigo']} em {r['segundos']} s"


def _pasta(ctx: Ctx, a: dict, chave: str = "pasta") -> Path:
    p = resolver(ctx, a.get(chave) or ".")
    if not p.is_dir():
        raise Falha(f"pasta nao encontrada: {p}")
    return p


@operacao("codigo.rodar_python", "Executa um script Python (arquivo) com argumentos opcionais; usa o .venv do "
          "projeto se houver.", nivel=lambda c, a: nivel_caminhos(c, 2, a.get("arquivo")), idempotente=False,
          efeitos="executa um programa local", riscos="o script pode alterar arquivos que ele mesmo manipula")
def rodar_python(ctx: Ctx, a: dict) -> dict:
    arq = resolver(ctx, arg(a, "arquivo", obrigatorio=True))
    if not arq.is_file():
        raise Falha(f"script nao encontrado: {arq}")
    pasta = resolver(ctx, a["pasta"]) if a.get("pasta") else arq.parent
    args = a.get("args") or []
    if isinstance(args, str):
        args = args.split()
    r = rodar(ctx, [python_do_projeto(pasta), str(arq), *map(str, args)], pasta, a.get("tempo"), arq.stem)
    ok, msg = _relato(r, f"python {arq.name}")
    return resultado(ok, f"{msg}\n--- saida ---\n{r['saida']}", True, "codigo de retorno e saida reais do processo",
                     r)


@operacao("codigo.testes", "Roda os testes automatizados de uma pasta (pytest; alvo opcional: arquivo ou -k).",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("pasta") or "."), idempotente=True,
          efeitos="executa os testes do projeto")
def testes(ctx: Ctx, a: dict) -> dict:
    pasta = _pasta(ctx, a)
    alvo = a.get("alvo") or ""
    cmd = [python_do_projeto(pasta), "-m", "pytest", "-q", "-p", "no:cacheprovider"] + (alvo.split() if alvo else [])
    r = rodar(ctx, cmd, pasta, a.get("tempo") or 600, "pytest")
    ok, msg = _relato(r, "pytest")
    resumo = next((ln for ln in reversed(r["saida"].splitlines()) if " passed" in ln or " failed" in ln or
                   " error" in ln or "no tests ran" in ln), "")
    return resultado(ok, f"{msg}. {resumo}\n--- saida ---\n{r['saida']}", True, "resultado real do pytest", r)


@operacao("codigo.criar_venv", "Cria um ambiente virtual Python (.venv) numa pasta de projeto.",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("pasta") or "."))
def criar_venv(ctx: Ctx, a: dict) -> dict:
    pasta = _pasta(ctx, a)
    destino = pasta / (a.get("nome") or ".venv")
    if destino.exists():
        return resultado(True, f"ja existe: {destino}", True, "conferido no disco", {"venv": str(destino)})
    r = rodar(ctx, [sys.executable, "-m", "venv", str(destino)], pasta, 300, "venv")
    exe = destino / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    ok = exe.exists()
    return resultado(ok, f"ambiente {'criado' if ok else 'NAO criado'}: {destino}\n{r['saida'][-1500:]}", ok,
                     "python do ambiente existe" if ok else "python do ambiente ausente", {"venv": str(destino)})


@operacao("codigo.instalar", "Instala pacotes Python no ambiente do projeto (pip).", nivel=lambda c, a: 3,
          idempotente=True, efeitos="baixa e instala pacotes no ambiente do projeto",
          riscos="usa a internet; pacotes de terceiros executam codigo na instalacao")
def instalar(ctx: Ctx, a: dict) -> dict:
    pasta = _pasta(ctx, a)
    pacotes = a.get("pacotes") or []
    if isinstance(pacotes, str):
        pacotes = pacotes.split()
    if not pacotes:
        raise Falha("diga os pacotes")
    r = rodar(ctx, [python_do_projeto(pasta), "-m", "pip", "install", *pacotes], pasta, 900, "pip")
    ok, msg = _relato(r, "pip install " + " ".join(pacotes))
    return resultado(ok, f"{msg}\n{r['saida'][-3000:]}", True, "saida real do pip", r)


@operacao("codigo.comando", "Executa um comando livre do sistema numa pasta (sempre com aprovacao).",
          nivel=lambda c, a: 3, idempotente=False, efeitos="executa o comando exatamente como escrito",
          riscos="um comando livre pode alterar ou apagar qualquer coisa que o usuario do Windows pode")
def comando(ctx: Ctx, a: dict) -> dict:
    pasta = _pasta(ctx, a)
    cmd = str(arg(a, "comando", obrigatorio=True))
    shell = ["powershell", "-NoProfile", "-Command", cmd] if os.name == "nt" else ["sh", "-c", cmd]
    r = rodar(ctx, shell, pasta, a.get("tempo"), "comando")
    ok, msg = _relato(r, cmd[:80])
    return resultado(ok, f"{msg}\n--- saida ---\n{r['saida']}", True, "saida real do processo", r)


GIT_LEITURA = {"status": ["status", "--short", "--branch"], "diff": ["diff", "--stat"], "diff_completo": ["diff"],
               "log": ["log", "--oneline", "-20"], "branch": ["branch", "-a"], "show": ["show", "--stat", "HEAD"],
               "diff_preparado": ["diff", "--cached"]}


def _nivel_git(ctx: Ctx, a: dict) -> int:
    acao = a.get("acao") or "status"
    base = {"add": 2, "commit": 3, "push": 4}.get(acao, 0)
    return nivel_caminhos(ctx, base, a.get("pasta") or ".")


@operacao("codigo.git", "Git: status, diff, diff_completo, diff_preparado, log, branch, show (leitura); add (preparar "
          "arquivos); commit (com aprovacao); push (nivel 4).", nivel=_nivel_git, idempotente=False,
          efeitos="consulta ou altera o repositorio git", riscos="commit e push mudam o historico compartilhado")
def git(ctx: Ctx, a: dict) -> dict:
    pasta = _pasta(ctx, a)
    acao = a.get("acao") or "status"
    if acao in GIT_LEITURA:
        cmd = GIT_LEITURA[acao] + ([str(a["arquivo"])] if a.get("arquivo") and acao.startswith("diff") else [])
    elif acao == "add":
        arquivos = a.get("arquivos") or []
        if isinstance(arquivos, str):
            arquivos = arquivos.split()
        if not arquivos:
            raise Falha("diga quais arquivos preparar (git add com lista explicita)")
        cmd = ["add", "--", *arquivos]
    elif acao == "commit":
        cmd = ["commit", "-m", str(arg(a, "mensagem", obrigatorio=True))]
    elif acao == "push":
        cmd = ["push"]
    else:
        raise Falha(f"acao git desconhecida: {acao}")
    r = rodar(ctx, ["git", *cmd], pasta, a.get("tempo") or 120, f"git_{acao}")
    ok, msg = _relato(r, "git " + acao)
    return resultado(ok, f"{msg}\n{r['saida']}", True, "saida real do git", r)


@operacao("codigo.ver_no_navegador", "Abre um arquivo HTML local no navegador (para ver um projeto HTML/CSS/JS).",
          nivel=lambda c, a: nivel_caminhos(c, 2, a.get("arquivo")))
def ver_no_navegador(ctx: Ctx, a: dict) -> dict:
    from . import win
    arq = resolver(ctx, arg(a, "arquivo", obrigatorio=True))
    if not arq.is_file():
        raise Falha(f"arquivo nao encontrado: {arq}")
    win.abrir(arq.as_uri())
    return resultado(True, f"aberto no navegador padrao: {arq}", False,
                     "o navegador recebeu o arquivo; a pagina renderizada nao e conferida pelo sistema",
                     {"arquivo": str(arq)}, _registrar_arquivo(ctx, arq))
