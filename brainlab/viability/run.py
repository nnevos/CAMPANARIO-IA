"""Experimento de viabilidade: modelos x bracos x casos (gerais e de documentos), com MODELOS REAIS.

Uso (na pasta brainlab):
  python viability/run.py --models qwen3.5:9b,gpt-oss:20b --arms bare,contexto,nucleo,brainlab
  python viability/run.py --backend openai --url http://127.0.0.1:8080 --models qwen --arms bare,contexto,nucleo
  python viability/run.py --consolidar lab_data/viabilidade/<pasta>     (depois de preencher notas.csv)
Saidas em lab_data/viabilidade/<data>/: report.md, report.json, runs/*.json (conversa completa),
avaliacao_cega.md + notas.csv (avaliacao humana sem saber qual braco/modelo respondeu) e chave_cega.json.
Nunca usa modelo simulado: sem servidor de modelo, nao roda (os testes usam um servidor falso so para a mecanica).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (ROOT, ROOT / "evals"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from campanario_lab.evaluation import (_answer_numbers, case_requirements, fold, is_exploratory,  # noqa: E402
                                       validate_cases)
from campanario_lab.shared.config import LabConfig  # noqa: E402
from viability.agent import RunResult, Toolbox, documents_as_text, run_nucleo, run_plain  # noqa: E402
from viability.backends import make_backend  # noqa: E402

ARMS = ("bare", "contexto", "nucleo", "brainlab")


# ---------------------------------------------------------------------- casos
def load_cases(path: Path = HERE / "cases.json", only: list[str] | None = None) -> list[dict]:
    spec = json.loads(path.read_text(encoding="utf-8"))
    suites = {"controlada": ROOT / "evals" / "cases.json", "geral": ROOT / "evals" / "cases_geral.json"}
    by_suite = {k: {c["id"]: c for c in json.loads(v.read_text(encoding="utf-8"))} for k, v in suites.items()}
    cases = [{**c, "group": "geral"} for c in spec.get("general", [])]
    for ref in spec.get("documents", []):
        if isinstance(ref, dict):          # caso proprio (ex.: livro real), escrito pelo usuario
            c = {**ref, "group": "documentos", "domain": ref.get("domain") or ref.get("competencia", "")}
            cases.append(c)
            continue
        suite, cid = ref.split(":", 1)
        c = dict(by_suite[suite][cid])
        c.update({"id": f"{suite}:{cid}", "group": "documentos", "domain": c.get("competencia", "")})
        c.pop("kinds_any", None)          # tipo epistemico so existe no Brain Lab: nao entra na comparacao
        cases.append(c)
    if only:
        cases = [c for c in cases if c["id"] in only or c["id"].split(":")[-1] in only]
    problems = validate_cases(cases)
    if problems:
        raise ValueError("casos invalidos: " + "; ".join(problems))
    return cases


def content_score(case: dict, text: str) -> dict:
    """Mesmo criterio de conteudo do benchmark (requisitos, valores com tolerancia, termos proibidos), SEM exigir
    a verificacao interna do Brain Lab: aqui se compara a RESPOSTA entregue, igual para todos os bracos."""
    if is_exploratory(case):
        return {"ok": None, "score": None, "requirements": {}, "wrong": []}
    t = fold(text or "")
    reqs = {r["id"]: any(fold(x) in t for x in r["any"]) for r in case_requirements(case)}
    nums = _answer_numbers(text or "")
    for v in case.get("expected_values") or []:
        tol = float(v.get("tol", 0.01))
        reqs[f"valor:{v.get('id')}"] = any(abs(n - float(v["value"])) <= tol + 1e-9 for n in nums)
    wrong = [x for x in case.get("must_not_include", []) if fold(x) in t]
    parts = list(reqs.values()) + [not wrong]
    return {"ok": all(parts), "score": round(sum(parts) / len(parts), 2), "requirements": reqs, "wrong": wrong}


# ---------------------------------------------------------------------- execucao
def prepare_store(out: Path, cfg: LabConfig, log=print, docs_dir: str | None = None):
    """Base isolada do experimento: fixtures ineditas geradas na hora, ou os arquivos de --docs-dir (ex.: o livro
    real). A base principal do laboratorio nunca e alterada."""
    from campanario_lab.cognition.store import KnowledgeStore

    store = KnowledgeStore(out / "knowledge.sqlite3")
    if docs_dir:
        files = sorted(f for f in Path(docs_dir).rglob("*") if f.is_file())
    else:
        import make_fixtures

        fx = out / "fixtures"
        make_fixtures.main(str(fx / "controlada"))
        make_fixtures.main_geral(str(fx / "geral"))
        files = sorted(f for d in (fx / "controlada", fx / "geral") for f in d.iterdir() if f.is_file())
    for f in files:
        log(f"  importando {f.name}")
        store.add_file(f, prefer_docling=cfg.prefer_docling)
    return store


def run_brainlab(cfg: LabConfig, store, model: str, question: str) -> RunResult:
    from campanario_lab.cli import make_brain

    t0 = time.monotonic()
    res = RunResult(arm="brainlab", answer_text="")
    try:
        brain = make_brain(cfg, store, model)
        r = brain.ask(question)
        res.answer_text = r.answer_text or r.text
        res.status = r.status
        res.calls = (r.context or {}).get("calls", r.steps)
        res.tokens_in, res.tokens_out = r.token_usage.get("input", 0), r.token_usage.get("output", 0)
        res.tool_calls = [{"tool": t.get("tool")} for t in r.tool_calls]
        res.transcript = [{"run_file": r.run_file}]
        res.grounding = {"brainlab_status": r.status, "warnings": len(r.warnings), "blocks": len(r.blocks)}
        res.error = r.error
    except Exception as exc:  # noqa: BLE001
        res.status, res.error = "error", f"{type(exc).__name__}: {exc}"
    res.seconds = time.monotonic() - t0
    return res


def execute(args, cfg: LabConfig, log=print, backend_factory=None) -> Path:
    out = Path(args.out) if args.out else cfg.data_dir / "viabilidade" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(exist_ok=True)
    cases = load_cases(Path(args.cases) if getattr(args, "cases", None) else HERE / "cases.json",
                       only=[x for x in (args.only or "").split(",") if x])
    arms = [a for a in args.arms.split(",") if a]
    bad = [a for a in arms if a not in ARMS]
    if bad:
        raise ValueError(f"bracos desconhecidos: {bad} (validos: {ARMS})")
    if "brainlab" in arms and args.backend != "ollama":
        log("aviso: o braco brainlab so roda com --backend ollama; removido")
        arms.remove("brainlab")
    models = [m for m in args.models.split(",") if m]
    log(f"Preparando documentos de teste em {out} ...")
    store = prepare_store(out, cfg, log, getattr(args, "docs_dir", None))
    doc_text, truncated = documents_as_text(store, int(args.num_ctx * 3.0 * 0.7))
    factory = backend_factory or (lambda m: make_backend(args.backend, m, args.url, args.num_ctx, args.temperature,
                                                         {"on": True, "off": False}.get(args.think)))
    state = {"started": time.time(), "models": models, "arms": arms, "repeat": args.repeat,
             "backend": args.backend, "url": args.url, "num_ctx": args.num_ctx, "temperature": args.temperature,
             "think": args.think, "max_steps": args.max_steps, "cases": [c["id"] for c in cases],
             "contexto_truncado": truncated, "contexto_chars": len(doc_text), "skipped_models": [],
             "environment": _environment(cfg, args)}
    rows: list[dict] = []
    per_model = sum(1 for c in cases for a in arms if a != "contexto" or c["group"] == "documentos")
    total = len(models) * per_model * args.repeat
    i = 0
    for model in models:
        backend = factory(model)
        try:
            inst = backend.installed()
            if inst and model not in inst and f"{model}:latest" not in inst:
                log(f"modelo {model} nao instalado: pulado (nada e baixado). Instalados: {', '.join(inst[:12])}")
                state["skipped_models"].append(model)
                continue
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"servidor de modelos indisponivel ({args.backend}): {exc}") from exc
        bcfg = replace(cfg, data_dir=out / "brainlab", model=model)
        for case in cases:
            for arm in arms:
                if arm == "contexto" and case["group"] != "documentos":
                    continue          # sem documentos, 'contexto' seria identico a 'bare'
                for rep in range(1, args.repeat + 1):
                    i += 1
                    log(f"[{i}/{total}] {model} | {arm:8} | {case['id']} #{rep}")
                    if arm == "bare":
                        res = run_plain(backend, case["question"])
                    elif arm == "contexto":
                        res = run_plain(backend, case["question"], doc_text, arm="contexto")
                    elif arm == "nucleo":
                        tb = Toolbox(store, out / "artifacts" / _slug(model) / _slug(case["id"]) / str(rep))
                        try:
                            res = run_nucleo(backend, case["question"], tb, args.max_steps, args.num_ctx)
                        finally:
                            tb.close()
                    else:
                        res = run_brainlab(bcfg, store, model, case["question"])
                    sc = content_score(case, res.answer_text)
                    name = f"{_slug(model)}__{arm}__{_slug(case['id'])}__{rep}.json"
                    (out / "runs" / name).write_text(json.dumps({"case": case, "model": model, **asdict(res)},
                                                                ensure_ascii=False, indent=2, default=str),
                                                     encoding="utf-8")
                    rows.append({"model": model, "arm": arm, "id": case["id"], "group": case["group"],
                                 "domain": case.get("domain", ""), "rep": rep, **sc, "status": res.status,
                                 "seconds": round(res.seconds, 1), "calls": res.calls, "tokens_in": res.tokens_in,
                                 "tokens_out": res.tokens_out, "tools": len(res.tool_calls),
                                 "tool_errors": res.tool_errors, "grounding": res.grounding, "error": res.error,
                                 "question": case["question"], "answer_text": res.answer_text, "run": name})
                    _write(out, state, rows)
                    log(f"      -> {'OK' if sc['ok'] else ('exploratorio' if sc['ok'] is None else 'falhou')} "
                        f"({res.seconds:.1f}s, {res.calls} chamadas)")
    state["finished"] = time.time()
    _write(out, state, rows)
    blind(out, rows, seed=args.seed)
    log(f"\nConcluido: {out / 'report.md'}\nAvaliacao humana: {out / 'avaliacao_cega.md'} (notas em notas.csv)")
    return out


def _slug(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-." else "_" for c in s)[:60]


def _environment(cfg: LabConfig, args) -> dict:
    import platform

    from campanario_lab.shared.version import version_info
    env = {"python": platform.python_version(), "platform": platform.platform(), "version": version_info(),
           "pdf_engine": cfg.pdf_engine, "brainlab_num_ctx": cfg.num_ctx, "brainlab_max_steps": cfg.max_steps}
    if args.backend == "ollama":
        try:
            import httpx
            env["ollama_version"] = httpx.get(f"{args.url or cfg.ollama_url}/api/version", timeout=3).json().get(
                "version")
        except Exception:  # noqa: BLE001
            pass
    return env


# ---------------------------------------------------------------------- relatorios
def summarize(rows: list[dict]) -> list[dict]:
    out = []
    keys = sorted({(r["model"], r["arm"]) for r in rows}, key=lambda k: (k[0], ARMS.index(k[1])))
    for model, arm in keys:
        rs = [r for r in rows if r["model"] == model and r["arm"] == arm]
        line = {"model": model, "arm": arm, "runs": len(rs)}
        for g in ("geral", "documentos", None):
            sub = [r for r in rs if (g is None or r["group"] == g) and r["ok"] is not None]
            tag = g or "total"
            line[f"{tag}_ok"] = f"{sum(1 for r in sub if r['ok'])}/{len(sub)}" if sub else "-"
            line[f"{tag}_score"] = round(sum(r["score"] for r in sub) / len(sub), 2) if sub else None
        line["seconds"] = round(sum(r["seconds"] for r in rs) / len(rs), 1)
        line["calls"] = round(sum(r["calls"] for r in rs) / len(rs), 1)
        line["tokens_in"] = round(sum(r["tokens_in"] for r in rs) / len(rs))
        line["errors"] = sum(1 for r in rs if r["status"] == "error")
        line["step_limit"] = sum(1 for r in rs if r["status"] == "limit")
        line["tool_errors"] = sum(r["tool_errors"] for r in rs)
        out.append(line)
    return out


def to_markdown(state: dict, rows: list[dict]) -> str:
    s = summarize(rows)
    L = ["# Experimento de viabilidade — resultados", "",
         f"Modelos: {', '.join(state['models'])} · braços: {', '.join(state['arms'])} · repetições: "
         f"{state['repeat']} · backend: {state['backend']} · num_ctx: {state['num_ctx']} · think: {state['think']}",
         f"Código: {state['environment'].get('version', {}).get('code_hash')} · "
         f"{'em andamento' if not state.get('finished') else 'concluído'}",
         "", "Pontuação automática = conteúdo da resposta entregue (requisitos, valores, termos proibidos). É "
         "tolerante (presença de termo ≠ resposta correta): a **avaliação cega** decide qualidade. Exploratórios "
         "não entram na pontuação automática.", "",
         "| modelo | braço | geral ok | geral pont. | docs ok | docs pont. | total ok | tempo médio (s) | chamadas | "
         "tokens entrada | erros | limite | erros de ferramenta |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in s:
        L.append(f"| {x['model']} | {x['arm']} | {x['geral_ok']} | {x['geral_score']} | {x['documentos_ok']} | "
                 f"{x['documentos_score']} | {x['total_ok']} | {x['seconds']} | {x['calls']} | {x['tokens_in']} | "
                 f"{x['errors']} | {x['step_limit']} | {x['tool_errors']} |")
    if state.get("skipped_models"):
        L += ["", f"Modelos pulados (não instalados): {', '.join(state['skipped_models'])}"]
    if state.get("contexto_truncado"):
        L += ["", "Atenção: no braço `contexto` os documentos foram cortados para caber na janela."]
    L += ["", "## Por caso", "", "| caso | grupo | " + " | ".join(f"{m} / {a}" for m, a in
                                                               sorted({(r['model'], r['arm']) for r in rows})) + " |"]
    cols = sorted({(r["model"], r["arm"]) for r in rows})
    L.append("|---|---|" + "---|" * len(cols))
    for cid in dict.fromkeys(r["id"] for r in rows):
        cells = []
        for m, a in cols:
            rs = [r for r in rows if r["id"] == cid and r["model"] == m and r["arm"] == a]
            cells.append(" ".join("—" if r["ok"] is None else ("✔" if r["ok"] else "✘") for r in rs) or " ")
        grp = next(r["group"] for r in rows if r["id"] == cid)
        L.append(f"| {cid} | {grp} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def _write(out: Path, state: dict, rows: list[dict]) -> None:
    for name, text in (("report.json", json.dumps({"state": state, "summary": summarize(rows), "rows": rows},
                                                   ensure_ascii=False, indent=2, default=str)),
                       ("report.md", to_markdown(state, rows))):
        tmp = out / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(out / name)


def blind(out: Path, rows: list[dict], seed: int = 7) -> None:
    """Avaliacao humana cega: por caso, respostas embaralhadas com rotulos; a chave fica em arquivo separado."""
    rng = random.Random(seed)
    key, L = {}, ["# Avaliação cega", "",
                  "Para cada caso, dê uma nota a cada resposta em `notas.csv` (0 = errada ou inútil, 1 = parcial, "
                  "2 = correta, 3 = correta e excelente). Não abra `chave_cega.json` antes de terminar.", ""]
    notes = [["caso", "rotulo", "nota", "comentario"]]
    for cid in dict.fromkeys(r["id"] for r in rows):
        rs = [r for r in rows if r["id"] == cid]
        rng.shuffle(rs)
        L += [f"## {cid}", "", f"**Pergunta:** {rs[0]['question']}", ""]
        for j, r in enumerate(rs):
            label = f"{cid}#{chr(65 + j) if j < 26 else j}"
            key[label] = {"model": r["model"], "arm": r["arm"], "rep": r["rep"]}
            L += [f"### Resposta {label.split('#')[1]}", "", (r["answer_text"] or "*(vazia)*").strip(), ""]
            notes.append([cid, label.split("#")[1], "", ""])
    (out / "avaliacao_cega.md").write_text("\n".join(L), encoding="utf-8")
    (out / "chave_cega.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8")
    if not (out / "notas.csv").exists():
        with open(out / "notas.csv", "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerows(notes)


def consolidate(out: Path) -> str:
    key = json.loads((out / "chave_cega.json").read_text(encoding="utf-8"))
    agg: dict[tuple, list[int]] = {}
    with open(out / "notas.csv", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            nota = (row.get("nota") or "").strip()
            k = key.get(f"{row['caso']}#{row['rotulo']}")
            if not nota or k is None:
                continue
            agg.setdefault((k["model"], k["arm"]), []).append(int(nota))
    L = ["# Avaliação cega — consolidado", "", "| modelo | braço | respostas avaliadas | nota média (0–3) | "
         "% corretas (nota ≥ 2) |", "|---|---|---|---|---|"]
    for (m, a), ns in sorted(agg.items()):
        L.append(f"| {m} | {a} | {len(ns)} | {sum(ns) / len(ns):.2f} | {100 * sum(1 for n in ns if n >= 2) / len(ns):.0f}% |")
    text = "\n".join(L) + "\n"
    (out / "avaliacao_cega_consolidada.md").write_text(text, encoding="utf-8")
    return text


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Experimento de viabilidade do Campanario (modelos reais)")
    p.add_argument("--models", default="qwen3.5:9b")
    p.add_argument("--arms", default="bare,contexto,nucleo,brainlab")
    p.add_argument("--backend", choices=("ollama", "openai"), default="ollama")
    p.add_argument("--url", default=None)
    p.add_argument("--num-ctx", type=int, default=32768)
    p.add_argument("--temperature", type=float, default=0.2)
    p.add_argument("--think", choices=("default", "on", "off"), default="default")
    p.add_argument("--max-steps", type=int, default=12)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--only", default="", help="ids de casos separados por virgula")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", default=None)
    p.add_argument("--cases", default=None, help="arquivo de casos (formato de viability/cases.json)")
    p.add_argument("--docs-dir", default=None, help="pasta com documentos reais (em vez das fixtures)")
    p.add_argument("--consolidar", default=None, help="pasta de um experimento com notas.csv preenchido")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    if args.consolidar:
        print(consolidate(Path(args.consolidar)))
        return 0
    cfg = LabConfig()
    if args.backend == "ollama" and not args.url:
        args.url = cfg.ollama_url
    execute(args, cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
