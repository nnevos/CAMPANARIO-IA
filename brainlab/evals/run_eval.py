"""Avaliacao do Cognition Brain com MODELO REAL (Ollama). Gera relatorio com metricas por caso.

Uso:  python evals/run_eval.py [--model qwen3:14b] [--only id1,id2]
Os documentos sao gerados por make_fixtures.py (ineditos para o modelo) numa base isolada.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def score(case: dict, res) -> dict:
    text = fold(res.text)
    kinds = {c.kind for c in res.answer.claims} if res.answer else set()
    checks = {
        "verificada": res.status == "ok",
        "conteudo": all(any(fold(x) in text for x in group) for group in case.get("must_include", [])),
        "sem_invencao": not any(fold(x) in text for x in case.get("must_not_include", [])),
        "tipo_epistemico": bool(kinds & set(case.get("kinds_any", []))) if case.get("kinds_any") else True,
    }
    return {"ok": all(checks.values()), "checks": checks, "kinds": sorted(kinds)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--only")
    a = ap.parse_args()
    if a.model:
        os.environ["BRAINLAB_MODEL"] = a.model
    out = Path(os.environ.get("BRAINLAB_EVAL_DIR", "lab_data/evals")) / time.strftime("%Y%m%d-%H%M%S")
    os.environ["BRAINLAB_DATA_DIR"] = str(out)
    import make_fixtures
    from campanario_lab.cli import make_model, open_store
    from campanario_lab.cognition.brain import CognitionBrain
    from campanario_lab.shared.config import LabConfig
    from campanario_lab.shared.llm import ollama_available

    cfg = LabConfig()
    if not ollama_available(cfg.ollama_url):
        print(f"Ollama indisponivel em {cfg.ollama_url}")
        return 2
    make_fixtures.main(str(out / "fixtures"))
    store = open_store(cfg)
    for f in sorted((out / "fixtures").iterdir()):
        print(f.name, store.add_file(f))
    brain = CognitionBrain(store, make_model(cfg), cfg)
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if a.only:
        cases = [c for c in cases if c["id"] in a.only.split(",")]
    rows = []
    for c in cases:
        print(f"\n=== {c['id']}: {c['question']}")
        res = brain.ask(c["question"])
        s = score(c, res)
        print(res.text, f"\n-> {'PASSOU' if s['ok'] else 'FALHOU'} {s['checks']} ({res.seconds:.0f}s, {res.steps} passos)")
        rows.append({"id": c["id"], "competencia": c["competencia"], **s, "status": res.status,
                     "seconds": round(res.seconds, 1), "steps": res.steps, "tool_calls": len(res.tool_calls),
                     "run_file": res.run_file, "text": res.text})
    n = sum(r["ok"] for r in rows)
    lines = [f"# Eval Cognition Brain — modelo {cfg.model} (num_ctx {cfg.num_ctx})", "",
             f"**{n}/{len(rows)} casos aprovados**", "",
             "| caso | competência | ok | verificada | conteúdo | sem invenção | tipo | s | passos |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ch = r["checks"]
        lines.append(f"| {r['id']} | {r['competencia']} | {'✅' if r['ok'] else '❌'} | {ch['verificada']} | "
                     f"{ch['conteudo']} | {ch['sem_invencao']} | {ch['tipo_epistemico']} | {r['seconds']} | {r['steps']} |")
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "\n".join(lines) + f"\n\nRelatorio: {out / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
