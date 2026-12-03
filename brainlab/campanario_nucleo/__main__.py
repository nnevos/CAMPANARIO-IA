"""Inicia o Campanario: `python -m campanario_nucleo [--abrir] [--porta 8770]`."""
from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser

import httpx


def _already_running(url: str) -> bool:
    try:
        return httpx.get(f"{url}/api/whoami", timeout=2).json().get("app") == "campanario-nucleo"
    except (httpx.HTTPError, ValueError):
        return False


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Campanario - assistente local")
    p.add_argument("--porta", type=int, default=8770)
    p.add_argument("--abrir", action="store_true", help="abre o navegador")
    args = p.parse_args(argv)
    url = f"http://127.0.0.1:{args.porta}"
    if _already_running(url):
        print(f"O Campanario ja esta aberto em {url}")
        if args.abrir:
            webbrowser.open(url)
        return 0
    import uvicorn

    from .service import Campanario
    from .web import create_app

    camp = Campanario()
    st = camp.status()
    print(f"Campanario {st['version']} | dados: {st['data_dir']}")
    print(f"Servidor de modelos: {'OK ' + str(st['server']) if st['server_ok'] else 'NAO ENCONTRADO'} | "
          f"modelo: {st['model']} ({'instalado' if st['model_ok'] else 'NAO instalado'})")
    if args.abrir:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    print(f"Interface: {url}  (feche esta janela para encerrar)")
    uvicorn.run(create_app(camp), host="127.0.0.1", port=args.porta, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
