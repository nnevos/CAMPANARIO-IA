"""Configuracao compartilhada por todos os cerebros (lida de variaveis de ambiente).

Nenhuma persona, nenhum segredo. Tudo local por padrao.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default).strip() or default


@dataclass(frozen=True)
class LabConfig:
    data_dir: Path = field(default_factory=lambda: Path(_env("BRAINLAB_DATA_DIR", "./lab_data")))
    ollama_url: str = field(default_factory=lambda: _env("BRAINLAB_OLLAMA_URL", "http://127.0.0.1:11434"))
    # Modelo de raciocinio. Para 16 GB de VRAM: qwen3:14b ou qwen2.5-coder:14b (ver README).
    model: str = field(default_factory=lambda: _env("BRAINLAB_MODEL", "qwen3:14b"))
    # Ollama trunca SILENCIOSAMENTE o prompt no num_ctx padrao. O prompt do agente + evidencias
    # precisa de bem mais que o padrao; por isso o valor e sempre enviado explicitamente.
    num_ctx: int = field(default_factory=lambda: int(_env("BRAINLAB_NUM_CTX", "16384")))
    # Embeddings opcionais (busca hibrida). Vazio = so lexical (BM25).
    embed_model: str = field(default_factory=lambda: os.environ.get("BRAINLAB_EMBED_MODEL", "").strip())
    max_steps: int = field(default_factory=lambda: int(_env("BRAINLAB_MAX_STEPS", "12")))
    temperature: float = field(default_factory=lambda: float(_env("BRAINLAB_TEMPERATURE", "0.2")))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "knowledge.sqlite3"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"
