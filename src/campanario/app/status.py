"""Estado da plataforma (diagnostico da tela Sistema). Liveness nao e prontidao do modelo; nunca contata a internet.

Desde 4.0.0-rc4 nao depende do runtime legado (removido): o "runtime" e o nucleo (`campanario_nucleo`) e os modelos
sao os que o nucleo configura (`Settings.perfil`), conferidos no Ollama local.
"""
import asyncio

import httpx

from campanario.config import get_settings


def _nucleo() -> dict:
    from campanario.nucleo_integracao import core
    try:
        camp = core.get()
    except Exception as exc:  # noqa: BLE001 - diagnostico: mostra o erro em vez de derrubar a tela
        return {"state": "unavailable", "erro": core.error or f"{type(exc).__name__}: {exc}"}
    s = camp.settings
    rapido = s.perfil("rapido")
    return {"state": "ready", "backend": s.backend, "url": s.url or "http://127.0.0.1:11434",
            "modelos": {"especialista": s.model, "rapido": rapido.model, "embeddings": s.embed_model},
            "roteamento": s.roteamento}


async def system_status() -> dict:
    settings = get_settings()
    nucleo = await asyncio.to_thread(_nucleo)
    parts = {
        "nucleo": {k: v for k, v in nucleo.items() if k != "modelos"},
        "model": {"state": "unconfigured", "modelos": nucleo.get("modelos", {})},
        "dados": {"state": "ready" if settings.data_dir.exists() else "unavailable"},
    }
    if nucleo["state"] == "ready" and nucleo.get("backend") == "ollama":
        try:
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                resp = await client.get(nucleo["url"].rstrip("/") + "/api/tags")
                resp.raise_for_status()
                instalados = {v.get("name", "") for v in resp.json().get("models", [])}
            faltando = [m for m in nucleo["modelos"].values()
                        if m and m not in ("off", "auto") and m not in instalados and m + ":latest" not in instalados]
            parts["model"]["state"] = "missing_model" if faltando else "ready"
            if faltando:
                parts["model"]["faltando"] = faltando
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            parts["model"]["state"] = "unavailable"
    elif nucleo["state"] == "ready":
        parts["model"]["state"] = "configured"
    can_chat = nucleo["state"] == "ready" and parts["model"]["state"] in {"ready", "configured"}
    return {"status": "ready" if can_chat else "degraded", "can_chat": can_chat, "components": parts}
