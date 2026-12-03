"""Servidor de validacao da interface (sessao 13). Ollama FALSO: prova o fluxo interface -> API -> persistencia,
nao a inteligencia. Uso: server.py <dados> [porta]"""
import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO = Path("/home/user/CAMPANARIO-IA")
sys.path[:0] = [str(REPO / "brainlab" / "tests"), str(REPO / "brainlab"), str(REPO / "src")]

if __name__ == "__main__":
    from test_nucleo import FakeOllama

    # coordenador simulado: uma fala por mensagem, alternando, e depois pausa
    FakeOllama.coord = [json.dumps(d) for d in [{"proximo": "morgana"}, {"proximo": None},
                                                 {"proximo": "todd", "funcao": "discordar"}, {"proximo": None}] * 30]
    srv = ThreadingHTTPServer(("127.0.0.1", 11668), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    data = Path(sys.argv[1])
    (data / "nucleo").mkdir(parents=True, exist_ok=True)
    (data / "nucleo" / "configuracoes.json").write_text(json.dumps({"url": "http://127.0.0.1:11668", "embed_model": "off"}))
    os.environ["CAMPANARIO_NUCLEO_DADOS"] = str(data / "nucleo")
    os.environ["CAMPANARIO_DATA_DIR"] = str(data / "app")
    import uvicorn

    uvicorn.run("campanario.main:app", host="127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 18792,
                log_level="warning")
