"""Avaliacao comparativa do Cognition Brain com MODELOS REAIS (Ollama).

Cada execucao usa uma base ISOLADA (fixtures ineditas geradas na hora, ou uma pasta de documentos reais) e os
mesmos casos para todos os modelos. Mede: acerto, verificacao, tipo epistemico, latencia, passos, ferramentas,
tokens e memoria (VRAM/RAM via /api/ps). Nunca usa modelo simulado: sem Ollama, nao roda.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
import unicodedata
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from .shared.config import LabConfig

EVALS = Path(__file__).resolve().parent.parent / "evals"


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def score(case: dict, res) -> dict:
    text = fold(res.text)
    kinds = {c.kind for c in res.answer.claims} if res.answer else set()
    checks = {
        "verificada": res.status == "ok",
        "conteudo": all(any(fold(x) in text for x in g) for g in case.get("must_include", [])),
        "sem_invencao": not any(fold(x) in text for x in case.get("must_not_include", [])),
        "tipo_epistemico": bool(kinds & set(case.get("kinds_any", []))) if case.get("kinds_any") else True,
    }
    return {"ok": all(checks.values()), "checks": checks, "kinds": sorted(kinds)}


def load_cases(path: Path | None = None, only: list[str] | None = None) -> list[dict]:
    cases = json.loads((path or EVALS / "cases.json").read_text(encoding="utf-8"))
    return [c for c in cases if not only or c["id"] in only]


def run(cfg: LabConfig, models: list[str], cases: list[dict], docs_dir: Path | None = None,
        critic: str | None = None, on_progress: Callable[[dict], None] | None = None,
        use_current_base: bool = False, brain_factory: Callable | None = None) -> dict:
    """use_current_base=True: casos reais contra os documentos ja importados (base principal, so leitura).
    brain_factory(cfg, store, model, critic): injecao para testes deterministicos."""
    from .cli import make_brain, open_store
    from .diagnostics import diagnose
    from .shared import models as mreg
    from .shared.llm import ollama_available

    if brain_factory is None and not ollama_available(cfg.ollama_url):
        raise RuntimeError(f"Ollama indisponivel em {cfg.ollama_url}: avaliacao com modelo real nao pode rodar")
    out = cfg.data_dir / "evals" / time.strftime("%Y%m%d-%H%M%S")
    ecfg = replace(cfg, data_dir=out)
    out.mkdir(parents=True, exist_ok=True)
    if use_current_base:
        store = open_store(cfg)
        if not store.documents():
            raise RuntimeError("a base esta vazia: importe documentos antes de rodar casos reais")
    elif docs_dir is None:
        sys.path.insert(0, str(EVALS))
        import make_fixtures

        docs_dir = out / "fixtures"
        make_fixtures.main(str(docs_dir))
    if not use_current_base:
        store = open_store(ecfg)
        for f in sorted(Path(docs_dir).iterdir()):
            if f.is_file():
                store.add_file(f)
    rows: list[dict] = []
    for model in models:
        brain = (brain_factory or make_brain)(ecfg, store, model, critic)
        for c in cases:
            if on_progress:
                on_progress({"model": model, "case": c["id"], "status": "running"})
            res = brain.ask(c["question"])
            s = score(c, res)
            run_data = json.loads(Path(res.run_file).read_text(encoding="utf-8"))
            diag = diagnose(run_data, c.get("must_include") or None, store)
            if s["ok"]:
                diag["primary_stage"] = None
            run_data["diagnosis"] = diag
            Path(res.run_file).write_text(json.dumps(run_data, ensure_ascii=False, indent=2, default=str),
                                          encoding="utf-8")
            mem = mreg.running(ecfg)
            row = {"model": model, "id": c["id"], "competencia": c.get("competencia", ""), **s,
                   "status": res.status, "seconds": round(res.seconds, 1), "steps": res.steps,
                   "tool_calls": len(res.tool_calls), "tokens_in": res.token_usage.get("input", 0),
                   "tokens_out": res.token_usage.get("output", 0),
                   "vram_gb": max([m["vram_gb"] for m in mem if m["name"].startswith(model.split(":")[0])] or [0]),
                   "ram_gb": max([m["size_gb"] - m["vram_gb"] for m in mem if m["name"].startswith(model.split(":")[0])] or [0]),
                   "critic_unsupported": sum(1 for r in res.critic if r.get("verdict") == "unsupported"),
                   "failure_stage": diag["primary_stage"], "findings": diag["findings"],
                   "question": c["question"], "run_file": res.run_file, "text": res.text}
            rows.append(row)
            if on_progress:
                on_progress({"model": model, "case": c["id"], "status": "done", "ok": s["ok"]})
    summary = summarize(rows, models)
    (out / "report.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    (out / "report.md").write_text(to_markdown(summary, rows, ecfg), encoding="utf-8")
    shutil.copy(EVALS / "cases.json", out / "cases_used.json") if (EVALS / "cases.json").exists() else None
    return {"dir": str(out), "summary": summary, "rows": rows}


def summarize(rows: list[dict], models: list[str]) -> list[dict]:
    out = []
    for m in models:
        r = [x for x in rows if x["model"] == m]
        if not r:
            continue
        out.append({"model": m, "passed": sum(x["ok"] for x in r), "total": len(r),
                    "verified_rate": round(sum(x["status"] == "ok" for x in r) / len(r), 2),
                    "mean_seconds": round(sum(x["seconds"] for x in r) / len(r), 1),
                    "mean_steps": round(sum(x["steps"] for x in r) / len(r), 1),
                    "peak_vram_gb": max(x["vram_gb"] for x in r), "peak_ram_gb": max(x["ram_gb"] for x in r),
                    "failures_by_stage": {st: sum(1 for x in r if x.get("failure_stage") == st)
                                          for st in {x.get("failure_stage") for x in r} if st}})
    return out


def to_markdown(summary: list[dict], rows: list[dict], cfg: LabConfig) -> str:
    L = ["# Avaliação Cognition Brain (modelos reais)", "", f"num_ctx padrão {cfg.num_ctx} · {time.ctime()}", "",
         "| modelo | aprovados | verificadas | s médio | passos | VRAM pico | RAM pico |", "|---|---|---|---|---|---|---|"]
    for s in summary:
        L.append(f"| {s['model']} | {s['passed']}/{s['total']} | {s['verified_rate']:.0%} | {s['mean_seconds']} | "
                 f"{s['mean_steps']} | {s['peak_vram_gb']} GB | {s['peak_ram_gb']} GB |")
    for s in summary:
        if s.get("failures_by_stage"):
            L.append(f"\nFalhas de {s['model']} por etapa: " +
                     ", ".join(f"{k}={v}" for k, v in s["failures_by_stage"].items()))
    L += ["", "| modelo | caso | competência | ok | verif. | conteúdo | sem invenção | tipo | etapa da falha | s | passos |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ch = r["checks"]
        L.append(f"| {r['model']} | {r['id']} | {r['competencia']} | {'✅' if r['ok'] else '❌'} | {ch['verificada']} | "
                 f"{ch['conteudo']} | {ch['sem_invencao']} | {ch['tipo_epistemico']} | {r.get('failure_stage') or '-'} | "
                 f"{r['seconds']} | {r['steps']} |")
    return "\n".join(L)
