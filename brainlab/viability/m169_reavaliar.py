"""M16.10 — reavalia os criterios AUTOMATICOS das conversas reais ja gravadas, sem modelo e sem tocar nos originais.

Uso (na raiz do repositorio):
    python brainlab/viability/m169_reavaliar.py docs/validacao/m169_conversas_dev_20261207_173224.jsonl [...]

Para cada arquivo, grava ao lado `m169_reavaliacao_<conjunto>_<data>.jsonl` com, por turno, o resultado original e o
resultado com o avaliador corrigido na M16.10 (normalizacao tipografica e ids citados sem colchetes). Os gabaritos
(casos_*.json) nao mudam e as respostas sao as gravadas: so a COMPARACAO muda. Os itens `humano` continuam sem nota.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from m168_bateria import avaliar  # noqa: E402
from m169_bateria import _casos, _docs  # noqa: E402


def _conjunto(path: Path) -> str:
    partes = path.stem.split("_")          # m169_conversas_<conjunto>_<data>_<hora>
    return partes[2]


def reavaliar(path: Path) -> dict:
    conjunto = _conjunto(path)
    convs = {c["id"]: c for c in _casos(conjunto)["conversas"]}
    saida = path.parent / f"m169_reavaliacao_{conjunto}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    tot = {"antes": [0, 0], "depois": [0, 0], "mudaram": []}
    with saida.open("w", encoding="utf-8") as out:
        for linha in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(linha)
            if r.get("tipo") != "turno":
                continue
            conv = convs[r["conversa"]]
            # ids na ordem de importacao da bateria (pasta temporaria nova por conversa: doc_id 1, 2, ...)
            doc_de = {k: p.stem for k, p in enumerate((p for p in _docs(conjunto) if p.name in conv["material"]), 1)}
            caso = conv["turnos"][r["turno"] - 1]
            resposta = "\n".join(f["texto"] for f in r["falas"])
            ferr = [x for f in r["falas"] for x in f["ferramentas"]]
            novo = avaliar({"criterios": caso["criterios"]}, resposta, ferr, doc_de)
            for chave, crit in (("antes", r["criterios"]), ("depois", novo)):
                auto = [x["ok"] for x in crit if x["ok"] is not None and x["criterio"]["tipo"] != "consultou_documentos"]
                tot[chave][0] += sum(1 for x in auto if x)
                tot[chave][1] += len(auto)
            mud = [{"criterio": a["criterio"], "antes": a["ok"], "depois": b["ok"]}
                   for a, b in zip(r["criterios"], novo) if a["ok"] != b["ok"]]
            if mud:
                tot["mudaram"].append(f"{r['conversa']} T{r['turno']}")
            out.write(json.dumps({"tipo": "turno", "conversa": r["conversa"], "turno": r["turno"],
                                  "criterios_originais": r["criterios"], "criterios_reavaliados": novo,
                                  "mudancas": mud}, ensure_ascii=False) + "\n")
        resumo = {"tipo": "resumo", "origem": path.name, "conjunto": conjunto,
                  "automaticos_antes": f"{tot['antes'][0]}/{tot['antes'][1]}",
                  "automaticos_depois": f"{tot['depois'][0]}/{tot['depois'][1]}", "turnos_com_mudanca": tot["mudaram"]}
        out.write(json.dumps(resumo, ensure_ascii=False) + "\n")
    print(json.dumps(resumo, ensure_ascii=False), flush=True)
    return resumo


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        reavaliar(Path(arg))
