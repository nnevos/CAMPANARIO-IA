"""R2.7: optional offline identities, audit principal and fail-closed config."""


import json


from types import SimpleNamespace


from unittest.mock import Mock


from fastapi.testclient import TestClient


import pytest


import campanario.utilities.api as api


from campanario.main import app


from campanario.utilities.pf6_identities import password_verifier, load_identities


from campanario.utilities.pf6_sessions import owner_sessions


from campanario.utilities.service import UtilityService


def login(client, username, password):
    return client.post('/api/v1/utilities/sessions/login', json={'username': username, 'credential': password})


def test_validation_and_no_default_credentials():
    with pytest.raises(ValueError):
        load_identities('{')
    with pytest.raises(ValueError):
        load_identities(json.dumps({'bad name': 'x'}))
    with pytest.raises(ValueError):
        load_identities('{}')
    assert load_identities('') == {}


def test_ui_username_is_plain_text_and_credentials_not_persisted():
    from pathlib import Path
    web = Path(__file__).resolve().parents[1] / 'src/campanario/web'
    html = (web / 'ferramentas.html').read_text(encoding='utf-8')
    js = (web / 'ferramentas.js').read_text(encoding='utf-8')
    assert 'id="pf6-username"' in html
    assert 'username.value.trim()' in js
    assert "details.textContent=login?'':" in js
    assert 'localStorage.setItem' not in js
    assert 'sessionStorage.setItem' not in js
