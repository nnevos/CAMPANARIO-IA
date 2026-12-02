"""Avaliacao comparativa do Cognition Brain com MODELOS REAIS (Ollama).

Cada execucao usa uma base ISOLADA (fixtures ineditas geradas na hora, ou uma pasta de documentos reais) e os
mesmos casos para todos os modelos. Mede: acerto, verificacao, tipo epistemico, latencia, passos, ferramentas,
tokens e memoria (VRAM/RAM via /api/ps). Nunca usa modelo simulado: sem Ollama, nao roda.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from .shared.config import LabConfig

EVALS = Path(__file__).resolve().parent.parent / "evals"
EVAL_ID = re.compile(r"\d{8}-\d{6}")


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


def _write_report(out: Path, state: dict, rows: list[dict], models: list[str], ecfg: LabConfig) -> None:
    """Grava status e relatorios a cada caso concluido (sobrevive a interrupcoes). Escrita atomica."""
    summary = summarize(rows, models)
    state = {**state, "summary": summary, "done_cases": len(rows), "updated": time.time()}
    for name, text in (("status.json", json.dumps(state, ensure_ascii=False, indent=2)),
                       ("report.json", json.dumps({"status": state, "summary": summary, "rows": rows},
                                                  ensure_ascii=False, indent=2, default=str)),
                       ("report.md", to_markdown(summary, rows, ecfg, state))):
        tmp = out / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(out / name)


def run(cfg: LabConfig, models: list[str], cases: list[dict], docs_dir: Path | None = None,
        critic: str | None = None, on_progress: Callable[[dict], None] | None = None,
        use_current_base: bool = False, brain_factory: Callable | None = None, cancel=None) -> dict:
    """use_current_base=True: casos reais contra os documentos ja importados (base principal, so leitura).
    brain_factory(cfg, store, model, critic): injecao para testes deterministicos.
    cancel: objeto com is_set(); interrompe a pergunta em andamento e preserva os resultados ja obtidos."""
    from .cli import make_brain, open_store
    from .diagnostics import diagnose
    from .shared import models as mreg
    from .shared.llm import ollama_available

    emit = on_progress or (lambda e: None)
    if brain_factory is None and not ollama_available(cfg.ollama_url):
        raise RuntimeError(f"Ollama indisponivel em {cfg.ollama_url}: avaliacao com modelo real nao pode rodar")
    out = cfg.data_dir / "evals" / time.strftime("%Y%m%d-%H%M%S")
    while out.exists():          # duas avaliacoes no mesmo segundo
        time.sleep(1)
        out = cfg.data_dir / "evals" / time.strftime("%Y%m%d-%H%M%S")
    ecfg = replace(cfg, data_dir=out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cases_used.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    total = len(models) * len(cases)
    state = {"id": out.name, "status": "running", "models": models, "total": total,
             "suite": "base" if use_current_base else ("pasta" if docs_dir else "controlada"),
             "started": time.time(), "finished": None, "error": None, "pid": os.getpid()}
    rows: list[dict] = []
    _write_report(out, state, rows, models, ecfg)
    emit({"phase": "start", "id": out.name, "dir": str(out), "total": total, "models": models,
          "cases": [c["id"] for c in cases]})
    try:
        if use_current_base:
            store = open_store(cfg)
            if not store.documents():
                raise RuntimeError("a base esta vazia: importe documentos antes de rodar casos reais")
        else:
            if docs_dir is None:
                sys.path.insert(0, str(EVALS))
                import make_fixtures

                docs_dir = out / "fixtures"
                make_fixtures.main(str(docs_dir))
            store = open_store(ecfg)
            files = [f for f in sorted(Path(docs_dir).iterdir()) if f.is_file()]
            for i, f in enumerate(files):
                emit({"phase": "prepare", "msg": f"importando {f.name} ({i + 1}/{len(files)})"})
                store.add_file(f, cancel=cancel)
        index = 0
        for model in models:
            if cancel is not None and cancel.is_set():
                break
            brain = (brain_factory or make_brain)(ecfg, store, model, critic)
            for c in cases:
                if cancel is not None and cancel.is_set():
                    break
                index += 1
                emit({"phase": "case", "model": model, "case": c["id"], "status": "running", "index": index,
                      "total": total, "question": c["question"]})
                kw = {"cancel": cancel} if cancel is not None else {}
                res = brain.ask(c["question"], on_event=lambda ev, m=model, cid=c["id"]: emit(
                    {**{k: v for k, v in ev.data.items() if k in ("tool", "step", "ok", "error", "seconds",
                                                                    "tokens", "status", "call", "lines")},
                     "phase": "activity", "sub": ev.data.get("phase"), "model": m, "case": cid,
                     "event": ev.kind}), **kw)
                if res.status == "cancelled":
                    break
                s = score(c, res)
                run_data = json.loads(Path(res.run_file).read_text(encoding="utf-8"))
                diag = diagnose(run_data, c.get("must_include") or None, store)
                if s["ok"]:
                    diag["primary_stage"] = None
                run_data["diagnosis"] = diag
                Path(res.run_file).write_text(json.dumps(run_data, ensure_ascii=False, indent=2, default=str),
                                              encoding="utf-8")
                mem = mreg.running(ecfg)
                mine = [m for m in mem if m["name"].startswith(model.split(":")[0])]
                row = {"model": model, "id": c["id"], "competencia": c.get("competencia", ""), **s,
                       "status": res.status, "seconds": round(res.seconds, 1), "steps": res.steps,
                       "tool_calls": len(res.tool_calls), "tokens_in": res.token_usage.get("input", 0),
                       "tokens_out": res.token_usage.get("output", 0),
                       "vram_gb": max([m["vram_gb"] for m in mine] or [0]),
                       "ram_gb": max([m["size_gb"] - m["vram_gb"] for m in mine] or [0]),
                       "critic_unsupported": sum(1 for r in res.critic if r.get("verdict") == "unsupported"),
                       "failure_stage": diag["primary_stage"], "findings": diag["findings"],
                       "question": c["question"], "run_file": res.run_file, "text": res.text, "error": res.error}
                rows.append(row)
                _write_report(out, state, rows, models, ecfg)
                emit({"phase": "case", "model": model, "case": c["id"], "status": "done", "ok": s["ok"],
                      "index": index, "total": total, "seconds": row["seconds"],
                      "failure_stage": row["failure_stage"]})
        state["status"] = "cancelled" if (cancel is not None and cancel.is_set()) else "completed"
    except BaseException as exc:
        state["status"], state["error"] = "error", f"{type(exc).__name__}: {exc}"
        raise
    finally:
        state["finished"] = time.time()
        _write_report(out, state, rows, models, ecfg)
    summary = summarize(rows, models)
    emit({"phase": "end", "status": state["status"], "id": out.name})
    return {"id": out.name, "dir": str(out), "status": state["status"], "summary": summary, "rows": rows}


def history(cfg: LabConfig, limit: int = 50) -> list[dict]:
    """Avaliacoes anteriores (mais recentes primeiro). 'running' de processo encerrado vira 'interrupted'."""
    base = cfg.data_dir / "evals"
    out = []
    for d in sorted(base.glob("*"), reverse=True) if base.exists() else []:
        if not (d.is_dir() and EVAL_ID.fullmatch(d.name)):
            continue
        try:
            st = json.loads((d / "status.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rep = d / "report.json"     # avaliacoes antigas (sessao 3) so tinham report.json
            if not rep.exists():
                continue
            try:
                data = json.loads(rep.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            rows = data.get("rows", [])
            st = {"id": d.name, "status": "completed", "summary": data.get("summary", []),
                  "done_cases": len(rows), "total": len(rows),
                  "models": sorted({r["model"] for r in rows})}
        if st.get("status") == "running" and st.get("pid") != os.getpid():
            st["status"] = "interrupted"
        st["id"] = d.name
        out.append(st)
        if len(out) >= limit:
            break
    return out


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


STATUS_PT = {"running": "em andamento (parcial)", "completed": "concluída", "cancelled": "cancelada (parcial)",
             "error": "interrompida por erro (parcial)", "interrupted": "interrompida (parcial)"}


def to_markdown(summary: list[dict], rows: list[dict], cfg: LabConfig, state: dict | None = None) -> str:
    st = state or {}
    head = f"Situação: **{STATUS_PT.get(st.get('status'), st.get('status', '-'))}** · {len(rows)}/{st.get('total', len(rows))} execuções"
    if st.get("error"):
        head += f" · erro: {st['error']}"
    L = ["# Avaliação Cognition Brain (modelos reais)", "", head, "",
         f"num_ctx padrão {cfg.num_ctx} · {time.ctime()}", "",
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
