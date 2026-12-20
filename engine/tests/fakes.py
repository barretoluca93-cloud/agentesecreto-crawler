"""An in-memory website that stands in for aiohttp, so tests never touch the network."""


class FakeContent:
    def __init__(self, body):
        self.body = body

    async def iter_chunked(self, size):
        for i in range(0, len(self.body), size):
            yield self.body[i:i + size]


class FakeResponse:
    def __init__(self, status, body=b'', headers=None, charset=None):
        self.status = status
        self.headers = headers or {}
        self.content = FakeContent(body)
        self.charset = charset

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def page(html, status=200, charset='utf-8'):
    return dict(status=status, body=html.encode(charset), headers={'Content-Type': f'text/html; charset={charset}'}, charset=charset)


def redirect(location, status=301):
    return dict(status=status, headers={'Location': location})


class FakeSite:
    def __init__(self, routes):
        self.routes = routes
        self.requested = []

    def __call__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, url, allow_redirects=False):
        assert allow_redirects is False
        self.requested.append(url)
        route = self.routes.get(url, dict(status=404, body=b'not found', headers={'Content-Type': 'text/html'}))
        return FakeResponse(**route)
