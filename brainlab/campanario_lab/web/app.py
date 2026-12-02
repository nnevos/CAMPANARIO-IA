"""Brain Lab Web: laboratorio local de inteligencia (nao e a interface definitiva do Campanario).

Escuta so em 127.0.0.1 por padrao. Sem autenticacao: nao exponha na rede.
Execucoes rodam em threads; a pagina acompanha os eventos por polling (/api/jobs/{id}).
"""
from __future__ import annotations

import io
import json
import platform
import threading
import time
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from ..shared.config import LabConfig

ALLOWED_EXT = {".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".md", ".txt"}
STATIC = Path(__file__).parent / "static"


class AskIn(BaseModel):
    question: str
    model: str | None = None
    critic: str | None = None
    sources: list[int] | None = None


class EvalIn(BaseModel):
    models: list[str]
    cases: list[str] | None = None
    critic: str | None = None


class Job:
    def __init__(self, kind: str):
        self.id, self.kind = uuid.uuid4().hex[:10], kind
        self.events: list[dict] = []
        self.done, self.result, self.error = False, None, None
        self.started = time.time()

    def emit(self, kind: str, data: dict) -> None:
        self.events.append({"kind": kind, "t": round(time.time() - self.started, 2), **data})


def create_app(cfg: LabConfig | None = None, brain_factory: Callable[..., Any] | None = None) -> FastAPI:
    from ..cli import make_brain, open_store
    from ..shared import models as mreg

    cfg = cfg or LabConfig()
    store = open_store(cfg)
    lock = threading.Lock()                # SQLite + uma inferencia por vez na GPU
    jobs: dict[str, Job] = {}
    factory = brain_factory or (lambda model, critic: make_brain(cfg, store, model, critic))
    app = FastAPI(title="Campanario Brain Lab")

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/api/models")
    def models():
        return {"default": cfg.model, "installed": mreg.installed(cfg), "running": mreg.running(cfg),
                "candidates": [c.__dict__ for c in mreg.CANDIDATES]}

    @app.get("/api/docs")
    def docs():
        return {"documents": store.documents(),
                "tables": [{k: t[k] for k in ("id", "doc_id", "doc", "page", "title", "columns", "n_rows")}
                           for t in store.tables()]}

    @app.post("/api/docs")
    async def upload(file: UploadFile = File(...)):
        name = Path(file.filename or "").name
        if Path(name).suffix.lower() not in ALLOWED_EXT:
            raise HTTPException(400, f"formato nao suportado: {name}")
        dest = cfg.data_dir / "uploads" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(await file.read())
        with lock:
            try:
                return store.add_file(dest)
            except Exception as exc:
                raise HTTPException(422, f"falha ao processar {name}: {exc}") from exc

    @app.delete("/api/docs/{doc_id}")
    def delete(doc_id: int):
        with lock:
            if not store.delete_document(doc_id):
                raise HTTPException(404, "documento inexistente")
        return {"deleted": doc_id}

    @app.get("/api/tables/{table_id}")
    def table(table_id: str):
        try:
            df = store.load_table(table_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        return {"columns": list(df.columns), "rows": df.head(200).values.tolist()}

    def start(kind: str, work: Callable[[Job], Any]) -> dict:
        job = Job(kind)
        jobs[job.id] = job

        def runner():
            try:
                with lock:
                    job.result = work(job)
            except Exception as exc:
                job.error = f"{type(exc).__name__}: {exc}"
                job.emit("error", {"error": job.error})
            finally:
                job.done = True
        threading.Thread(target=runner, daemon=True).start()
        return {"job": job.id}

    @app.post("/api/ask")
    def ask(body: AskIn):
        def work(job: Job):
            brain = factory(body.model, body.critic)
            res = brain.ask(body.question, set(body.sources) if body.sources else None,
                            on_event=lambda ev: job.emit(ev.kind, ev.data))
            return res.to_dict()
        return start("ask", work)

    @app.post("/api/eval")
    def run_eval(body: EvalIn):
        from .. import evaluation

        def work(job: Job):
            cases = evaluation.load_cases(None, body.cases)
            return evaluation.run(cfg, body.models, cases, None, body.critic,
                                  on_progress=lambda e: job.emit("eval", e))
        return start("eval", work)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, since: int = 0):
        j = jobs.get(job_id)
        if j is None:
            raise HTTPException(404, "job inexistente")
        return {"events": j.events[since:], "next": len(j.events), "done": j.done,
                "result": j.result if j.done else None, "error": j.error}

    @app.get("/api/runs")
    def runs():
        files = sorted(cfg.runs_dir.glob("*.json"), reverse=True)[:100] if cfg.runs_dir.exists() else []
        out = []
        for f in files:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                out.append({"name": f.name, "question": d.get("question"), "status": d.get("status"),
                            "model": d.get("model"), "seconds": round(d.get("seconds") or 0, 1)})
            except (OSError, json.JSONDecodeError):
                continue
        return out

    @app.get("/api/runs/{name}")
    def run_file(name: str):
        f = cfg.runs_dir / Path(name).name
        if not f.exists():
            raise HTTPException(404, "registro inexistente")
        return FileResponse(f, media_type="application/json", filename=f.name)

    @app.get("/api/diagnostics.zip")
    def diagnostics():
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ambiente.json", json.dumps({
                "python": platform.python_version(), "os": platform.platform(), "config": {
                    k: str(v) for k, v in cfg.__dict__.items()}, "models_installed": mreg.installed(cfg),
                "models_running": mreg.running(cfg), "documents": store.documents()}, ensure_ascii=False, indent=2))
            if cfg.runs_dir.exists():
                for f in sorted(cfg.runs_dir.glob("*.json"))[-50:]:
                    z.write(f, f"runs/{f.name}")
            ev = cfg.data_dir / "evals"
            if ev.exists():
                for f in ev.rglob("report.*"):
                    z.write(f, f"evals/{f.relative_to(ev)}")
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": "attachment; filename=brainlab_diagnostico.zip"})

    return app
