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


def changelog() -> dict:
    try:
        return json.loads((project_root() / "CHANGELOG.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"versoes": []}


@router.get("/novidades")
def novidades() -> dict:
    """Historico de atualizacoes (CHANGELOG.json, escrito a mao; nada gerado por IA) e a versao instalada.
    `coerente` = a versao instalada (VERSAO.json, que vai junto no ZIP) e a mais recente do historico."""
    instalada = product_version().get("version", "")
    hist = changelog().get("versoes", [])
    return {"instalada": instalada, "nucleo": core_version(), "versoes": hist,
            "coerente": bool(hist) and hist[0].get("versao") == instalada}


def _utilidades():
    from campanario.utilities.integration import service
    return service()


@router.get("/migracao")
def migracao() -> dict:
    """O que existe nas ferramentas antigas (Notas e Tarefas) e ainda nao foi trazido. Nada e apagado de la."""
    try:
        util = _utilidades()
        notas = util.list_records("notes", {}).get("items", [])
        tarefas = util.list_records("tasks", {}).get("items", [])
    except Exception as exc:  # noqa: BLE001
        return {"disponivel": False, "erro": f"{type(exc).__name__}: {exc}", "notas": 0, "tarefas": 0}
    camp = core.get()
    camp.db.db.execute("CREATE TABLE IF NOT EXISTS legacy_imports(kind TEXT, source_id TEXT, target_id INTEGER, "
                       "created REAL)")
    feitas = {(r[0], r[1]) for r in camp.db.db.execute("SELECT kind, source_id FROM legacy_imports")}
    tar_feitas = {r[0] for r in camp.db.db.execute("SELECT origem FROM tarefas WHERE origem LIKE 'legado:%'")}
    return {"disponivel": True,
            "notas": sum(1 for n in notas if ("nota_utilidades", str(n.get("id"))) not in feitas),
            "tarefas": sum(1 for t in tarefas if f"legado:{t.get('id')}" not in tar_feitas)}


@router.post("/migracao")
def migrar() -> dict:
    """Traz as notas antigas para o Conhecimento (como notas, com data) e as tarefas antigas para Tarefas.
    Idempotente; os originais continuam onde estavam (backup natural)."""
    import time
    try:
        util = _utilidades()
        notas = util.list_records("notes", {}).get("items", [])
        tarefas = util.list_records("tasks", {}).get("items", [])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"ferramentas antigas indisponiveis: {exc}") from exc
    camp = core.get()
    camp.db.db.execute("CREATE TABLE IF NOT EXISTS legacy_imports(kind TEXT, source_id TEXT, target_id INTEGER, "
                       "created REAL)")
    feitas = {(r[0], r[1]) for r in camp.db.db.execute("SELECT kind, source_id FROM legacy_imports")}
    n_notas = 0
    for n in notas:
        sid = str(n.get("id"))
        if ("nota_utilidades", sid) in feitas:
            continue
        titulo = str(n.get("title") or "Nota").strip()[:200]
        corpo = str(n.get("content") or n.get("body") or n.get("text") or "").strip()
        texto = f"# {titulo}\n\n{corpo}\n\n_(nota trazida das ferramentas antigas; criada em {n.get('created', '?')})_"
        r = camp.store.add_text(titulo, texto, "nota", None, time.time(), {"origem": "notas antigas", "id": sid})
        camp.db.db.execute("INSERT INTO legacy_imports VALUES(?,?,?,?)", ("nota_utilidades", sid, r.get("doc_id"), time.time()))
        n_notas += 1
    camp.db.db.commit()
    n_tar = camp.tarefas.importar_legado(tarefas, camp.usuarios.current_id())
    return {"notas": n_notas, "tarefas": n_tar}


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
