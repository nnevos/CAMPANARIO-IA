"""Brain Lab Web: laboratorio local de inteligencia (nao e a interface definitiva do Campanario).

Escuta so em 127.0.0.1 por padrao. Sem autenticacao: nao exponha na rede.
Execucoes rodam em threads; a pagina acompanha os eventos por polling (/api/jobs/{id}).
"""
from __future__ import annotations

import io
import json
import re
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
    suite: str = "controlada"           # controlada (documentos de teste gerados) | base (documentos importados)
    cases: list[str] | None = None      # ids da suite controlada
    custom_cases: list[dict] | None = None   # casos reais (mesmo formato de evals/cases.json)
    critic: str | None = None


class PullIn(BaseModel):
    name: str


class Job:
    def __init__(self, kind: str):
        self.id, self.kind = uuid.uuid4().hex[:10], kind
        self.events: list[dict] = []
        self.done, self.result, self.error = False, None, None
        self.started = time.time()

    def emit(self, kind: str, data: dict) -> None:
        self.events.append({"kind": kind, "t": round(time.time() - self.started, 2), **data})


def create_app(cfg: LabConfig | None = None, brain_factory: Callable[..., Any] | None = None,
               eval_brain_factory: Callable[..., Any] | None = None) -> FastAPI:
    from ..cli import make_brain, open_store
    from ..shared import models as mreg

    cfg = cfg or LabConfig()
    store = open_store(cfg)
    lock = threading.Lock()                # SQLite + uma inferencia por vez na GPU
    jobs: dict[str, Job] = {}
    def resolve_model(name: str | None) -> str | None:
        """Sem escolha explicita: o padrao configurado, se instalado; senao o primeiro modelo instalado."""
        if name:
            return name
        names = [m["name"] for m in mreg.installed(cfg) if "embed" not in m["name"]]
        return cfg.model if (cfg.model in names or not names) else names[0]

    factory = brain_factory or (lambda model, critic: make_brain(cfg, store, resolve_model(model), critic))
    app = FastAPI(title="Campanario Brain Lab")

    @app.get("/api/health")
    def health():
        from ..shared.health import check
        return check(cfg)

    @app.post("/api/models/pull")
    def pull(body: PullIn):
        from ..shared.health import pull_model
        name = body.name.strip()
        if not re.fullmatch(r"[A-Za-z0-9._\-/]+(:[A-Za-z0-9._\-]+)?", name) or len(name) > 120:
            raise HTTPException(400, "nome de modelo invalido")
        return start("pull", lambda job: pull_model(cfg, name, lambda e: job.emit("pull", e)), use_lock=False)

    @app.get("/api/cases")
    def cases():
        from .. import evaluation
        tpl = evaluation.EVALS / "real_cases.template.json"
        return {"controlled": evaluation.load_cases(),
                "real_template": json.loads(tpl.read_text(encoding="utf-8")) if tpl.exists() else []}

    @app.get("/", response_class=HTMLResponse)
    def index():
        return (STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/api/models")
    def models():
        return {"default": resolve_model(None), "installed": mreg.installed(cfg), "running": mreg.running(cfg),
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

    def start(kind: str, work: Callable[[Job], Any], use_lock: bool = True) -> dict:
        job = Job(kind)
        jobs[job.id] = job

        def runner():
            try:
                if use_lock:
                    with lock:
                        job.result = work(job)
                else:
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
            from ..diagnostics import diagnose
            brain = factory(body.model, body.critic)
            res = brain.ask(body.question, set(body.sources) if body.sources else None,
                            on_event=lambda ev: job.emit(ev.kind, ev.data))
            out = res.to_dict()
            if res.run_file:
                out["diagnosis"] = diagnose(json.loads(Path(res.run_file).read_text(encoding="utf-8")))
            return out
        return start("ask", work)

    @app.post("/api/eval")
    def run_eval(body: EvalIn):
        from .. import evaluation

        if body.suite not in ("controlada", "base"):
            raise HTTPException(400, "suite deve ser 'controlada' ou 'base'")
        if body.suite == "base" and not body.custom_cases:
            raise HTTPException(400, "a suite 'base' exige casos (custom_cases) com o que a resposta deve conter")
        for c in body.custom_cases or []:
            if not c.get("id") or not c.get("question"):
                raise HTTPException(400, "cada caso precisa de 'id' e 'question'")

        def work(job: Job):
            cases = body.custom_cases or evaluation.load_cases(None, body.cases)
            return evaluation.run(cfg, body.models, cases, None, body.critic,
                                  on_progress=lambda e: job.emit("eval", e),
                                  use_current_base=body.suite == "base", brain_factory=eval_brain_factory)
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

    def find_run(name: str) -> Path:
        name = Path(name).name
        cands = [cfg.runs_dir / name] + sorted((cfg.data_dir / "evals").glob(f"*/runs/{name}"))
        for f in cands:
            if f.exists():
                return f
        raise HTTPException(404, "registro inexistente")

    @app.get("/api/runs/{name}")
    def run_file(name: str):
        f = find_run(name)
        return FileResponse(f, media_type="application/json", filename=f.name)

    @app.get("/api/runs/{name}/diagnosis")
    def run_diagnosis(name: str):
        from ..diagnostics import diagnose
        f = find_run(name)
        run = json.loads(f.read_text(encoding="utf-8"))
        return run.get("diagnosis") or diagnose(run)

    @app.get("/api/diagnostics.zip")
    def diagnostics():
        buf = io.BytesIO()
        from ..diagnostics import diagnose
        from ..shared.health import check
        summary = []
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ambiente.json", json.dumps({**check(cfg), "config": {k: str(v) for k, v in cfg.__dict__.items()},
                                                    "documents": store.documents(), "tables": store.tables()},
                                                   ensure_ascii=False, indent=2, default=str))
            if cfg.runs_dir.exists():
                for f in sorted(cfg.runs_dir.glob("*.json"))[-100:]:
                    z.write(f, f"runs/{f.name}")
                    try:
                        run = json.loads(f.read_text(encoding="utf-8"))
                        d = run.get("diagnosis") or diagnose(run)
                        summary.append({"run": f.name, "question": run.get("question"), "model": run.get("model"),
                                        "status": run.get("status"), "primary_stage": d["primary_stage"],
                                        "findings": d["findings"]})
                    except (OSError, json.JSONDecodeError, KeyError):
                        continue
            ev = cfg.data_dir / "evals"
            if ev.exists():
                for f in ev.rglob("*"):
                    if f.is_file() and f.suffix in (".md", ".json") and "fixtures" not in f.parts:
                        z.write(f, f"evals/{f.relative_to(ev)}")
            z.writestr("diagnostico_resumo.json", json.dumps(summary, ensure_ascii=False, indent=2))
            z.writestr("LEIA.txt", "Diagnostico do Campanario Brain Lab.\nambiente.json: maquina, dependencias, Ollama, "
                       "modelos, GPU, documentos.\nruns/: registro completo de cada pergunta (passos, codigo, "
                       "observacoes, ferramentas, evidencias, verificacao).\ndiagnostico_resumo.json: etapa provavel "
                       "de falha por execucao.\nevals/: relatorios de benchmark e registros.\nATENCAO: contem trechos "
                       "dos seus documentos; revise antes de compartilhar.\n")
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": "attachment; filename=brainlab_diagnostico.zip"})

    return app
