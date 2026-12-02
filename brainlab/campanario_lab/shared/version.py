"""Identificacao do codigo EM EXECUCAO (sessao 7).

Problema real: os relatorios das sessoes 5 e 6 registravam o commit c0fcdf5, que nao existe no repositorio. A pasta
do usuario e um clone git; quando a atualizacao e feita arrastando o ZIP sobre o UPDATE.bat, os arquivos mudam mas
o HEAD do git continua no commit antigo. `git rev-parse HEAD` diz qual commit o clone aponta, nao qual codigo roda.

Agora cada registro leva:
- `release`: rotulo da entrega, mantido a mao neste arquivo (muda a cada sessao);
- `code_hash`: impressao digital (sha1 curto) de todos os .py, .html e .json do pacote, calculada na hora: identifica
  o codigo realmente carregado, venha de git, ZIP ou edicao local;
- `git_commit` e `git_dirty`: o que o git diz, apenas como informacao (dirty = ha arquivos alterados em relacao ao
  HEAD, o caso tipico de ZIP aplicado sobre um clone).
"""
from __future__ import annotations

import hashlib
import subprocess
from functools import lru_cache
from pathlib import Path

RELEASE = "sessao-7b"
PKG = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def code_hash() -> str:
    h = hashlib.sha1()
    for f in sorted(PKG.rglob("*")):
        if f.suffix in (".py", ".html", ".json") and "__pycache__" not in f.parts and f.is_file():
            h.update(f.relative_to(PKG).as_posix().encode())
            h.update(f.read_bytes().replace(b"\r\n", b"\n"))   # igual no Windows (CRLF) e no Linux
    return h.hexdigest()[:10]


def _git(*args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=PKG, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def version_info() -> dict:
    commit = _git("rev-parse", "--short", "HEAD")
    dirty = None
    if commit:
        st = _git("status", "--porcelain", "--untracked-files=no", "--", ".")
        dirty = bool(st) if st is not None else None
    return {"release": RELEASE, "code_hash": code_hash(), "git_commit": commit, "git_dirty": dirty}


def version_label() -> str:
    v = version_info()
    g = f" · git {v['git_commit']}{' (com alteracoes locais: o codigo NAO e o do commit)' if v['git_dirty'] else ''}" \
        if v["git_commit"] else ""
    return f"{v['release']} · codigo {v['code_hash']}{g}"
