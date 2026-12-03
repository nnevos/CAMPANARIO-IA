"""Sessao 15 (produto): Novidades coerentes com a versao instalada, Central do Sistema com valores reais e migracao
das Notas/Tarefas antigas sem apagar nada. Testes DETERMINISTICOS (sem modelo)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from campanario.main import app

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "src" / "campanario" / "web" / "app"


def test_changelog_estruturado_comeca_pela_versao_instalada() -> None:
    versao = json.loads((ROOT / "VERSAO.json").read_text(encoding="utf-8"))["version"]
    hist = json.loads((ROOT / "CHANGELOG.json").read_text(encoding="utf-8"))["versoes"]
    assert hist[0]["versao"] == versao, "atualize CHANGELOG.json junto com VERSAO.json (obrigacao do CLAUDE.md)"
    for v in hist:
        assert v["data"] and v["titulo"] and v["itens"]
        assert all(i["tipo"] in ("novo", "melhoria", "correcao", "removido") and i["texto"] for i in v["itens"])
    nov = TestClient(app).get("/api/produto/novidades").json()
    assert nov["instalada"] == versao and nov["coerente"] is True and nov["versoes"][0]["versao"] == versao


def test_central_do_sistema_so_valores_reais() -> None:
    d = TestClient(app).get("/api/sistema").json()
    assert d["maquina"]["sistema"] and (isinstance(d["gpu"], list) or d["gpu"].startswith("indisponivel"))
    assert d["armazenamento"]["pasta_de_dados"] and {"modelo", "nucleo", "dependencias"} <= set(d)
    assert all(set(x) == {"modulo", "uso", "instalado"} for x in d["dependencias"])


def test_migracao_de_notas_e_tarefas_antigas_preserva_os_originais(tmp_path, monkeypatch) -> None:
    from campanario import produto_api
    from campanario.utilities.service import UtilityService
    util = UtilityService(tmp_path / "util")
    util.record("notes", {"title": "Receita de pao", "content": "farinha, agua, sal"})
    util.record("tasks", {"title": "Trocar o filtro", "status": "todo"})
    util.record("tasks", {"title": "Pagar IPTU", "status": "done"})
    monkeypatch.setattr(produto_api, "_utilidades", lambda: util)
    cl = TestClient(app)
    assert cl.get("/api/produto/migracao").json() == {"disponivel": True, "notas": 1, "tarefas": 2}
    r = cl.post("/api/produto/migracao").json()
    assert r == {"notas": 1, "tarefas": 2}
    assert cl.post("/api/produto/migracao").json() == {"notas": 0, "tarefas": 0}       # idempotente
    assert len(util.list_records("notes", {})["items"]) == 1                          # original preservado
    tarefas = {t["titulo"]: t["estado"] for t in cl.get("/api/tarefas").json()["tarefas"]}
    assert tarefas["Trocar o filtro"] == "aberta" and tarefas["Pagar IPTU"] == "concluida"


def test_interface_sem_botao_deixar_conversarem_nem_telemetria_na_conversa_nova() -> None:
    chat = (APP_DIR / "js" / "chat.js").read_text(encoding="utf-8")
    assert "Deixar conversarem" not in chat and "CORE / LOCAL NODE" not in chat and "SUGGESTIONS" not in chat
    html = (APP_DIR / "index.html").read_text(encoding="utf-8")
    for nav in ("chat", "agents", "library", "about", "tasks", "routines", "map", "files", "news", "settings"):
        assert f'data-nav="{nav}"' in html, nav
