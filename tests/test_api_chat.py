from types import SimpleNamespace


from uuid import UUID, uuid4


from fastapi.testclient import TestClient


from campanario.model.protocol import FakeModelProvider


from campanario.main import app


def test_web_ui_disables_cache_and_contains_build_marker() -> None:
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert 'id="build"' in response.text
    assert 'src="/static/chat.js?v=0.8.0"' in response.text
    assert "Status do sistema" in response.text
