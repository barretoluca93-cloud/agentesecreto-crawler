import time

import pytest
from fastapi.testclient import TestClient

import engine.crawler as crawler
from engine.app import create_app
from engine.tests.fakes import FakeSite, page

KEY = 'k' * 40
ROOT = 'https://exemplo.com.br/'


@pytest.fixture
def client(monkeypatch):
    site = FakeSite({ROOT + 'robots.txt': dict(status=404, headers={}),
                     ROOT: page('<html><body><main><h1>Olá</h1><p>' + 'conteúdo ' * 40 + '</p></main></body></html>')})
    monkeypatch.setenv('CRAWLER_API_KEY', KEY)
    monkeypatch.setattr(crawler, 'default_session', site)
    monkeypatch.setattr(crawler.Engine.__init__, '__defaults__', (False, 0.0, site))
    with TestClient(create_app()) as c:
        yield c


def test_requires_api_key(client):
    assert client.get('/health').status_code == 401
    assert client.get('/health', headers={'X-API-Key': 'errada'}).status_code == 401
    assert client.get('/livez').json() == {'status': 'ok'}
    assert client.get('/').status_code == 200


def test_rejects_internal_targets(client):
    response = client.post('/crawl', json={'url': 'http://127.0.0.1/'}, headers={'X-API-Key': KEY})
    assert response.status_code == 422


def test_full_crawl_flow(client):
    headers = {'X-API-Key': KEY}
    started = client.post('/crawl', json={'url': ROOT, 'max_pages': 5}, headers=headers)
    assert started.status_code == 202
    id = started.json()['id']
    for _ in range(100):
        status = client.get(f'/crawl/{id}', headers=headers).json()
        if status['status'] in ('completed', 'failed'):
            break
        time.sleep(0.05)
    assert status['status'] == 'completed' and status['processed'] == 1 and status['progress'] == 100
    results = client.get(f'/crawl/{id}/results', headers=headers).json()
    assert results['total'] == 1 and results['next_offset'] is None
    markdown = client.get(f'/crawl/{id}/markdown', headers=headers)
    assert markdown.text.startswith('# Olá') and '**URL:** https://exemplo.com.br/' in markdown.text
    assert client.get('/crawl/inexistente', headers=headers).status_code == 404


def test_sync_endpoint_returns_markdown_for_a_bare_domain(client):
    response = client.post('/crawl/sync?wait=30', json={'url': 'exemplo.com.br', 'max_pages': 5}, headers={'X-API-Key': KEY})
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'completed' and body['pages'] == 1
    assert body['sources'] == [ROOT]
    assert body['markdown'].startswith('# Olá') and body['truncated'] is False


def test_finished_executions_never_block_new_ones(client, monkeypatch):
    import engine.app as app_module
    monkeypatch.setattr(app_module, 'MAX_STORED', 2)
    headers = {'X-API-Key': KEY}
    ids = [client.post('/crawl/sync', json={'url': ROOT}, headers=headers).json()['id'] for _ in range(4)]
    assert client.get(f'/crawl/{ids[-1]}', headers=headers).status_code == 200
    assert client.get(f'/crawl/{ids[0]}', headers=headers).status_code == 404
