"""M16.3.1 — a interface oficial nao pode rodar com JS de uma versao anterior guardado pelo navegador."""
from __future__ import annotations

from fastapi.testclient import TestClient

from campanario.main import app


def test_arquivos_da_interface_sao_revalidados_a_cada_carga() -> None:
    cl = TestClient(app)
    r = cl.get("/app/js/chat.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "sem_sustentacao" in r.text and "tokens_por_chamada" in r.text
    etag = r.headers.get("etag")
    if etag:   # revalidacao barata: 304 sem corpo quando nada mudou
        assert cl.get("/app/js/chat.js", headers={"If-None-Match": etag}).status_code == 304
