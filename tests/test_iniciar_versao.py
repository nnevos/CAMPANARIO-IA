"""Sessao 13: o lancador nao abre o navegador num Campanario ANTIGO que continua aberto.

Causa do "Not Found" ao escolher agentes: com a trava ocupada, o lancador abria o navegador no servidor ja em
execucao, que podia ser de uma versao anterior (servia a interface nova do disco sem as rotas novas). Determinístico."""
from __future__ import annotations

import pytest

from campanario.app import iniciar


class _Busy:
    def __init__(self, *a, **k):
        pass

    def acquire(self):
        raise RuntimeError("ocupada")

    def release(self):
        pass


@pytest.fixture()
def lancador(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)                       # main() faz chdir(project_root): restaurado ao final
    monkeypatch.setenv("CAMPANARIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(iniciar, "InstanceLock", _Busy)
    monkeypatch.setattr(iniciar, "project_root", lambda: tmp_path)
    abertos = []
    monkeypatch.setattr(iniciar.webbrowser, "open", lambda url: abertos.append(url))
    return abertos


def test_servidor_antigo_aberto_nao_recebe_o_navegador(lancador, monkeypatch, capsys):
    monkeypatch.setattr(iniciar, "versao_em_execucao", lambda porta: None)      # antigo: sem o campo "api"
    assert iniciar.main(["--porta", "18999"]) == 3
    assert lancador == [] and "versao anterior" in capsys.readouterr().out


def test_mesma_versao_aberta_so_reabre_o_navegador(lancador, monkeypatch):
    from campanario_nucleo.web import API_VERSION

    monkeypatch.setattr(iniciar, "versao_em_execucao", lambda porta: API_VERSION)
    assert iniciar.main(["--porta", "18999"]) == 0
    assert lancador == ["http://127.0.0.1:18999/"]


def test_versao_em_execucao_sem_servidor():
    assert iniciar.versao_em_execucao(1) is None
