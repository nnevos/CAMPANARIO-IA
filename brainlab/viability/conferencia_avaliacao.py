"""Avaliacao da conferencia semantica experimental (rc7) contra os ROTULOS DA PESSOA.

Uso: python viability/conferencia_avaliacao.py [--rodadas 3] [--modelos conversa,rapido]
Le docs/validacao/conferencia_semantica/ROTULAR_v1.md (rotulos S/I/A/C/?) e conjunto_v1.json; recusa rodar se faltar
rotulo. O gabarito e SO o rotulo da pessoa: nada do modelo nem da intencao de quem montou vira gabarito.
Grava cada julgamento em docs/validacao/conferencia_semantica/avaliacao_<data>.jsonl e imprime as metricas."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "brainlab"))
PASTA = RAIZ / "docs" / "validacao" / "conferencia_semantica"
LETRA = {"S": "sustentada", "I": "inferencia", "A": "acrescimo", "C": "contradita"}
PROBLEMA = {"acrescimo", "contradita"}


def rotulos(md: Path) -> dict[str, str]:
    out, atual = {}, None
    for linha in md.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\*\*(a\d+)\.\*\*", linha.strip())
        if m:
            atual = m.group(1)
        elif atual and linha.strip().lower().startswith("rótulo:"):
            out[atual] = linha.split(":", 1)[1].strip().upper()[:1]
    return out


def metricas(regs: list[dict]) -> dict:
    ok = [r for r in regs if r["ok"]]
    tp = sum(r["julgamento"] in PROBLEMA and r["gabarito"] in PROBLEMA for r in ok)
    fp = sum(r["julgamento"] in PROBLEMA and r["gabarito"] not in PROBLEMA for r in ok)
    fn = sum(r["julgamento"] not in PROBLEMA and r["gabarito"] in PROBLEMA for r in ok)
    tn = len(ok) - tp - fp - fn
    seg = sorted(r["segundos"] for r in regs)
    return {"julgamentos": len(regs), "falhas_de_saida": len(regs) - len(ok),
            "acerto_4_classes": round(sum(r["julgamento"] == r["gabarito"] for r in ok) / max(1, len(ok)), 3),
            "problema_precisao": round(tp / max(1, tp + fp), 3), "problema_revocacao": round(tp / max(1, tp + fn), 3),
            "falsos_positivos": fp, "falsos_negativos": fn, "verdadeiros_positivos": tp, "verdadeiros_negativos": tn,
            "latencia_mediana_s": statistics.median(seg) if seg else None,
            "latencia_p90_s": seg[int(0.9 * (len(seg) - 1))] if seg else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=3)
    ap.add_argument("--modelos", default="conversa")
    a = ap.parse_args()
    conj = json.loads((PASTA / "conjunto_v1.json").read_text(encoding="utf-8"))
    rot = rotulos(PASTA / "ROTULAR_v1.md")
    faltam = [x["id"] for x in conj["itens"] if rot.get(x["id"], "") not in "SIAC?" or not rot.get(x["id"])]
    if faltam:
        sys.exit(f"Rotulos faltando ou invalidos: {', '.join(faltam)}. Nada foi executado.")
    from campanario_nucleo.config import Settings
    from campanario_nucleo.llm import make_backend
    from campanario_nucleo.v4 import conferencia as cf
    s = Settings().normalized()
    saida = PASTA / f"avaliacao_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    itens = [x for x in conj["itens"] if rot[x["id"]] != "?"]
    resumo = {}
    with saida.open("w", encoding="utf-8") as f:
        for nome in a.modelos.split(","):
            p = s.perfil(nome)
            b = make_backend(p)
            regs = []
            for rodada in range(1, a.rodadas + 1):
                for x in itens:
                    fonte = conj["fontes"][x["fonte"]]
                    j = cf.julgar(b, x["afirmacao"], f"{fonte['descricao']}\n\n{fonte['texto']}")
                    r = {"perfil": nome, "modelo": p.model, "rodada": rodada, "id": x["id"], "fonte": x["fonte"],
                         "gabarito": LETRA[rot[x["id"]]], **j}
                    regs.append(r)
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            m = metricas(regs)
            por_item = {}
            for r in regs:
                por_item.setdefault(r["id"], []).append(r["julgamento"])
            m["consistencia_entre_rodadas"] = round(sum(len(set(v)) == 1 for v in por_item.values()) / max(1, len(por_item)), 3)
            m["por_gabarito"] = {g: dict(Counter(r["julgamento"] for r in regs if r["gabarito"] == g)) for g in LETRA.values()}
            resumo[f"{nome} ({p.model})"] = m
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    print("Registro:", saida)


if __name__ == "__main__":
    main()
