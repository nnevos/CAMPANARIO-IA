"""Verificacao do ambiente: Python, dependencias, Ollama, modelos, GPU e pasta de dados.

Usado pelo SETUP/START (CLI `brainlab doctor`) e pela interface (/api/health). Nao instala nada sozinho.
"""
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable

import httpx

from .config import LabConfig

REQUIRED = ["smolagents", "pandas", "openpyxl", "python-docx", "pypdf", "pdfplumber", "fastapi", "uvicorn",
            "python-multipart", "httpx", "pydantic"]
OPTIONAL = {"docling": "extracao de PDF de alta qualidade (tabelas complexas, OCR)",
            "reportlab": "gerar documentos de teste (benchmark controlado)",
            "pytest": "testes automatizados"}


def _version(pkg: str) -> str | None:
    try:
        return md.version(pkg)
    except md.PackageNotFoundError:
        return None


def ollama_info(cfg: LabConfig) -> dict:
    info = {"url": cfg.ollama_url, "reachable": False, "version": None, "installed_cli": bool(shutil.which("ollama"))}
    try:
        r = httpx.get(f"{cfg.ollama_url}/api/version", timeout=3)
        info["reachable"] = r.status_code == 200
        info["version"] = r.json().get("version") if info["reachable"] else None
    except (httpx.HTTPError, ValueError):
        pass
    return info


def gpu_info() -> list[dict]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        gpus = []
        for line in out.strip().splitlines():
            name, total, used, driver = [x.strip() for x in line.split(",")]
            gpus.append({"name": name, "vram_total_gb": round(int(total) / 1024, 1),
                         "vram_used_gb": round(int(used) / 1024, 1), "driver": driver})
        return gpus
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def check(cfg: LabConfig) -> dict:
    from . import models as mreg

    req = {p: _version(p) for p in REQUIRED}
    opt = {p: {"version": _version(p), "purpose": why} for p, why in OPTIONAL.items()}
    writable = True
    try:
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        (cfg.data_dir / ".write_test").write_text("ok")
        (cfg.data_dir / ".write_test").unlink()
    except OSError:
        writable = False
    oll = ollama_info(cfg)
    installed = mreg.installed(cfg) if oll["reachable"] else []
    problems = [f"dependencia ausente: {p}" for p, v in req.items() if v is None]
    if sys.version_info < (3, 11):
        problems.append("Python 3.11+ necessario")
    if not writable:
        problems.append(f"pasta de dados sem permissao de escrita: {cfg.data_dir}")
    if not oll["reachable"]:
        problems.append("Ollama nao responde" + ("" if oll["installed_cli"] else " (nao instalado)"))
    elif not [m for m in installed if "embed" not in m["name"]]:
        problems.append("nenhum modelo de linguagem instalado no Ollama")
    from .version import version_info
    return {"ok": not problems, "problems": problems, "version": version_info(), "python": platform.python_version(),
            "os": platform.platform(), "data_dir": str(cfg.data_dir.resolve()), "data_dir_writable": writable,
            "required": req, "optional": opt, "ollama": oll, "models_installed": installed,
            "models_running": mreg.running(cfg) if oll["reachable"] else [], "gpus": gpu_info(),
            "default_model": cfg.model, "num_ctx": cfg.num_ctx}


def pull_model(cfg: LabConfig, name: str, on_progress: Callable[[dict], None] | None = None) -> dict:
    """Instala um modelo pelo Ollama (/api/pull), repassando o progresso."""
    last: dict = {}
    with httpx.stream("POST", f"{cfg.ollama_url}/api/pull", json={"model": name, "stream": True},
                      timeout=httpx.Timeout(30, read=None)) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            msg = json.loads(line)
            if "error" in msg:
                raise RuntimeError(msg["error"])
            last = msg
            if on_progress:
                pct = round(100 * msg["completed"] / msg["total"], 1) if msg.get("total") and msg.get("completed") else None
                on_progress({"status": msg.get("status"), "percent": pct})
    return {"model": name, "status": last.get("status", "?")}
