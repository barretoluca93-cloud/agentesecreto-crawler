import pytest

from engine.security import CrawlError, in_scope, normalize_url, public_ip


@pytest.mark.parametrize('url', [
    'http://localhost/', 'http://127.0.0.1/', 'http://10.0.0.5/', 'http://169.254.169.254/latest/meta-data',
    'http://[::1]/', 'http://[::ffff:127.0.0.1]/', 'http://intranet/', 'http://app.internal/',
    'ftp://exemplo.com.br/', 'https://user:pass@exemplo.com.br/', 'https://exemplo.com.br:8080/',
    'https://exemplo.com.br\\@evil.com/', 'https://exemplo.com.br/\nX',
])
def test_blocks_internal_and_malformed_urls(url):
    with pytest.raises(CrawlError):
        normalize_url(url)


def test_normalizes_public_urls():
    assert normalize_url('HTTPS://Exemplo.COM.br') == 'https://exemplo.com.br/'
    assert normalize_url('https://exemplo.com.br:443/a?b=1#frag') == 'https://exemplo.com.br/a?b=1'
    assert normalize_url('https://ação.com.br/') == 'https://xn--ao-siap.com.br/'


def test_public_ip():
    assert public_ip('8.8.8.8')
    assert not public_ip('192.168.1.1')
    assert not public_ip('::ffff:10.0.0.1')
    assert not public_ip('not-an-ip')


def test_scope_treats_www_as_same_site_but_requires_opt_in_for_subdomains():
    root = 'https://exemplo.com.br/'
    assert in_scope('https://www.exemplo.com.br/x', root, False)
    assert in_scope('https://exemplo.com.br/x', 'https://www.exemplo.com.br/', False)
    assert not in_scope('https://blog.exemplo.com.br/', root, False)
    assert in_scope('https://blog.exemplo.com.br/', root, True)
    assert not in_scope('https://exemplo.com.br.evil.com/', root, True)
    assert not in_scope('https://notexemplo.com.br/', root, True)
