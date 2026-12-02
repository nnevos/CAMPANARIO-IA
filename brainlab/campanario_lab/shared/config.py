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
    # Embeddings (busca hibrida lexical + semantica). "auto" = usa um modelo de embedding ja instalado no Ollama
    # (nome contendo "embed"), se houver; "off" = so lexical (BM25); ou o nome exato do modelo.
    embed_model: str = field(default_factory=lambda: os.environ.get("BRAINLAB_EMBED_MODEL", "auto").strip())
    max_steps: int = field(default_factory=lambda: int(_env("BRAINLAB_MAX_STEPS", "12")))
    # Extensao do orcamento: usada so enquanto cada passo extra traz informacao nova (cognition/monitor.py).
    extra_steps: int = field(default_factory=lambda: int(_env("BRAINLAB_EXTRA_STEPS", "4")))
    # Continuacao autonoma (sessao 7): rodadas extras quando a resposta ficou parcial COM avanco real de requisitos.
    # 0 desliga. Nunca e um ciclo: cada rodada e limitada pelo orcamento normal e so continua se avancar.
    auto_continue: int = field(default_factory=lambda: int(_env("BRAINLAB_AUTO_CONTINUE", "1")))
    temperature: float = field(default_factory=lambda: float(_env("BRAINLAB_TEMPERATURE", "0.2")))
    # Leitura de PDF: auto (Docling se instalado, senao pdfplumber) | docling | pdfplumber.
    # Os testes automaticos fixam "pdfplumber" para nao depender de modelos externos (tests/conftest.py).
    pdf_engine: str = field(default_factory=lambda: _env("BRAINLAB_PDF_ENGINE", "auto").lower())

    @property
    def prefer_docling(self) -> bool:
        return self.pdf_engine != "pdfplumber"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "knowledge.sqlite3"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"
