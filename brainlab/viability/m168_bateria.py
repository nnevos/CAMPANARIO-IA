"""M16.8 — bateria geral de conhecimento, coordenacao e rotinas (cenarios em m168/casos.json).

Partes (escolha uma ou mais):
  --componentes   DETERMINISTICO, sem modelo: importa os documentos ineditos de m168/documentos numa pasta temporaria e
                  mede ingestao (trechos, secoes, profundidade, tabelas) e recuperacao (a pergunta crua, sem dizer onde
                  esta a resposta: o trecho de referencia aparece entre os 6 primeiros da busca?).
  --conhecimento  MODELO REAL: cada cenario numa conversa nova, num Campanario NOVO em pasta temporaria (os dados do
                  usuario nunca sao usados); documentos importados e (opcional --estudar) estudados; criterios
                  automaticos + itens para avaliacao humana.
  --coordenacao   MODELO REAL: o coordenador do nucleo (coletivo.Coordenador) com os agentes reais, por semente.
  --rotinas       MODELO REAL: a deteccao de rotinas do nucleo (rotinas.detectar) com a rotina "Bom dia", por semente.
                  Mede so a DECISAO do modelo; as condicoes da rotina (horario, 1x/dia) sao filtradas antes, no produto.
Filtros: --conjunto dev|val|final (o 'final' so deve rodar na validacao final), --so id1,id2, --sementes 7,11,...
Modelo: por padrao, as configuracoes padrao do Campanario (Ollama, gpt-oss:20b, contexto 32768). Para outro servidor
compativel (ex.: llama.cpp): --backend openai --url http://127.0.0.1:8080 --modelo gpt-oss-20b. Nada e inventado:
cada registro grava modelo, url, contexto, raciocinio, temperatura, semente e se havia embeddings.
Saida: docs/validacao/m168_<parte>_<data>.jsonl e um resumo no terminal.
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from campanario_nucleo.conhecimento.store import fold  # noqa: E402

BASE = HERE / "m168"
CONJUNTOS = ("dev", "val", "final")


_HIFENS = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_MILHAR = re.compile(r"(?<=\d)[ .](?=\d{3}(?!\d))")       # 8 767 / 8.767 -> 8767 (separador de milhar)
_UNIDADE = re.compile(r"(?<=\d) (?=(?:%|h\b))")             # "15 %" -> "15%", "13 h" -> "13h"


def _n(s: str) -> str:
    """Normalizacao TIPOGRAFICA para os criterios `contem` (M16.10). Auditoria das conversas reais da M16.9: respostas
    certas reprovavam por hifen nao separavel (U+2011 em "5-10"), espaco fino como separador de milhar ("8 767",
    "R$ 1 500,00") e espaco antes de unidade ("15 %", "13 h"). Os gabaritos nao mudam; so a grafia e comparada igual."""
    t = " ".join(fold(s or "").translate(_HIFENS).replace("\u00a0", " ").replace("\u202f", " ").split())
    while _MILHAR.search(t):
        t = _MILHAR.sub("", t)
    return _UNIDADE.sub("", t)


def _saida(parte: str) -> Path:
    d = HERE.parent.parent / "docs" / "validacao"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"m168_{parte}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"


def _grava(path: Path, linha: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def _casos() -> dict:
    return json.loads((BASE / "casos.json").read_text(encoding="utf-8"))


def _filtra(itens: list[dict], conjunto: str | None, so: list[str] | None) -> list[dict]:
    return [c for c in itens if (not conjunto or c["conjunto"] == conjunto) and (not so or c["id"] in so)]


def _documentos(conjuntos=CONJUNTOS) -> list[Path]:
    return sorted(p for c in conjuntos for p in (BASE / "documentos" / c).iterdir() if p.is_file())


def _nome_doc(nome: str) -> str:
    return Path(nome).stem


# ------------------------------------------------------------------------------------------------ componentes
def componentes(saida: Path, conjunto: str | None, so: list[str] | None) -> dict:
    """Ingestao e recuperacao, deterministico. Toda a biblioteca e importada (como no uso normal: a busca escolhe entre
    todos os documentos); a pergunta vai crua para a busca hibrida do nucleo (sem embeddings aqui: so lexical)."""
    from campanario_nucleo.conhecimento.store import KnowledgeStore
    tmp = Path(tempfile.mkdtemp(prefix="m168_comp_"))
    try:
        st = KnowledgeStore(tmp / "kb.sqlite3")
        ids = {}
        for p in _documentos():
            r = st.add_file(p, prefer_docling=False)
            ids[_nome_doc(p.name)] = r["doc_id"]
            secs = [o for o in st.outline(r["doc_id"], limit=100000) if o.get("section")]
            n = st.db.execute("SELECT COUNT(*) FROM chunks WHERE doc_id=?", (r["doc_id"],)).fetchone()[0]
            tabs = st.db.execute("SELECT COUNT(*) FROM tables_ WHERE doc_id=?", (r["doc_id"],)).fetchone()[0]
            _grava(saida, {"tipo": "ingestao", "documento": p.name, "conjunto": p.parent.name, "trechos": n,
                           "secoes": len(secs), "profundidade": max((len(o["section"].split(" > ")) for o in secs),
                                                                    default=0),
                           "tabelas": tabs, "avisos": r.get("warnings") or []})
        tot = ach = 0
        por_conj: dict[str, list[int]] = {}
        for c in _filtra(_casos()["conhecimento"], conjunto, so):
            for g in c.get("recuperacao") or []:
                hits = st.search(c["mensagens"][-1], k=6)
                alvo = ids[g["documento"]]
                pos = next((k + 1 for k, h in enumerate(hits) if h.chunk_id.startswith(f"d{alvo}:")
                            and _n(g["contem"]) in _n(h.text)), None)
                tot += 1
                ach += pos is not None
                por_conj.setdefault(c["conjunto"], []).append(pos is not None)
                _grava(saida, {"tipo": "recuperacao", "caso": c["id"], "conjunto": c["conjunto"],
                               "documento": g["documento"], "referencia": g["contem"], "posicao_top6": pos,
                               "top6": [f"{h.chunk_id} {(h.section or '')[:40]}" for h in hits],
                               "embeddings": st.embedding_coverage()})
        resumo = {"tipo": "resumo_recuperacao", "recall_top6": f"{ach}/{tot}",
                  "por_conjunto": {k: f"{sum(v)}/{len(v)}" for k, v in por_conj.items()}}
        _grava(saida, resumo)
        return resumo
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ modelo real
def _camp(args, tmp: Path):
    from campanario_nucleo.service import Campanario
    camp = Campanario(tmp)
    mudar = {k: v for k, v in {"backend": args.backend, "url": args.url, "model": args.modelo}.items() if v}
    if mudar:
        camp.update_settings(mudar)
    return camp


def _config(camp) -> dict:
    s = camp.settings
    return {"backend": s.backend, "url": s.url or "(padrao do backend)", "modelo": s.model, "contexto": s.num_ctx, "raciocinio": s.reasoning,
            "temperatura": s.temperature, "embeddings": camp.store.embedding_coverage(),
            "iniciativa": {p["slug"]: p.get("iniciativa") for p in camp.personas.list()}}   # M16.10: quem responde por padrao


def _com_semente(camp, semente):
    """O mesmo _coord_chat do nucleo (raciocinio baixo), com semente fixa (llm.*Backend.seed)."""
    from dataclasses import replace

    def chat(messages):
        b = camp.backend_factory(replace(camp.settings, reasoning="baixo"))
        b.seed = semente
        return b.chat(messages).content or ""
    return chat


def coordenacao(args, saida: Path) -> dict:
    from campanario_nucleo.coletivo import Coordenador
    tmp = Path(tempfile.mkdtemp(prefix="m168_coord_"))
    camp = _camp(args, tmp)
    placar: dict[str, list[bool]] = {}
    try:
        conv = camp.db.create_conversation()
        for slug in ("morgana", "todd"):
            camp.participantes.add(conv["id"], slug)
        ativos = camp.participantes.ativos(conv["id"])
        nomes = {a["nome"].lower(): a["agente"] for a in ativos}
        print("Configuracao:", json.dumps(_config(camp), ensure_ascii=False))
        for c in _filtra(_casos()["coordenacao"], args.conjunto, args.so):
            transcricao = []
            for linha in c["transcricao"]:
                quem, txt = linha.split(":", 1)
                transcricao.append(f"[{quem.strip()}]: {txt.strip()}")
            for semente in args.sementes:
                bruto = {}

                def chat(msgs, _s=semente, _b=bruto):
                    _b["saida"] = _com_semente(camp, _s)(msgs)
                    return _b["saida"]
                t0 = time.time()
                d = Coordenador(chat).proximo(ativos, transcricao, c["rodada"], c["ultimo"], 6, "Pessoa")
                prox = d["proximo"] if d else None
                ok = prox in c["esperado"]["proximo_em"]
                placar.setdefault(c["id"], []).append(ok)
                bruto_json = re.search(r"\{.*\}", bruto.get("saida", ""), re.S)
                cru = None
                try:
                    cru = json.loads(bruto_json.group(0)).get("proximo") if bruto_json else None
                except ValueError:
                    pass
                _grava(saida, {"tipo": "coordenacao", "caso": c["id"], "conjunto": c["conjunto"], "semente": semente,
                               "decisao_efetiva": d, "proximo_cru": cru,
                               "cru_fora_dos_agentes": cru is not None and str(cru).lower() not in nomes
                               and cru not in nomes.values(),
                               "esperado": c["esperado"], "ok": ok, "saida_bruta": bruto.get("saida", ""),
                               "segundos": round(time.time() - t0, 1), "observar": c.get("observar", ""),
                               "config": _config(camp)})
                print(f"{c['id']} s{semente}: {prox} {'ok' if ok else 'FALHA'}", flush=True)
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return {k: f"{sum(v)}/{len(v)}" for k, v in placar.items()}


def rotinas(args, saida: Path) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="m168_rot_"))
    camp = _camp(args, tmp)
    placar: dict[str, list] = {}
    try:
        camp.rotinas.semear()       # como o aplicativo faz ao abrir (start_background), sem ligar o agendador
        cand = [r for r in camp.rotinas.list() if r.get("padrao") == "bom_dia"]
        if not cand:       # sem candidata, detectar() nunca aciona: o resultado seria falso
            raise SystemExit("rotina de referencia Bom dia nao encontrada; a parte --rotinas nao pode rodar")
        for c in _filtra(_casos()["rotinas"], args.conjunto, args.so):
            for semente in args.sementes:
                bruto = {}

                def chat(msgs, _s=semente, _b=bruto):
                    _b["saida"] = _com_semente(camp, _s)(msgs)
                    return _b["saida"]
                r = camp.rotinas.detectar(c["mensagem"], cand, chat)
                acionou = r is not None
                ok = None if c["esperado"] == "ambigua" else acionou == (c["esperado"] == "aciona")
                placar.setdefault(c["id"], []).append(ok)
                _grava(saida, {"tipo": "rotina", "caso": c["id"], "conjunto": c["conjunto"], "semente": semente,
                               "acionou": acionou, "esperado": c["esperado"], "ok": ok,
                               "saida_bruta": bruto.get("saida", ""), "config": _config(camp)})
                print(f"{c['id']} s{semente}: {'aciona' if acionou else 'nao'} "
                      f"{'' if ok is None else ('ok' if ok else 'FALHA')}", flush=True)
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return {k: f"{sum(1 for x in v if x)}/{sum(1 for x in v if x is not None)}" for k, v in placar.items()}


def avaliar(caso: dict, texto: str, ferramentas: list[dict], doc_de: dict[int, str]) -> list[dict]:
    """Criterios objetivos. 'contem' confere fatos; 'cita_documento' confere a ORIGEM ([dN:...] do documento certo).
    Nenhum dos dois prova compreensao: o item 'humano' fica para a avaliacao com o documento aberto."""
    out = []
    # M16.10: o produto reconhece o id com ou sem colchetes ("(secao 2, d1:c4)"); o criterio so aceitava "[d1:c4]"
    citados = {doc_de.get(int(n)) for n in re.findall(r"\bd(\d+):c\d+\b", texto)}
    for cr in caso["criterios"]:
        t = cr["tipo"]
        if t == "contem":
            ok = any(_n(v) in _n(texto) for v in cr["qualquer"])
        elif t == "nao_contem":
            ok = not any(_n(v) in _n(texto) for v in cr["qualquer"])
        elif t == "cita_documento":
            ok = all(d in citados for d in cr["documentos"])
        else:
            out.append({"criterio": cr, "ok": None})
            continue
        out.append({"criterio": cr, "ok": ok})
    out.append({"criterio": {"tipo": "consultou_documentos"},
                "ok": any(f["nome"] in ("buscar_documentos", "ler_documento", "listar_documentos") for f in ferramentas)})
    return out


def conhecimento(args, saida: Path) -> dict:
    from m163_conhecimento import _resumo_fala
    tmp = Path(tempfile.mkdtemp(prefix="m168_conh_"))
    placar: dict[str, list] = {}
    try:
        camp = _camp(args, tmp)
        doc_de = {}
        for p in _documentos():
            doc_de[camp.import_file(p, p.name)["doc_id"]] = _nome_doc(p.name)
        if args.estudar:
            for did in doc_de:
                camp.estudar_documento(did)
                camp.estudos[did]["thread"].join()
                if camp.estudos[did].get("erro"):
                    print(f"estudo de {doc_de[did]} com erro: {camp.estudos[did]['erro']}", flush=True)
        print("Configuracao:", json.dumps(_config(camp), ensure_ascii=False))
        camp.close()
        for c in _filtra(_casos()["conhecimento"], args.conjunto, args.so):
            agentes = c.get("agentes") or ["morgana"]   # varios = UMA conversa em grupo com todos eles
            # Campanario reaberto por cenario sobre os mesmos dados: nada fica em memoria entre cenarios, entao todo
            # cenario ja e "sessao nova" (o que foi importado/estudado antes vem so do disco); sessao_nova so marca o
            # objetivo do caso.
            camp = _camp(args, tmp)
            try:
                conv = camp.db.create_conversation(title=f"M16.8 {c['id']}")
                for agente in agentes:
                    camp.participantes.add(conv["id"], agente)
                if args.anexar:
                    for did, nome in doc_de.items():
                        if any(_nome_doc(m) == nome for m in c["material"]):
                            camp.db.attach(conv["id"], did)
                falas_todas = []
                for texto in c["mensagens"]:
                    antes = len(camp.db.messages(conv["id"]))
                    t0, erro = time.time(), ""
                    try:
                        camp.send(conv["id"], texto, lambda *_a: None)
                    except Exception as exc:  # noqa: BLE001
                        erro = f"{type(exc).__name__}: {exc}"
                    falas = [_resumo_fala(m) for m in camp.db.messages(conv["id"])[antes:]
                             if m["role"] == "assistant"]
                    falas_todas.append({"mensagem": texto, "erro": erro, "segundos": round(time.time() - t0, 1),
                                        "falas": falas})
                ultima = falas_todas[-1]["falas"]
                resposta = "\n".join(f["texto"] for f in ultima)
                ferr = [x for f in ultima for x in f["ferramentas"]]
                crit = avaliar(c, resposta, ferr, doc_de)
                auto = [x["ok"] for x in crit if x["ok"] is not None]
                placar.setdefault(c["conjunto"], []).append(all(auto))
                _grava(saida, {"tipo": "conhecimento", "caso": c["id"], "conjunto": c["conjunto"],
                               "categoria": c["categoria"], "agentes": agentes, "sessao_nova": bool(c.get("sessao_nova")),
                               "anexado": bool(args.anexar),
                               "estudado": bool(args.estudar), "turnos": falas_todas, "criterios": crit,
                               "automaticos_ok": all(auto), "esperado": c["esperado"], "config": _config(camp)})
                print(f"{c['id']} [{','.join(agentes)}]: automaticos {sum(auto)}/{len(auto)}", flush=True)
            finally:
                camp.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {k: f"{sum(v)}/{len(v)}" for k, v in placar.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--componentes", action="store_true")
    ap.add_argument("--conhecimento", action="store_true")
    ap.add_argument("--coordenacao", action="store_true")
    ap.add_argument("--rotinas", action="store_true")
    ap.add_argument("--conjunto", choices=CONJUNTOS)
    ap.add_argument("--so")
    ap.add_argument("--sementes", help="padrao: as 12 de casos.json (inclui 7 e 11 da S15)")
    ap.add_argument("--estudar", action="store_true", help="estuda os documentos antes (uma chamada por parte)")
    ap.add_argument("--anexar", action="store_true", help="anexa o material a conversa (texto inteiro no prompt)")
    ap.add_argument("--backend", choices=["ollama", "openai"])
    ap.add_argument("--url")
    ap.add_argument("--modelo")
    a = ap.parse_args(argv)
    a.so = a.so.split(",") if a.so else None
    a.sementes = [int(x) for x in a.sementes.split(",")] if a.sementes else _casos()["sementes"]
    feito = False
    for parte, fn in (("componentes", lambda s: componentes(s, a.conjunto, a.so)),
                      ("coordenacao", lambda s: coordenacao(a, s)), ("rotinas", lambda s: rotinas(a, s)),
                      ("conhecimento", lambda s: conhecimento(a, s))):
        if getattr(a, parte):
            feito = True
            s = _saida(parte)
            print(f"== {parte} -> {s}")
            print(json.dumps(fn(s), ensure_ascii=False, indent=1))
    if not feito:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
