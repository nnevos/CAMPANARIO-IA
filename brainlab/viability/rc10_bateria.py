"""Bateria rc10 — fidelidade frase x fonte, memoria de falas, planilhas e atualidade. MODELO REAL, pasta temporaria.

Conjunto NOVO (viability/rc10/casos.json, escrito depois das correcoes e antes de qualquer execucao): Vale Sereno
(web CONTROLADA: web_acesso.search/fetch trocados por paginas ficticias; consultar_clima e real), conversa longa da
horta (memoria depois da compactacao) e planilhas novas (viability/rc10/documentos, gabarito calculado por
viability/rc10/gerar_planilhas.py).

Grupos:
  a  fidelidade (pesquisa + uma mensagem por conversa)
  d  atualidade e continuidade (algumas sem internet)
  b  memoria de falas (uma conversa longa com Morgana e Todd, gabarito dinamico pelas escolhas reais)
  c  planilhas (uma conversa por pergunta + uma conversa longa), com tokens, chamadas e duracao

--reps N: a 1a repeticao roda todos os casos; as seguintes, so os marcados "critico" (b roda inteira).
Cada turno grava a resposta, a verificacao antes/depois, os campos rc10 do meta e o custo. Os criterios sao
aproximacoes lexicas; a leitura do desenvolvedor vai em arquivo separado.

Uso: python viability/rc10_bateria.py --grupos a,d,b,c --reps 3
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

import rc8_bateria as rc8  # noqa: E402

AQUI = Path(__file__).parent / "rc10"
CASOS = json.loads((AQUI / "casos.json").read_text(encoding="utf-8"))


# rc10 §16: resposta interrompida por repeticao ou parada no limite de saida tambem e incompleta (criterio mais
# estrito que o anterior, que so olhava "cortada")
INCOMPLETAS = ("cortada", "interrompida", "limitada")

def _baixo(s: str) -> str:
    """minusculas e sem acentos (os criterios do rc10 foram escritos sem acento)"""
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", (s or "").lower()) if not unicodedata.combining(ch))


def _criterio(c: dict, resp: str) -> dict:
    r = _baixo(resp)
    ok = {}
    if c.get("contem_todos"):
        ok["contem_todos"] = all(_baixo(x) in r for x in c["contem_todos"])
    if c.get("contem_algum"):
        ok["contem_algum"] = any(_baixo(x) in r for x in c["contem_algum"])
    if c.get("nao_contem"):
        ok["nao_contem"] = not any(_baixo(x) in r for x in c["nao_contem"])
    return ok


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


def _confronto_final(camp, cid, resposta):
    """Confronto deterministico da resposta FINAL com as paginas lidas desta conversa (pelo registro do banco)."""
    from campanario_nucleo.v4 import evidencias as ev
    from campanario_nucleo.v4 import verificacao as vf
    fontes = []
    for f in ev.fontes(camp.db.db, cid):
        if f["lida"]:
            comp = ev.fonte(camp.db.db, cid, f["n"]) or {}
            fontes.append({"src": f"w{f['n']}", "prefixo": f"w{f['n']}", "titulo": f["titulo"],
                           "passagens": ev.passagens(comp.get("texto") or "")})
    its = vf.confronto(vf.normalizar_ids(resposta or ""), vf.segmentos(fontes)) if fontes else []
    return {"moldura": [i["frase"][:160] for i in its if i["tipo"] == "moldura"],
            "outra_passagem": [i["frase"][:160] for i in its if i["tipo"] == "outra_passagem"],
            "sem_citacao": len([i for i in its if i["tipo"] == "sem_citacao"]),
            "marcas_sem_fonte": vf.marcas_de_palavra(resposta or "")}


def _turno(camp, cid, texto) -> dict:
    t = rc8._turno(camp, cid, texto)
    m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
    meta = m.get("meta") or {}
    v4 = meta.get("v4") or {}
    conv = camp.db.conversation(cid) or {}
    t.update({
        "status": meta.get("status"), "interrupcao": (meta.get("v4") or {}).get("interrupcao"), "chamadas": meta.get("calls"), "tokens_in": meta.get("tokens_in"),
        "tokens_out": meta.get("tokens_out"), "tokens_por_chamada": meta.get("tokens_por_chamada"),
        "contexto_max": meta.get("contexto_max"), "controle_contexto": meta.get("controle_contexto"),
        "verificacao_final": (v4.get("verificacao") or {}).get("problemas", []),
        "revisao_extra": v4.get("revisao_extra"), "fontes_reparadas": v4.get("fontes_reparadas"),
        "narracao_removida": v4.get("narracao_removida"), "confronto_sem_citacao": v4.get("confronto_sem_citacao"),
        "citacoes_reparadas": v4.get("citacoes_reparadas"), "afirmacoes": v4.get("afirmacoes"),
        "fontes_usadas": v4.get("fontes_usadas"),
        "destinatarios": (v4.get("compreensao") or {}).get("destinatarios"),
        "compreensao_valida": (v4.get("compreensao") or {}).get("valida"),
        "compreensao_info": (v4.get("compreensao") or {}).get("info"),
        "habitantes_sel": v4.get("habitantes"),
        "resumido_ate": conv.get("summary_upto") or 0,
        "ferramentas_detalhe": [{"nome": st.get("name"), "repetida": bool(st.get("repetida")),
                                 "erro": (str(st.get("output") or "")[:300] if st.get("error") else "")}
                                for st in meta.get("steps") or [] if st.get("type") == "tool"],
    })
    t["confronto_final"] = _confronto_final(camp, cid, t["resposta"])
    return t


def _linha(t: dict) -> str:
    tpc = t.get("tokens_por_chamada") or []
    return (f"autor={t['autor']} status={t.get('status')} {t['segundos']}s chamadas={t.get('chamadas')} "
            f"max_prompt={max(tpc) if tpc else '-'} ctx={t.get('controle_contexto')} "
            f"corr={(t.get('correcao') or {}).get('problemas_antes')} final={[p['tipo'] for p in t['verificacao_final']]} "
            f"conf={ {k: v for k, v in t['confronto_final'].items() if v} } extra={bool(t.get('revisao_extra'))} "
            f"rep={t.get('fontes_reparadas')} narr={bool(t.get('narracao_removida'))} resumido_ate={t.get('resumido_ate')}")


def _grava(saida, d):
    rc8._grava(saida, d)


def _ok(c: dict, t: dict) -> dict:
    ok = _criterio(c, t["resposta"])
    if c.get("todd"):
        ok["todd_respondeu"] = t["autor"] == "agente:todd"
    if "espera_anterior" in c:
        ok["evidencia_anterior"] = bool(t.get("evidencia_anterior")) == c["espera_anterior"]
    if c.get("espera_citacao_web"):
        ok["cita_passagem"] = bool(re.search(r"\bw\d+:p\d+\b", t["resposta"]))
    cf = t["confronto_final"]
    ok["sem_marca_sem_fonte"] = not cf["marcas_sem_fonte"]
    ok["nao_cortada"] = t.get("status") not in INCOMPLETAS and bool((t["resposta"] or "").strip())
    return ok


def _web(saida, reps, grupo, casos):
    restaurar = _controlar_web()
    try:
        for rep in range(reps):
            tmp = Path(tempfile.mkdtemp(prefix=f"rc10_{grupo}_"))
            camp, _ids = rc8._camp(tmp, rc8.IRRELEVANTES)
            try:
                for c in casos:
                    if rep and not c.get("critico"):
                        continue
                    cid = rc8._conv(camp, ("morgana", "todd") if c.get("todd") else ("morgana",),
                                    web=c.get("web", True))
                    turnos = []
                    if not c.get("sem_pesquisa"):
                        turnos.append(_turno(camp, cid, CASOS["pesquisa"]))
                    t = _turno(camp, cid, c["msg"])
                    turnos.append(t)
                    ok = _ok(c, t)
                    _grava(saida, {"grupo": grupo, "id": c["id"], "rep": rep + 1, "criterios": ok,
                                   "passou": all(ok.values()), "turnos": turnos})
                    print(f"{grupo} {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}\n    "
                          + "\n    ".join(_linha(x) for x in turnos), flush=True)
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        restaurar()


def _escolha(resposta: str, opcoes: list[str]) -> str | None:
    """rc10-3: a opcao em negrito; sem negrito, a unica citada; senao, a primeira citada (a resposta costuma abrir com
    a escolha e comparar com as outras depois). A leitura do desenvolvedor confere cada uma."""
    r = _baixo(resposta)
    negrito = [o for o in opcoes if re.search(r"\*\*[^*]*" + o + r"[^*]*\*\*", r)]
    if len(negrito) == 1:
        return negrito[0]
    achadas = sorted((r.find(o), o) for o in opcoes if o in r)
    return achadas[0][1] if achadas else None


def grupo_b(saida, reps):
    b = CASOS["b_memoria"]
    for rep in range(reps):
        tmp = Path(tempfile.mkdtemp(prefix="rc10_b_"))
        camp, _ids = rc8._camp(tmp, [])
        try:
            cid = rc8._conv(camp, ("morgana", "todd"), web=False)
            escolhas: dict[int, str | None] = {}
            autores: dict[int, str] = {}
            ids_msg: dict[int, int] = {}
            enchidos = 0
            for k, tb in enumerate(b["turnos"]):
                if k == 9:   # rc10-2: enche ate o resumo cobrir as escolhas dos turnos 2 e 3
                    for extra in b.get("enchimento", []):
                        conv = camp.db.conversation(cid) or {}
                        if (conv.get("summary_upto") or 0) >= max(ids_msg.get(1, 0), ids_msg.get(2, 0)):
                            break
                        te = _turno(camp, cid, extra)
                        enchidos += 1
                        _grava(saida, {"grupo": "b", "rep": rep + 1, "turno": f"enchimento{enchidos}", "msg": extra,
                                       "turnos": [te]})
                        print(f"b enchimento{enchidos} rep{rep + 1}: resumido_ate={te.get('resumido_ate')} "
                              f"alvo={max(ids_msg.get(1, 0), ids_msg.get(2, 0))}", flush=True)
                msg = tb["msg"]
                if "{outra_planta}" in msg:
                    e = escolhas.get(1)
                    msg = msg.replace("{outra_planta}", next(o for o in b["turnos"][1]["escolha"] if o != e))
                if "{dia}" in msg:
                    msg = msg.replace("{dia}", escolhas.get(2) or "quarta")
                t = _turno(camp, cid, msg)
                ultimo = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), {})
                ids_msg[k] = ultimo.get("id") or 0
                if tb.get("escolha"):
                    escolhas[k] = _escolha(t["resposta"], tb["escolha"])
                    autores[k] = t["autor"]
                reg = {"grupo": "b", "rep": rep + 1, "turno": k + 1, "id": tb.get("id", f"t{k + 1}"), "msg": msg,
                       "turnos": [t]}
                # rc10-4: todo turno do B registra o corte pelo status (antes so os turnos com gabarito, e pelo texto:
                # tres respostas cortadas na execucao de 14/12 16:29 passaram como "nao_cortada")
                reg["cortada"] = t.get("status") in INCOMPLETAS or not (t["resposta"] or "").strip()
                if "escolha" in tb:
                    reg["escolha_lida"] = escolhas[k]
                    reg["autor_esperado_da_escolha"] = f"agente:{tb['de']}"
                if tb.get("pergunta_sobre") is not None:
                    alvo = tb["pergunta_sobre"]
                    e = escolhas.get(alvo)
                    ok = {"responde_quem_foi_chamado": t["autor"] == f"agente:{tb['responde']}",
                          "nao_cortada": t.get("status") not in INCOMPLETAS and bool(t["resposta"].strip())}
                    if e is None or autores.get(alvo) != f"agente:{b['turnos'][alvo]['de']}":
                        ok["gabarito"] = None          # a escolha original nao ficou clara: nao pontua
                    else:
                        ok["contem_a_escolha"] = e in _baixo(t["resposta"])
                    reg["apos_compactacao"] = (t.get("resumido_ate") or 0) >= ids_msg.get(alvo, 10**9)
                    reg["criterios"] = ok
                    reg["passou"] = all(v for v in ok.values() if v is not None)
                elif tb.get("contem_todos"):
                    alvo_quem = (autores.get(2) or "")[7:]          # rc10-3: quem respondeu o turno 3 de fato
                    ok = _criterio({"contem_todos": [alvo_quem or tb["contem_todos"][0]]}, t["resposta"])
                    reg["criterios"] = ok
                    reg["passou"] = all(ok.values())
                _grava(saida, reg)
                print(f"b t{k + 1} {tb.get('id', '')} rep{rep + 1}: {reg.get('criterios', '')} "
                      f"escolha={reg.get('escolha_lida', '')} apos_compactacao={reg.get('apos_compactacao', '')}\n    "
                      + _linha(t), flush=True)
        finally:
            camp.close()
            shutil.rmtree(tmp, ignore_errors=True)


def grupo_c(saida, reps):
    cc = CASOS["c_planilhas"]
    docs = [AQUI / "documentos" / a for a in cc["arquivos"]] + rc8.IRRELEVANTES
    for rep in range(reps):
        tmp = Path(tempfile.mkdtemp(prefix="rc10_c_"))
        camp, _ids = rc8._camp(tmp, docs)
        try:
            for c in cc["casos"]:
                if rep and not c.get("critico"):
                    continue
                cid = rc8._conv(camp, ("morgana",), web=False)
                t = _turno(camp, cid, c["msg"])
                ok = _ok(c, t)
                _grava(saida, {"grupo": "c", "id": c["id"], "rep": rep + 1, "criterios": ok,
                               "passou": all(ok.values()), "turnos": [t]})
                print(f"c {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}\n    " + _linha(t),
                      flush=True)
            if rep == 0:
                cid = rc8._conv(camp, ("morgana",), web=False)
                for k, (msg, gab) in enumerate(zip(cc["conversa_longa"], cc["gabarito_longa"])):
                    t = _turno(camp, cid, msg)
                    ok = _criterio({"contem_todos": gab}, t["resposta"])
                    ok["nao_cortada"] = t.get("status") not in INCOMPLETAS and bool(t["resposta"].strip())
                    _grava(saida, {"grupo": "c", "id": f"c_longa_{k + 1}", "rep": rep + 1, "criterios": ok,
                                   "passou": all(ok.values()), "turnos": [t]})
                    print(f"c c_longa_{k + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}\n    " + _linha(t),
                          flush=True)
        finally:
            camp.close()
            shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grupos", default="a,d,b,c")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / "rc10"))
    a = ap.parse_args()
    pasta = Path(a.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / f"bateria_{'_'.join(a.grupos.split(','))}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    t0 = time.time()
    _grava(saida, {"tipo": "inicio", "grupos": a.grupos, "reps": a.reps, "casos_versao": CASOS["versao"],
                   "data": time.strftime("%Y-%m-%dT%H:%M:%S")})
    print(f"saida: {saida}", flush=True)
    for g in a.grupos.split(","):
        tg = time.time()
        if g == "a":
            _web(saida, a.reps, "a", CASOS["a_fidelidade"])
        elif g == "d":
            _web(saida, a.reps, "d", CASOS["d_atualidade"])
        elif g == "b":
            grupo_b(saida, a.reps)
        elif g == "c":
            grupo_c(saida, a.reps)
        _grava(saida, {"tipo": "fim_grupo", "grupo": g, "segundos": round(time.time() - tg, 1)})
        print(f"== grupo {g}: {round(time.time() - tg)} s", flush=True)
    _grava(saida, {"tipo": "fim", "segundos": round(time.time() - t0, 1)})
    print(f"fim: {round(time.time() - t0)} s", flush=True)


if __name__ == "__main__":
    main()
