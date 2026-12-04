"""M16.6 — estudo de documento no PC de referencia (modelo real).

Partes, nesta ordem:
  1. --estudar NOME: estuda o documento (parte do nome) nos DADOS REAIS (feche o Campanario antes): o fichamento fica
     guardado e passa a servir as conversas. Retomavel: rodar de novo continua de onde parou. Mede tempo por parte,
     itens fichados, conferidos e descartados.
  2. --modelo: roda os cenarios de m166_casos.json numa COPIA dos dados, cada um numa conversa nova de um processo
     novo (retencao), e grava respostas, ferramentas (inclusive se as fichas foram usadas), tokens e tempos.
  3. --atualizacao: numa COPIA, reprocessa o documento e confere que as fichas antigas ficam desatualizadas (teste 9).
Sem gabarito: a avaliacao e humana, com o livro aberto (ver 'observar' em cada cenario).

M16.7: --casos m167_casos_genericos.json --documento NOME roda os cenarios genericos num segundo documento (de outra
natureza); cada turno registra tambem a cobertura de embeddings (busca hibrida ou so lexical).

Uso (Windows): M166_ESTUDO.bat --estudar capital --modelo
Os registros vao para docs/validacao/m166_*.jsonl (envie esses arquivos de volta).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from m163_conhecimento import _copia_dados, _dados, _grava, _porta_ocupada, _ps, _resumo_fala  # noqa: E402

from campanario_nucleo.conhecimento.store import fold  # noqa: E402


def _saida(tipo: str) -> Path:
    d = HERE.parent.parent / "docs" / "validacao"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"m166_{tipo}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"


def _doc(camp, nome: str) -> dict | None:
    return next((d for d in camp.store.documents() if fold(nome) in fold(d["name"])), None)


def estudar(dados: Path, nome: str, saida: Path) -> None:
    from campanario_nucleo.service import Campanario
    if _porta_ocupada():
        print("O Campanario esta aberto: feche-o antes de estudar nos dados reais.")
        return
    camp = Campanario(dados)
    try:
        d = _doc(camp, nome)
        if not d:
            print(f"Documento '{nome}' nao encontrado.")
            return
        tempos: list[float] = []
        original = camp._estudo_chat

        def medido(msgs):
            t0 = time.time()
            try:
                return original(msgs)
            finally:
                tempos.append(time.time() - t0)
                if len(tempos) % 10 == 0:
                    print(f"  {len(tempos)} parte(s), media {sum(tempos) / len(tempos):.1f} s/parte", flush=True)
        camp._estudo_chat = medido
        inicio = camp.estado_estudo(d["id"])
        print(f"Estudando '{d['name']}': {inicio['estudadas']} de {inicio['unidades']} partes ja prontas.")
        t0 = time.time()
        camp.estudar_documento(d["id"])
        camp.estudos[d["id"]]["thread"].join()
        fim = camp.estado_estudo(d["id"])
        _grava(saida, {"tipo": "estudo", "documento": d["name"], "modelo": camp.settings.model, "inicio": inicio,
                       "fim": fim, "segundos_total": round(time.time() - t0, 1), "chamadas": len(tempos),
                       "segundos_por_parte": [round(x, 1) for x in tempos], "vram": _ps(camp.settings.url)})
        print(f"Fim: {fim['estudadas']} de {fim['unidades']} partes; itens {fim['itens']}, conferidos "
              f"{fim['conferidos']}, descartados {fim['descartados']}, falhas {fim['falhas']}; "
              f"{time.time() - t0:.0f} s.")
    finally:
        camp.close()


def modelo(dados: Path, casos: dict, saida: Path, so: list[str] | None = None) -> None:
    from campanario_nucleo.service import Campanario
    tmp = _copia_dados(dados)
    try:
        for cen in casos["cenarios"]:
            if so and cen["id"] not in so:
                continue
            camp = Campanario(tmp)             # processo "novo" a cada cenario: nada fica em memoria entre eles
            try:
                d = _doc(camp, casos["documento"])
                agentes = [p["slug"] for p in camp.personas.disponiveis()]
                if not d or not agentes:
                    print(f"- {cen['id']}: pulado (sem documento '{casos['documento']}' ou sem agente)")
                    continue
                conv = camp.db.create_conversation(title=f"M16.6 {cen['id']}")
                camp.participantes.add(conv["id"], agentes[0])
                camp.db.attach(conv["id"], d["id"])
                print(f"- {cen['id']}: ", end="", flush=True)
                for texto in cen["mensagens"]:
                    antes = len(camp.db.messages(conv["id"]))
                    t0 = time.time()
                    erro = ""
                    try:
                        camp.send(conv["id"], texto, lambda *_a: None)
                    except Exception as exc:  # noqa: BLE001
                        erro = f"{type(exc).__name__}: {exc}"
                    falas = [_resumo_fala(m) for m in camp.db.messages(conv["id"])[antes:] if m["role"] == "assistant"]
                    usou_fichas = any(f2["nome"] == "listar_documentos" and ((f2.get("args") or {}).get("secao")
                                                                            or (f2.get("args") or {}).get("conceito"))
                                      for f in falas for f2 in f["ferramentas"])
                    _grava(saida, {"tipo": "turno", "cenario": cen["id"], "mensagem": texto, "erro": erro,
                                   "embeddings": camp.store.embedding_coverage(),
                                   "segundos": round(time.time() - t0, 1), "estudo": camp.estado_estudo(d["id"]),
                                   "usou_fichas": usou_fichas, "falas": falas, "observar": cen.get("observar", ""),
                                   "vram": _ps(camp.settings.url)})
                    print(f"{time.time() - t0:.0f} s{' (fichas)' if usou_fichas else ''}; ", end="", flush=True)
                print()
            finally:
                camp.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def atualizacao(dados: Path, nome: str, saida: Path) -> None:
    from campanario_nucleo.service import Campanario
    tmp = _copia_dados(dados)
    camp = Campanario(tmp)
    try:
        d = _doc(camp, nome)
        if not d:
            print(f"Documento '{nome}' nao encontrado.")
            return
        antes = camp.estado_estudo(d["id"])
        novo = camp.reprocess_document(d["id"])["doc_id"]
        depois = camp.estado_estudo(novo)
        _grava(saida, {"tipo": "atualizacao", "documento": d["name"], "antes": antes, "depois": depois})
        print(f"Antes: {antes['estudadas']} partes fichadas. Depois do reprocessamento: {depois['estudadas']} "
              f"validas, {depois['desatualizadas']} desatualizadas (esperado: 0 validas ate estudar de novo).")
    finally:
        camp.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados")
    ap.add_argument("--estudar", metavar="NOME")
    ap.add_argument("--modelo", action="store_true")
    ap.add_argument("--atualizacao", metavar="NOME")
    ap.add_argument("--so", help="ids de cenarios separados por virgula")
    ap.add_argument("--casos", default="m166_casos.json", help="arquivo de cenarios (ex.: m167_casos_genericos.json)")
    ap.add_argument("--documento", help="parte do nome do documento (substitui o do arquivo de cenarios)")
    a = ap.parse_args(argv)
    dados = _dados(a.dados)
    casos = json.loads((HERE / a.casos).read_text(encoding="utf-8"))
    if a.documento:
        casos["documento"] = a.documento
    if not casos.get("documento"):
        ap.error("os cenarios genericos pedem --documento NOME")
    if a.estudar:
        estudar(dados, a.estudar, _saida("estudo"))
    if a.modelo:
        modelo(dados, casos, _saida("modelo"), a.so.split(",") if a.so else None)
    if a.atualizacao:
        atualizacao(dados, a.atualizacao, _saida("atualizacao"))
    if not (a.estudar or a.modelo or a.atualizacao):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
