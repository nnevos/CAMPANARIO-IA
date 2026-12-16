"""M16.9 — conversas longas com documentos (cenarios em m169/casos_<conjunto>.json).

  --componentes   DETERMINISTICO, sem modelo, no codigo real do nucleo:
                  estrutura extraida x titulos reais (m169/estrutura_<conjunto>.json), moldura de pagina (cabecalho/rodape
                  repetidos dentro dos trechos), ordem das tabelas, recuperacao da frase de referencia de cada turno
                  (mensagem crua, top-6; global e dentro do documento) e cobertura do sumario (`_mapa`).
  --conversas     MODELO REAL: cada conversa num Campanario NOVO em pasta temporaria (dados do usuario intocados);
                  documentos importados como a pessoa faria (formato nao aceito = registrado e renomeado para .txt),
                  estudados quando o cenario pede; todos os turnos em sequencia, criterios por turno.
Filtros: --conjunto dev|indep|indep2|indep3|indep4, --so id1,id2, --ate N (so os N primeiros turnos de cada conversa).
Modelo: como m168_bateria (padrao do Campanario; --backend/--url/--modelo para outro servidor). --semente fixa a semente.
Saida: docs/validacao/m169_<parte>_<conjunto>_<data>.jsonl
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from m168_bateria import _camp, _config, _grava, _n, avaliar  # noqa: E402

BASE = HERE / "m169"


def _saida(parte: str, conjunto: str) -> Path:
    d = HERE.parent.parent / "docs" / "validacao"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"m169_{parte}_{conjunto}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"


def _casos(conjunto: str) -> dict:
    return json.loads((BASE / f"casos_{conjunto}.json").read_text(encoding="utf-8"))


def _docs(conjunto: str) -> list[Path]:
    return sorted(p for p in (BASE / "documentos" / conjunto).iterdir() if p.is_file())


def _importavel(p: Path, tmp: Path) -> tuple[Path, str]:
    """O arquivo como a pessoa o enviaria; se o formato nao for aceito, a copia .txt que ela teria de fazer."""
    from campanario_nucleo.conhecimento.ingest import parse_file
    try:
        parse_file(p, prefer_docling=False)
        return p, ""
    except ValueError as exc:
        if "nao suportado" not in str(exc):
            raise
        alvo = tmp / (p.stem + ".txt")
        shutil.copy(p, alvo)
        return alvo, f"{p.suffix} nao aceito: importado como .txt"


# ------------------------------------------------------------------------------------------------ componentes
def componentes(conjunto: str, saida: Path) -> dict:
    from campanario_nucleo.conhecimento.store import KnowledgeStore
    from campanario_nucleo.conhecimento.estudo import Estudo
    from campanario_nucleo.tools import Toolbox
    tmp = Path(tempfile.mkdtemp(prefix="m169_comp_"))
    resumo: dict = {"estrutura": {}, "recuperacao": {}}
    try:
        st = KnowledgeStore(tmp / "kb.sqlite3")
        estr = json.loads((BASE / f"estrutura_{conjunto}.json").read_text(encoding="utf-8"))
        gab, gab_caminhos = estr["titulos"], estr.get("caminhos", {})
        ids = {}
        for p in _docs(conjunto):
            arq, aviso = _importavel(p, tmp)
            r = st.add_file(arq, prefer_docling=False)
            did = ids[p.stem] = r["doc_id"]
            rows = st.db.execute("SELECT seq, section, kind, text FROM chunks WHERE doc_id=? ORDER BY seq",
                                 (did,)).fetchall()
            comps = {c.strip() for r_ in rows if r_["section"] for c in r_["section"].split(" > ")}
            verdade = gab.get(p.stem, [])
            achados = [t for t in verdade if _n(t) in {_n(c) for c in comps}]
            falsos = sorted(c for c in comps if _n(c) not in {_n(t) for t in verdade})
            # moldura: a mesma linha curta no inicio/fim de trechos de paginas diferentes
            linhas: dict[str, set] = {}
            for r_ in st.db.execute("SELECT page, text FROM chunks WHERE doc_id=? AND page IS NOT NULL", (did,)):
                ls = [x.strip() for x in r_["text"].splitlines() if x.strip()]
                for x in ls[:1] + ls[-1:]:
                    if len(x) <= 80:
                        linhas.setdefault(_n("".join(ch for ch in x if not ch.isdigit())), set()).add(r_["page"])
            moldura = sorted(k for k, v in linhas.items() if len(v) >= 2)
            # tabelas: a secao da tabela e a do trecho de texto imediatamente anterior?
            # (a partir da 2a iteracao: so conta tabela depois de TEXTO, e a secao absorvida pelo trecho anterior
            # -- chunk_secoes, 3.2.9 -- conta como a mesma; planilhas com uma aba por tabela nao sao "fora")
            fora_de_ordem = 0
            for i, r_ in enumerate(rows):
                ant = rows[i - 1] if i else None
                if r_["kind"] == "table" and ant is not None and ant["kind"] == "text":
                    junto = {ant["section"]} | {x[0] for x in st.db.execute(
                        "SELECT section FROM chunk_secoes WHERE doc_id=? AND seq=?", (did, ant["seq"]))}
                    fora_de_ordem += r_["section"] not in junto
            est = Estudo(st)
            unidades = est.unidades(did)
            try:       # o sumario que o agente ve (listar_documentos sem filtro): quantos titulos reais aparecem
                mapa = Toolbox(st, None, tmp / "arquivos").call("listar_documentos", {"documento_id": did})
            except Exception as exc:  # noqa: BLE001
                mapa = f"(erro: {exc})"
            no_mapa = sum(1 for t in verdade if _n(t)[:60] in _n(mapa))
            # M16.10 (auditoria M16.9): metricas que faltavam. O que o SUMARIO mostra (inclui secoes juntadas):
            outline = st.outline(did, limit=100000)
            secs_out = [o["section"] for o in outline if o.get("section") and not str(o["section"]).startswith("(p.")]
            comps_out = [c.strip() for sec in secs_out for c in sec.split(" > ")]
            achados_sumario = [t for t in verdade if _n(t) in {_n(c) for c in comps_out}]
            falsos_sumario = sorted({c for c in comps_out if _n(c) not in {_n(t) for t in verdade}})
            # ordem: a primeira aparicao de cada titulo real no sumario segue a ordem do documento?
            pos = {}
            for k_, sec in enumerate(secs_out):
                for c in sec.split(" > "):
                    pos.setdefault(_n(c.strip()), k_)
            seq_ = [pos[_n(t)] for t in verdade if _n(t) in pos]
            inversoes = sum(1 for a_, b_ in zip(seq_, seq_[1:]) if b_ < a_)
            # hierarquia: o caminho completo de cada titulo real (gabarito `caminhos`) aparece como secao extraida?
            todas = {_n(r_["section"]) for r_ in rows if r_["section"]} | {_n(x[0]) for x in st.db.execute(
                "SELECT section FROM chunk_secoes WHERE doc_id=?", (did,))}
            esperado_c = gab_caminhos.get(p.stem, [])
            caminhos_ok = [c for c in esperado_c if _n(c) in todas]
            linha = {"tipo": "estrutura", "documento": p.name, "aviso_formato": aviso, "trechos": len(rows),
                     "titulos_reais": len(verdade), "titulos_achados": len(achados),
                     "titulos_faltando": [t for t in verdade if t not in achados][:40],
                     "secoes_falsas": falsos[:40], "n_secoes_falsas": len(falsos), "moldura_repetida": moldura,
                     "tabelas_fora_da_secao_vizinha": fora_de_ordem, "unidades_de_estudo": len(unidades),
                     "titulos_no_sumario": no_mapa, "titulos_no_outline": len(achados_sumario),
                     "titulos_reais_fora_do_outline": [t for t in verdade if t not in achados_sumario][:40],
                     "secoes_falsas_no_outline": falsos_sumario[:40], "inversoes_de_ordem_no_outline": inversoes,
                     "caminhos_certos": f"{len(caminhos_ok)}/{len(esperado_c)}" if esperado_c else None,
                     "caminhos_errados": [c for c in esperado_c if c not in caminhos_ok][:40], "sumario": mapa[:6000]}
            _grava(saida, linha)
            resumo["estrutura"][p.name] = (f"titulos {len(achados)}/{len(verdade)}, falsos {len(falsos)}, "
                                           f"moldura {len(moldura)}, tabelas fora {fora_de_ordem}, no sumario {no_mapa}, "
                                           f"unidades {len(unidades)}; outline: titulos {len(achados_sumario)}/"
                                           f"{len(verdade)}, falsos {len(falsos_sumario)}, inversoes {inversoes}"
                                           + (f", caminhos {len(caminhos_ok)}/{len(esperado_c)}" if esperado_c else ""))
        tot = {"global": [0, 0], "no_documento": [0, 0]}
        for conv in _casos(conjunto)["conversas"]:
            for k, t in enumerate(conv["turnos"], 1):
                for g in t.get("recuperacao") or []:
                    alvo = ids[g["documento"]]
                    for modo, filtro in (("global", None), ("no_documento", alvo)):
                        hits = st.search(t["mensagem"], k=6, doc_id=filtro)
                        pos = next((i + 1 for i, h in enumerate(hits) if h.chunk_id.startswith(f"d{alvo}:")
                                    and _n(g["contem"]) in _n(h.text)), None)
                        tot[modo][0] += pos is not None
                        tot[modo][1] += 1
                        _grava(saida, {"tipo": "recuperacao", "conversa": conv["id"], "turno": k, "modo": modo,
                                       "referencia": g["contem"], "posicao_top6": pos,
                                       "top6": [f"{h.chunk_id} {(h.section or '')[-50:]}" for h in hits]})
        resumo["recuperacao"] = {m: f"{a}/{b}" for m, (a, b) in tot.items()}
        resumo["embeddings"] = st.embedding_coverage()
        _grava(saida, {"tipo": "resumo", **resumo})
        return resumo
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ modelo real
def conversas(args, saida: Path) -> dict:
    from m163_conhecimento import _resumo_fala
    placar: dict[str, list] = {}
    for conv in _casos(args.conjunto)["conversas"]:
        if args.so and conv["id"] not in args.so:
            continue
        tmp = Path(tempfile.mkdtemp(prefix="m169_conv_"))
        try:
            camp = _camp(args, tmp)
            doc_de, avisos = {}, []
            for p in _docs(args.conjunto):
                if p.name not in conv["material"] and not args.biblioteca_inteira:
                    continue
                arq, aviso = _importavel(p, tmp)
                if aviso:
                    avisos.append(f"{p.name}: {aviso}")
                doc_de[camp.import_file(arq, arq.name)["doc_id"]] = p.stem
            if conv.get("estudar"):
                for did in doc_de:
                    t0 = time.time()
                    camp.estudar_documento(did)
                    camp.estudos[did]["thread"].join()
                    _grava(saida, {"tipo": "estudo", "conversa": conv["id"], "documento": doc_de[did],
                                   "segundos": round(time.time() - t0, 1), "erro": camp.estudos[did].get("erro", ""),
                                   "estado": camp.estado_estudo(did)})
            c = camp.db.create_conversation(title=f"M16.9 {conv['id']}")
            for a in conv["agentes"]:
                camp.participantes.add(c["id"], a)
            print(f"== {conv['id']} ({len(conv['turnos'])} turnos) {json.dumps(_config(camp), ensure_ascii=False)}",
                  flush=True)
            for k, t in enumerate(conv["turnos"][: args.ate or None], 1):
                antes = len(camp.db.messages(c["id"]))
                t0, erro = time.time(), ""
                try:
                    camp.send(c["id"], t["mensagem"], lambda *_a: None)
                except Exception as exc:  # noqa: BLE001
                    erro = f"{type(exc).__name__}: {exc}"
                novas = camp.db.messages(c["id"])[antes:]
                falas = [_resumo_fala(m) for m in novas if m["role"] == "assistant"]
                resposta = "\n".join(f["texto"] for f in falas)
                ferr = [x for f in falas for x in f["ferramentas"]]
                crit = avaliar({"criterios": t["criterios"]}, resposta, ferr, doc_de)
                auto = [x["ok"] for x in crit if x["ok"] is not None and x["criterio"]["tipo"] != "consultou_documentos"]
                conv_db = camp.db.conversation(c["id"])
                placar.setdefault(t["tipo"], []).append(all(auto) if auto else None)
                _grava(saida, {"tipo": "turno", "conversa": conv["id"], "turno": k, "tipo_turno": t["tipo"],
                               "mensagem": t["mensagem"], "esperado": t["esperado"], "falas": falas, "erro": erro,
                               "segundos": round(time.time() - t0, 1), "criterios": crit, "automaticos_ok":
                               (all(auto) if auto else None), "resumo_da_conversa": bool(conv_db.get("summary")),
                               "resumido_ate": conv_db.get("summary_upto"), "avisos_formato": avisos,
                               "config": _config(camp)})
                print(f"  {k:2d} {t['tipo']:<14} auto {sum(1 for x in auto if x)}/{len(auto)} "
                      f"{'(erro) ' + erro if erro else ''}", flush=True)
            if conv_db.get("summary"):
                _grava(saida, {"tipo": "resumo_conversa", "conversa": conv["id"], "texto": conv_db["summary"]})
        finally:
            try:
                camp.close()
            except Exception:  # noqa: BLE001
                pass
            shutil.rmtree(tmp, ignore_errors=True)
    return {k: f"{sum(1 for x in v if x)}/{sum(1 for x in v if x is not None)}" for k, v in placar.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--componentes", action="store_true")
    ap.add_argument("--conversas", action="store_true")
    ap.add_argument("--conjunto", choices=["dev", "indep", "indep2", "indep3", "indep4"], default="dev")
    ap.add_argument("--so")
    ap.add_argument("--ate", type=int)
    ap.add_argument("--biblioteca-inteira", action="store_true",
                    help="importa todos os documentos do conjunto em cada conversa (a busca escolhe entre eles)")
    ap.add_argument("--backend", choices=["ollama", "openai"])
    ap.add_argument("--url")
    ap.add_argument("--modelo")
    a = ap.parse_args(argv)
    a.so = a.so.split(",") if a.so else None
    if not (a.componentes or a.conversas):
        ap.print_help()
        return 0
    if a.componentes:
        s = _saida("componentes", a.conjunto)
        print(f"== componentes -> {s}")
        print(json.dumps(componentes(a.conjunto, s), ensure_ascii=False, indent=1))
    if a.conversas:
        s = _saida("conversas", a.conjunto)
        print(f"== conversas -> {s}")
        print(json.dumps(conversas(a, s), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
