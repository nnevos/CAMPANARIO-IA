"""R1 incremental: central policy, no implicit browser privilege in V9 opt-in."""


from types import SimpleNamespace


from unittest.mock import Mock


from fastapi.testclient import TestClient


import pytest


import campanario.utilities.api as api


from campanario.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    from campanario.utilities.service import UtilityService
    util = UtilityService(tmp_path / 'test-utilities')
    monkeypatch.setattr(api, 'service', lambda: util)
    return TestClient(app), util


def test_legacy_browser_operations_unchanged(client, monkeypatch):
    http, _ = client
    monkeypatch.setattr('campanario.config.get_settings', lambda: SimpleNamespace(brains_v9_enabled=False))
    result = http.post('/api/v1/utilities/invoke', json={'tool': 'notes.save', 'arguments': {'title': 'legacy', 'confirm': True}})
    assert result.status_code == 200 and result.json()['status'] == 'success'
