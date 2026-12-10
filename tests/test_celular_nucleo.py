"""Celular no nucleo (4.0.0-rc3) — teste SIMULADO (modelo roteirizado, sem Ollama, sem dados reais).

Fluxo do app (apps/mobile/www/app.mjs): POST sessions -> POST sessions/<id>/turn -> GET sessions/<id>/messages.
Sessoes novas viram conversas do nucleo ("n<id>"); sessoes antigas (UUID) seguem no pipeline legado.
"""
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
for p in (RAIZ / "brainlab", RAIZ / "brainlab" / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from campanario.app.remote import create_companion_app  # noqa: E402
from campanario.companion import api as companion_api  # noqa: E402
from campanario.companion.store import CompanionStore  # noqa: E402


@pytest.fixture()
def celular(tmp_path, monkeypatch):
    monkeypatch.setenv("CAMPANARIO_CONFIG", str(tmp_path / "sem_config.yaml"))
    monkeypatch.setenv("CAMPANARIO_ROTEAMENTO", "false")
    monkeypatch.setenv("CAMPANARIO_EMBED_MODEL", "off")
    monkeypatch.setenv("CAMPANARIO_REINDEXAR_AUTO", "0")
    monkeypatch.setenv("CAMPANARIO_CELULAR_NUCLEO", "1")
    from campanario_nucleo.service import Campanario
    from test_m17_v4 import Roteiro, _comp

    rot = Roteiro()
    camp = Campanario(tmp_path / "dados", backend_factory=lambda s: rot)
    camp.update_settings({"embed_model": "off", "motor": "v4", "auto_titles": False, "reflexao": False,
                          "memoria_automatica": False})
    camp.rotinas.candidatas_conversa = lambda: []
    store = CompanionStore(tmp_path / "companion.db")
    monkeypatch.setattr("campanario.companion.api.get_store", lambda: store)
    monkeypatch.setattr(companion_api, "_nucleo", lambda: camp)
    token = store.redeem(store.create_pair_code("Telefone", True)["code"])["token"]
    client = TestClient(create_companion_app(), base_url="https://testserver")
    yield client, {"Authorization": "Bearer " + token}, camp, rot, _comp
    camp.close()


def test_sessao_nova_do_celular_conversa_pelo_nucleo(celular):
    client, auth, camp, rot, _comp = celular
    r = client.post("/api/companion/v1/sessions", json={"client_id": str(uuid4())}, headers=auth)
    assert r.status_code == 200
    sid = r.json()["id"]
    assert sid.startswith("n")
    conv = int(sid[1:])
    assert camp.db.conversation(conv)["origin"] == "celular"
    assert camp.participantes.ativos(conv)                     # agentes habilitados entram como no PC

    rot.estruturadas = [_comp(["conversa"], pergunta="oi")]
    rot.respostas = ["Oi, Neves!"]
    rid = str(uuid4())
    t = client.post(f"/api/companion/v1/sessions/{sid}/turn", json={"request_id": rid, "message": "oi"},
                    headers=auth)
    assert t.status_code == 200, t.text
    msgs = t.json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["content"] == "Oi, Neves!" and msgs[1]["agent_id"]          # autor agente:<slug>
    # repetir o mesmo request_id nao gera de novo (no maximo uma execucao)
    again = client.post(f"/api/companion/v1/sessions/{sid}/turn", json={"request_id": rid, "message": "oi"},
                        headers=auth)
    assert again.json()["messages"] == msgs
    assert client.get(f"/api/companion/v1/sessions/{sid}/messages", headers=auth).json() == msgs


def test_sessao_de_outro_aparelho_ou_inexistente_nao_abre(celular):
    client, auth, camp, _rot, _comp = celular
    conv = camp.db.create_conversation()["id"]                  # conversa do PC, nao pareada ao celular
    assert client.get(f"/api/companion/v1/sessions/n{conv}/messages", headers=auth).status_code == 404
    assert client.get("/api/companion/v1/sessions/lixo/messages", headers=auth).status_code == 404


def test_reversao_para_o_legado_por_ambiente(celular, monkeypatch):
    client, auth, _camp, _rot, _comp = celular
    monkeypatch.setenv("CAMPANARIO_CELULAR_NUCLEO", "0")
    criado = {}

    class Conversa:
        def create_session(self, title, agent_id):
            criado["ok"] = True
            return type("S", (), {"id": uuid4()})()

    monkeypatch.setattr("campanario.bootstrap.get_runtime", lambda: type("R", (), {"conversation": Conversa()})())
    sid = client.post("/api/companion/v1/sessions", json={"client_id": str(uuid4())}, headers=auth).json()["id"]
    assert criado and not sid.startswith("n")
