"""Camada de selecao de modelos locais (Ollama).

O sistema nao depende de um modelo: o modelo e um parametro por execucao (UI, CLI, avaliacao).
Perfis so guardam parametros de execucao (janela, temperatura, papel sugerido); nao contem logica.
Lista inicial = CANDIDATOS a testar, nao recomendacao comprovada (ver VALIDATION_PROTOCOL.md).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from .config import LabConfig
from .llm import OllamaModel


@dataclass
class ModelProfile:
    name: str
    num_ctx: int = 16384
    temperature: float = 0.2
    role: str = "reasoning"        # reasoning | critic | embedding
    notes: str = ""


# Candidatos para RTX 5060 Ti 16 GB (VRAM aproximada com Q4_K_M + janela 16k; medir no hardware real).
CANDIDATES = [
    ModelProfile("qwen3:14b", notes="~10-11 GB; bom em codigo e instrucoes; candidato principal"),
    ModelProfile("qwen2.5-coder:14b", notes="~10 GB; forte em codigo, mais fraco em texto livre"),
    ModelProfile("gpt-oss:20b", notes="MoE ~13-14 GB (MXFP4); raciocinio forte; testar latencia"),
    ModelProfile("mistral-small3.2:24b", num_ctx=12288, notes="~15 GB; no limite da VRAM, pode transbordar p/ CPU"),
    ModelProfile("gemma3:12b", notes="~9 GB; multimodal; codigo mais fraco"),
    ModelProfile("qwen3:8b", notes="~6 GB; alternativa rapida / critico"),
    ModelProfile("qwen3:4b", num_ctx=12288, notes="~3-4 GB; piso de competencia; util p/ medir dependencia do modelo"),
    ModelProfile("nomic-embed-text", role="embedding", notes="embeddings 768d, ~0,3 GB"),
    ModelProfile("bge-m3", role="embedding", notes="embeddings multilingues 1024d, ~1,2 GB"),
]


def installed(cfg: LabConfig) -> list[dict]:
    try:
        r = httpx.get(f"{cfg.ollama_url}/api/tags", timeout=5)
        r.raise_for_status()
        return [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 1),
                 "params": m.get("details", {}).get("parameter_size"),
                 "quant": m.get("details", {}).get("quantization_level")} for m in r.json().get("models", [])]
    except httpx.HTTPError:
        return []


def running(cfg: LabConfig) -> list[dict]:
    """Uso real de memoria dos modelos carregados (VRAM x RAM) segundo o Ollama."""
    try:
        r = httpx.get(f"{cfg.ollama_url}/api/ps", timeout=5)
        r.raise_for_status()
        return [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 2),
                 "vram_gb": round(m.get("size_vram", 0) / 1e9, 2),
                 "context": m.get("context_length")} for m in r.json().get("models", [])]
    except httpx.HTTPError:
        return []


def profiles_path(cfg: LabConfig) -> Path:
    return cfg.data_dir / "models.json"


def get_profile(cfg: LabConfig, name: str) -> ModelProfile:
    p = profiles_path(cfg)
    custom = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if name in custom:
        return ModelProfile(**{**asdict(ModelProfile(name)), **custom[name], "name": name})
    base = next((c for c in CANDIDATES if c.name == name), None)
    return base or ModelProfile(name, num_ctx=cfg.num_ctx, temperature=cfg.temperature)


def make(cfg: LabConfig, name: str | None = None) -> OllamaModel:
    prof = get_profile(cfg, name or cfg.model)
    return OllamaModel(prof.name, cfg.ollama_url, num_ctx=prof.num_ctx, temperature=prof.temperature)
