"""M16.3 — diagnostico curto e reproduzivel do conhecimento local e da conversa basica (PC de referencia).

Tres partes, nesta ordem:
  1. diagnostico (padrao, SO LEITURA): para cada documento da biblioteca, extrator, tamanho dos trechos, versao da
     leitura de PDF e, para PDFs lidos sem Docling, quanto a ordem do texto muda com a leitura por colunas; depois as
     sondas de recuperacao (os trechos que a busca devolve, sem modelo).
  2. --reprocessar todos|ID[,ID]: refaz a extracao dos arquivos a partir do original guardado (feche o Campanario
     antes). Conversas mantem os anexos.
  3. --modelo: roda os casos fixos com o modelo real numa COPIA dos dados (nada da conversa real e alterado) e grava
     um registro jsonl com respostas, ferramentas, ids lidos, citacoes sem leitura, tempos e o uso de VRAM (/api/ps).

Uso (Windows): M163_CONHECIMENTO.bat [--reprocessar todos] [--modelo]
Os registros vao para docs/validacao/m163_*.jsonl (envie esses arquivos de volta).
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import socket
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAINLAB = HERE.parent
REPO = BRAINLAB.parent
sys.path.insert(0, str(BRAINLAB))

from campanario_nucleo.conhecimento.ingest import LEITURA_PDF, _plumber_pages  # noqa: E402
from campanario_nucleo.conhecimento.store import TRECHOS_VERSAO  # noqa: E402
from campanario_nucleo.conhecimento.store import KnowledgeStore, fold  # noqa: E402


def _dados(arg: str | None) -> Path:
    env = os.environ.get("CAMPANARIO_NUCLEO_DADOS", "").strip()
    return Path(arg or env or BRAINLAB / "campanario_dados").expanduser().resolve()


def _saida(tipo: str) -> Path:
    d = REPO / "docs" / "validacao"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"m163_{tipo}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"


def _grava(path: Path, linha: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(linha, ensure_ascii=False) + "\n")


def _palavras(t: str) -> list[str]:
    return fold(t).split()


def _ordem_por_colunas(store: KnowledgeStore, d: dict, amostra: int = 6) -> dict | None:
    """Para PDF lido pelo pdfplumber antes da M16.3: compara o texto guardado com a leitura por colunas em algumas
    paginas. Semelhanca baixa = a ordem antiga misturava colunas (o mesmo texto, em outra ordem)."""
    path = Path(store.db.execute("SELECT path FROM documents WHERE id=?", (d["id"],)).fetchone()[0] or "")
    if path.suffix.lower() != ".pdf" or not path.is_file() or "pdfplumber" not in (d.get("engine") or ""):
        return None
    total = d.get("pages") or 0
    paginas = sorted({max(1, int(total * f)) for f in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85)})[:amostra] if total else []
    notas = []
    for p in paginas:
        antigo = "\n".join(r[0] for r in store.db.execute(
            "SELECT text FROM chunks WHERE doc_id=? AND page=? AND kind='text' ORDER BY seq", (d["id"], p)))
        novo = "\n".join(b.text for b in _plumber_pages(path, [p]) if b.kind == "text")
        if antigo.strip() and novo.strip():
            notas.append(round(difflib.SequenceMatcher(None, _palavras(antigo)[:1500], _palavras(novo)[:1500],
                                                       autojunk=False).ratio(), 3))
    return {"paginas": paginas, "semelhanca": notas, "media": round(statistics.mean(notas), 3) if notas else None}


def diagnostico(dados: Path, casos: dict, saida: Path) -> list[dict]:
    kpath = dados / "conhecimento" / "knowledge.sqlite3"
    if not kpath.is_file():
        print(f"Base de conhecimento nao encontrada em {kpath}")
        return []
    store = KnowledgeStore(kpath)
    try:
        import docling  # noqa: F401
        docling_ok = True
    except ImportError:
        docling_ok = False
    print(f"Dados: {dados}\nDocling instalado: {'sim' if docling_ok else 'NAO (PDFs usam o pdfplumber)'}\n")
    _grava(saida, {"tipo": "ambiente", "dados": str(dados), "docling": docling_ok, "leitura_pdf_atual": LEITURA_PDF})
    docs = [d for d in store.documents() if d["kind"] == "arquivo"]
    para_reprocessar = []
    for d in docs:
        tam = [r[0] for r in store.db.execute("SELECT LENGTH(text) FROM chunks WHERE doc_id=? AND kind='text'", (d["id"],))]
        mediana = int(statistics.median(tam)) if tam else 0
        minusculos = round(sum(1 for t in tam if t < 200) / len(tam), 2) if tam else 0
        path = Path(store.db.execute("SELECT path FROM documents WHERE id=?", (d["id"],)).fetchone()[0] or "")
        pdf = path.suffix.lower() == ".pdf"
        leitura = (d.get("stats") or {}).get("leitura_pdf")
        ordem = _ordem_por_colunas(store, d) if pdf and not leitura else None
        motivos = []
        if pdf and not leitura:
            motivos.append("PDF importado antes da leitura por colunas")
        elif pdf and leitura < LEITURA_PDF:
            motivos.append(f"PDF lido pela versao {leitura} da extracao (atual {LEITURA_PDF}: caminho de secao)")
        if ((d.get("stats") or {}).get("trechos") or 1) < TRECHOS_VERSAO:
            motivos.append(f"trechos divididos pela versao anterior (atual {TRECHOS_VERSAO}: sem trechos de uma palavra)")
        if minusculos > 0.5:
            motivos.append(f"{int(minusculos * 100)}% dos trechos tem menos de 200 caracteres")
        if motivos and path.is_file():
            para_reprocessar.append(d["id"])
        linha = {"tipo": "documento", "id": d["id"], "nome": d["name"], "extrator": d.get("engine"), "paginas": d.get("pages"),
                 "trechos": d.get("n_chunks"), "tabelas": d.get("n_tables"), "mediana_caracteres": mediana,
                 "fracao_trechos_minusculos": minusculos, "leitura_pdf": leitura, "original_existe": path.is_file(),
                 "avisos": (d.get("warnings") or [])[:5], "ordem_por_colunas": ordem, "reprocessar": motivos}
        _grava(saida, linha)
        print(f"[{d['id']}] {d['name']}: {d.get('engine')}, {d.get('pages') or '?'} p., {d.get('n_chunks')} trechos "
              f"(mediana {mediana} caracteres, {int(minusculos * 100)}% < 200), {d.get('n_tables')} tabelas")
        if ordem and ordem["media"] is not None:
            print(f"     ordem do texto vs. leitura por colunas: semelhanca media {ordem['media']} "
                  f"(1.0 = igual; abaixo de ~0.8 a leitura antiga misturava colunas)")
        for m in motivos:
            print(f"     -> reprocessar: {m}" + ("" if path.is_file() else " (original nao encontrado: importe de novo)"))
    print("\nSondas de recuperacao (sem modelo):")
    for s in casos.get("sondas", []):
        alvo = next((d for d in docs if fold(s.get("documento", "")) in fold(d["name"])), None)
        if s.get("documento") and not alvo:
            continue
        hits = store.search(s["consulta"], k=6, doc_id=alvo["id"] if alvo else None)
        esperado = s.get("esperado") or []
        texto = fold(" ".join(h.text for h in hits))
        achou = [e for e in esperado if fold(e) in texto]
        _grava(saida, {"tipo": "sonda", "consulta": s["consulta"], "documento": alvo["name"] if alvo else None,
                       "esperado": esperado, "encontrado": achou,
                       "trechos": [{"id": h.chunk_id, "pagina": h.page, "secao": h.section, "texto": h.text[:600]}
                                   for h in hits]})
        print(f"- «{s['consulta']}»" + (f" esperado {len(achou)}/{len(esperado)}" if esperado else ""))
        for h in hits[:3]:
            print(f"    [{h.chunk_id}] p.{h.page}: {' '.join(h.text.split())[:150]}")
    store.db.close()
    if para_reprocessar:
        print(f"\nRecomendado reprocessar: {', '.join(map(str, para_reprocessar))}  "
              f"(M163_CONHECIMENTO.bat --reprocessar todos, com o Campanario fechado)")
    return para_reprocessar


def _porta_ocupada(porta: int = 8770) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", porta)) == 0


def reprocessar(dados: Path, alvo: str, saida: Path) -> None:
    if _porta_ocupada():
        print("O Campanario parece estar aberto (porta 8770). Feche-o e rode de novo.")
        return
    from campanario_nucleo.service import Campanario

    camp = Campanario(dados)
    try:
        docs = [d for d in camp.store.documents() if d["kind"] == "arquivo"]
        ids = [d["id"] for d in docs] if alvo == "todos" else [int(x) for x in alvo.split(",") if x.strip()]
        for i in ids:
            t0 = time.time()
            try:
                res = camp.reprocess_document(i, progress=lambda e, f, det="": print(f"   {e} {det}", end="\r"))
                print(f"[{i}] reprocessado -> documento {res['doc_id']} ({res['chunks']} trechos, {res['engine']}) "
                      f"em {time.time() - t0:.0f} s" + " " * 20)
                _grava(saida, {"tipo": "reprocessado", "anterior": i, **{k: res.get(k) for k in
                                                                       ("doc_id", "chunks", "tables", "engine", "warnings")}})
            except Exception as exc:  # noqa: BLE001 - registra e segue para o proximo
                print(f"[{i}] nao reprocessado: {type(exc).__name__}: {exc}")
                _grava(saida, {"tipo": "reprocessado", "anterior": i, "erro": f"{type(exc).__name__}: {exc}"})
    finally:
        camp.close()


def _copia_dados(dados: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="campanario_m163_"))
    for nome in ("campanario.sqlite3", "configuracoes.json"):
        if (dados / nome).is_file():
            shutil.copy2(dados / nome, tmp / nome)
    if (dados / "conhecimento").is_dir():
        shutil.copytree(dados / "conhecimento", tmp / "conhecimento")
    return tmp


def _ps(url: str) -> list[dict]:
    import urllib.request
    try:
        with urllib.request.urlopen((url or "http://127.0.0.1:11434").rstrip("/") + "/api/ps", timeout=5) as r:
            return [{"modelo": m.get("name"), "tamanho": m.get("size"), "vram": m.get("size_vram"),
                     "contexto": m.get("context_length")} for m in json.loads(r.read()).get("models", [])]
    except Exception as exc:  # noqa: BLE001
        return [{"erro": str(exc)}]


def _resumo_fala(m: dict) -> dict:
    meta = m.get("meta") or {}
    ferramentas = [{"nome": s.get("name"), "args": s.get("args"), "erro": s.get("error"),
                    "ids": re.findall(r"^\[(d\d+:c\d+)\]", str(s.get("output") or ""), re.M)[:12],
                    # rc10: sem a mensagem de erro, o t11 do indep4 nao pode ser diagnosticado pelo registro
                    **({"saida_erro": str(s.get("output") or "")[:400]} if s.get("error") else {}),
                    **({"repetida": True} if s.get("repetida") else {})}
                   for s in meta.get("steps") or [] if s.get("type") == "tool"]
    return {"autor": m.get("author"), "texto": m["content"], "status": meta.get("status"), "interrupcao": (meta.get("v4") or {}).get("interrupcao"),
            "erro": meta.get("error"),
            "segundos": meta.get("seconds"), "chamadas": meta.get("calls"), "tokens_entrada": meta.get("tokens_in"),
            "tokens_saida": meta.get("tokens_out"), "ferramentas": ferramentas, "citou_sem_ler": meta.get("unverified"),
            "revisao_citacoes": meta.get("revisao_citacoes"), "erros_formato": meta.get("format_errors"),
            "tokens_por_chamada": meta.get("tokens_por_chamada"), "contexto_max": meta.get("contexto_max"),
            "sem_sustentacao": meta.get("sem_sustentacao"),
            "vez": meta.get("vez"),   # M16.10: funcao e foco dados pela coordenacao (diagnostico das falas extras)
            # Fase 0 (V4): a busca e do sistema; "sem consulta" precisa contar a evidencia entregue, nao so ferramentas
            "modelo": meta.get("model"), "rota": ((meta.get("v4") or {}).get("rota")),
            "estrategias": (((meta.get("v4") or {}).get("compreensao") or {}).get("estrategias")),
            "evidencia_v4": (((meta.get("v4") or {}).get("evidencia") or {}).get("ids")),
            "verificacao_v4": (((meta.get("v4") or {}).get("verificacao") or {}).get("problemas")),
            # rc10: controle de contexto, destinatarios da compreensao e correcao (diagnostico; nao muda criterio)
            "controle_contexto": meta.get("controle_contexto"),
            "destinatarios": (((meta.get("v4") or {}).get("compreensao") or {}).get("destinatarios")),
            "correcao_v4": ((meta.get("v4") or {}).get("correcao"))}


def modelo(dados: Path, casos: dict, saida: Path, so: list[str] | None = None) -> None:
    from campanario_nucleo.service import Campanario

    tmp = _copia_dados(dados)
    camp = Campanario(tmp)
    print(f"Copia dos dados em {tmp} (a conversa real nao e alterada). Modelo: {camp.settings.model}, "
          f"contexto {camp.settings.num_ctx}, raciocinio {camp.settings.reasoning}")
    try:
        agentes = [p["slug"] for p in camp.personas.disponiveis()]
        if not agentes:
            print("Nenhum agente habilitado: crie um agente no Campanario antes.")
            return
        nomes = {p["slug"]: p["nome"] for p in camp.personas.disponiveis()}
        docs = camp.store.documents()
        _grava(saida, {"tipo": "ambiente", "modelo": camp.settings.model, "num_ctx": camp.settings.num_ctx,
                       "raciocinio": camp.settings.reasoning, "agentes": list(nomes.values()),
                       "documentos": [d["name"] for d in docs]})
        for caso in casos.get("casos", []):
            if so and caso["id"] not in so:
                continue
            req = caso.get("requer_documento")
            if req and not any(fold(req) in fold(d["name"]) for d in docs):
                print(f"- {caso['id']}: pulado (sem documento '{req}')")
                continue
            if caso.get("agentes") == "todos" and len(agentes) < 2:
                print(f"- {caso['id']}: pulado (precisa de 2 agentes)")
                continue
            conv = camp.db.create_conversation(title=f"M16.3 {caso['id']}")
            for s in (agentes if caso.get("agentes") == "todos" else agentes[:1]):
                camp.participantes.add(conv["id"], s)
            print(f"- {caso['id']}: ", end="", flush=True)
            for texto in caso["mensagens"]:
                texto = texto.replace("{A1}", nomes[agentes[0]]).replace("{A2}", nomes[agentes[min(1, len(agentes) - 1)]])
                antes = len(camp.db.messages(conv["id"]))
                t0 = time.time()
                erro = ""
                try:
                    camp.send(conv["id"], texto, lambda *_a: None)
                except Exception as exc:  # noqa: BLE001
                    erro = f"{type(exc).__name__}: {exc}"
                novas = [m for m in camp.db.messages(conv["id"])[antes:] if m["role"] == "assistant"]
                falas = [_resumo_fala(m) for m in novas]
                semelhanca = None
                if len(novas) >= 2:
                    semelhanca = round(max(difflib.SequenceMatcher(None, _palavras(a["content"]), _palavras(b["content"])).ratio()
                                           for i, a in enumerate(novas) for b in novas[i + 1:]), 3)
                _grava(saida, {"tipo": "turno", "caso": caso["id"], "mensagem": texto, "segundos": round(time.time() - t0, 1),
                               "erro": erro, "falas": falas, "maior_semelhanca_entre_falas": semelhanca,
                               "observar": caso.get("observar", ""), "vram": _ps(camp.settings.url)})
                print(f"{len(falas)} fala(s) em {time.time() - t0:.0f} s; ", end="", flush=True)
            print()
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dados", help="pasta de dados do nucleo (padrao: brainlab/campanario_dados)")
    ap.add_argument("--casos", default=str(HERE / "m163_casos.json"))
    ap.add_argument("--reprocessar", metavar="todos|ID[,ID]")
    ap.add_argument("--modelo", action="store_true", help="roda os casos com o modelo real numa copia dos dados")
    ap.add_argument("--so", help="ids de casos separados por virgula (com --modelo)")
    a = ap.parse_args(argv)
    dados = _dados(a.dados)
    casos = json.loads(Path(a.casos).read_text(encoding="utf-8"))
    saida = _saida("diagnostico")
    diagnostico(dados, casos, saida)
    print(f"\nRegistro: {saida}")
    if a.reprocessar:
        s = _saida("reprocessamento")
        reprocessar(dados, a.reprocessar, s)
        print(f"Registro: {s}")
        depois = _saida("diagnostico_depois")
        diagnostico(dados, casos, depois)
        print(f"Registro: {depois}")
    if a.modelo:
        s = _saida("modelo")
        modelo(dados, casos, s, [x.strip() for x in a.so.split(",")] if a.so else None)
        print(f"Registro: {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
