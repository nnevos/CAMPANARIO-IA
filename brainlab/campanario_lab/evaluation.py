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


# texto de modelo de caso nao preenchido (o modelo em evals/real_cases.template.json usa "PREENCHA ...")
PLACEHOLDER = re.compile(r"preench|\bTODO\b|\bXXX+\b|^\s*\.\.\.\s*$", re.I)
SUITES = {"controlada": ("cases.json", "main"), "geral": ("cases_geral.json", "main_geral")}


def is_exploratory(case: dict) -> bool:
    """Caso sem gabarito: roda e registra tudo, mas NAO e pontuado quanto a correcao factual."""
    if case.get("exploratory"):
        return True
    return not (case.get("must_include") or case.get("must_not_include") or case.get("kinds_any")
                or case.get("requirements") or case.get("expected_values"))


def case_requirements(case: dict) -> list[dict]:
    """Requisitos independentes do caso: `requirements` nomeados + grupos de `must_include` (compatibilidade)."""
    reqs = [{"id": r.get("id") or f"req{i + 1}", "any": list(r.get("any") or [])}
            for i, r in enumerate(case.get("requirements") or [])]
    reqs += [{"id": f"contem:{g[0]}", "any": list(g)} for g in (case.get("must_include") or []) if g]
    return reqs


def validate_case(case: dict) -> list[str]:
    """Problemas que impedem rodar o caso (gabarito de modelo nao preenchido, formato invalido)."""
    cid = case.get("id") or "?"
    errs = []
    if not str(case.get("id") or "").strip():
        errs.append("caso sem 'id'")
    if not str(case.get("question") or "").strip():
        errs.append(f"{cid}: sem 'question'")
    elif PLACEHOLDER.search(case["question"]):
        errs.append(f"{cid}: a pergunta ainda contem texto de preenchimento")
    groups = case.get("must_include") or []
    if not isinstance(groups, list) or any(not isinstance(g, list) for g in groups):
        errs.append(f"{cid}: 'must_include' deve ser uma lista de grupos (listas de termos alternativos)")
        groups = []
    for g in groups:
        if not g or any(not str(t).strip() for t in g):
            errs.append(f"{cid}: grupo vazio ou termo em branco em 'must_include'")
        elif any(PLACEHOLDER.search(str(t)) for t in g):
            errs.append(f"{cid}: 'must_include' contem texto de modelo nao preenchido ({g[0][:60]!r}); "
                        "escreva o termo esperado ou marque o caso como exploratory")
    for t in case.get("must_not_include") or []:
        if not str(t).strip() or PLACEHOLDER.search(str(t)):
            errs.append(f"{cid}: termo invalido em 'must_not_include' ({t!r})")
    for r in case.get("requirements") or []:
        terms = r.get("any") if isinstance(r, dict) else None
        if not isinstance(terms, list) or not terms or any(not str(t).strip() for t in terms):
            errs.append(f"{cid}: requisito sem termos validos em 'requirements' ({r!r:.80})")
        elif any(PLACEHOLDER.search(str(t)) for t in terms):
            errs.append(f"{cid}: 'requirements' contem texto de preenchimento ({terms[0][:60]!r})")
    for v in case.get("expected_values") or []:
        if not isinstance(v, dict) or not isinstance(v.get("value"), (int, float)):
            errs.append(f"{cid}: 'expected_values' exige itens {{id, value numerico, tol}} ({v!r:.80})")
    from .cognition.answer import KINDS
    bad = [k for k in case.get("kinds_any") or [] if k not in KINDS]
    if bad:
        errs.append(f"{cid}: tipos epistemicos desconhecidos em 'kinds_any': {bad} (validos: {list(KINDS)})")
    return errs


def validate_cases(cases: list[dict]) -> list[str]:
    errs = [e for c in cases for e in validate_case(c)]
    ids = [c.get("id") for c in cases]
    errs += [f"id repetido: {i}" for i in sorted({i for i in ids if ids.count(i) > 1 and i})]
    return errs


