"""Avaliacao com MODELOS REAIS (Ollama). Mesmos casos para todos os modelos, base isolada.

  python evals/run_eval.py --models qwen3.5:9b,qwen3:14b,qwen2.5-coder:14b --repeat 3
  python evals/run_eval.py --suite geral                       # suite de dominios variados (nao RPG)
  python evals/run_eval.py --only superlativo_com_calculo,ausencia_real
  python evals/run_eval.py --cases evals/real_cases.json --docs C:\\livros   # documentos reais
  python evals/run_eval.py --cases evals/real_cases.json --base           # documentos ja importados na UI

Modelos nao instalados sao PULADOS (nada e baixado automaticamente). Casos com gabarito de modelo nao preenchido
("PREENCHA ...") impedem a execucao. Casos com "exploratory": true rodam, mas nao sao pontuados.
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
        rep = f" #{e['rep']}" if e.get("rep") else ""
        ok = e.get("ok")
        print(f"[{e['index']}/{e['total']}] [{e['model']}] {e['case']}{rep}: {e['status']}"
              + (f" ok={'-' if ok is None else ok} ({e['seconds']}s)" if "ok" in e else ""), flush=True)
    elif e.get("phase") in ("prepare", "start", "end"):
        print(f"-- {e.get('msg') or e.get('dir') or e.get('status')}", flush=True)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", help="lista separada por virgulas (padrao: BRAINLAB_MODEL)")
    ap.add_argument("--only")
    ap.add_argument("--suite", choices=sorted(evaluation.SUITES), default="controlada")
    ap.add_argument("--cases", type=Path)
    ap.add_argument("--docs", type=Path, help="pasta com documentos reais (em vez das fixtures)")
    ap.add_argument("--base", action="store_true", help="usar os documentos ja importados (lab_data)")
    ap.add_argument("--critic", help="modelo revisor opcional")
    ap.add_argument("--repeat", type=int, default=1, help="repeticoes de cada caso por modelo (consistencia)")
    ap.add_argument("--variants", default="completo",
                    help="completo,simples = experimento controlado (com e sem plano/requisitos/secoes)")
    a = ap.parse_args()
    cfg = LabConfig()
    models = a.models.split(",") if a.models else [cfg.model]
    from campanario_lab.shared import models as mreg
    inst = {m["name"] for m in mreg.installed(cfg)}
    if inst:
        missing = [m for m in models if m not in inst and f"{m}:latest" not in inst]
        for m in missing:
            print(f"-- modelo {m} nao instalado: pulado (instale com 'ollama pull {m}' se quiser compara-lo)")
        models = [m for m in models if m not in missing]
        if not models:
            print("nenhum dos modelos pedidos esta instalado")
            return 2
    cases = evaluation.load_cases(a.cases, a.only.split(",") if a.only else None, suite=a.suite)
    problems = evaluation.validate_cases(cases)
    if problems:
        print("Casos invalidos (corrija o arquivo de casos antes de rodar):")
        print("\n".join(f"  - {p}" for p in problems))
        return 2
    try:
        rep = evaluation.run(cfg, models, cases, a.docs, a.critic, on_progress=_print_progress,
                             use_current_base=a.base, repeat=a.repeat, suite=a.suite,
                             variants=[v.strip() for v in a.variants.split(",") if v.strip()])
    except KeyboardInterrupt:
        print("\nInterrompido: os resultados parciais ja foram salvos em lab_data/evals/<data>/")
        return 130
    except (RuntimeError, ValueError) as exc:
        print(exc)
        return 2
    print((Path(rep["dir"]) / "report.md").read_text(encoding="utf-8"))
    print(f"\nRelatorio e registros: {rep['dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
