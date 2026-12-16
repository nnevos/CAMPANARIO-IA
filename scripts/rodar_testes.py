"""Executa as suites do Campanario de forma rastreavel: uma por vez, com log completo, duracao, codigo de saida,
JUnit XML e os testes mais lentos. Nada e filtrado (sem `tail`): o log inteiro fica em docs/validacao/testes/.

Suites (pytest, deterministicas e simuladas; nenhuma chama modelo ou internet real):
  nucleo   brainlab/tests   (~520 testes, ~6,5 min no PC de referencia)
  produto  tests            (~215 testes, ~30 s; ha falhas antigas registradas no DEVELOPMENT_PROGRESS)
Validacao com modelo real NAO e pytest: brainlab/viability/*.py (baterias).

Uso (na raiz do repositorio):
  brainlab\\.venv\\Scripts\\python scripts\\rodar_testes.py                 # as duas
  brainlab\\.venv\\Scripts\\python scripts\\rodar_testes.py nucleo -k rc9   # argumentos extras vao ao pytest

Limite externo por suite (--limite, minutos; padrao 20): se estourar, o processo e encerrado, o log mostra ate onde
chegou e o codigo de saida e 124. `faulthandler_timeout` (pyproject) despeja a pilha de um teste parado ha 120 s.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PY = RAIZ / "brainlab" / ".venv" / "Scripts" / "python.exe"
SUITES = {"nucleo": (RAIZ / "brainlab", "tests"), "produto": (RAIZ, "tests")}


def rodar(nome: str, extra: list[str], limite_min: float, pasta: Path) -> dict:
    cwd, alvo = SUITES[nome]
    carimbo = time.strftime("%Y%m%d_%H%M%S")
    log, xml = pasta / f"{nome}_{carimbo}.log", pasta / f"{nome}_{carimbo}.xml"
    cmd = [str(PY if PY.exists() else sys.executable), "-m", "pytest", "-v", "-p", "no:cacheprovider",
           "--durations=15", f"--junitxml={xml}", alvo, *extra]
    print(f"[{nome}] {' '.join(cmd)}\n[{nome}] log: {log}", flush=True)
    t0 = time.time()
    with log.open("w", encoding="utf-8") as f:
        f.write(f"# cwd={cwd}\n# cmd={' '.join(cmd)}\n")
        f.flush()
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
        try:
            rc = proc.wait(timeout=limite_min * 60)
        except subprocess.TimeoutExpired:
            # encerra a arvore inteira (o sandbox abre processos-filho), so a deste pytest
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.kill()
            proc.wait()
            rc = 124
            f.write(f"\n# LIMITE EXTERNO DE {limite_min} MIN ESTOURADO: suite interrompida (resultado incompleto)\n")
    dur = round(time.time() - t0, 1)
    res = {"suite": nome, "codigo_saida": rc, "segundos": dur, "log": str(log)}
    if xml.exists():
        r = ET.parse(xml).getroot()
        s = r if r.tag == "testsuite" else r.find("testsuite")
        res.update({k: int(s.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")})
        casos = [(float(c.get("time") or 0), f"{c.get('classname')}::{c.get('name')}") for c in r.iter("testcase")]
        res["mais_lentos"] = [f"{t:.1f}s {n}" for t, n in sorted(casos, reverse=True)[:10]]
        res["falhas"] = [f"{c.get('classname')}::{c.get('name')}" for c in r.iter("testcase")
                         if c.find("failure") is not None or c.find("error") is not None]
    else:
        res["incompleto"] = True                   # sem XML: interrompida antes do fim
    print(json.dumps({k: v for k, v in res.items() if k not in ("mais_lentos",)}, ensure_ascii=False), flush=True)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("suites", nargs="*", help="nucleo e/ou produto (padrao: as duas)")
    ap.add_argument("--limite", type=float, default=20.0, help="minutos por suite")
    a, extra = ap.parse_known_args()
    desconhecidas = [x for x in a.suites if x not in SUITES]
    if desconhecidas:
        ap.error(f"suite desconhecida: {desconhecidas} (use {list(SUITES)})")
    pasta = RAIZ / "docs" / "validacao" / "testes"
    pasta.mkdir(parents=True, exist_ok=True)
    resultados = [rodar(s, extra, a.limite, pasta) for s in (a.suites or ["nucleo", "produto"])]
    resumo = pasta / f"resumo_{time.strftime('%Y%m%d_%H%M%S')}.json"
    resumo.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"resumo: {resumo}")
    return max((r["codigo_saida"] for r in resultados), default=0)


if __name__ == "__main__":
    sys.exit(main())
