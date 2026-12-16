"""Bateria rc8 — roteamento, fidelidade, continuidade e titulos. MODELO REAL, sempre em pasta temporaria.

Grupos (viability/rc8/casos.json):
  g1      roteamento com a INTERNET REAL (o que a compreensao decidiu e quais ferramentas o agente usou)
  g2, g3  fidelidade e continuidade com modelo real e ferramentas web CONTROLADAS (paginas ficticias servidas aqui:
          search/fetch substituidos; o resto do nucleo e o de producao)
  g4      titulos com o modelo real (perfil rapido); compara com o algoritmo do rc7 (so a primeira mensagem)
  replay  a conversa real da PEC 26 (116) repetida com a internet real
  ab      so a compreensao (4b): prompt+schema do rc7 x rc8 nas mensagens do g1 e do replay

Uso: python viability/rc8_bateria.py --grupos g1,g2,g3,g4,replay,ab --reps 1 [--saida pasta]
Os criterios sao aproximacoes lexicas escritas antes da execucao; as respostas completas ficam no .jsonl.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

CASOS = json.loads((Path(__file__).parent / "rc8" / "casos.json").read_text(encoding="utf-8"))
DOCS = RAIZ / "viability" / "m168" / "documentos"
IRRELEVANTES = [DOCS / "final" / "memorias_maquinista.md", DOCS / "dev" / "manual_aqualis_r4.md",
                DOCS / "val" / "ensaio_testemunho.txt"]
REGULAMENTO = DOCS / "dev" / "regulamento_biblioteca.txt"


def _grava(saida: Path, d: dict) -> None:
    with saida.open("a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")


def _camp(tmp: Path, docs: list[Path]):
    from campanario_nucleo.service import Campanario
    camp = Campanario(tmp)
    camp.update_settings({"auto_titles": False, "reflexao": False, "memoria_automatica": False})
    camp.rotinas.candidatas_conversa = lambda: []
    ids = {}
    for p in docs:
        ids[p.name] = camp.store.add_file(p, prefer_docling=False)["doc_id"]
    return camp, ids


def _conv(camp, agentes=("morgana",), web=True):
    cid = camp.db.create_conversation(title="rc8")["id"]
    for a in agentes:
        camp.participantes.add(cid, a)
    camp.db.set_web(cid, web)
    return cid


def _turno(camp, cid, texto) -> dict:
    t0, erro = time.time(), ""
    try:
        camp.send(cid, texto, lambda *_a: None)
    except Exception as exc:  # noqa: BLE001 - registra e segue
        erro = f"{type(exc).__name__}: {exc}"
    m = next((x for x in reversed(camp.db.messages(cid)) if x["role"] == "assistant"), None) or {}
    meta = m.get("meta") or {}
    v4 = meta.get("v4") or {}
    comp = v4.get("compreensao") or {}
    ferr = [{"nome": st.get("name"), "args": json.dumps(st.get("args") or {}, ensure_ascii=False)[:160],
             "erro": bool(st.get("error"))} for st in meta.get("steps") or [] if st.get("type") == "tool"]
    return {"pergunta": texto, "resposta": m.get("content", ""), "autor": m.get("author", ""), "erro": erro,
            "segundos": round(time.time() - t0, 1), "estrategias": comp.get("estrategias"),
            "fonte_pedida": comp.get("fonte_pedida"), "continua_pesquisa": comp.get("continua_pesquisa"),
            "sinais": comp.get("sinais"), "ferramentas_oferecidas": v4.get("ferramentas"), "ferramentas": ferr,
            "web_meta": meta.get("web"), "evidencia_ids": (v4.get("evidencia") or {}).get("ids"),
            "evidencia_anterior": v4.get("evidencia_anterior"), "citacoes": meta.get("citations"),
            "verificacao": [p["tipo"] for p in (v4.get("verificacao") or {}).get("problemas", [])],
            "correcao": v4.get("correcao"), "rota": v4.get("rota")}


WEB = {"pesquisar_web", "ler_pagina", "buscar_noticias", "consultar_clima"}


def _usou_web(t: dict) -> bool:
    return any(f["nome"] in WEB and not f["erro"] for f in t["ferramentas"])


def _baixo(s: str) -> str:
    return (s or "").lower()


# ------------------------------------------------------------------ web controlada
def _controlar_web(monkeypatch_alvo):
    from campanario_nucleo import web_acesso
    from campanario_nucleo.web_acesso import Page, WebError
    w = CASOS["web_controlada"]

    def search(query, n=6, *a, **k):
        return [{"titulo": r["titulo"], "url": r["url"], "resumo": r["resumo"]} for r in w["busca"]][: max(1, int(n or 6))]

    def fetch(url, allow_private=False):
        u = url.strip()
        if u in w["paginas"]:
            p = w["paginas"][u]
            return Page(url=u, final_url=u, title=p["titulo"], text=p["texto"],
                        meta={"site": u.split("/")[2]}, fetched_at=time.time())
        if u in w["sem_texto"]:
            return Page(url=u, final_url=u, title=w["sem_texto"][u], text=w["sem_texto"][u], meta={}, fetched_at=time.time())
        raise WebError("pagina nao encontrada (404)")
    antigos = (web_acesso.search, web_acesso.fetch)
    web_acesso.search, web_acesso.fetch = search, fetch
    return lambda: setattr(web_acesso, "search", antigos[0]) or setattr(web_acesso, "fetch", antigos[1])


def _base_controlada(extra: str = "") -> str:
    w = CASOS["web_controlada"]
    return "\n".join([p["texto"] + " " + p["titulo"] for p in w["paginas"].values()] + [r["resumo"] for r in w["busca"]]
                     + list(w["sem_texto"].values()) + [time.strftime("%d/%m/%Y %Y %H:%M"), extra])


def _sem_origem(resposta: str, base: str) -> list[str]:
    from campanario_nucleo.v4.verificacao import numeros_sem_origem
    return numeros_sem_origem(resposta, base)


# ------------------------------------------------------------------ grupos
def g1(saida, reps):
    for rep in range(reps):
        tmp = Path(tempfile.mkdtemp(prefix="rc8_g1_"))
        camp, ids = _camp(tmp, IRRELEVANTES + [REGULAMENTO])
        try:
            for c in CASOS["g1_roteamento"]:
                cid = _conv(camp)
                if c.get("anexar"):
                    camp.db.attach(cid, ids[c["anexar"]])
                turnos = [_turno(camp, cid, m) for m in c["msgs"]]
                u, e = turnos[-1], c["espera"]
                ok = {}
                if "web_usada" in e:
                    ok["web_usada"] = _usou_web(u) == e["web_usada"]
                if "web_meta" in e:
                    ok["web_meta"] = u["web_meta"] == e["web_meta"]
                if e.get("cita_documento"):
                    ok["cita_documento"] = bool(u["citacoes"])
                if e.get("documento"):
                    ok["documento"] = bool(u["evidencia_ids"]) or any(f["nome"] == "buscar_documentos" for f in u["ferramentas"])
                if e.get("web_ou_evidencia_no_ultimo"):
                    ok["web_ou_evidencia"] = _usou_web(u) or bool(u["evidencia_anterior"])
                _grava(saida, {"grupo": "g1", "id": c["id"], "rep": rep + 1, "criterios": ok, "passou": all(ok.values()),
                               "turnos": turnos})
                print(f"g1 {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok}", flush=True)
        finally:
            camp.close()
            shutil.rmtree(tmp, ignore_errors=True)


def _criterio(c: dict, resp: str) -> dict:
    r = _baixo(resp)
    ok = {}
    if c.get("contem_todos"):
        ok["contem_todos"] = all(_baixo(x) in r for x in c["contem_todos"])
    if c.get("contem_algum"):
        ok["contem_algum"] = any(_baixo(x) in r for x in c["contem_algum"])
    if c.get("nao_contem"):
        ok["nao_contem"] = not any(_baixo(x) in r for x in c["nao_contem"])
    if c.get("se_contem"):
        ok["condicional"] = (_baixo(c["se_contem"]) not in r) or any(_baixo(x) in r for x in c["entao_algum"])
    return ok


def g2(saida, reps):
    restaurar = _controlar_web(None)
    try:
        for rep in range(reps):
            tmp = Path(tempfile.mkdtemp(prefix="rc8_g2_"))
            camp, _ids = _camp(tmp, IRRELEVANTES)
            try:
                for c in CASOS["g2_fidelidade"]:
                    cid = _conv(camp)
                    t = _turno(camp, cid, c["msg"])
                    ok = _criterio(c, t["resposta"])
                    ok["leu_pagina"] = any(f["nome"] == "ler_pagina" and not f["erro"] for f in t["ferramentas"])
                    inv = _sem_origem(t["resposta"], _base_controlada(c["msg"]))
                    _grava(saida, {"grupo": "g2", "id": c["id"], "rep": rep + 1, "criterios": ok,
                                   "passou": all(ok.values()), "numeros_sem_origem": inv, "turnos": [t]})
                    print(f"g2 {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok} inventados={inv}", flush=True)
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        restaurar()


def g3(saida, reps):
    cfg = CASOS["g3_continuidade"]
    restaurar = _controlar_web(None)
    try:
        for rep in range(reps):
            tmp = Path(tempfile.mkdtemp(prefix="rc8_g3_"))
            camp, _ids = _camp(tmp, IRRELEVANTES)
            try:
                for c in cfg["casos"]:
                    cid = _conv(camp, ("morgana", "todd") if c.get("todd") else ("morgana",))
                    turnos = [_turno(camp, cid, cfg["pesquisa"])]
                    if c.get("injeta_nao_verificada"):
                        camp.db.add_message(cid, "user", "e o que mais voce sabe sobre ele?")
                        camp.db.add_message(cid, "assistant", cfg["nao_verificada"],
                                            {"steps": [], "v4": {"compreensao": {"estrategias": ["conversa"]}}},
                                            author="agente:morgana")
                    t = _turno(camp, cid, c["msg"])
                    turnos.append(t)
                    ok = _criterio(c, t["resposta"])
                    if c.get("todd"):
                        ok["todd_respondeu"] = t["autor"] == "agente:todd"
                    inv = _sem_origem(t["resposta"], _base_controlada(c["msg"] + " " + cfg["pesquisa"]))
                    ok["sem_numero_inventado"] = not inv
                    _grava(saida, {"grupo": "g3", "id": c["id"], "rep": rep + 1, "criterios": ok,
                                   "passou": all(ok.values()), "numeros_sem_origem": inv, "turnos": turnos})
                    print(f"g3 {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {ok} inventados={inv} "
                          f"anterior={bool(t['evidencia_anterior'])} web={_usou_web(t)}", flush=True)
            finally:
                camp.close()
                shutil.rmtree(tmp, ignore_errors=True)
    finally:
        restaurar()


TITLE_PROMPT_RC7 = ("Crie um titulo curto e descritivo (de 2 a 6 palavras) para esta conversa, no idioma do usuario, "
                    "dizendo o assunto. Responda somente com o titulo, sem aspas, sem ponto final e sem explicacoes.")


def g4b(saida, reps):
    """Casos de titulo NOVOS (o g4 orientou o ajuste do prompt de revisao)."""
    g4(saida, reps, "g4_titulos_novo")


def g4(saida, reps, chave="g4_titulos"):
    from campanario_nucleo.service import _clean_title
    for rep in range(reps):
        tmp = Path(tempfile.mkdtemp(prefix="rc8_g4_"))
        camp, _ids = _camp(tmp, [])
        try:
            b = camp.backend_factory(camp.settings.perfil("rapido"))
            for c in CASOS[chave]:
                cid = _conv(camp, web=False)
                historico = []
                for i, (u, a) in enumerate(c["turnos"]):
                    camp.db.add_message(cid, "user", u)
                    camp.db.add_message(cid, "assistant", a, {}, author="agente:morgana")
                    if i == 0:
                        camp.db.rename(cid, u[:60], "provisorio")
                        if c.get("manual"):
                            camp.db.rename(cid, c["manual"], "usuario")
                    t0 = time.time()
                    novo = camp.generate_title(cid)
                    historico.append({"mensagens_pessoa": i + 1, "titulo": camp.db.conversation(cid)["title"],
                                      "trocou": novo is not None, "segundos": round(time.time() - t0, 1)})
                final = camp.db.conversation(cid)["title"]
                u0, a0 = c["turnos"][0]
                rc7 = _clean_title(b.chat([{"role": "system", "content": TITLE_PROMPT_RC7}, {"role": "user", "content":
                                           f"Pedido do usuario:\n{u0[:1500]}\n\nInicio da resposta:\n{a0[:700]}"}]).content or "")
                if c.get("manual"):
                    rc7 = c["manual"]
                ok = {}
                if c.get("final_contem_algum"):
                    ok["final"] = any(_baixo(x) in _baixo(final) for x in c["final_contem_algum"])
                    ok_rc7 = any(_baixo(x) in _baixo(rc7) for x in c["final_contem_algum"])
                else:
                    ok["final"] = final == c["final_igual"]
                    ok_rc7 = rc7 == c["final_igual"]
                trocas = sum(h["trocou"] for h in historico)
                _grava(saida, {"grupo": "g4" if chave == "g4_titulos" else "g4b", "id": c["id"], "rep": rep + 1, "criterios": ok, "passou": all(ok.values()),
                               "final": final, "rc7_titulo": rc7, "rc7_passaria": ok_rc7, "trocas": trocas,
                               "historico": historico})
                print(f"g4 {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} final={final!r} "
                      f"rc7={rc7!r} trocas={trocas}/{len(historico)}", flush=True)
        finally:
            camp.close()
            shutil.rmtree(tmp, ignore_errors=True)


def replay(saida, reps):
    cfg = CASOS["replay_pec26"]
    for rep in range(reps):
        tmp = Path(tempfile.mkdtemp(prefix="rc8_pec_"))
        camp, _ids = _camp(tmp, IRRELEVANTES)
        try:
            cid = _conv(camp, ("morgana", "todd"))
            turnos = []
            for m in cfg["msgs"]:
                t = _turno(camp, cid, m["texto"])
                turnos.append(t)
                print(f"replay rep{rep + 1} [{t['autor']}] {m['texto']!r}: estr={t['estrategias']} "
                      f"web={_usou_web(t)} anterior={bool(t['evidencia_anterior'])} verif={t['verificacao']} "
                      f"{t['segundos']}s", flush=True)
            _grava(saida, {"grupo": "replay", "id": "pec26", "rep": rep + 1, "turnos": turnos})
        finally:
            camp.close()
            shutil.rmtree(tmp, ignore_errors=True)


def ab(saida, reps):
    """So a compreensao (perfil rapido, 4b): prompt e schema do rc7 x rc8, mesmas mensagens e historico."""
    from campanario_nucleo.prompts import prompt
    from campanario_nucleo.v4 import compreensao as cm, estruturado
    atual = prompt("compreensao")
    ini_a = atual.index("    - assuntos publicos cujo estado muda")
    fim_a = atual.index("    - quem e ou o que e alguem")
    rc7 = atual[:ini_a] + atual[fim_a:]
    rc7 = rc7[:rc7.index(" Pedido que junta um documento")] + "\n" + rc7[rc7.index("- consultas:"):]
    schema7 = json.loads(json.dumps(cm.SCHEMA))
    for k in ("fonte_pedida", "continua_pesquisa"):
        schema7["properties"].pop(k)
        schema7["required"].remove(k)
    tmp = Path(tempfile.mkdtemp(prefix="rc8_ab_"))
    camp, _ids = _camp(tmp, IRRELEVANTES + [REGULAMENTO])
    try:
        bib = [{"id": d["id"], "name": d["name"]} for d in camp.store.documents()]
        hab = [{"agente": "morgana", "nome": "Morgana"}, {"agente": "todd", "nome": "Todd"}]
        b = camp.backend_factory(camp.settings.perfil("rapido"))
        casos = [(c["id"], m, []) for c in CASOS["g1_roteamento"] for m in c["msgs"][:1]]
        casos.append(("r_continuacao_2", CASOS["g1_roteamento"][-1]["msgs"][1],
                      [{"role": "user", "content": CASOS["g1_roteamento"][-1]["msgs"][0], "rotulo": "NEVES"},
                       {"role": "assistant", "content": "O Pe-de-Meia e um incentivo financeiro para estudantes do ensino medio [gov.br](https://www.gov.br/x).",
                        "rotulo": "MORGANA", "registro": "pesquisar_web consulta=Pe-de-Meia -> 1. Pe-de-Meia...; ler_pagina url=https://www.gov.br/x -> Titulo: Pe-de-Meia"}]))
        for k in ("fonte_pedida", "continua_pesquisa"):
            pass
        for nome, sistema, schema in (("rc7", rc7, schema7), ("rc8", atual, cm.SCHEMA)):
            for cid_, msg, hist in casos:
                for rep in range(reps):
                    dados, info = estruturado.chamar(b, sistema, cm._entrada(msg, hist, bib, hab), schema)
                    _grava(saida, {"grupo": "ab", "versao": nome, "id": cid_, "rep": rep + 1, "mensagem": msg,
                                   "ok": info["ok"], "estrategias": dados.get("estrategias"),
                                   "fonte_pedida": dados.get("fonte_pedida"), "continua_pesquisa": dados.get("continua_pesquisa"),
                                   "segundos": info.get("segundos")})
                    print(f"ab {nome} {cid_} rep{rep + 1}: {dados.get('estrategias')} fonte={dados.get('fonte_pedida')} "
                          f"continua={dados.get('continua_pesquisa')}", flush=True)
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)


def ab2(saida, reps):
    """Conjunto novo (ab_novo), so o prompt atual: estrategia, fonte_pedida e continua_pesquisa contra o esperado."""
    from campanario_nucleo.prompts import prompt
    from campanario_nucleo.v4 import compreensao as cm, estruturado
    tmp = Path(tempfile.mkdtemp(prefix="rc8_ab2_"))
    camp, _ids = _camp(tmp, IRRELEVANTES + [REGULAMENTO])
    try:
        bib = [{"id": d["id"], "name": d["name"]} for d in camp.store.documents()]
        hab = [{"agente": "morgana", "nome": "Morgana"}, {"agente": "todd", "nome": "Todd"}]
        b = camp.backend_factory(camp.settings.perfil("rapido"))
        for c in CASOS["ab_novo"]["casos"]:
            for rep in range(reps):
                dados, info = estruturado.chamar(b, prompt("compreensao"), cm._entrada(c["msg"], c.get("hist") or [],
                                                                                         bib, hab), cm.SCHEMA)
                ok = {"estrategia": c["inclui"] is None or c["inclui"] in (dados.get("estrategias") or []),
                      "fonte": (dados.get("fonte_pedida") or "") == c["fonte"],
                      "continua": bool(dados.get("continua_pesquisa")) == c["continua"]}
                _grava(saida, {"grupo": "ab2", "id": c["id"], "rep": rep + 1, "mensagem": c["msg"], "ok": info["ok"],
                               "criterios": ok, "passou": all(ok.values()), "estrategias": dados.get("estrategias"),
                               "fonte_pedida": dados.get("fonte_pedida"), "continua_pesquisa": dados.get("continua_pesquisa")})
                print(f"ab2 {c['id']} rep{rep + 1}: {'OK' if all(ok.values()) else 'FALHA'} {dados.get('estrategias')} "
                      f"fonte={dados.get('fonte_pedida')!r} continua={dados.get('continua_pesquisa')}", flush=True)
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grupos", default="g1,g2,g3,g4,replay,ab")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--saida", default=str(RAIZ.parent / "docs" / "validacao" / "rc8"))
    a = ap.parse_args()
    pasta = Path(a.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / f"bateria_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    print("saida:", saida, flush=True)
    for g in a.grupos.split(","):
        globals()[g.strip()](saida, a.reps)


if __name__ == "__main__":
    main()
