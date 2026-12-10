"""R2.5 local owner session lifecycle, per-operation consent, safe denial."""


from types import SimpleNamespace


from unittest.mock import Mock


from fastapi.testclient import TestClient


import pytest


from campanario.main import app


import campanario.utilities.api as api


from campanario.utilities.pf6_sessions import OwnerSessions, owner_sessions


from campanario.utilities.service import UtilityService


def login(client, key='Z' * 48):
    return client.post('/api/v1/utilities/sessions/login', json={'credential': key})


def test_ttl_and_in_memory_revoke(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr('campanario.utilities.pf6_sessions.time.monotonic', lambda: clock[0])
    sessions = OwnerSessions()
    token, _ = sessions.login('Z' * 48, 'Z' * 48, client='127.0.0.1')
    assert sessions.authenticate(token, 'Z' * 48)
    clock[0] += 901
    assert sessions.authenticate(token, 'Z' * 48) is None
    token, _ = sessions.login('Z' * 48, 'Z' * 48, client='127.0.0.1')
    sessions.revoke(token)
    assert sessions.authenticate(token, 'Z' * 48) is None
