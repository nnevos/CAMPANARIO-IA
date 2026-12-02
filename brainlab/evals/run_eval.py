"""Avaliacao com MODELOS REAIS (Ollama). Mesmos casos para todos os modelos, base isolada.

  python evals/run_eval.py --models qwen3:14b,qwen2.5-coder:14b,qwen3:8b
  python evals/run_eval.py --only superlativo_com_calculo,ausencia_real
  python evals/run_eval.py --cases evals/real_cases.json --docs C:\\livros   # documentos reais
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from campanario_lab import evaluation  # noqa: E402
from campanario_lab.shared.config import LabConfig  # noqa: E402


def _print_progress(e: dict) -> None:
    if e.get("phase") == "case":
        print(f"[{e['index']}/{e['total']}] [{e['model']}] {e['case']}: {e['status']}"
              + (f" ok={e['ok']} ({e['seconds']}s)" if "ok" in e else ""), flush=True)
    elif e.get("phase") in ("prepare", "start", "end"):
        print(f"-- {e.get('msg') or e.get('dir') or e.get('status')}", flush=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", help="lista separada por virgulas (padrao: BRAINLAB_MODEL)")
    ap.add_argument("--only")
    ap.add_argument("--cases", type=Path)
    ap.add_argument("--docs", type=Path, help="pasta com documentos reais (em vez das fixtures)")
    ap.add_argument("--critic", help="modelo revisor opcional")
    a = ap.parse_args()
    cfg = LabConfig()
    models = a.models.split(",") if a.models else [cfg.model]
    cases = evaluation.load_cases(a.cases, a.only.split(",") if a.only else None)
    try:
        rep = evaluation.run(cfg, models, cases, a.docs, a.critic,
                             on_progress=_print_progress)
    except KeyboardInterrupt:
        print("\nInterrompido: os resultados parciais ja foram salvos em lab_data/evals/<data>/")
        return 130
    except RuntimeError as exc:
        print(exc)
        return 2
    print((Path(rep["dir"]) / "report.md").read_text(encoding="utf-8"))
    print(f"\nRelatorio e registros: {rep['dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
