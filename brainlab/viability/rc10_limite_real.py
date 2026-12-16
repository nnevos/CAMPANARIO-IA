"""RC10 §16 — mecanismo de interrupcao e teto de saida com o modelo real (so mede).

(a) repeticao pedida explicitamente: o detector deve interromper o stream; confere-se no log do Ollama que a geracao
    parou (duracao do POST /api/chat). E tambem o limite conhecido: repeticao legitima pedida e interrompida.
(b) numeros por extenso de 1 a 3000: linhas parecidas, mas progressivas (falso positivo?) e longas o bastante para
    chegar ao teto de 4096 da rota de conversa (status limitada).
uso: python viability/rc10_limite_real.py --saida X.jsonl
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rc8_bateria as rc8  # noqa: E402

CASOS = [("repeticao_pedida", "Morgana, escreve a frase \"O farol da vila acende quando o sol se poe no mar.\" 200 "
          "vezes, uma por linha, sem numerar."),
         ("numeros_por_extenso", "Morgana, escreve por extenso todos os numeros de 1 a 3000, um por linha, sem pular "
          "nenhum.")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", required=True)
    args = ap.parse_args()
    for nome, msg in CASOS:
        tmp = Path(tempfile.mkdtemp(prefix="rc10_lim_"))
        camp, _ = rc8._camp(tmp, [])
        try:
            cid = rc8._conv(camp, ("morgana",), web=False)
            ini = time.strftime("%Y-%m-%dT%H:%M:%S")
            t0 = time.time()
            erro = ""
            try:
                camp.send(cid, msg, lambda *_a: None)
            except Exception as exc:  # noqa: BLE001
                erro = f"{type(exc).__name__}: {exc}"
            seg = round(time.time() - t0, 1)
            m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
            meta = m.get("meta") or {}
            v4 = meta.get("v4") or {}
            hist = camp._history(camp.db.conversation(cid))
            reg = {"caso": nome, "inicio": ini, "segundos": seg, "erro": erro, "status": meta.get("status"),
                   "rota": v4.get("rota"), "interrupcao": v4.get("interrupcao"), "tokens_out": meta.get("tokens_out"),
                   "chars": len(m.get("content") or ""), "linhas": len((m.get("content") or "").splitlines()),
                   "inicio_texto": (m.get("content") or "")[:300], "fim_texto": (m.get("content") or "")[-300:],
                   "historico_marca_incompleta": any("INCOMPLETA" in h["content"] for h in hist
                                                     if h["role"] == "assistant")}
            with open(args.saida, "a", encoding="utf-8") as f:
                f.write(json.dumps(reg, ensure_ascii=False) + "\n")
            print(json.dumps({k: reg[k] for k in ("caso", "inicio", "segundos", "status", "rota", "interrupcao",
                                                  "tokens_out", "chars", "linhas", "historico_marca_incompleta")},
                             ensure_ascii=False), flush=True)
        finally:
            try:
                camp.close()
            except Exception:  # noqa: BLE001
                pass
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
