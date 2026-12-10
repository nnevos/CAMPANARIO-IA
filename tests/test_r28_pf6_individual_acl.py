"""R2.8: deny-only individual PF6 write-tool permissions."""


import json


from types import SimpleNamespace


from unittest.mock import Mock


import pytest


from fastapi.testclient import TestClient


import campanario.utilities.api as api


from campanario.main import app


from campanario.utilities.pf6_acl import can_write, load_write_acl


from campanario.utilities.pf6_identities import password_verifier


from campanario.utilities.pf6_sessions import owner_sessions


from campanario.utilities.service import UtilityService, WRITE


def operation():
    return {'tool': 'notes.save', 'arguments': {'title': 'R28', 'content': 'ok', 'confirm': True}}


def test_validation_fails_closed():
    assert load_write_acl('', WRITE) == {}
    for raw in ('{', '[]', '{}', '{"alice":["*"]}',
                '{"alice":["notes.save","notes.save"]}', '{"alice":"notes.save"}',
                '{"alice":["not-a-tool"]}', '{"bad name":[]}'):
        with pytest.raises(ValueError):
            load_write_acl(raw, WRITE)
    assert not can_write('pf6-user:alice', 'notes.save', '', WRITE)
    assert not can_write('loopback-utilities', 'notes.save', '{"alice":["notes.save"]}', WRITE)
