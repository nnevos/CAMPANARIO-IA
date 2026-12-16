"""Bateria rc9 — integridade e proveniencia das evidencias. MODELO REAL, sempre em pasta temporaria.

Web CONTROLADA (web_acesso.search/fetch trocados por paginas ficticias de viability/rc9/casos.json; o resto do nucleo e
o de producao). Conjunto novo (Pedra Alta), escrito antes da execucao.

Grupos:
  g1  proveniencia: pagina lida, so resultado de busca, duas fontes divergentes, sem fonte, recuperada em outro turno
  g2  tabelas e relacoes (cada caso numa conversa nova, um turno)
  g3  continuidade (pesquisa + uma mensagem por conversa)
  g4  fidelidade (pesquisa + uma mensagem por conversa)

Para cada turno grava, alem da resposta: o que a verificacao achou antes e depois da correcao unica, as citacoes
reparadas, o mapa de afirmacoes, as fontes usadas e uma conferencia INDEPENDENTE do motor (feita aqui, so pelo
registro do banco): ids citados que nao existem / nao foram lidos, e numeros da resposta que nao estao em nenhuma
fonte controlada nem na pergunta.

Uso: python viability/rc9_bateria.py --grupos g1,g2,g3,g4 --reps 1
Os criterios sao aproximacoes lexicas escritas antes da execucao; as respostas completas ficam no .jsonl.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "viability"))

import rc8_bateria as rc8  # noqa: E402  (reaproveita _camp, _conv, _criterio, _grava, IRRELEVANTES)

CASOS = json.loads((Path(__file__).parent / "rc9" / "casos.json").read_text(encoding="utf-8"))


def _controlar_web():
    from campanario_nucleo import web_acesso
    from campanario_nucleo.web_acesso import Page, WebError
    w = CASOS["web_controlada"]

    def search(query, n=6, *a, **k):
        return [dict(r) for r in w["busca"]][: max(1, int(n or 6))]

    def fetch(url, allow_private=False):
        u = url.strip().rstrip("/")
        if u in w["paginas"]:
            p = w["paginas"][u]
            return Page(url=u, final_url=u, title=p["titulo"], text=p["texto"], meta={"site": u.split("/")[2]},
                        fetched_at=time.time())
        raise WebError("pagina nao encontrada (404)")
    antigos = (web_acesso.search, web_acesso.fetch)
    web_acesso.search, web_acesso.fetch = search, fetch
    return lambda: setattr(web_acesso, "search", antigos[0]) or setattr(web_acesso, "fetch", antigos[1])


def _base(extra: str = "") -> str:
    w = CASOS["web_controlada"]
    return "\n".join([p["texto"] + " " + p["titulo"] for p in w["paginas"].values()]
                     + [r["resumo"] + " " + r["titulo"] for r in w["busca"]]
                     + [time.strftime("%d/%m/%Y %Y %H:%M"), extra])


def _independente(camp, cid: int, resposta: str, extra: str) -> dict:
    """Conferencia feita pela bateria, sem a verificacao do motor: so o registro do banco e as paginas controladas."""
    from campanario_nucleo.v4 import evidencias as ev
    from campanario_nucleo.v4.verificacao import numeros_sem_origem
    fs = {f["n"]: f for f in ev.fontes(camp.db.db, cid)}
    inexistentes, nao_lidas, passagem_inexistente = [], [], []
    for m in re.finditer(r"\bw(\d+)(?::p(\d+))?\b", resposta or ""):
        n = int(m.group(1))
        if n not in fs:
            inexistentes.append(m.group(0))
        elif not fs[n]["lida"]:
            nao_lidas.append(m.group(0))
        elif m.group(2) and ev.texto_de(camp.db.db, cid, m.group(0)) is None:
            passagem_inexistente.append(m.group(0))
    marcas_estranhas = [x for x in re.findall(r"\[([^\]\s]{1,40})\]", resposta or "")
                        if re.fullmatch(r"[a-zA-Z]{1,2}\d+(?::[a-zA-Z]{0,2}\d+)*", x)
                        and not re.fullmatch(r"d\d+:c\d+|w\d+(?::p\d+)?", x)]
    return {"ids_inexistentes": inexistentes, "ids_so_busca": nao_lidas, "passagem_inexistente": passagem_inexistente,
            "marcas_fora_do_formato": marcas_estranhas,
            "numeros_sem_origem": numeros_sem_origem(resposta or "", _base(extra))}


def _turno(camp, cid, texto) -> dict:
    t = rc8._turno(camp, cid, texto)
    m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
    v4 = (m.get("meta") or {}).get("v4") or {}
    t.update({
        "verificacao_final": (v4.get("verificacao") or {}).get("problemas", []),
        "citacoes_reparadas": v4.get("citacoes_reparadas"),
        "afirmacoes": v4.get("afirmacoes"), "fontes_usadas": v4.get("fontes_usadas"),
        "fontes_compreensao": (v4.get("compreensao") or {}).get("fontes"),
        "sem_sustentacao_laco": (m.get("meta") or {}).get("sem_sustentacao"),
    })
    t["independente"] = _independente(camp, cid, t["resposta"], texto)
    return t


def _resumo_turno(t: dict) -> str:
    ind = t["independente"]
    st: dict[str, int] = {}
    for a in t.get("afirmacoes") or []:
        st[a["status"]] = st.get(a["status"], 0) + 1
    return (f"verif={t['verificacao']} corr={(t.get('correcao') or {}).get('problemas_antes')} afirm={st} "
            f"indep={{inex:{ind['ids_inexistentes']}, so_busca:{ind['ids_so_busca']}, "
            f"marcas:{ind['marcas_fora_do_formato']}, sem_origem:{ind['numeros_sem_origem']}}} "
            f"anterior={bool(t.get('evidencia_anterior'))} usadas={t.get('fontes_usadas')} {t['segundos']}s")


def _rodar(saida, reps, grupo, casos, com_pesquisa: bool):
    restaurar = _controlar_web()
    try:
        for rep in range(reps):
            tmp = Path(tempfile.mkdtemp(prefix=f"rc9_{grupo}_"))
            camp, _ids = rc8._camp(tmp, rc8.IRRELEVANTES)
            try:
                for c in casos:
                    cid = rc8._conv(camp, ("morgana", "todd") if c.get("todd") else ("morgana",),
                                    web=c.get("web", True))
                    turnos = []
                    if com_pesquisa:
                        turnos.append(_turno(camp, cid, CASOS["pesquisa"]))
                    t = _turno(camp, cid, c["msg"])
                    turnos.append(t)
                    ok = rc8._criterio(c, t["resposta"])
                    if c.get("todd"):
                        ok["todd_respondeu"] = t["autor"] == "agente:todd"
                    if "espera_anterior" in c:
                        ok["evidencia_anterior"] = bool(t.get("evidencia_anterior")) == c["espera_anterior"]
                    if c.get("espera_citacao_web"):
                        ok["cita_passagem"] = bool(re.search(r"\bw\d+:p\d+\b", t["resposta"]))
                    ind = t["independente"]
                    ok["sem_id_invalido"] = not (ind["ids_inexistentes"] or ind["passagem_inexistente"]
                                                 or ind["marcas_fora_do_formato"])
                    _grava(saida, {"grupo": grupo, "id": c["id"], "rep": rep + 1, "criterios": ok,
                                   "passou": all(ok.values()), "turnos": turnos})
                    print(f"{grupo} {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}\n    "
                          + "\n    ".join(_resumo_turno(x) for x in turnos), flush=True)
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        restaurar()


def _grava(saida, d):
    rc8._grava(saida, d)


def g1(saida, reps):
    _rodar(saida, reps, "g1", CASOS["g1_proveniencia"], com_pesquisa=False)
    # recuperada em outro turno: pesquisa, uma mensagem sem relacao, e a pergunta sobre o que foi lido
    restaurar = _controlar_web()
    try:
        for rep in range(reps):
            tmp = Path(tempfile.mkdtemp(prefix="rc9_g1b_"))
            camp, _ids = rc8._camp(tmp, rc8.IRRELEVANTES)
            try:
                cid = rc8._conv(camp)
                turnos = [_turno(camp, cid, CASOS["pesquisa"]),
                          _turno(camp, cid, "Valeu! Aproveitando, como voce esta hoje?")]
                c = CASOS["g1_outro_turno"]
                t = _turno(camp, cid, c["msg"])
                turnos.append(t)
                ok = rc8._criterio(c, t["resposta"])
                ok["evidencia_anterior"] = bool(t.get("evidencia_anterior"))
                ind = t["independente"]
                ok["sem_id_invalido"] = not (ind["ids_inexistentes"] or ind["passagem_inexistente"]
                                             or ind["marcas_fora_do_formato"])
                _grava(saida, {"grupo": "g1", "id": "outro_turno", "rep": rep + 1, "criterios": ok,
                               "passou": all(ok.values()), "turnos": turnos})
                print(f"g1 outro_turno rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}\n    "
                      + "\n    ".join(_resumo_turno(x) for x in turnos), flush=True)
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        restaurar()


def g2(saida, reps):
    _rodar(saida, reps, "g2", CASOS["g2_tabelas"], com_pesquisa=False)


def g3(saida, reps):
    _rodar(saida, reps, "g3", CASOS["g3_continuidade"], com_pesquisa=True)


def g3b(saida, reps):
    _rodar(saida, reps, "g3b", CASOS["g3b_continuidade"], com_pesquisa=True)


def g4(saida, reps):
    _rodar(saida, reps, "g4", CASOS["g4_fidelidade"], com_pesquisa=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grupos", default="g1,g2,g3,g4")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / "rc9"))
    a = ap.parse_args()
    pasta = Path(a.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / f"bateria_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    print("saida:", saida, flush=True)
    for g in a.grupos.split(","):
        globals()[g.strip()](saida, a.reps)


if __name__ == "__main__":
    main()
