"""Verifica o contrato HTTP do adaptador Ollama contra um servidor local falso (sem modelo real)."""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from smolagents.models import ChatMessage, MessageRole  # noqa: E402

from campanario_lab.shared.llm import OllamaModel, ollama_available  # noqa: E402

SEEN: list[dict] = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": []})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append(payload)
        self._send({"message": {"role": "assistant", "content": "ok"}, "prompt_eval_count": 10, "eval_count": 2})


def test_envia_num_ctx_e_stop_na_api_nativa():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}"
    try:
        assert ollama_available(url)
        m = OllamaModel("modelo-x", url, num_ctx=12345)
        out = m.generate([ChatMessage(role=MessageRole.SYSTEM, content=[{"type": "text", "text": "sys"}]),
                          ChatMessage(role=MessageRole.USER, content=[{"type": "text", "text": "oi"}])], stop_sequences=["</code>"])
        p = SEEN[-1]
        assert out.content == "ok" and out.token_usage.input_tokens == 10
        assert p["options"]["num_ctx"] == 12345 and p["options"]["stop"] == ["</code>"]
        assert [x["role"] for x in p["messages"]] == ["system", "user"] and p["messages"][0]["content"] == "sys"
        assert p["stream"] is False
    finally:
        srv.shutdown()
