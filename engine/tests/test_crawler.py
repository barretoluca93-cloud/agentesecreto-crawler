import asyncio

from engine.crawler import CrawlRequest, Engine, Job, decode, extract
from engine.tests.fakes import FakeSite, page, redirect

ROOT = 'https://exemplo.com.br/'
HOME = '''<html><head><title>Início</title><script>x()</script></head><body>
<nav><a href="/menu">Menu</a></nav>
<main><h1>Bem-vindo</h1><p>Somos uma empresa de exemplo com conteúdo suficiente para extração real e testes automatizados. Oferecemos serviços de consultoria, atendimento e suporte em todo o Brasil desde 2010.</p>
<a href="/sobre">Sobre</a> <a href="https://outro.com/">Fora</a> <a href="/arquivo.pdf">PDF</a> <a href="/privado/x">Privado</a></main>
<footer><a href="mailto:oi@exemplo.com.br">oi@exemplo.com.br</a></footer></body></html>'''
ABOUT = '<html><body><main><h1>Sobre nós</h1><p>' + 'História da empresa. ' * 20 + '<a href="/">Início</a></p></main></body></html>'


def run(site, **config):
    job = Job(id='t', config=CrawlRequest(url=config.pop('url', ROOT), **config))
    engine = Engine(job, session_factory=site)
    engine.delay = 0  # The 1-second politeness delay is covered by production defaults, not by unit tests.
    asyncio.run(engine.run())
    return job


def test_extract_keeps_main_content_and_contacts():
    document, links, size = extract(HOME, ROOT)
    assert document['title'] == 'Bem-vindo'
    assert 'Somos uma empresa' in document['markdown']
    assert 'Menu' not in document['markdown']
    assert '### Contato' in document['markdown'] and 'oi@exemplo.com.br' in document['markdown']
    assert 'https://exemplo.com.br/sobre' in links
    assert size > 0


def test_decode_reads_meta_charset_when_header_is_missing():
    body = '<html><head><meta charset="iso-8859-1"></head><body>Ação</body></html>'.encode('iso-8859-1')
    assert 'Ação' in decode(body, None)


def test_crawls_internal_pages_respecting_robots_and_scope():
    site = FakeSite({
        ROOT + 'robots.txt': dict(status=200, body=b'User-agent: *\nDisallow: /privado/', headers={'Content-Type': 'text/plain'}),
        ROOT: page(HOME),
        ROOT + 'sobre': page(ABOUT),
    })
    job = run(site)
    assert job.status == 'completed'
    assert [d['url'] for d in job.documents] == [ROOT, ROOT + 'sobre']
    assert job.skipped == 1  # /privado/x is blocked by robots.txt
    assert not any('outro.com' in u or u.endswith('.pdf') or '/privado/' in u for u in site.requested)


def test_follows_redirect_to_www_variant():
    www = 'https://www.exemplo.com.br/'
    site = FakeSite({
        ROOT + 'robots.txt': redirect(www + 'robots.txt'),
        www + 'robots.txt': dict(status=404, body=b'', headers={}),
        ROOT: redirect(www),
        www: page(ABOUT),
    })
    job = run(site, max_pages=1)
    assert job.status == 'completed'
    assert job.documents[0]['url'] == www


def test_robots_server_error_blocks_everything():
    site = FakeSite({ROOT + 'robots.txt': dict(status=503, body=b'', headers={}), ROOT: page(HOME)})
    job = run(site)
    assert job.documents == []
    assert ROOT not in site.requested
    assert any('robots.txt' in w for w in job.warnings)


def test_redirect_out_of_scope_is_refused():
    site = FakeSite({ROOT + 'robots.txt': dict(status=404, headers={}), ROOT: redirect('http://169.254.169.254/')})
    job = run(site)
    assert job.documents == [] and len(job.errors) == 1
    assert '169.254.169.254' not in ''.join(site.requested)


def test_protected_pages_are_not_bypassed():
    site = FakeSite({ROOT + 'robots.txt': dict(status=404, headers={}),
                     ROOT: page('<html><body><div class="g-recaptcha"></div>' + 'x' * 300 + '</body></html>')})
    job = run(site)
    assert job.documents == [] and 'protegida' in job.errors[0]['message']


def test_page_limit_and_depth_are_enforced():
    pages = {ROOT + 'robots.txt': dict(status=404, headers={})}
    for i in range(10):
        nxt = f'<a href="/p{i + 1}">próxima</a>'
        pages[ROOT + (f'p{i}' if i else '')] = page(f'<html><body><main><h1>P{i}</h1><p>{"texto " * 50}</p>{nxt}</main></body></html>')
    job = run(FakeSite(pages), max_depth=3)
    assert [d['title'] for d in job.documents] == ['P0', 'P1', 'P2', 'P3']
    job = run(FakeSite(pages), max_pages=2, max_depth=10)
    assert len(job.documents) == 2
    assert any('limite configurado' in w for w in job.warnings)


def test_javascript_only_page_reports_instead_of_returning_empty_content():
    site = FakeSite({ROOT + 'robots.txt': dict(status=404, headers={}),
                     ROOT: page('<html><body><div id="root"></div><script src="/app.js"></script></body></html>')})
    job = run(site)
    assert job.documents == [] and 'JavaScript' in job.errors[0]['message']


def test_markdown_has_no_runs_of_blank_lines():
    document, _, _ = extract('<main><h1>T</h1><p>a</p><br><br><br><div></div><div></div><p>b   </p></main>', ROOT)
    assert '\n\n\n' not in document['markdown'] and '   \n' not in document['markdown']


def test_skipped_urls_do_not_consume_the_page_budget():
    links = ''.join(f'<a href="/privado/{i}">x</a>' for i in range(5)) + '<a href="/sobre">Sobre</a>'
    site = FakeSite({
        ROOT + 'robots.txt': dict(status=200, body=b'User-agent: *\nDisallow: /privado/', headers={}),
        ROOT: page(f'<html><body><main><h1>Home</h1><p>{"texto " * 50}</p>{links}</main></body></html>'),
        ROOT + 'sobre': page(ABOUT),
    })
    job = run(site, max_pages=2)
    assert job.processed == 2 and job.skipped == 5


def test_markdown_limit_keeps_whole_pages_and_states_the_cut():
    job = Job(id='t', config=CrawlRequest(url=ROOT))
    job.documents = [dict(url=ROOT + str(i), title=str(i), markdown='x' * 600) for i in range(3)]
    full, omitted = job.markdown()
    assert omitted == [] and full.count('x') == 1800
    text, omitted = job.markdown(1300)
    assert omitted == [ROOT + '2'] and text.count('x' * 600) == 2
    assert '1 de 3 páginas não incluídas' in text and ROOT + '2' in text
