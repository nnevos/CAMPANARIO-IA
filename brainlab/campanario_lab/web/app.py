"""Brain Lab Web: laboratorio local de inteligencia (nao e a interface definitiva do Campanario).

Escuta so em 127.0.0.1 por padrao. Sem autenticacao: nao exponha na rede.
Execucoes rodam em threads; a pagina acompanha os eventos por polling (/api/jobs/{id}).

Concorrencia (sessao 4): importacoes NAO usam a trava de inferencia (a GPU); sao serializadas por uma trava
propria. Perguntas e avaliacoes compartilham a trava de inferencia e informam quando estao aguardando.
Toda operacao longa aceita cancelamento (POST /api/jobs/{id}/cancel).
"""
from __future__ import annotations

import inspect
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
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from ..shared.config import LabConfig

ALLOWED_EXT = {".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".md", ".txt"}
STATIC = Path(__file__).parent / "static"
LEIA_EVAL = ("Avaliacao do Campanario Brain Lab.\nreport.md / report.json: resultados por modelo e caso (gravados a "
             "cada caso: tambem existem em avaliacoes interrompidas).\nstatus.json: situacao da avaliacao.\n"
             "runs/: registro completo de cada pergunta.\nambiente.json: maquina, Ollama, modelos, documentos.\n"
             "ATENCAO: pode conter trechos dos seus documentos; revise antes de compartilhar.\n")


class AskIn(BaseModel):
    question: str
    model: str | None = None
    critic: str | None = None
    sources: list[int] | None = None
    resume: str | None = None            # nome do registro (runs/*.json) de uma resposta parcial a continuar


class EvalIn(BaseModel):
    models: list[str]
    suite: str = "controlada"           # controlada | geral (documentos de teste gerados) | base (importados)
    cases: list[str] | None = None      # ids da suite controlada/geral
    custom_cases: list[dict] | None = None   # casos reais (mesmo formato de evals/cases.json)
    critic: str | None = None
    repeat: int = 1                     # repeticoes de cada caso por modelo (consistencia)


class PullIn(BaseModel):
    name: str


class Job:
    MAX_EVENTS = 5000

    def __init__(self, kind: str, title: str = ""):
        self.id, self.kind, self.title = uuid.uuid4().hex[:10], kind, title
        self.events: list[dict] = []
        self.done, self.result, self.error = False, None, None
        self.started, self.finished = time.time(), None
        self.cancel = threading.Event()
        self.state = "queued"           # queued | waiting | running | done | error | cancelled
        self.dropped = 0

    def emit(self, kind: str, data: dict) -> None:
        if len(self.events) >= self.MAX_EVENTS:   # protege memoria/rede em execucoes muito longas
            self.dropped += 1
            if kind in ("tokens",) or data.get("phase") == "tokens":
                return
        self.events.append({"kind": kind, "t": round(time.time() - self.started, 2), **data})

    def summary(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "state": self.state, "done": self.done,
                "error": self.error, "started": self.started, "cancel_requested": self.cancel.is_set(),
                "elapsed": round((self.finished or time.time()) - self.started, 1)}


def ask_with_cancel(brain: Any, question: str, sources, on_event, cancel, resume_from: str | None = None):
    """Chama brain.ask repassando o cancelamento (e a continuacao) quando o cerebro, ou um substituto, os aceita."""
    try:
        params = inspect.signature(brain.ask).parameters
    except (TypeError, ValueError):
        params = {}
    kw = {}
    if "cancel" in params:
        kw["cancel"] = cancel
    if resume_from and "resume_from" in params:
        kw["resume_from"] = resume_from
    return brain.ask(question, sources, on_event, **kw)


def _short(v: Any, n: int = 160) -> Any:
    if isinstance(v, str) and len(v) > n:
        return v[:n] + "…"
    return v


def create_app(cfg: LabConfig | None = None, brain_factory: Callable[..., Any] | None = None,
               eval_brain_factory: Callable[..., Any] | None = None) -> FastAPI:
    from ..cli import make_brain, open_store
    from ..shared import models as mreg

    from .. import evaluation as evaluation_mod

    cfg = cfg or LabConfig()
    store = open_store(cfg)
    lock = threading.Lock()                # uma inferencia por vez na GPU (perguntas e avaliacoes)
    import_lock = threading.Lock()         # uma importacao pesada (Docling/OCR) por vez
    jobs: dict[str, Job] = {}
    interrupted = store.mark_interrupted_imports()   # importacoes de uma execucao anterior que caiu
    def resolve_model(name: str | None) -> str | None:
        """Sem escolha explicita: o padrao configurado, se instalado; senao o primeiro modelo instalado."""
        if name:
            return name
        names = [m["name"] for m in mreg.installed(cfg) if "embed" not in m["name"]]
        return cfg.model if (cfg.model in names or not names) else names[0]

    factory = brain_factory or (lambda model, critic: make_brain(cfg, store, resolve_model(model), critic))
    app = FastAPI(title="Campanario Brain Lab")

    @app.get("/api/whoami")
    def whoami():
        import os
        return {"app": "campanario-brainlab", "pid": os.getpid(), "data_dir": str(cfg.data_dir.resolve())}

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
        return {"controlled": evaluation.load_cases(), "general": evaluation.load_cases(suite="geral"),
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

    @app.get("/api/imports")
    def imports():
        return {"imports": store.imports(), "active": store.active_imports(), "interrupted_at_startup": interrupted}

    def import_work(import_id: int, dest: Path, name: str, job: Job | None) -> dict:
        from ..cognition.ingest import ImportCancelled
        cancel = job.cancel if job else None
        t0 = time.time()
        last = {"t": 0.0}

        def progress(stage: str, fraction: float | None, detail: str = "") -> None:
            if job:
                job.emit("import", {"stage": stage, "fraction": fraction, "detail": detail,
                                    "elapsed": round(time.time() - t0, 1)})
            if time.time() - last["t"] > 0.5 or fraction in (0.0, 1.0):   # registro persistente com folga
                last["t"] = time.time()
                store.update_import(import_id, stage=stage, progress=fraction, detail=detail)

        if job:
            job.emit("import", {"stage": "na fila", "fraction": None, "detail": "aguardando outra importacao"
                                if import_lock.locked() else "", "elapsed": 0})
        with import_lock:
            if cancel is not None and cancel.is_set():
                store.update_import(import_id, status="cancelled", stage="cancelada", finished=time.time())
                raise ImportCancelled()
            store.update_import(import_id, status="processing", stage="iniciando", started=time.time())
            try:
                res = store.add_file(dest, prefer_docling=cfg.prefer_docling, progress=progress, cancel=cancel)
            except ImportCancelled:
                store.update_import(import_id, status="cancelled", stage="cancelada", finished=time.time(),
                                    error="cancelada pelo usuario")
                raise
            except Exception as exc:
                store.update_import(import_id, status="error", stage="falhou", finished=time.time(),
                                    error=f"{type(exc).__name__}: {exc}")
                raise
            store.update_import(import_id, status="ready", stage="disponivel", progress=1.0, finished=time.time(),
                                doc_id=res.get("doc_id"), result=res)
            if job:
                job.emit("import", {"stage": "disponivel", "fraction": 1.0, "detail": res.get("status", ""),
                                    "elapsed": round(time.time() - t0, 1)})
            return {**res, "import_id": import_id, "name": name, "seconds": round(time.time() - t0, 1)}

    @app.post("/api/docs")
    async def upload(file: UploadFile = File(...), background: bool = False):
        """background=true: devolve imediatamente {job, import_id} e processa em segundo plano (interface).
        Sem o parametro: responde quando o documento estiver disponivel (scripts e testes)."""
        name = Path(file.filename or "").name
        if Path(name).suffix.lower() not in ALLOWED_EXT:
            raise HTTPException(400, f"formato nao suportado: {name or '(sem nome)'}. "
                                     f"Aceitos: {', '.join(sorted(ALLOWED_EXT))}")
        import_id = store.create_import(name, "")
        dest = cfg.data_dir / "uploads" / str(import_id) / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        try:
            with dest.open("wb") as fh:          # grava em blocos: nao segura o arquivo inteiro na memoria
                while chunk := await file.read(1 << 20):
                    fh.write(chunk)
                    size += len(chunk)
        except Exception as exc:
            store.update_import(import_id, status="error", stage="falhou no envio", finished=time.time(),
                                error=str(exc))
            raise HTTPException(500, f"falha ao receber {name}: {exc}") from exc
        if size == 0:
            store.update_import(import_id, status="error", stage="arquivo vazio", finished=time.time(),
                                error="arquivo vazio")
            raise HTTPException(400, f"arquivo vazio: {name}")
        store.update_import(import_id, path=str(dest), detail=f"{size / 1e6:.1f} MB recebidos")
        if background:
            out = start("import", lambda job: import_work(import_id, dest, name, job), use_lock=False,
                        title=name)
            store.update_import(import_id, job=out["job"])
            return {**out, "import_id": import_id, "name": name}
        try:
            return await run_in_threadpool(import_work, import_id, dest, name, None)
        except Exception as exc:
            raise HTTPException(422, f"falha ao processar {name}: {type(exc).__name__}: {exc}") from exc

    @app.get("/api/embeddings")
    def embeddings():
        return store.embedding_coverage()

    @app.post("/api/embeddings")
    def build_embeddings():
        if not store.embedder:
            raise HTTPException(400, "nenhum modelo de embedding instalado no Ollama (ex.: ollama pull "
                                     "embeddinggemma) ou BRAINLAB_EMBED_MODEL=off")

        def work(job: Job):
            def progress(stage, fraction, detail=""):
                job.emit("import", {"stage": stage, "fraction": fraction, "detail": detail})
            with import_lock:
                n = store.embed_missing(progress=progress, cancel=job.cancel)
            return {**store.embedding_coverage(), "processed": n}
        return start("embeddings", work, use_lock=False, title="busca semantica")

    @app.delete("/api/docs/{doc_id}")
    def delete(doc_id: int):
        with import_lock:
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

    def acquire(job: Job) -> bool:
        """Espera a trava de inferencia sem bloquear para sempre; informa a espera e respeita cancelamento."""
        if lock.acquire(blocking=False):
            return True
        busy = [j.title or j.kind for j in jobs.values() if j.kind in ("ask", "eval") and j.state == "running"]
        job.state = "waiting"
        job.emit("waiting", {"msg": "aguardando a operacao em andamento terminar"
                             + (f": {busy[0]}" if busy else "")})
        while not lock.acquire(timeout=0.5):
            if job.cancel.is_set():
                return False
        return True

    def start(kind: str, work: Callable[[Job], Any], use_lock: bool = True, title: str = "") -> dict:
        job = Job(kind, title)
        jobs[job.id] = job
        for old in [j for j in jobs.values() if j.done][:-50]:   # mantem so os 50 ultimos concluidos
            jobs.pop(old.id, None)

        def runner():
            from ..cognition.ingest import ImportCancelled
            from ..core.contracts import OperationCancelled
            locked = False
            try:
                if use_lock:
                    locked = acquire(job)
                    if not locked:
                        raise OperationCancelled("cancelado enquanto aguardava")
                job.state = "running"
                job.emit("started", {})
                job.result = work(job)
                cancelled = job.cancel.is_set() or (isinstance(job.result, dict) and
                                                    job.result.get("status") == "cancelled")
                job.state = "cancelled" if cancelled else "done"
            except (OperationCancelled, ImportCancelled):
                job.state, job.error = "cancelled", "cancelado pelo usuario"
                job.emit("cancelled", {})
            except Exception as exc:
                job.state = "error"
                job.error = f"{type(exc).__name__}: {exc}"
                job.emit("error", {"error": job.error})
            finally:
                if locked:
                    lock.release()
                job.finished = time.time()
                job.done = True
        threading.Thread(target=runner, daemon=True, name=f"job-{kind}-{job.id}").start()
        return {"job": job.id}

    @app.get("/api/jobs")
    def list_jobs():
        return {"jobs": [j.summary() for j in sorted(jobs.values(), key=lambda j: -j.started)][:50]}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        j = jobs.get(job_id)
        if j is None:
            raise HTTPException(404, "operacao inexistente (o servidor pode ter sido reiniciado)")
        if not j.done:
            j.cancel.set()
            j.emit("cancel_requested", {})
        return j.summary()

    @app.post("/api/ask")
    def ask(body: AskIn):
        resume_path = None
        if body.resume:
            resume_path = str(find_run(body.resume))     # valida o nome (sem caminhos arbitrarios)
            prev = json.loads(Path(resume_path).read_text(encoding="utf-8"))
            body.question = body.question.strip() or prev.get("question", "")
        if not body.question.strip():
            raise HTTPException(400, "pergunta vazia")
        active = store.active_imports()
        if active:
            raise HTTPException(409, "aguarde: documento(s) ainda em importacao: "
                                     + ", ".join(i["name"] for i in active))
        if not store.documents():
            raise HTTPException(409, "nenhum documento disponivel: importe um documento antes de perguntar")
        if body.sources:
            known = {d["id"] for d in store.documents()}
            missing = sorted(set(body.sources) - known)
            if missing:
                raise HTTPException(409, f"documento(s) {missing} nao disponivel(is); atualize a lista")

        def work(job: Job):
            from ..diagnostics import diagnose
            job.emit("info", {"msg": "carregando o modelo e preparando as ferramentas"})
            brain = factory(body.model, body.critic)

            def relay(ev):
                data = {k: _short(v) if k not in ("model_output", "code", "observations") else v
                        for k, v in ev.data.items()}
                job.emit(ev.kind, data)
            res = ask_with_cancel(brain, body.question, set(body.sources) if body.sources else None, relay,
                                  job.cancel, resume_path)
            out = res.to_dict()
            if res.run_file:
                out["diagnosis"] = diagnose(json.loads(Path(res.run_file).read_text(encoding="utf-8")))
            return out
        return start("ask", work, title=("continuação: " if resume_path else "") + body.question[:80])

    @app.post("/api/eval")
    def run_eval(body: EvalIn):
        from .. import evaluation

        if body.suite not in ("controlada", "geral", "base"):
            raise HTTPException(400, "suite deve ser 'controlada', 'geral' ou 'base'")
        if not 1 <= body.repeat <= 20:
            raise HTTPException(400, "repeticoes devem estar entre 1 e 20")
        if body.suite == "base" and not body.custom_cases:
            raise HTTPException(400, "a suite 'base' exige casos (custom_cases): com gabarito (must_include) ou marcados como exploratory")
        if not body.models:
            raise HTTPException(400, "escolha ao menos um modelo")
        for c in body.custom_cases or []:
            if not isinstance(c, dict) or not c.get("id") or not c.get("question"):
                raise HTTPException(400, "cada caso precisa de 'id' e 'question'")
        fixed_suite = "geral" if body.suite == "geral" else "controlada"
        chosen = body.custom_cases or evaluation.load_cases(None, body.cases, suite=fixed_suite)
        problems = evaluation.validate_cases(chosen)
        if problems:      # gabarito de modelo nao preenchido etc.: nao roda (nao pontuar contra texto falso)
            raise HTTPException(400, "casos invalidos: " + "; ".join(problems[:8]))
        if not chosen:
            raise HTTPException(400, "nenhum caso selecionado")
        if body.suite == "base" and not store.documents() and not store.active_imports():
            raise HTTPException(400, "a base esta vazia: importe documentos antes de rodar casos reais")

        def work(job: Job):
            if body.suite == "base":
                while store.active_imports():      # casos reais precisam dos documentos disponiveis
                    if job.cancel.is_set():
                        return {"status": "cancelled"}
                    job.emit("eval", {"phase": "prepare", "msg": "aguardando importacoes terminarem"})
                    time.sleep(1)
            cases = chosen
            factory_ = None
            if eval_brain_factory is not None:     # cerebros injetados (testes) podem nao aceitar cancel
                def factory_(c_, s_, m_, cr_):
                    b = eval_brain_factory(c_, s_, m_, cr_)

                    class _Compat:
                        def ask(self, q, sources=None, on_event=None, cancel=None):
                            return ask_with_cancel(b, q, sources, on_event, cancel)
                    return _Compat()
            return evaluation.run(cfg, body.models, cases, None, body.critic,
                                  on_progress=lambda e: job.emit("eval", e),
                                  use_current_base=body.suite == "base", brain_factory=factory_, cancel=job.cancel,
                                  repeat=body.repeat, suite=fixed_suite)
        label = f"benchmark {body.suite}: {', '.join(body.models)}" + (f" ×{body.repeat}" if body.repeat > 1 else "")
        return start("eval", work, title=label)

    def eval_dir(eid: str) -> Path:
        if not evaluation_mod.EVAL_ID.fullmatch(eid):
            raise HTTPException(400, "identificador de avaliacao invalido")
        d = cfg.data_dir / "evals" / eid
        if not d.is_dir():
            raise HTTPException(404, "avaliacao inexistente")
        return d

    @app.get("/api/evals")
    def evals_history():
        return {"evals": evaluation_mod.history(cfg)}

    @app.get("/api/evals/{eid}")
    def eval_detail(eid: str):
        f = eval_dir(eid) / "report.json"
        if not f.exists():
            raise HTTPException(404, "relatorio ainda nao gravado")
        data = json.loads(f.read_text(encoding="utf-8"))
        hist = {e["id"]: e for e in evaluation_mod.history(cfg, 500)}
        if eid in hist:
            data["status"] = {**data.get("status", {}), "status": hist[eid]["status"]}
        return data

    @app.get("/api/evals/{eid}/report.md")
    def eval_md(eid: str):
        f = eval_dir(eid) / "report.md"
        if not f.exists():
            raise HTTPException(404, "relatorio Markdown ainda nao gravado")
        return FileResponse(f, media_type="text/markdown; charset=utf-8", filename=f"avaliacao_{eid}.md")

    @app.get("/api/evals/{eid}/report.json")
    def eval_json(eid: str):
        f = eval_dir(eid) / "report.json"
        if not f.exists():
            raise HTTPException(404, "relatorio JSON ainda nao gravado")
        return FileResponse(f, media_type="application/json", filename=f"avaliacao_{eid}.json")

    @app.get("/api/evals/{eid}/download.zip")
    def eval_zip(eid: str):
        d = eval_dir(eid)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ambiente.json", json.dumps(env_snapshot(), ensure_ascii=False, indent=2, default=str))
            for f in sorted(d.rglob("*")):
                if f.is_file() and "fixtures" not in f.relative_to(d).parts and f.suffix in (".md", ".json"):
                    z.write(f, f"{eid}/{f.relative_to(d)}")
            z.writestr("LEIA.txt", LEIA_EVAL)
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f"attachment; filename=avaliacao_{eid}.zip"})

    def env_snapshot() -> dict:
        from ..shared.health import check
        try:
            h = check(cfg)
        except Exception as exc:   # o diagnostico nao pode falhar por causa da verificacao de ambiente
            h = {"error": f"{type(exc).__name__}: {exc}"}
        return {**h, "config": {k: str(v) for k, v in cfg.__dict__.items()},
                "documents": store.documents(), "tables": store.tables(), "imports": store.imports()}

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
        summary = []
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("ambiente.json", json.dumps(env_snapshot(), ensure_ascii=False, indent=2, default=str))
            convs = []
            if cfg.runs_dir.exists():
                # sessao 7: TODAS as conversas livres recentes (antes: 100), com registro completo e um indice legivel
                for f in sorted(cfg.runs_dir.glob("*.json"))[-300:]:
                    z.write(f, f"runs/{f.name}")
                    try:
                        run = json.loads(f.read_text(encoding="utf-8"))
                        d = run.get("diagnosis") or diagnose(run)
                        summary.append({"run": f.name, "question": run.get("question"), "model": run.get("model"),
                                        "status": run.get("status"), "primary_stage": d["primary_stage"],
                                        "findings": d["findings"]})
                        convs.append(_conversation_md(f.name, run, d))
                    except (OSError, json.JSONDecodeError, KeyError):
                        continue
            z.writestr("conversas.md", "# Conversas livres (registro completo em runs/)\n\n" + "\n\n".join(convs))
            ev = cfg.data_dir / "evals"
            if ev.exists():
                for f in ev.rglob("*"):
                    if f.is_file() and f.suffix in (".md", ".json") and "fixtures" not in f.parts:
                        z.write(f, f"evals/{f.relative_to(ev)}")
            z.writestr("diagnostico_resumo.json", json.dumps(summary, ensure_ascii=False, indent=2))
            z.writestr("LEIA.txt", "Diagnostico do Campanario Brain Lab.\nambiente.json: maquina, dependencias, Ollama, "
                       "modelos, GPU, documentos, versao do codigo.\nconversas.md: cada conversa livre com pergunta, resposta, plano, "
                       "avaliacao da entrega e verificacao.\nruns/: registro completo de cada pergunta (passos, codigo, "
                       "observacoes, ferramentas, evidencias, verificacao).\ndiagnostico_resumo.json: etapa provavel "
                       "de falha por execucao.\nevals/: relatorios de benchmark e registros.\nATENCAO: contem trechos "
                       "dos seus documentos; revise antes de compartilhar.\n")
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": "attachment; filename=brainlab_diagnostico.zip"})

    return app


