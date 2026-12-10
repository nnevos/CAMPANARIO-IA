"""v0.8 platform tests. No real credentials, models, LAN or user databases."""


from concurrent.futures import ThreadPoolExecutor


from pathlib import Path


from types import SimpleNamespace


from uuid import uuid4


import json


import sqlite3


import time


import pytest


from fastapi.testclient import TestClient


from campanario.app.security import LocalOnlyBoundary


from campanario.app.updates import version_tuple


from campanario.app.instance import InstanceLock


from campanario.config import Settings


def mutation(**kw):
    return {'id': str(uuid4()), 'mutation_id': str(uuid4()), 'base_revision': 0,
            'title': 'Offline', 'body': 'My note', 'deleted': False, **kw}


def auth(token):return {'Authorization':'Bearer '+token}


@pytest.mark.parametrize('headers',[
    {'Host':'evil.example'}, {'Origin':'https://evil.example'},
    {'X-Forwarded-For':'10.0.0.5'}, {'Forwarded':'for=10.0.0.5'},
    {'X-Forwarded-Host':'public.example'},
])
def test_local_boundary_blocks_cross_site_and_proxy(headers):
    from campanario.main import app
    assert TestClient(app).get('/api/app/devices',headers=headers).status_code==403


def test_local_boundary_denies_remote_peer():
    from campanario.app.security import local_request
    assert not local_request({'client':('192.168.1.20',10),'headers':[(b'host',b'127.0.0.1:8000')]})


def test_lock_never_kills_existing_process(tmp_path):
    a=InstanceLock(tmp_path/'lock').acquire()
    try:
        with pytest.raises(RuntimeError):InstanceLock(tmp_path/'lock').acquire()
    finally:a.release()
    InstanceLock(tmp_path/'lock').acquire().release()


@pytest.mark.parametrize('value,expected',[('v0.8.0',(0,8,0)),('1.10.2',(1,10,2))])
def test_release_semver(value,expected):assert version_tuple(value)==expected


@pytest.mark.parametrize('value',['main','v0.8.0-beta','../../evil','0.8','0.8.0;rm'])
def test_release_rejects_unstable_or_invalid_tag(value):
    with pytest.raises(ValueError):version_tuple(value)


def test_legacy_implementation_not_on_active_import_path():
    root=Path(__file__).resolve().parents[1]
    assert not (root/'voice').exists()
    assert not (root/'src/campanario/renpy_factory').exists()
    assert not (root/'src/campanario/runtime/host_voice.py').exists()
    assert 'uv sync' not in (root/'src/campanario/app/desktop.py').read_text()
    assert 'taskkill' not in (root/'CAMPANARIO.bat').read_text()
