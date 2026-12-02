"""Brain Lab CLI.

  brainlab ingest <arquivo|pasta>...   indexa documentos na base local
  brainlab docs                        lista documentos e tabelas
  brainlab ask "pergunta" [-v]         Cognition Brain com o modelo do Ollama
  brainlab check                       verifica Ollama, modelo e base
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .shared.config import LabConfig
from .shared.llm import OllamaModel, ollama_available, ollama_embed


def resolve_embed_model(cfg: LabConfig) -> str:
    """'auto' -> primeiro modelo de embedding instalado no Ollama (ou nenhum). 'off'/'' -> nenhum."""
    name = (cfg.embed_model or "").strip()
    if name.lower() in ("", "off", "none", "0"):
        return ""
    if name.lower() != "auto":
        return name
    from .shared import models as mreg
    names = [m["name"] for m in mreg.installed(cfg) if "embed" in m["name"].lower()]
    return names[0] if names else ""


def open_store(cfg: LabConfig):
    from .cognition.store import KnowledgeStore

    model = resolve_embed_model(cfg)
    embedder = (lambda texts: ollama_embed(cfg.ollama_url, model, texts)) if model else None
    return KnowledgeStore(cfg.db_path, embedder=embedder, embed_model=model)


def port_state(host: str, port: int) -> str:
    """'free' | 'brainlab' (uma instancia deste laboratorio responde) | 'other' (outro programa). Nao encerra nada."""
    import socket

    import httpx

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return "free"
        except OSError:
            pass
    try:
        r = httpx.get(f"http://{host}:{port}/api/whoami", timeout=2)
        if r.status_code == 200 and r.json().get("app") == "campanario-brainlab":
            return "brainlab"
    except (httpx.HTTPError, ValueError):
        pass
    return "other"


def choose_port(host: str, port: int, tries: int = 10) -> tuple[int, str]:
    for p in range(port, port + tries + 1):
        st = port_state(host, p)
        if st in ("free", "brainlab"):
            return p, st
    return port, "none"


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
    sub.add_parser("doctor", help="verifica Python, dependencias, Ollama, modelos e GPU")
    pw = sub.add_parser("web")
    pw.add_argument("--open", action="store_true", help="abre o navegador")
    pw.add_argument("--host", default="127.0.0.1")
    pw.add_argument("--port", type=int, default=8765)
    a = p.parse_args(argv)
    cfg = LabConfig()

    if a.cmd == "doctor":
        from .shared.health import check
        h = check(cfg)
        print(f"Python {h['python']} | {h['os']}")
        print(f"Pasta de dados: {h['data_dir']} ({'gravavel' if h['data_dir_writable'] else 'SEM PERMISSAO'})")
        miss = [p for p, v in h["required"].items() if not v]
        print("Dependencias obrigatorias: " + ("OK" if not miss else "FALTAM " + ", ".join(miss)))
        for p, o in h["optional"].items():
            print(f"  opcional {p}: {o['version'] or 'nao instalado'} ({o['purpose']})")
        o = h["ollama"]
        print(f"Ollama: {'OK v' + str(o['version']) if o['reachable'] else 'NAO RESPONDE'} em {o['url']}"
              + ("" if o["installed_cli"] else " | programa ollama nao encontrado no PATH"))
        names = [m["name"] for m in h["models_installed"]]
        print("Modelos instalados: " + (", ".join(names) if names else "nenhum"))
        for g in h["gpus"]:
            print(f"GPU: {g['name']} {g['vram_total_gb']} GB (driver {g['driver']})")
        for p in h["problems"]:
            print("PROBLEMA:", p)
        return 0 if h["ok"] else 1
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
            t0 = time.time()

            def progress(stage, fraction, detail="", f=f, t0=t0):
                pct = f" {fraction:.0%}" if fraction is not None else ""
                print(f"  {f.name}: {stage}{pct} {detail} ({time.time() - t0:.0f}s)", flush=True)
            try:
                res = store.add_file(f, prefer_docling=cfg.prefer_docling and not a.no_docling,
                                     progress=progress)
                for w in res.get("warnings") or []:
                    print("  AVISO:", w)
                print(f.name, {k: res.get(k) for k in ("doc_id", "status", "engine", "chunks", "tables")})
            except KeyboardInterrupt:
                print(f.name, "cancelado (nada foi gravado para este arquivo)")
                return 130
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

        import webbrowser

        port, state = choose_port(a.host, a.port)
        if state == "brainlab":
            print(f"O Brain Lab ja esta aberto em http://{a.host}:{port} (outra janela). Abrindo o navegador...")
            if a.open:
                webbrowser.open(f"http://{a.host}:{port}")
            return 0
        if state == "none":
            print(f"ERRO: portas {a.port}-{a.port + 10} ocupadas por outros programas. Use --port.")
            return 1
        if port != a.port:
            print(f"A porta {a.port} esta em uso por outro programa (nao foi encerrado). Usando a porta {port}.")
        if a.open:
            import threading
            threading.Timer(2.0, lambda: webbrowser.open(f"http://{a.host}:{port}")).start()
        print(f"Brain Lab em http://{a.host}:{port}  (Ctrl+C para encerrar)")
        uvicorn.run(create_app(cfg), host=a.host, port=port, log_level="warning")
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
