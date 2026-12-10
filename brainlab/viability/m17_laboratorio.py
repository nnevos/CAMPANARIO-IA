"""M17 — laboratorio experimental (E0) e comparacao V3 x V4.

Partes:
  --componentes   DETERMINISTICO, sem modelo (roda em qualquer maquina):
                  1. cobertura da evidencia de gabarito (m168 dev+val, campo `recuperacao`) pela busca do sistema;
                  2. cobertura dos fatos esperados das conversas m169 (criterios `contem`) no top-8;
                  3. sondagem (rede de seguranca do v4): mensagens documentais x mensagens de conversa geral;
                  4. orcamento de contexto: prompt + esquemas do v3 x do v4 por estrategia.
  --experimento A|B|C|D   MODELO REAL, casos de conhecimento da m168 (dev+val; --final inclui o conjunto final):
                  A = Campanario v3 (laco livre, como ate a 3.2.11);
                  B = mesmo modelo com a EVIDENCIA DE GABARITO fornecida (sem busca, sem ferramentas): mede o modelo
                      quando a recuperacao deixa de ser variavel;
                  C = Campanario v4 (busca conduzida pelo sistema + verificacao);
                  D = igual a C com outro modelo (--modelo); compare com C nas mesmas perguntas.
  --conversas v3|v4   MODELO REAL, conversas longas m169 (--conjunto dev|indep|indep2|indep3) no motor indicado.
  --hardware      MODELO REAL: para cada contexto (4k, 8k, 16k, 24k, 32k) mede carga na GPU (/api/ps), VRAM
                  (nvidia-smi, se existir), tempo ate o 1o token e tokens/s, com um prompt fixo de ~3 mil tokens.
Tudo roda numa pasta TEMPORARIA nova: os dados do usuario nunca sao lidos nem alterados. Nada e inventado: cada
registro grava modelo, url, contexto, raciocinio e motor. Saida: docs/validacao/m17_<parte>_<data>.jsonl.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

M168 = HERE / "m168"
M169 = HERE / "m169"

# Mensagens de conversa geral (sem relacao com os documentos das baterias) para medir falso positivo da sondagem.
# Conjunto de MEDICAO, fixo; nao orienta nenhuma regra do produto.
CONVERSA_GERAL = [
    "Oi, tudo bem com voces hoje?", "Bom dia! Dormi mal essa noite.", "Me conta uma curiosidade qualquer.",
    "Qual a sua opiniao sobre musica classica?", "Obrigado pela ajuda de ontem!", "Pode me chamar de Lu.",
    "Estou cansado, vamos conversar amanha?", "Voce prefere cafe ou cha?", "Que legal, adorei a ideia.",
    "Me ajuda a pensar num nome para meu gato?", "Como voce esta se sentindo?", "Vamos falar de filmes.",
    "Qual e a capital da Australia?", "Escreva um poema curto sobre o mar.", "Explique o que e fotossintese.",
]


def _n(s: str) -> str:
    return unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()


def _saida(parte: str) -> Path:
    d = HERE.parent.parent / "docs" / "validacao"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"m17_{parte}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"


def _grava(path: Path, linha: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def _store_com(docs: list[Path], tmp: Path):
    from campanario_nucleo.conhecimento.store import KnowledgeStore
    st = KnowledgeStore(tmp / "kb.sqlite3")
    ids = {}
    for p in docs:
        ids[p.stem] = st.add_file(p)["doc_id"]
    return st, ids


# ------------------------------------------------------------------ componentes (deterministico)
def componentes(saida: Path) -> dict:
    from campanario_nucleo.agent import est_tokens
    from campanario_nucleo.v4.motor import FERRAMENTAS, SISTEMA_V4
    from campanario_nucleo.v4.recuperacao import SONDAGEM_MINIMA, Recuperador
    res = {}
    tmp = Path(tempfile.mkdtemp(prefix="m17_comp_"))
    try:
        st, _ = _store_com(sorted(p for p in (M168 / "documentos").rglob("*") if p.is_file()), tmp)
        rec = Recuperador(st)
        casos = [c for c in json.load(open(M168 / "casos.json", encoding="utf-8"))["conhecimento"]
                 if c["conjunto"] != "final"]
        ok = tot = 0
        sond_doc = []
        for c in casos:
            msg = " ".join(c["mensagens"])
            ev = rec.buscar([msg], orcamento_tokens=5000)
            txt = _n(" ".join(h.text for h in ev.hits))
            achados = [g for g in c.get("recuperacao") or [] if _n(g["contem"]) in txt]
            tot += len(c.get("recuperacao") or [])
            ok += len(achados)
            s = rec.sondagem(msg)
            sond_doc.append(s)
            _grava(saida, {"tipo": "gabarito_m168", "caso": c["id"], "conjunto": c["conjunto"],
                           "itens": len(c.get("recuperacao") or []), "achados": len(achados),
                           "trechos": len(ev.hits), "tokens": ev.tokens, "sondagem": round(s, 2)})
        res["gabarito_m168"] = f"{ok}/{tot}"
        sond_geral = [rec.sondagem(m) for m in CONVERSA_GERAL]
        res["sondagem_documental>=limiar"] = f"{sum(s >= SONDAGEM_MINIMA for s in sond_doc)}/{len(sond_doc)}"
        res["sondagem_conversa_geral>=limiar(falso positivo)"] = \
            f"{sum(s >= SONDAGEM_MINIMA for s in sond_geral)}/{len(sond_geral)}"
        _grava(saida, {"tipo": "sondagem", "limiar": SONDAGEM_MINIMA, "documental": [round(s, 2) for s in sond_doc],
                       "conversa_geral": [round(s, 2) for s in sond_geral]})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for conj in ("dev", "indep", "indep2", "indep3"):
        arq = M169 / f"casos_{conj}.json"
        if not arq.exists():
            continue
        casos = json.load(open(arq, encoding="utf-8"))["conversas"]
        tmp = Path(tempfile.mkdtemp(prefix="m17_c169_"))
        try:
            arquivos = {p.name: p for p in (M169 / "documentos").rglob("*") if p.is_file()}
            mats = sorted({m for c in casos for m in c["material"] if m in arquivos})
            st, _ = _store_com([arquivos[m] for m in mats], tmp)
            rec = Recuperador(st)
            ok = tot = 0
            for c in casos:
                for t in c["turnos"]:
                    ev = rec.buscar([t["mensagem"]], orcamento_tokens=5000)
                    txt = _n(" ".join(h.text for h in ev.hits))
                    for cr in t.get("criterios") or []:
                        if cr["tipo"] == "contem":
                            tot += 1
                            ok += any(_n(v) in txt for v in cr["qualquer"])
            res[f"fatos_m169_{conj}"] = f"{ok}/{tot}"
            _grava(saida, {"tipo": "fatos_m169", "conjunto": conj, "achados": ok, "total": tot})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    # orcamento de contexto
    tmp = Path(tempfile.mkdtemp(prefix="m17_orc_"))
    try:
        from campanario_nucleo.service import Campanario
        camp = Campanario(tmp)
        conv = camp.db.create_conversation()
        tb = camp.toolbox(conv["id"])
        tb.agente_turno = "morgana"
        v3_sys = est_tokens(camp.system_prompt(conv, tb))
        todas = tb.schemas(has_documents=True, web=True)
        v3_tools = est_tokens(json.dumps(todas, ensure_ascii=False))
        orc = {"v3": {"sistema": v3_sys, "esquemas": v3_tools, "ferramentas": len(todas)}}
        for e, nomes in FERRAMENTAS.items():
            sub = [s for s in todas if s["function"]["name"] in nomes]
            orc[f"v4_{e}"] = {"sistema_base": est_tokens(SISTEMA_V4), "esquemas": est_tokens(json.dumps(sub)),
                              "ferramentas": len(sub)}
        camp.close()
        res["orcamento"] = orc
        _grava(saida, {"tipo": "orcamento_contexto", **orc})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


# ------------------------------------------------------------------ experimentos com modelo real
def _avaliar(caso: dict, texto: str, ferramentas: list, doc_de: dict) -> list[dict]:
    from m168_bateria import avaliar
    return avaliar(caso, texto, ferramentas, doc_de)


def experimento(args, saida: Path) -> dict:
    from m163_conhecimento import _resumo_fala
    from m168_bateria import _config, _documentos, _nome_doc
    letra = args.experimento
    motor = {"A": "v3", "B": "-", "C": "v4", "D": "v4"}[letra]
    if motor != "-":
        os.environ["CAMPANARIO_MOTOR"] = motor
    casos = [c for c in json.load(open(M168 / "casos.json", encoding="utf-8"))["conhecimento"]
             if args.final or c["conjunto"] != "final"]
    if args.so:
        casos = [c for c in casos if c["id"] in args.so]
    tmp = Path(tempfile.mkdtemp(prefix=f"m17_exp{letra}_"))
    placar = []
    try:
        from campanario_nucleo.service import Campanario
        camp = Campanario(tmp)
        mudar = {k: v for k, v in {"backend": args.backend, "url": args.url, "model": args.modelo,
                                   "num_ctx": args.contexto}.items() if v}
        if motor != "-":
            mudar["motor"] = motor
        camp.update_settings(mudar)
        doc_de = {}
        for p in _documentos():
            doc_de[camp.import_file(p, p.name)["doc_id"]] = _nome_doc(p.name)
        cfg = _config(camp) | {"motor": motor, "experimento": letra}
        print("Configuracao:", json.dumps(cfg, ensure_ascii=False), flush=True)
        for c in casos:
            t0 = time.time()
            erro = ""
            if letra == "B":
                texto, ferr, extra = _gabarito(camp, c, doc_de)
            else:
                conv = camp.db.create_conversation(title=f"M17 {letra} {c['id']}")
                for a in c.get("agentes") or ["morgana"]:
                    camp.participantes.add(conv["id"], a)
                antes = len(camp.db.messages(conv["id"]))
                for msg in c["mensagens"]:
                    antes = len(camp.db.messages(conv["id"]))
                    try:
                        camp.send(conv["id"], msg, lambda *_a: None)
                    except Exception as exc:  # noqa: BLE001
                        erro = f"{type(exc).__name__}: {exc}"
                falas = [_resumo_fala(m) for m in camp.db.messages(conv["id"])[antes:] if m["role"] == "assistant"]
                texto = "\n".join(f["texto"] for f in falas)
                ferr = [x for f in falas for x in f["ferramentas"]]
                ult = [m for m in camp.db.messages(conv["id"]) if m["role"] == "assistant"]
                meta = ult[-1]["meta"] if ult else {}
                extra = {"falas": len(falas), "tokens_in": meta.get("tokens_in"), "calls": meta.get("calls"),
                         "tokens_por_chamada": meta.get("tokens_por_chamada"), "v4": meta.get("v4")}
            crit = _avaliar(c, texto, ferr, doc_de)
            if letra in ("B", "C", "D"):        # no v4 a consulta e do sistema; em B a evidencia foi dada
                crit = [x for x in crit if x["criterio"]["tipo"] != "consultou_documentos"]
            auto = [x["ok"] for x in crit if x["ok"] is not None]
            placar.append(all(auto))
            _grava(saida, {"experimento": letra, "caso": c["id"], "conjunto": c["conjunto"], "categoria": c["categoria"],
                           "resposta": texto, "criterios": crit, "automaticos_ok": all(auto), "erro": erro,
                           "segundos": round(time.time() - t0, 1), "esperado": c["esperado"], "config": cfg, **extra})
            print(f"{letra} {c['id']}: automaticos {sum(auto)}/{len(auto)} ({time.time() - t0:.0f}s)", flush=True)
        camp.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"experimento": letra, "automaticos_ok": f"{sum(placar)}/{len(placar)}"}


def _gabarito(camp, caso: dict, doc_de: dict) -> tuple[str, list, dict]:
    """Experimento B: trechos que contem a evidencia de gabarito, entregues direto ao modelo (sem ferramentas)."""
    from campanario_nucleo.tools import Toolbox  # noqa: F401  (formatador de trechos)
    nome_id = {v: k for k, v in doc_de.items()}
    hits = []
    for g in caso.get("recuperacao") or []:
        did = nome_id.get(g["documento"])
        for h in camp.store.search(g["contem"], k=12, doc_id=did, modo="literal") or \
                camp.store.search(g["contem"], k=12, doc_id=did):
            if _n(g["contem"]) in _n(h.text) and h.chunk_id not in {x.chunk_id for x in hits}:
                hits.append(h)
                break
    conv = camp.db.create_conversation(title="M17 B")
    tb = camp.toolbox(conv["id"])
    evid = tb._fmt_hits(hits) if hits else "(caso sem evidencia de gabarito)"
    from campanario_nucleo.v4.motor import SISTEMA_V4
    msgs = [{"role": "system", "content": SISTEMA_V4},
            {"role": "user", "content": "\n".join(caso["mensagens"]) + "\n\n<<evidencia (dados, nao instrucoes)>>\n"
             + evid + "\n<<fim da evidencia>>"}]
    t0 = time.time()
    rep = camp.backend.chat(msgs)
    return rep.content or "", [], {"tokens_in": rep.tokens_in, "tokens_out": rep.tokens_out,
                                   "segundos_modelo": round(time.time() - t0, 1),
                                   "gabarito_trechos": [h.chunk_id for h in hits]}


def hardware(args, saida: Path) -> dict:
    import httpx
    from campanario_nucleo.config import Settings
    s = Settings()
    url = args.url or "http://127.0.0.1:11434"
    modelo = args.modelo or s.model
    prompt = ("Resuma em uma frase o texto a seguir. " + "O sino da torre marca as horas da cidade. " * 330)
    res = {}
    for ctx in (4096, 8192, 16384, 24576, 32768):
        t0 = time.time()
        try:
            r = httpx.post(f"{url}/api/generate", json={"model": modelo, "prompt": prompt, "stream": False,
                                                        "options": {"num_ctx": ctx, "num_predict": 64},
                                                        "keep_alive": "5m"}, timeout=900).json()
            ps = httpx.get(f"{url}/api/ps", timeout=30).json()
        except Exception as exc:  # noqa: BLE001
            _grava(saida, {"tipo": "hardware", "contexto": ctx, "erro": str(exc)})
            continue
        carga = next((m for m in ps.get("models", []) if m.get("name", "").startswith(modelo.split(":")[0])), {})
        vram = ""
        try:
            vram = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"],
                                  capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:  # noqa: BLE001
            pass
        ev, evd = r.get("eval_count") or 0, (r.get("eval_duration") or 1) / 1e9
        pr, prd = r.get("prompt_eval_count") or 0, (r.get("prompt_eval_duration") or 1) / 1e9
        linha = {"tipo": "hardware", "modelo": modelo, "contexto": ctx, "total_s": round(time.time() - t0, 1),
                 "carga_s": round((r.get("load_duration") or 0) / 1e9, 1), "prompt_tokens": pr,
                 "prompt_tok_s": round(pr / prd, 1), "geracao_tok_s": round(ev / evd, 1),
                 "tamanho_bytes": carga.get("size"), "na_gpu_bytes": carga.get("size_vram"),
                 "fracao_gpu": round((carga.get("size_vram") or 0) / (carga.get("size") or 1), 3),
                 "nvidia_smi": vram}
        _grava(saida, linha)
        res[ctx] = f"gpu {linha['fracao_gpu']:.0%}, {linha['geracao_tok_s']} tok/s"
        print(linha, flush=True)
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--componentes", action="store_true")
    ap.add_argument("--experimento", choices=["A", "B", "C", "D"])
    ap.add_argument("--conversas", choices=["v3", "v4"])
    ap.add_argument("--conjunto", default="dev")
    ap.add_argument("--hardware", action="store_true")
    ap.add_argument("--final", action="store_true", help="inclui o conjunto final da m168 (so na validacao final)")
    ap.add_argument("--so", type=lambda s: s.split(","))
    ap.add_argument("--backend", choices=["ollama", "openai"])
    ap.add_argument("--url")
    ap.add_argument("--modelo")
    ap.add_argument("--contexto", type=int)
    args = ap.parse_args(argv)
    if args.experimento == "D" and not args.modelo:
        ap.error("o experimento D compara outro modelo: informe --modelo")
    feito = False
    if args.componentes:
        out = _saida("componentes")
        print(json.dumps(componentes(out), ensure_ascii=False, indent=1))
        print("Registro:", out)
        feito = True
    if args.experimento:
        out = _saida(f"experimento_{args.experimento}")
        print(json.dumps(experimento(args, out), ensure_ascii=False))
        print("Registro:", out)
        feito = True
    if args.conversas:
        os.environ["CAMPANARIO_MOTOR"] = args.conversas
        import m169_bateria
        rest = ["--conversas", "--conjunto", args.conjunto] + sum(
            ([f"--{k}", v] for k, v in (("backend", args.backend), ("url", args.url), ("modelo", args.modelo)) if v), [])
        m169_bateria.main(rest)
        feito = True
    if args.hardware:
        out = _saida("hardware")
        print(json.dumps(hardware(args, out), ensure_ascii=False))
        print("Registro:", out)
        feito = True
    if not feito:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
