"""API do produto unificado: estado geral, recursos opcionais e importacao dos dados do Campanario anterior.

As conversas, documentos, conhecimento, memoria e configuracoes da inteligencia vem do nucleo (`/api/...`,
`campanario_nucleo.web.create_router`). Aqui ficam so as informacoes que pertencem ao produto.
"""
from __future__ import annotations

import importlib.util
import json

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from campanario.app.paths import project_root
from campanario.nucleo_integracao import (core, core_data_dir, core_version, import_legacy, legacy_db_path,
                                          legacy_summary)

router = APIRouter(prefix="/api/produto", tags=["produto"])


def product_version() -> dict:
    try:
        return json.loads((project_root() / "VERSAO.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": "", "feature": ""}


@router.get("")
def produto() -> dict:
    """Estado consolidado para a interface: o que esta disponivel de verdade nesta instalacao."""
    try:
        core.get()
        core_ok, core_error = True, ""
    except Exception as exc:  # noqa: BLE001
        core_ok, core_error = False, core.error or f"{type(exc).__name__}: {exc}"
    voz = {"stt": importlib.util.find_spec("faster_whisper") is not None,
           "tts": importlib.util.find_spec("pocket_tts") is not None
           or importlib.util.find_spec("piper") is not None or importlib.util.find_spec("TTS") is not None}
    legacy = legacy_db_path()
    return {
        "produto": product_version(),
        "nucleo": {"ok": core_ok, "versao": core_version(), "erro": core_error,
                   "dados": str(core_data_dir())},
        "voz": voz,
        "legado": {"banco": str(legacy) if legacy else ""},
        "interface_classica": "/classico",
    }


@router.get("/legado")
def legado() -> dict:
    try:
        return legacy_summary(core.get())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"nucleo indisponivel: {exc}") from exc


@router.post("/legado/importar")
async def importar_legado() -> dict:
    try:
        camp = core.get()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"nucleo indisponivel: {exc}") from exc
    try:
        return await run_in_threadpool(import_legacy, camp)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
