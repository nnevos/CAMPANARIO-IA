"""Compara execucoes da bateria de pesquisa web (viability/pesquisa_web_bateria.py), so a partir dos .jsonl gravados.

Metricas por execucao (deterministicas, sobre o registro; a qualidade do conteudo e da leitura humana):
- casos que passaram nos criterios lexicos;
- turnos que dependiam de fonte (atualidade com internet) SEM nenhuma busca/leitura tentada;
- buscas: total, com erro, com lista inteira de enderecos relativos, com anuncio do buscador;
- primeira busca do turno igual a pergunta reescrita (palavras da pessoa) x so a consulta do modelo;
- paginas lidas sem nenhum termo da pergunta da pessoa no titulo/endereco (provavel outra entidade);
- citacoes de fonte vista so na busca, ids inexistentes;
- tempo mediano por turno.
Uso: python viability/pesquisa_web_comparar.py rotulo=arquivo.jsonl [rotulo=arquivo.jsonl ...]
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campanario_nucleo.conhecimento.store import _terms  # noqa: E402


def metricas(arq: Path) -> dict:
    m = {"casos": 0, "passou": 0, "turnos": 0, "fonte_sem_busca": 0, "buscas": 0, "buscas_erro": 0,
         "lista_relativa": 0, "com_anuncio": 0, "primeira_e_pedido": 0, "turnos_com_busca": 0,
         "lidas": 0, "lidas_fora_do_pedido": 0, "cita_so_busca": 0, "ids_inexistentes": 0, "segundos": []}
    por_caso: dict[str, list[bool]] = {}
    for linha in arq.open(encoding="utf-8"):
        d = json.loads(linha)
        m["casos"] += 1
        m["passou"] += d["passou"]
        por_caso.setdefault(d["id"], []).append(d["passou"])
        for t in d["turnos"]:
            m["turnos"] += 1
            m["segundos"].append(t["segundos"])
            buscas = [c for c in t["chamadas_web"] if c["chamada"] in ("search", "buscar")]
            lidas = [c for c in t["chamadas_web"] if c["chamada"] == "fetch"]
            ferr = [f["nome"] for f in t["ferramentas"]]
            if t.get("web", True) and "atualidade" in (t.get("estrategias") or []) and not (
                    buscas or lidas or {"buscar_noticias", "consultar_clima"} & set(ferr)):
                m["fonte_sem_busca"] += 1
            pedido = set(_terms(t.get("pergunta_autonoma") or t["pergunta"]))
            if buscas:
                m["turnos_com_busca"] += 1
                if set(_terms(buscas[0]["args"][0])) == pedido:
                    m["primeira_e_pedido"] += 1
            for b in buscas:
                m["buscas"] += 1
                if b.get("erro"):
                    m["buscas_erro"] += 1
                    continue
                urls = [r[1] for r in b.get("resultados") or []]
                if urls and all(not u.startswith("http") for u in urls):
                    m["lista_relativa"] += 1
                if any("bing.com/aclick" in u for u in urls):
                    m["com_anuncio"] += 1
            for f in lidas:
                if f.get("erro"):
                    continue
                m["lidas"] += 1
                if pedido and not (pedido & set(_terms(f["args"][0] + " " + (f.get("titulo") or "")))):
                    m["lidas_fora_do_pedido"] += 1
            ind = t.get("independente") or {}
            m["cita_so_busca"] += len(ind.get("ids_so_busca") or [])
            m["ids_inexistentes"] += len(ind.get("ids_inexistentes") or [])
    m["segundos"] = statistics.median(m["segundos"]) if m["segundos"] else 0
    m["por_caso"] = {k: f"{sum(v)}/{len(v)}" for k, v in por_caso.items()}
    return m


def main():
    res = {}
    for a in sys.argv[1:]:
        rot, arq = a.split("=", 1)
        res[rot] = metricas(Path(arq))
    chaves = [k for k in next(iter(res.values())) if k != "por_caso"]
    print("| metrica | " + " | ".join(res) + " |\n|---|" + "---|" * len(res))
    for k in chaves:
        print(f"| {k} | " + " | ".join(str(r[k]) for r in res.values()) + " |")
    casos = list(dict.fromkeys(c for r in res.values() for c in r["por_caso"]))
    print("\n| caso | " + " | ".join(res) + " |\n|---|" + "---|" * len(res))
    for c in casos:
        print(f"| {c} | " + " | ".join(r["por_caso"].get(c, "-") for r in res.values()) + " |")


if __name__ == "__main__":
    main()