def _conversation_md(name: str, run: dict, diag: dict) -> str:
    """Resumo legivel de uma conversa livre para o ZIP de diagnostico (o JSON completo vai junto em runs/)."""
    plan = run.get("plan") or {}
    dl = run.get("delivery") or {}
    v = run.get("version") or {}
    lines = [f"## {run.get('question')}", f"`{name}` · status **{run.get('status')}** · modelo {run.get('model')} · "
             f"{len(run.get('steps') or [])} passos · {round(run.get('seconds') or 0, 1)} s · "
             f"variante {run.get('variant', '-')} · codigo {v.get('code_hash', '-')}"
             + (f" · continuacao de {Path(run['resumed_from']).name}" if run.get("resumed_from") else ""), "",
             "**Resposta entregue:**", "", str(run.get("answer_text") or run.get("text") or "")[:4000], ""]
    if plan.get("requirements"):
        lines += ["**Plano:** " + str(plan.get("deliverable") or "")] + [
            f"- {r['id']} [{(dl.get('requirements') or {}).get(r['id'], r.get('status'))}] {r['text']}"
            for r in plan["requirements"]]
    if dl.get("dimensions"):
        lines.append("**Entrega:** " + " · ".join(f"{k}: {x}" for k, x in dl["dimensions"].items()))
    for k in ("issues", "alerts"):
        if dl.get(k):
            lines.append(f"**{k}:** " + " | ".join(dl[k]))
    if run.get("blocks"):
        lines.append("**Bloqueios da verificacao:** " + " | ".join(run["blocks"]))
    tools = [c.get("tool") or c.get("name") for c in run.get("tool_calls") or [] if isinstance(c, dict)]
    lines.append(f"**Ferramentas ({len(tools)}):** " + ", ".join(t for t in tools[:40] if t))
    lines.append(f"**Etapa provavel:** {diag.get('primary_stage')} · " + "; ".join(
        f"{f['stage']} ({f['severity']}): {f.get('why', '')[:200]}" for f in diag.get("findings") or [])[:1500])
    return "\n".join(lines)
