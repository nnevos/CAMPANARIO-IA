"""rc10: aplica verificacao.confronto (deterministico) as respostas JA GRAVADAS das baterias rc9 (Pedra Alta), com as
paginas controladas como fontes lidas. Mede o que o confronto marcaria, sem modelo. Nao altera os arquivos lidos.
Uso: python viability/rc10_confronto_offline.py arquivo.jsonl [...] > saida"""
from __future__ import annotations
import json, sys
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from campanario_nucleo.v4 import verificacao, evidencias  # noqa: E402

def segs_pedra_alta():
    casos = json.loads((RAIZ / "viability" / "rc9" / "casos.json").read_text(encoding="utf-8"))
    fontes = []
    for n, (url, pg) in enumerate(casos["web_controlada"]["paginas"].items(), 1):
        fontes.append({"src": f"w{n}", "prefixo": f"w{n}", "titulo": pg.get("titulo", ""),
                       "passagens": evidencias.passagens(pg["texto"])})
    return verificacao.segmentos(fontes)

def main():
    segs = segs_pedra_alta()
    total = marcadas = 0
    for arq in sys.argv[1:]:
        for l in open(arq, encoding="utf-8"):
            d = json.loads(l)
            for k, t in enumerate(d.get("turnos") or []):
                resp = verificacao.normalizar_ids(t.get("resposta") or "")
                if not resp.strip():
                    continue
                total += 1
                its = verificacao.confronto(resp, segs)
                if its:
                    marcadas += 1
                for it in its:
                    print(json.dumps({"arquivo": Path(arq).name, "grupo": d.get("grupo"), "id": d.get("id"),
                                      "turno": k + 1, **it}, ensure_ascii=False))
    print(json.dumps({"respostas": total, "com_item": marcadas}))

if __name__ == "__main__":
    main()
