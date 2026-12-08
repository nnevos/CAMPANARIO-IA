"""Sessao 12: erro inesperado no servidor chega a interface como JSON com `detail` (DETERMINISTICO)."""
from fastapi import APIRouter
from fastapi.testclient import TestClient


def test_erro_nao_tratado_vira_json():
    from campanario.main import app

    r = APIRouter()

    @r.get("/api/_teste_erro_json")
    def boom():
        raise ValueError("falhou de proposito")

    app.include_router(r)
    try:
        client = TestClient(app, raise_server_exceptions=False, base_url="http://127.0.0.1")
        resp = client.get("/api/_teste_erro_json")
        assert resp.status_code == 500 and resp.headers["content-type"].startswith("application/json")
        assert "falhou de proposito" in resp.json()["detail"]
    finally:
        app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/api/_teste_erro_json"]
