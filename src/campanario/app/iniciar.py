"""Abre o Campanario no navegador padrao (sem janela nativa): servidor local + nucleo cognitivo + interface unificada.

Uso: python -m campanario.app.iniciar [--porta 8770] [--sem-navegador]
A janela nativa (pywebview) continua disponivel em campanario.app.desktop; os dois servem a mesma interface.
A guarda `if __name__ == "__main__"` e obrigatoria: o sandbox de codigo usa processos 'spawn', que reimportam
o modulo principal.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import webbrowser
from logging.handlers import RotatingFileHandler

from campanario.app.desktop import DesktopServer
from campanario.app.instance import InstanceLock
from campanario.app.kiwix_autostart import DesktopKiwix
from campanario.app.paths import project_root
from campanario.nucleo_integracao import ensure_core_importable


def versao_em_execucao(porta: int) -> int | None:
    """Contrato da API do Campanario que ja esta rodando na porta (None = antigo, sem o campo, ou inacessivel)."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/whoami", timeout=3) as r:
            v = json.loads(r.read().decode("utf-8")).get("api")
        return int(v) if v is not None else None
    except Exception:  # noqa: BLE001
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="campanario", description="Abre o Campanario no navegador.")
    ap.add_argument("--porta", type=int, default=int(os.environ.get("CAMPANARIO_PORTA") or 8770))
    ap.add_argument("--sem-navegador", action="store_true", help="so inicia o servidor")
    args = ap.parse_args(argv)
    root = project_root()
    os.chdir(root)
    ensure_core_importable()
    from campanario.config import get_settings

    settings = get_settings()
    logs = settings.database_path.parent / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(logs / "campanario.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    lock = InstanceLock(settings.database_path.parent / "desktop.lock")
    server = DesktopServer(args.porta)
    kiwix = DesktopKiwix(settings)
    try:
        try:
            lock.acquire()
        except Exception as exc:  # outra janela ja aberta
            aberta = versao_em_execucao(args.porta)
            from campanario_nucleo.web import API_VERSION
            if aberta != API_VERSION:
                # Sessao 13: um servidor ANTIGO continuava aberto e servia a interface nova sem as rotas novas
                # ("Not Found" nos integrantes, prompt e memoria antigos). Nao abrimos o navegador nele.
                print("\nATENCAO: uma versao anterior do Campanario ainda esta aberta "
                      f"(contrato {aberta or 'desconhecido'}; esta versao: {API_VERSION}).\n"
                      "Feche todas as janelas pretas do Campanario (ou encerre o python.exe dele no Gerenciador de "
                      "Tarefas) e abra de novo. Nada foi alterado nos seus dados.")
                return 3
            print(f"O Campanario ja esta aberto ({exc}). Endereco: http://127.0.0.1:{args.porta}/")
            if not args.sem_navegador:
                webbrowser.open(f"http://127.0.0.1:{args.porta}/")
            return 0
        try:
            kiwix.start()
        except Exception:
            logging.getLogger(__name__).exception("Kiwix opcional indisponivel; seguindo sem ele")
        url = server.start()
        print(f"Campanario aberto em {url}  (feche esta janela ou tecle Ctrl+C para encerrar)")
        print(f"Registro: {logs / 'campanario.log'}")
        if not args.sem_navegador:
            webbrowser.open(url)
        while server.thread and server.thread.is_alive():
            time.sleep(0.5)
        return 0 if not server.error else 1
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        logging.getLogger(__name__).exception("Falha ao iniciar")
        print(f"Nao foi possivel abrir o Campanario: {exc}\nRegistro: {logs / 'campanario.log'}", file=sys.stderr)
        return 1
    finally:
        from campanario.app.remote import listener

        listener.stop()
        server.stop()
        kiwix.stop()
        lock.release()
        handler.close()


if __name__ == "__main__":
    raise SystemExit(main())
