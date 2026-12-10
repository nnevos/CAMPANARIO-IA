from uuid import UUID, uuid4


from fastapi.testclient import TestClient


from campanario.main import app


from campanario.model.protocol import FakeModelProvider


def receive_until_ready(ws):
    events = []
    while True:
        frame = ws.receive_json()
        if frame["frame_type"] == "ready":
            return events, frame
        events.append(frame["event"])


def test_pf3_launcher_remains_localhost_only() -> None:
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    launcher = (root / "tools" / "windows" / "INICIAR_CAMPANARIO.bat").read_text(encoding="utf-8")
    assert "CAMPANARIO.vbs" in launcher
    desktop = (root / "src/campanario/app/desktop.py").read_text(encoding="utf-8")
    assert 'sock.bind(("127.0.0.1", self.port))' in desktop
    assert "--host 0.0.0.0" not in launcher
