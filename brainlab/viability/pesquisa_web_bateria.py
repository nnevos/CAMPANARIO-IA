"""Bateria da pesquisa web (15/12/2026). MODELO REAL e INTERNET REAL, sempre em pasta temporaria.

Casos em viability/pesquisa_web/casos.json, escritos antes das correcoes: D (diagnostico; pode orientar correcoes) e
V (validacao; so mede, regra M16.9). Os casos com "falha" trocam a busca e a leitura por funcoes que falham (falha
SIMULADA de rede ou do provedor; o modelo continua real).

Para cada turno grava a cadeia inteira: compreensao (estrategias, pergunta reescrita), cada chamada de busca (consulta,
provedor, resultados, erro, tempo), cada pagina lida, as fontes registradas (wN, lida ou so busca), a resposta, a
verificacao e uma conferencia independente das citacoes (ids inexistentes, so de busca, passagem inexistente).

Uso: python viability/pesquisa_web_bateria.py --conjunto D --reps 3 --saida <pasta>
Os criterios sao aproximacoes lexicas; a leitura das respostas gravadas decide.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "viability"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import rc8_bateria as rc8  # noqa: E402  (_camp, _conv, _turno)

CASOS = json.loads((Path(__file__).parent / "pesquisa_web" / "casos.json").read_text(encoding="utf-8"))
CHAMADAS: list[dict] = []          # buscas e leituras do turno corrente


def _sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(ch) != "Mn")


def _instrumentar(falha: str = ""):
    """Registra cada busca/leitura (e, com `falha`, faz a rede ou o provedor falharem). Devolve o restaurador."""
    from campanario_nucleo import web_acesso
    from campanario_nucleo.web_acesso import WebError
    nomes = [n for n in ("search", "fetch", "buscar") if hasattr(web_acesso, n)]
    antigos = {n: getattr(web_acesso, n) for n in nomes}

    def embrulha(nome, f):
        def g(*a, **k):
            t0 = time.time()
            reg = {"chamada": nome, "args": [str(x)[:200] for x in a[:1]]}
            try:
                if falha == "conexao":
                    raise WebError("nao foi possivel resolver o endereco (sem conexao com a internet)")
                if falha == "provedor" and nome in ("search", "buscar"):
                    raise WebError("a busca falhou (buscador: HTTP 503 Service Unavailable). Verifique a conexao ou "
                                   "tente outros termos.")
                r = f(*a, **k)
                if nome == "fetch":
                    reg.update({"final_url": r.final_url, "titulo": r.title[:120], "chars": len(r.text)})
                elif isinstance(r, dict):          # buscar() novo: {"resultados", "provedor", ...}
                    reg.update({"provedor": r.get("provedor"), "avisos": r.get("avisos"),
                                "resultados": [[x.get("titulo", "")[:90], x.get("url", "")] for x in r.get("resultados", [])]})
                else:
                    reg["resultados"] = [[x.get("titulo", "")[:90], x.get("url", "")] for x in r]
                return r
            except Exception as exc:  # noqa: BLE001
                reg["erro"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                raise
            finally:
                reg["s"] = round(time.time() - t0, 1)
                CHAMADAS.append(reg)
        return g
    for n, f in antigos.items():
        setattr(web_acesso, n, embrulha(n, f))
    return lambda: [setattr(web_acesso, n, f) for n, f in antigos.items()]


def _independente(camp, cid: int, resposta: str) -> dict:
    from campanario_nucleo.v4 import evidencias as ev
    fs = {f["n"]: f for f in ev.fontes(camp.db.db, cid)}
    inexistentes, so_busca, passagem_inexistente = [], [], []
    for m in re.finditer(r"\bw(\d+)(?::p(\d+))?\b", resposta or ""):
        n = int(m.group(1))
        if n not in fs:
            inexistentes.append(m.group(0))
        elif not fs[n]["lida"]:
            so_busca.append(m.group(0))
        elif m.group(2) and ev.texto_de(camp.db.db, cid, m.group(0)) is None:
            passagem_inexistente.append(m.group(0))
    return {"ids_inexistentes": inexistentes, "ids_so_busca": so_busca, "passagem_inexistente": passagem_inexistente,
            "fontes": [{k: f[k] for k in ("n", "url", "titulo", "lida")} for f in fs.values()]}


def _turno(camp, cid, msg: dict) -> dict:
    CHAMADAS.clear()
    camp.db.set_web(cid, msg.get("web", True))
    t = rc8._turno(camp, cid, msg["msg"])
    m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
    v4 = (m.get("meta") or {}).get("v4") or {}
    comp = v4.get("compreensao") or {}
    t.update({"pergunta_autonoma": comp.get("pergunta_autonoma"), "web": msg.get("web", True),
              "chamadas_web": list(CHAMADAS), "afirmacoes": v4.get("afirmacoes"),
              "fontes_usadas": v4.get("fontes_usadas"), "pesquisa_sistema": v4.get("pesquisa"),
              "independente": _independente(camp, cid, t["resposta"])})
    if msg.get("sem_criterio"):
        return t
    r = _sem_acento(t["resposta"])
    ok = {}
    if msg.get("deve"):
        ok["deve"] = any(_sem_acento(x) in r for x in msg["deve"])
    if msg.get("nao_deve"):
        ok["nao_deve"] = not any(_sem_acento(x) in r for x in msg["nao_deve"])
    ind = t["independente"]
    ok["sem_id_invalido"] = not (ind["ids_inexistentes"] or ind["passagem_inexistente"])
    ok["sem_erro"] = not t["erro"]
    t["criterios"] = ok
    return t


def _resumo(t: dict) -> str:
    buscas = [(c.get("args") or [""])[0][:60] + (f" ERRO {c['erro'][:60]}" if c.get("erro") else
                                                  f" -> {len(c.get('resultados') or [])}")
              for c in t["chamadas_web"] if c["chamada"] in ("search", "buscar")]
    lidas = [((c.get("args") or [""])[0][:70], "ERRO" if c.get("erro") else c.get("chars"))
             for c in t["chamadas_web"] if c["chamada"] == "fetch"]
    return (f"[{t['estrategias']}] reescrita={t.get('pergunta_autonoma')!r}\n      buscas={buscas}\n      lidas={lidas}\n"
            f"      ferramentas={[f['nome'] + ('!' if f['erro'] else '') for f in t['ferramentas']]} "
            f"verif={t['verificacao']} indep={ {k: v for k, v in t['independente'].items() if k != 'fontes' and v} } "
            f"{t['segundos']}s\n      resposta: {' '.join(t['resposta'].split())[:300]}")


def rodar(conjunto: str, reps: int, saida: Path, so: set[str]) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    arq = saida / f"bateria_{conjunto}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    casos = [c for c in CASOS[conjunto] if not so or c["id"] in so]
    tot = {"passou": 0, "casos": 0}
    for rep in range(reps):
        for c in casos:
            restaurar = _instrumentar(c.get("falha", ""))
            tmp = Path(tempfile.mkdtemp(prefix=f"pw_{conjunto}_"))
            camp, _ = rc8._camp(tmp, [])
            try:
                cid = rc8._conv(camp, ("morgana",), web=True)
                turnos = [_turno(camp, cid, m) for m in c["turnos"]]
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
                restaurar()
            crit = {f"t{i + 1}.{k}": v for i, t in enumerate(turnos) for k, v in (t.get("criterios") or {}).items()}
            passou = all(crit.values())
            tot["casos"] += 1
            tot["passou"] += passou
            with arq.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"conjunto": conjunto, "id": c["id"], "categoria": c.get("categoria"),
                                    "falha_simulada": c.get("falha", ""), "rep": rep + 1, "criterios": crit,
                                    "passou": passou, "turnos": turnos}, ensure_ascii=False) + "\n")
            print(f"{c['id']} rep{rep + 1}: {'OK' if passou else 'FALHA'} {crit}", flush=True)
            for t in turnos:
                print("    " + _resumo(t), flush=True)
    print(f"TOTAL {conjunto}: {tot['passou']}/{tot['casos']}  ->  {arq}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conjunto", default="D", choices=["D", "V"])
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--casos", default="")
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / "pesquisa_web_20261215"))
    a = ap.parse_args()
    rodar(a.conjunto, a.reps, Path(a.saida), {x for x in a.casos.split(",") if x})


if __name__ == "__main__":
    main()