def _answer_numbers(text: str) -> set[float]:
    from .cognition.answer import numbers
    # "1.234,50" -> 1234.5 alem da leitura direta; tolera milhar com ponto e decimal com virgula
    extra = {round(float(m.replace(".", "").replace(",", ".")), 4)
             for m in re.findall(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", text or "")}
    return numbers(text) | extra


def score(case: dict, res) -> dict:
    """Pontua a RESPOSTA ENTREGUE (answer_text), nao o texto com afirmacoes, citacoes e lacunas: na sessao 5,
    "Arco longo" (sem o peso pedido) passava porque o peso estava numa afirmacao do detalhamento.
    Cada requisito e avaliado de forma independente; ok so com todos atendidos; `score` = fracao atendida."""
    delivered = getattr(res, "answer_text", "") or res.text
    text = fold(delivered)
    kinds = {c.kind for c in res.answer.claims} if res.answer else set()
    if is_exploratory(case):    # sem gabarito: so registra; correcao factual nao avaliada
        return {"ok": None, "checks": {"verificada": res.status == "ok"}, "kinds": sorted(kinds),
                "exploratory": True, "score": None, "requirements": {}}
    reqs = {r["id"]: any(fold(x) in text for x in r["any"]) for r in case_requirements(case)}
    nums = _answer_numbers(delivered)
    for v in case.get("expected_values") or []:
        tol = float(v.get("tol", 0.01))
        reqs[f"valor:{v.get('id') or v['value']}"] = any(abs(n - float(v["value"])) <= tol for n in nums)
    wrong = [x for x in case.get("must_not_include", []) if fold(x) in text]
    checks = {
        "verificada": res.status == "ok",
        "conteudo": all(reqs.values()) if reqs else True,
        "sem_invencao": not wrong,
        "tipo_epistemico": bool(kinds & set(case.get("kinds_any", []))) if case.get("kinds_any") else True,
    }
    parts = list(reqs.values()) + [checks["sem_invencao"], checks["tipo_epistemico"], checks["verificada"]]
    return {"ok": all(checks.values()), "checks": checks, "kinds": sorted(kinds), "exploratory": False,
            "requirements": reqs, "wrong_claims": wrong, "score": round(sum(parts) / len(parts), 2)}


def load_cases(path: Path | None = None, only: list[str] | None = None, suite: str = "controlada") -> list[dict]:
    cases = json.loads((path or EVALS / SUITES[suite][0]).read_text(encoding="utf-8"))
    return [c for c in cases if not only or c["id"] in only]


def _version(pkg: str) -> str | None:
    try:
        from importlib.metadata import version
        return version(pkg)
    except Exception:  # noqa: BLE001
        return None


def environment(cfg: LabConfig, models: list[str], critic: str | None, repeat: int, suite: str) -> dict:
    """Configuracao completa da avaliacao (reprodutibilidade): modelos, parametros, versoes, hardware visivel."""
    import platform
    import subprocess

    import httpx

    from .shared import models as mreg

    ollama = None
    try:
        ollama = httpx.get(f"{cfg.ollama_url}/api/version", timeout=3).json().get("version")
    except Exception:  # noqa: BLE001
        pass
    inst = {m["name"]: m for m in mreg.installed(cfg)}
    from .shared.version import version_info
    ver = version_info()
    commit = ver["git_commit"]
    try:
        from .cli import resolve_embed_model
        embed = resolve_embed_model(cfg) or "off"
    except Exception:  # noqa: BLE001
        embed = cfg.embed_model
    return {"suite": suite, "models": models, "model_details": {m: inst.get(m) for m in models},
            "critic": critic, "repeat": repeat, "num_ctx": cfg.num_ctx, "temperature": cfg.temperature,
            "max_steps": cfg.max_steps, "extra_steps": cfg.extra_steps, "pdf_engine": cfg.pdf_engine,
            "embed_model": embed, "ollama_url": cfg.ollama_url, "ollama_version": ollama,
            "python": platform.python_version(), "platform": platform.platform(), "git_commit": commit,
            "version": ver,
            "packages": {p: _version(p) for p in ("smolagents", "docling", "docling-core", "pdfplumber", "pandas",
                                                   "httpx", "fastapi")}}


def consistency(rows: list[dict]) -> list[dict]:
    """Concordancia entre repeticoes do mesmo caso com o mesmo modelo."""
    import difflib
    from itertools import combinations

    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((r["model"], r["id"]), []).append(r)
    out = []
    for (model, cid), rs in groups.items():
        if len(rs) < 2:
            continue
        texts = [fold(r.get("answer_text") or r.get("text") or "") for r in rs]
        sims = [difflib.SequenceMatcher(None, a, b).ratio() for a, b in combinations(texts, 2)]
        oks = [r["ok"] for r in rs if r["ok"] is not None]
        ver = [r["status"] == "ok" for r in rs]
        out.append({"model": model, "id": cid, "runs": len(rs),
                    "passed": sum(1 for o in oks if o) if oks else None,
                    "ok_agreement": round(max(oks.count(True), oks.count(False)) / len(oks), 2) if oks else None,
                    "verified_agreement": round(max(ver.count(True), ver.count(False)) / len(ver), 2),
                    "answer_similarity": round(sum(sims) / len(sims), 2),
                    "stages": sorted({r.get("failure_stage") for r in rs if r.get("failure_stage")})})
    return out


def _write_report(out: Path, state: dict, rows: list[dict], models: list[str], ecfg: LabConfig) -> None:
    """Grava status e relatorios a cada caso concluido (sobrevive a interrupcoes). Escrita atomica."""
    summary = summarize(rows, models)
    cons = consistency(rows)
    state = {**state, "summary": summary, "done_cases": len(rows), "updated": time.time()}
    for name, text in (("status.json", json.dumps(state, ensure_ascii=False, indent=2, default=str)),
                       ("report.json", json.dumps({"status": state, "summary": summary, "consistency": cons,
                                                   "rows": rows}, ensure_ascii=False, indent=2, default=str)),
                       ("report.md", to_markdown(summary, rows, ecfg, state, cons))):
        tmp = out / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(out / name)


def run(cfg: LabConfig, models: list[str], cases: list[dict], docs_dir: Path | None = None,
        critic: str | None = None, on_progress: Callable[[dict], None] | None = None,
        use_current_base: bool = False, brain_factory: Callable | None = None, cancel=None,
        repeat: int = 1, suite: str = "controlada", variants: list[str] | None = None) -> dict:
    """use_current_base=True: casos reais contra os documentos ja importados (base principal, so leitura).
    brain_factory(cfg, store, model, critic): injecao para testes deterministicos.
    cancel: objeto com is_set(); interrompe a pergunta em andamento e preserva os resultados ja obtidos.
    repeat: quantas vezes cada caso roda por modelo (mede consistencia). suite: 'controlada' | 'geral' (fixtures).
    variants (sessao 7): 'completo' (plano, requisitos, secoes) e/ou 'simples' (mesmo motor, ferramentas e
    verificacao, SEM os mecanismos de acompanhamento). Experimento controlado: mesma suite, mesmo modelo; as linhas
    da variante simples aparecem como "<modelo> [simples]".
    Casos com gabarito invalido (texto de preenchimento, grupos vazios) impedem a execucao (ValueError)."""
    from .cli import make_brain, open_store
    from .diagnostics import diagnose
    from .shared import models as mreg
    from .shared.llm import ollama_available

    problems = validate_cases(cases)
    if problems:
        raise ValueError("casos invalidos — corrija antes de rodar: " + "; ".join(problems[:12]))
    if not cases:
        raise ValueError("nenhum caso para rodar")
    repeat = max(1, min(int(repeat or 1), 20))
    if suite not in SUITES:
        raise ValueError(f"suite desconhecida: {suite}")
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
    variants = [v for v in (variants or ["completo"]) if v in ("completo", "simples")] or ["completo"]
    total = len(models) * len(cases) * repeat * len(variants)
    labels = [m if v == "completo" else f"{m} [simples]" for m in models for v in variants]
    suite_name = "base" if use_current_base else ("pasta" if docs_dir else suite)
    state = {"id": out.name, "status": "running", "models": models, "total": total, "repeat": repeat,
             "suite": suite_name, "started": time.time(), "finished": None, "error": None, "pid": os.getpid(),
             "exploratory_cases": [c["id"] for c in cases if is_exploratory(c)],
             "variants": variants, "config": {**environment(cfg, models, critic, repeat, suite_name),
                                              "variants": variants, "auto_continue": cfg.auto_continue}}
    rows: list[dict] = []
    _write_report(out, state, rows, labels, ecfg)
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
                getattr(make_fixtures, SUITES[suite][1])(str(docs_dir))
            store = open_store(ecfg)
            files = [f for f in sorted(Path(docs_dir).iterdir()) if f.is_file()]
            for i, f in enumerate(files):
                emit({"phase": "prepare", "msg": f"importando {f.name} ({i + 1}/{len(files)})"})
                store.add_file(f, prefer_docling=cfg.prefer_docling, cancel=cancel)
        index = 0
        for model, variant in [(m, v) for m in models for v in variants]:
            if cancel is not None and cancel.is_set():
                break
            brain = (brain_factory or make_brain)(ecfg, store, model, critic)
            brain.task_tools = variant == "completo"
            label = model if variant == "completo" else f"{model} [simples]"
            plan = [(c, rep) for c in cases for rep in range(1, repeat + 1)]
            for c, rep in plan:
                if cancel is not None and cancel.is_set():
                    break
                index += 1
                emit({"phase": "case", "model": label, "case": c["id"], "status": "running", "index": index,
                      "total": total, "question": c["question"], "rep": rep})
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
                expected = None if s["exploratory"] else ([r["any"] for r in case_requirements(c)] or None)
                diag = diagnose(run_data, expected, store)
                if s["ok"]:
                    diag["primary_stage"] = None
                run_data["diagnosis"] = diag
                Path(res.run_file).write_text(json.dumps(run_data, ensure_ascii=False, indent=2, default=str),
                                              encoding="utf-8")
                mem = mreg.running(ecfg)
                mine = [m for m in mem if m["name"].startswith(model.split(":")[0])]
                ctx = res.context or {}
                cited = sorted({src for cl in (res.answer.claims if res.answer else []) for src in cl.sources})
                row = {"model": label, "variant": variant, "id": c["id"], "rep": rep, "competencia": c.get("competencia", ""), **s,
                       "status": res.status, "seconds": round(res.seconds, 1), "steps": res.steps,
                       "tool_calls": len(res.tool_calls), "tools": [t.get("tool") for t in res.tool_calls],
                       "tokens_in": res.token_usage.get("input", 0),
                       "tokens_out": res.token_usage.get("output", 0),
                       "peak_prompt_tokens": ctx.get("peak_prompt_tokens"), "context_window": ctx.get("window"),
                       "compactions": ctx.get("compactions", 0), "truncated_calls": ctx.get("truncated_calls", 0),
                       "finalization": res.finalization, "plan": getattr(res, "plan", {}) or {},
                       "delivery": getattr(res, "delivery", {}) or {},
                       "vram_gb": max([m["vram_gb"] for m in mine] or [0]),
                       "ram_gb": max([m["size_gb"] - m["vram_gb"] for m in mine] or [0]),
                       "critic_unsupported": sum(1 for r in res.critic if r.get("verdict") == "unsupported"),
                       "failure_stage": diag["primary_stage"], "findings": diag["findings"],
                       "sources_cited": cited, "question": c["question"], "run_file": res.run_file,
                       "answer_text": res.answer_text, "text": res.text, "error": res.error}
                rows.append(row)
                _write_report(out, state, rows, labels, ecfg)
                emit({"phase": "case", "model": label, "case": c["id"], "status": "done", "ok": s["ok"],
                      "index": index, "total": total, "seconds": row["seconds"], "rep": rep,
                      "failure_stage": row["failure_stage"]})
        state["status"] = "cancelled" if (cancel is not None and cancel.is_set()) else "completed"
    except BaseException as exc:
        state["status"], state["error"] = "error", f"{type(exc).__name__}: {exc}"
        raise
    finally:
        state["finished"] = time.time()
        _write_report(out, state, rows, labels, ecfg)
    summary = summarize(rows, labels)
    emit({"phase": "end", "status": state["status"], "id": out.name})
    return {"id": out.name, "dir": str(out), "status": state["status"], "summary": summary,
            "consistency": consistency(rows), "rows": rows}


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
        scored = [x for x in r if x["ok"] is not None]
        out.append({"model": m, "passed": sum(1 for x in scored if x["ok"]), "total": len(scored),
                    "exploratory": len(r) - len(scored), "runs": len(r),
                    "verified_rate": round(sum(x["status"] == "ok" for x in r) / len(r), 2),
                    "partial_rate": round(sum(x["status"] == "partial" for x in r) / len(r), 2),
                    "mean_score": round(sum(x.get("score") or 0 for x in scored) / len(scored), 2) if scored else None,
                    "planned_rate": round(sum(1 for x in r if (x.get("plan") or {}).get("requirements")) / len(r), 2),
                    "mean_seconds": round(sum(x["seconds"] for x in r) / len(r), 1),
                    "mean_steps": round(sum(x["steps"] for x in r) / len(r), 1),
                    "mean_tokens_in": round(sum(x.get("tokens_in", 0) for x in r) / len(r)),
                    "peak_prompt_tokens": max([x.get("peak_prompt_tokens") or 0 for x in r]),
                    "truncated_runs": sum(1 for x in r if x.get("truncated_calls")),
                    "synthesized_runs": sum(1 for x in r if x.get("finalization")),
                    "peak_vram_gb": max(x["vram_gb"] for x in r), "peak_ram_gb": max(x["ram_gb"] for x in r),
                    "failures_by_stage": {st: sum(1 for x in r if x.get("failure_stage") == st)
                                          for st in {x.get("failure_stage") for x in r} if st}})
    return out


STATUS_PT = {"running": "em andamento (parcial)", "completed": "concluída", "cancelled": "cancelada (parcial)",
             "error": "interrompida por erro (parcial)", "interrupted": "interrompida (parcial)"}


def _mark(ok) -> str:
    return "—" if ok is None else ("✅" if ok else "❌")


def to_markdown(summary: list[dict], rows: list[dict], cfg: LabConfig, state: dict | None = None,
                cons: list[dict] | None = None) -> str:
    st = state or {}
    head = f"Situação: **{STATUS_PT.get(st.get('status'), st.get('status', '-'))}** · {len(rows)}/{st.get('total', len(rows))} execuções"
    if st.get("error"):
        head += f" · erro: {st['error']}"
    conf = st.get("config") or {}
    L = ["# Avaliação Cognition Brain (modelos reais)", "", head, "",
         f"suite {st.get('suite', '-')} · repetições {st.get('repeat', 1)} · num_ctx {conf.get('num_ctx', cfg.num_ctx)} · "
         f"temperatura {conf.get('temperature', cfg.temperature)} · passos {conf.get('max_steps', cfg.max_steps)}"
         f"+{conf.get('extra_steps', cfg.extra_steps)} · PDF {conf.get('pdf_engine', cfg.pdf_engine)} · "
         f"embeddings {conf.get('embed_model', '-')} · Ollama {conf.get('ollama_version') or '-'} · "
         f"versao {(conf.get('version') or {}).get('release', '-')} · codigo {(conf.get('version') or {}).get('code_hash', '-')} "
         f"· git {conf.get('git_commit') or '-'}{' (alterado localmente)' if (conf.get('version') or {}).get('git_dirty') else ''} "
         f"· {time.ctime()}", "",
         "Casos exploratórios (sem gabarito) são executados e registrados, mas não pontuados (—).", "",
         "Pontuação = fração de requisitos independentes atendidos NA RESPOSTA ENTREGUE (não no detalhamento).", "",
         "| modelo | aprovados | pontuação média | exploratórios | verificadas | parciais | com plano | s médio | passos | tokens entrada (média) | pico prompt | truncadas | sintetizadas | VRAM pico | RAM pico |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summary:
        L.append(f"| {s['model']} | {s['passed']}/{s['total']} | {s.get('mean_score', '-')} | {s.get('exploratory', 0)} | "
                 f"{s['verified_rate']:.0%} | {s.get('partial_rate', 0):.0%} | {s.get('planned_rate', 0):.0%} | "
                 f"{s['mean_seconds']} | {s['mean_steps']} | {s.get('mean_tokens_in', '-')} | "
                 f"{s.get('peak_prompt_tokens', '-')} | {s.get('truncated_runs', 0)} | {s.get('synthesized_runs', 0)} | "
                 f"{s['peak_vram_gb']} GB | {s['peak_ram_gb']} GB |")
    for s in summary:
        if s.get("failures_by_stage"):
            L.append(f"\nFalhas de {s['model']} por etapa: " +
                     ", ".join(f"{k}={v}" for k, v in s["failures_by_stage"].items()))
    if cons:
        L += ["", "## Consistência entre repetições", "",
              "| modelo | caso | execuções | aprovadas | concordância (ok) | concordância (verificação) | similaridade das respostas | etapas |",
              "|---|---|---|---|---|---|---|---|"]
        for c in cons:
            L.append(f"| {c['model']} | {c['id']} | {c['runs']} | {'-' if c['passed'] is None else c['passed']} | "
                     f"{'-' if c['ok_agreement'] is None else c['ok_agreement']} | {c['verified_agreement']} | "
                     f"{c['answer_similarity']} | {', '.join(c['stages']) or '-'} |")
    L += ["", "| modelo | caso | rep | competência | ok | pontuação | status | conteúdo | sem invenção | tipo | requisitos faltando | etapa da falha | finalização | s | passos |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ch = r["checks"]
        miss = ", ".join(k for k, v in (r.get("requirements") or {}).items() if not v) or "-"
        L.append(f"| {r['model']} | {r['id']} | {r.get('rep', 1)} | {r['competencia']} | {_mark(r['ok'])} | "
                 f"{'-' if r.get('score') is None else r['score']} | {r['status']} | {ch.get('conteudo', '—')} | "
                 f"{ch.get('sem_invencao', '—')} | {ch.get('tipo_epistemico', '—')} | {miss} | "
                 f"{r.get('failure_stage') or '-'} | {r.get('finalization') or '-'} | "
                 f"{r['seconds']} | {r['steps']} |")
    L += ["", "## Respostas completas", ""]
    for r in rows:
        L += [f"### {r['model']} · {r['id']} · rep {r.get('rep', 1)} · {_mark(r['ok'])}", "",
              f"**Pergunta:** {r['question']}", "", (r.get("answer_text") or r.get("text") or "").strip() or "(vazia)", ""]
        if r.get("error"):
            L += [f"Erro: `{str(r['error'])[:400]}`", ""]
        if r.get("findings"):
            L += ["Diagnóstico: " + "; ".join(f"{f['stage']} ({f['severity']}): {f['why']}" for f in r["findings"]), ""]
    return "\n".join(L)
