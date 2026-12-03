"""Preparacao automatica da voz (sessao 12): o usuario nao configura dependencias a mao.

`python -m campanario_nucleo.dependencias` (chamado pelo START.bat/UPDATE.bat, nunca bloqueia a abertura):
1. instala o que falta para falar e ouvir: faster-whisper e piper-tts (extra `voz` do pyproject);
2. com placa NVIDIA (nvidia-smi presente), instala as rodas `nvidia-cublas-cu12` e `nvidia-cudnn-cu12`, que trazem
   o cublas64_12.dll/cuDNN que o ctranslate2 procura. `fala.preparar_cuda()` registra essas pastas ao carregar;
3. baixa o modelo de reconhecimento escolhido automaticamente (CPU: small; GPU: large-v3-turbo) e as vozes Piper
   pt-BR oficiais para `vozes/`, se ainda nao existirem.
Tudo e idempotente, local depois do primeiro download e opcional: sem internet, informa e segue.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
VOZES_DIR = Path(os.environ.get("CAMPANARIO_VOZES") or RAIZ_PROJETO / "vozes")
HF_VOZES = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR"
# vozes pt-BR oficiais do Piper (qualidade "medium"); cada agente pode usar uma e ajustar ritmo
VOZES_OFICIAIS = ["faber", "cadu", "jeff"]
PACOTES_VOZ = ["faster-whisper>=1.1", "piper-tts>=1.3"]
PACOTES_GPU = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12>=9,<10"]


def _tem(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def nvidia_presente() -> bool:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return False
    try:
        return subprocess.run([exe, "-L"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def voz_arquivo(nome: str) -> Path:
    return VOZES_DIR / f"pt_BR-{nome}-medium.onnx"


def vozes_locais() -> list[Path]:
    """Modelos Piper utilizaveis (com o .onnx.json ao lado) na pasta de vozes."""
    if not VOZES_DIR.is_dir():
        return []
    return sorted(p for p in VOZES_DIR.glob("*.onnx") if Path(str(p) + ".json").is_file())


def verificar() -> dict:
    gpu = nvidia_presente()
    return {"faster_whisper": _tem("faster_whisper"), "piper": _tem("piper"), "nvidia": gpu,
            "cuda_rodas": _tem("nvidia.cublas") and _tem("nvidia.cudnn") if gpu else None,
            "vozes": [p.name for p in vozes_locais()]}


def _instalar(pacotes: list[str]) -> bool:
    uv = shutil.which("uv") or shutil.which(str(Path.home() / ".local" / "bin" / "uv"))
    cmd = [uv, "pip", "install", "--python", sys.executable] if uv else [sys.executable, "-m", "pip", "install"]
    print("  instalando:", " ".join(pacotes), flush=True)
    try:
        return subprocess.run(cmd + pacotes, timeout=3600).returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        print("  falhou:", exc)
        return False


def _baixar(url: str, dest: Path) -> bool:
    tmp = dest.with_suffix(dest.suffix + ".parcial")
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        tmp.replace(dest)
        return True
    except OSError as exc:
        print(f"  sem download de {dest.name}: {exc}")
        tmp.unlink(missing_ok=True)
        return False


def baixar_vozes(nomes: list[str] | None = None) -> list[Path]:
    VOZES_DIR.mkdir(parents=True, exist_ok=True)
    feitas = []
    for nome in nomes or VOZES_OFICIAIS:
        onnx = voz_arquivo(nome)
        base = f"{HF_VOZES}/{nome}/medium/pt_BR-{nome}-medium.onnx"
        ok = Path(str(onnx) + ".json").is_file() or _baixar(base + ".json", Path(str(onnx) + ".json"))
        ok = ok and (onnx.is_file() or _baixar(base, onnx))
        if ok:
            feitas.append(onnx)
    return feitas


def baixar_modelo_fala() -> str | None:
    try:
        from . import fala
        nome, disp, _ = fala.MotorFala.escolher("auto", "auto")
        from faster_whisper import download_model
        cache = os.environ.get("CAMPANARIO_MODELOS_FALA") or None
        try:
            download_model(nome, cache_dir=cache, local_files_only=True)      # ja baixado: nao toca na rede
        except Exception:  # noqa: BLE001
            print(f"  baixando o modelo de reconhecimento de fala {nome} (uma vez so)...", flush=True)
            download_model(nome, cache_dir=cache)
        return f"{nome} ({disp})"
    except Exception as exc:  # noqa: BLE001 - offline ou pacote ausente: segue sem
        print("  modelo de fala nao baixado agora:", str(exc)[:200])
        return None


def preparar(instalar: bool = True, baixar: bool = True) -> dict:
    st = verificar()
    faltam = [p for p, k in zip(PACOTES_VOZ, ("faster_whisper", "piper")) if not st[k]]
    if instalar and faltam:
        _instalar(faltam)
    if instalar and st["nvidia"] and not st["cuda_rodas"]:
        print("  placa NVIDIA encontrada: instalando as bibliotecas CUDA para a transcricao na GPU")
        _instalar(PACOTES_GPU)
    importlib.invalidate_caches()
    if baixar:
        if not vozes_locais():
            baixar_vozes()
        if _tem("faster_whisper"):
            baixar_modelo_fala()
    return verificar()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prepara a voz do Campanario (instala e baixa o que faltar).")
    ap.add_argument("--verificar", action="store_true", help="so mostra o estado")
    ap.add_argument("--sem-download", action="store_true")
    a = ap.parse_args(argv)
    st = verificar() if a.verificar else preparar(baixar=not a.sem_download)
    print(json.dumps(st, ensure_ascii=False))
    return 0                                               # nunca impede a abertura do Campanario


if __name__ == "__main__":
    raise SystemExit(main())
