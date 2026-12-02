"""Brain Lab CLI.

  brainlab ingest <arquivo|pasta>...   indexa documentos na base local
  brainlab docs                        lista documentos e tabelas
  brainlab ask "pergunta" [-v]         Cognition Brain com o modelo do Ollama
  brainlab check                       verifica Ollama, modelo e base
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .shared.config import LabConfig
from .shared.llm import OllamaModel, ollama_available, ollama_embed


def open_store(cfg: LabConfig):
    from .cognition.store import KnowledgeStore

    embedder = ((lambda texts: ollama_embed(cfg.ollama_url, cfg.embed_model, texts))
                if cfg.embed_model else None)
    return KnowledgeStore(cfg.db_path, embedder=embedder, embed_model=cfg.embed_model)


def make_model(cfg: LabConfig, name: str | None = None) -> OllamaModel:
    from .shared import models

    return models.make(cfg, name)


def make_brain(cfg: LabConfig, store, model_name: str | None = None, critic: str | None = None, verbosity: int = 0):
    from .cognition.brain import CognitionBrain
    from .engines.smolagents_engine import SmolagentsEngine

    engine = SmolagentsEngine(make_model(cfg, model_name), verbosity=verbosity)
    return CognitionBrain(store, engine, cfg, critic_model=make_model(cfg, critic) if critic else None)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # console do Windows
    p = argparse.ArgumentParser(prog="brainlab")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("ingest")
    pi.add_argument("paths", nargs="+")
    pi.add_argument("--no-docling", action="store_true")
    sub.add_parser("docs")
    pa = sub.add_parser("ask")
    pa.add_argument("question")
    pa.add_argument("-v", "--verbose", action="store_true")
    pa.add_argument("--model")
    pa.add_argument("--critic", help="modelo revisor opcional")
    pa.add_argument("--docs", help="ids de documentos separados por virgula (fontes)")
    sub.add_parser("check")
    pw = sub.add_parser("web")
    pw.add_argument("--host", default="127.0.0.1")
    pw.add_argument("--port", type=int, default=8765)
    a = p.parse_args(argv)
    cfg = LabConfig()

    if a.cmd == "check":
        ok = ollama_available(cfg.ollama_url)
        print(f"Ollama em {cfg.ollama_url}: {'OK' if ok else 'INDISPONIVEL'}")
        print(f"Modelo: {cfg.model} | num_ctx: {cfg.num_ctx} | embeddings: {cfg.embed_model or '(desligado)'}")
        print(f"Base: {cfg.db_path} ({len(open_store(cfg).documents())} documentos)")
        return 0 if ok else 1
    store = open_store(cfg)
    if a.cmd == "ingest":
        exts = {".pdf", ".docx", ".xlsx", ".xlsm", ".xls", ".csv", ".md", ".txt"}
        files = [f for p_ in a.paths for f in ([Path(p_)] if Path(p_).is_file() else sorted(Path(p_).rglob("*")))
                 if f.is_file() and f.suffix.lower() in exts]
        for f in files:
            try:
                print(f.name, store.add_file(f, prefer_docling=not a.no_docling))
            except Exception as exc:
                print(f.name, "ERRO:", exc)
        return 0
    if a.cmd == "docs":
        for d in store.documents():
            print(f"[{d['id']}] {d['name']} ({d['engine']}, {d['pages'] or '-'} p., {d['n_chunks']} trechos, "
                  f"{d['n_tables']} tabelas)")
        for t in store.tables():
            print(f"   {t['id']}: {t['title']} | p.{t['page']} | {t['n_rows']} linhas | {t['columns']}")
        return 0
    if a.cmd == "web":
        import uvicorn

        from .web.app import create_app

        uvicorn.run(create_app(cfg), host=a.host, port=a.port)
        return 0
    if a.cmd == "ask":
        if not ollama_available(cfg.ollama_url):
            print(f"Ollama indisponivel em {cfg.ollama_url}. Rode 'ollama serve' e 'ollama pull {cfg.model}'.")
            return 2
        brain = make_brain(cfg, store, a.model, a.critic, 1 if a.verbose else 0)
        res = brain.ask(a.question, {int(x) for x in a.docs.split(",")} if a.docs else None)
        print("\n" + res.text)
        print(f"\n[status={res.status} passos={res.steps} {res.seconds:.1f}s registro={res.run_file}]")
        return 0 if res.status == "ok" else 3
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
