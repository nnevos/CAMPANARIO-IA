"""Offline regression coverage for the v3.2 knowledge lookup integration.

No web traffic and no Ollama required. Every external response is simulated.
"""


import json


import sqlite3


import pytest


from campanario.utilities import integration, web_research


def test_wikipedia_search_before_duckduckgo(monkeypatch):
    calls = []

    def fake_request(url, *, params=None, **_):
        calls.append((url, params))
        if 'w/rest.php/v1/search/page' in url:
            return json.dumps({'pages': [
                {'key': 'Cellbit', 'title': 'Cellbit', 'excerpt': '<span class="searchmatch">Cellbit</span> é um streamer'},
            ]})
        raise AssertionError('DuckDuckGo should not be requested on wiki hit')

    monkeypatch.setattr(web_research, 'request', fake_request)
    data = web_research.search_results('cellbit', limit=5)
    assert data['provider'].startswith('Wikipedia API')
    assert data['results'][0]['url'] == 'https://pt.wikipedia.org/wiki/Cellbit'
    assert 'searchmatch' not in data['results'][0]['snippet']
    assert len(calls) == 1


def test_wikipedia_fallback_to_ddg_when_api_unavailable(monkeypatch):
    def fake_request(url, *, params=None, **_):
        if 'w/rest.php/v1/search/page' in url:
            raise web_research.httpx.HTTPError('simulated 403')
        if 'duckduckgo.com' in url:
            return '<a class="result__a" href="https://example.org/doc">Example</a>'
        raise AssertionError(url)

    monkeypatch.setattr(web_research, 'request', fake_request)
    monkeypatch.setattr(web_research, 'public_url', lambda value: value)
    data = web_research.search_results('cellbit')
    assert data['provider'].startswith('DuckDuckGo')
    assert data['results'][0]['url'] == 'https://example.org/doc'


class Storage:
    def __init__(self, path):
        self.path = path

    def connect(self):
        return sqlite3.connect(self.path)


def test_wikipedia_summary_is_a_real_page_read(monkeypatch, tmp_path):
    def fake_request(url, **_):
        if '/api/rest_v1/page/summary/Cellbit' in url:
            return json.dumps({
                'type': 'standard', 'title': 'Cellbit',
                'extract': 'Rafael Lange, mais conhecido como Cellbit, é um streamer brasileiro que criou Ordem Paranormal.'
            })
        raise AssertionError('Wikipedia HTML must not be requested when summary exists')

    monkeypatch.setattr(web_research, 'public_url', lambda value: value)
    monkeypatch.setattr(web_research, 'request', fake_request)
    service = web_research.WebResearch(Storage(tmp_path/'sources.sqlite'))
    result = service.execute('web.read', {'url': 'https://pt.wikipedia.org/wiki/Cellbit'})
    assert result['read_method'] == 'wikipedia_summary'
    assert 'Rafael Lange' in result['content']
    assert result['source_id']


class FakeTools:
    def __init__(self, hits, pages):
        self.hits = hits
        self.pages = pages

    def run(self, op, args):
        if op == 'web.search':
            return {'status': 'success', 'result': {'results': self.hits}}
        if op == 'web.read':
            data = self.pages.get(args['url'])
            if data is None:
                return {'status': 'failure', 'result': {'error': '403 Forbidden'}}
            return {'status': 'success', 'result': data}
        raise AssertionError(op)
