"""Fase 4 incremento 1: biblioteca real por SQLite isolado, 100% offline."""


from __future__ import annotations


import hashlib


import json


from pathlib import Path


import sqlite3


import pytest


from campanario.model.protocol import ModelChunk


from campanario.utilities.service import UtilityService


class CountingProvider:
    def __init__(self):
        self.calls = 0
    async def health(self):
        return True
    async def stream(self, request):
        self.calls += 1
        yield ModelChunk(text='ALUCINACAO_DO_MODELO_NAO_PERMITIDA')
        yield ModelChunk(text='', done=True)


@pytest.fixture
def library(tmp_path):
    util = UtilityService(tmp_path / 'utilities')
    for name, content in {
        'manual_faro.md': (
            '# Manual de Faro\n\n'
            'O Projeto Faro opera apenas com relatórios locais e não consulta serviços externos por padrão.\n'
            'O índice do Projeto Faro é atualizado manualmente às quartas-feiras.\n'
        ),
        'guia_rumo.md': (
            '# Guia de Rumo\n\n'
            'O selo de conferência do Guia Rumo é azul.\n'
            'O intervalo padrão da revisão em Rumo é de 18 minutos.\n'
        ),
    }.items():
        path = util.roots[0] / name
        path.write_text(content, encoding='utf-8')
        result = util.run('library.import', {'path': str(path), 'confirm': True})
        assert result['status'] == 'success'
    return util


async def _ask(chat, question, *, agent_id=None, group=False):
    session = chat.create_session(agent_id=agent_id)
    events = [ev async for ev in chat.stream_turn(
        session.id, question, independent_group_turn=group,
    )]
    return events, chat.get_messages(session.id)


def test_config_defaults_to_offline(monkeypatch):
    from campanario.config import Settings
    monkeypatch.delenv('CAMPANARIO_WEB_AUTO_SEARCH', raising=False)
    settings = Settings(_env_file=None)
    assert settings.web_auto_search is False
