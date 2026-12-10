"""Prompts versionados do Campanario: um arquivo `.md` por prompt em `prompts/` (raiz do repositorio).

Editar o comportamento do modelo e editar texto, sem tocar no codigo. `CAMPANARIO_PROMPTS_DIR` aponta outra pasta
(ex.: experimentos do laboratorio). O texto e lido uma vez por processo."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache(maxsize=None)
def prompt(nome: str) -> str:
    pasta = Path(os.environ.get("CAMPANARIO_PROMPTS_DIR", "").strip() or PROMPTS_DIR)
    arquivo = pasta / f"{nome}.md"
    if not arquivo.is_file():
        raise FileNotFoundError(f"Prompt '{nome}' nao encontrado em {pasta} (esperado {arquivo.name}).")
    return arquivo.read_text(encoding="utf-8")
