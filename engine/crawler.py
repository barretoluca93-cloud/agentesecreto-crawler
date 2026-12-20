"""Self-hosted, volatile crawler. No commercial APIs or persistent storage."""
import asyncio
import re
import time
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import aiohttp
from bs4 import BeautifulSoup, UnicodeDammit
from markdownify import markdownify
from pydantic import BaseModel, Field, field_validator

from engine.security import CrawlError, connector, in_scope, normalize_url

AGENT = 'AgenteSecretoCrawler'
MAX_BODY = 8 * 1024 * 1024
MAX_RESULTS = 16 * 1024 * 1024
SKIP_EXT = ('.pdf', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.zip', '.mp4', '.css', '.js', '.woff', '.ico')


class CrawlRequest(BaseModel):
    url: str
    include_subdomains: bool = False
    max_depth: int = Field(default=3, ge=1, le=10)
    max_pages: int = Field(default=50, ge=1, le=500)

    @field_validator('url')
    @classmethod
    def validate_url(cls, value):
        value = value.strip()
        if '://' not in value:
            value = 'https://' + value  # Agents usually send a bare domain.
        return normalize_url(value)


@dataclass
class Job:
    id: str
    config: CrawlRequest
    status: str = 'queued'
    found: int = 1
    processed: int = 0
    errors: list = field(default_factory=list)
    skipped: int = 0
    documents: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    current_url: str = ''
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    result_bytes: int = 0

    def snapshot(self):
        attempted = self.processed + len(self.errors) + self.skipped
        return dict(id=self.id, url=self.config.url, status=self.status,
                    found=self.found, processed=self.processed, errors=len(self.errors),
                    skipped=self.skipped, attempted=attempted, current_url=self.current_url,
                    progress=100 if self.status == 'completed' else min(99, round(100 * attempted / max(self.found, 1))),
                    warnings=self.warnings, error_details=self.errors[-20:],
                    finished_at=self.finished_at)

    def markdown(self, max_chars=None):
        """Whole pages only. With max_chars, later pages are left out and the cut is stated in the text."""
        separator = '\n\n---\n\n'
        parts, used, omitted = [], 0, []
        for d in self.documents:
            size = len(d['markdown']) + (len(separator) if parts else 0)
            if max_chars is not None and (omitted or used + size > max_chars):
                omitted.append(d['url'])
                continue
            parts.append(d['markdown'])
            used += size
        text = separator.join(parts)
        if omitted:
            text += (separator + f'> Conteúdo limitado a {max_chars} caracteres: {len(omitted)} de '
                     f'{len(self.documents)} páginas não incluídas:\n' + '\n'.join(f'> - {u}' for u in omitted))
        return text, omitted


def tidy(markdown):
    """Drop trailing spaces and runs of blank lines: fewer tokens for the agent, same content."""
    lines = [line.rstrip() for line in markdown.splitlines()]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def extract(html, url):
    soup = BeautifulSoup(html, 'lxml')
    title_tag = soup.find('h1') or soup.find('title')
    title = title_tag.get_text(' ', strip=True) if title_tag else urlsplit(url).hostname
    links = [urljoin(url, tag.get('href')) for tag in soup.select('a[href]')]
    contact = [str(tag) for tag in soup.select('footer address, footer a[href^="mailto:"], footer a[href^="tel:"]')]
    for tag in soup.select('script, style, nav, footer, header, noscript, iframe, form, [role="navigation"], [role="banner"], .cookie-banner, #cookie-banner'):
        tag.decompose()
    content = soup.find('main') or soup.find('article') or soup.body or soup
    for a in content.select('a[href]'):
        a['href'] = urljoin(url, a['href'])
    for img in content.select('img'):
        img.decompose()
    text = tidy(markdownify(str(content), heading_style='ATX', strip=['img']))
    if contact:
        text += '\n\n### Contato\n\n' + markdownify('\n'.join(contact), heading_style='ATX').strip()
    safe_title = ' '.join(str(title).split())
    return dict(url=url, title=safe_title, markdown=f'# {safe_title}\n\n**URL:** {url}\n\n## Conteúdo\n\n{text}\n'), links, len(content.get_text(' ', strip=True))


def decode(body, charset=None):
    """Honor the HTTP charset; otherwise detect it from the document (meta tag, BOM)."""
    if charset:
        try:
            return body.decode(charset, errors='replace')
        except LookupError:
            pass
    detected = UnicodeDammit(body, ['utf-8', 'windows-1252']).unicode_markup
    return detected if detected is not None else body.decode('utf-8', errors='replace')


def default_session():
    return aiohttp.ClientSession(
        connector=connector(), timeout=aiohttp.ClientTimeout(total=35), trust_env=False,
        headers={'User-Agent': AGENT + '/1.0', 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.5'})


class Engine:
    def __init__(self, job, browser_enabled=False, delay=1.0, session_factory=default_session):
        self.session_factory = session_factory
        self.job = job
        self.browser_enabled = browser_enabled
        self.delay = max(1.0, delay)
        self.next_request = 0.0
        self.robots = {}
        self.session = None

    async def request(self, url, robots_check=True):
        """Each hop uses public-only DNS and refuses redirects outside authorized scope."""
        for _ in range(6):
            url = normalize_url(url)
            if not in_scope(url, self.job.config.url, self.job.config.include_subdomains):
                raise CrawlError('Redirecionamento ou recurso fora do domínio autorizado.')
            if robots_check and not await self.allowed(url):
                raise CrawlError('Acesso não permitido por robots.txt.')
            await asyncio.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + self.delay
            async with self.session.get(url, allow_redirects=False) as response:
                if response.status in (301, 302, 303, 307, 308):
                    location = response.headers.get('Location')
                    if not location:
                        raise CrawlError('Redirecionamento sem destino.')
                    url = normalize_url(urljoin(url, location))
                    continue
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body) > MAX_BODY:
                        raise CrawlError('Página excede 8 MiB; não foi truncada nem extraída.')
                return url, response.status, dict(response.headers), decode(bytes(body), response.charset), bytes(body)
        raise CrawlError('Número máximo de redirecionamentos excedido.')

    async def allowed(self, url):
        p = urlsplit(url)
        origin = f'{p.scheme}://{p.netloc}'
        if origin not in self.robots:
            parser = RobotFileParser()
            self.robots[origin] = None  # Prevent recursion on redirects.
            try:
                _, status, _, text, _ = await self.request(origin + '/robots.txt', robots_check=False)
                if 400 <= status < 500:
                    # RFC 9309: an unavailable robots.txt (4xx) means no restrictions.
                    parser.parse([])
                elif status == 200:
                    parser.parse(text.splitlines())
                    crawl_delay = parser.crawl_delay(AGENT) or parser.crawl_delay('*') or 0
                    rate = parser.request_rate(AGENT) or parser.request_rate('*')
                    self.delay = max(self.delay, crawl_delay, rate.seconds / rate.requests if rate and rate.requests else 0)
                else:
                    # RFC 9309: an unreachable robots.txt (5xx) means complete disallow.
                    raise CrawlError(f'robots.txt indisponível (HTTP {status}).')
                self.robots[origin] = parser
            except Exception as exc:
                self.job.warnings.append(f'{origin}: robots.txt não verificado; acesso bloqueado. {str(exc)[:180]}')
        parser = self.robots[origin]
        return parser is not None and parser.can_fetch(AGENT, url)

    async def sitemap(self):
        p = urlsplit(self.job.config.url)
        origin = f'{p.scheme}://{p.netloc}'
        await self.allowed(self.job.config.url)
        parser = self.robots.get(origin)
        maps = deque((parser.site_maps() if parser else None) or [origin + '/sitemap.xml'])
        seen = set()
        pages = []
        while maps and len(seen) < 10:
            value = maps.popleft()
            try:
                value = normalize_url(value)
                if value in seen or not in_scope(value, self.job.config.url, self.job.config.include_subdomains):
                    continue
                seen.add(value)
                _, status, _, text, _ = await self.request(value)
                if status != 200:
                    continue
                xml = BeautifulSoup(text, 'xml')
                if xml.find('sitemapindex'):
                    maps.extend(tag.get_text(strip=True) for tag in xml.find_all('loc'))
                else:
                    pages.extend(tag.get_text(strip=True) for tag in xml.find_all('loc'))
                if len(pages) >= self.job.config.max_pages * 20:
                    self.job.warnings.append('Descoberta do sitemap limitada; o limite de páginas continua valendo.')
                    break
            except Exception as exc:
                self.job.warnings.append(f'Sitemap: {str(exc)[:180]}')
        if maps:
            self.job.warnings.append('Sitemaps adicionais não visitados: limite de 10 mapas por execução.')
        return pages[:self.job.config.max_pages * 20]

    async def render(self, url):
        """Browser never fetches directly: every resource goes through the pinned HTTP connector."""
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=['--disable-background-networking'])
            context = await browser.new_context(service_workers='block', accept_downloads=False)
            async def route_request(route):
                try:
                    target = route.request.url
                    if route.request.method != 'GET' or route.request.resource_type in ('image', 'media', 'font'):
                        await route.abort()
                        return
                    _, status, headers, _, body = await self.request(target)
                    headers = {k: v for k, v in headers.items() if k.lower() not in ('content-encoding', 'content-length', 'transfer-encoding', 'set-cookie')}
                    await route.fulfill(status=status, headers=headers, body=body)
                except Exception:
                    await route.abort()
            await context.route('**/*', route_request)
            await context.route_web_socket('**/*', lambda ws: ws.close())
            page = await context.new_page()
            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=30000)
                await asyncio.sleep(1.5)
                html = await page.content()
                if len(html.encode()) > MAX_BODY:
                    raise CrawlError('HTML renderizado excede 8 MiB; não foi truncado.')
                return html
            finally:
                await browser.close()

    async def run(self):
        job = self.job
        job.status = 'running'
        config = job.config
        queue = deque([(config.url, 0)])
        seen = {config.url}
        visited = set()
        frontier_limit = min(config.max_pages * 20, 10000)
        def enqueue(raw, depth):
            if depth > config.max_depth:
                return
            try:
                value = normalize_url(raw)
            except ValueError:
                return
            if not in_scope(value, config.url, config.include_subdomains) or urlsplit(value).path.lower().endswith(SKIP_EXT):
                return
            if value not in seen:
                if len(seen) >= frontier_limit:
                    if 'Fila de descoberta limitada para proteger a memória.' not in job.warnings:
                        job.warnings.append('Fila de descoberta limitada para proteger a memória.')
                    return
                seen.add(value)
                queue.append((value, depth))
                job.found = len(seen)
        try:
            async with self.session_factory() as session:
                self.session = session
                for url in await self.sitemap():
                    enqueue(url, 1)
                # Skipped URLs (robots, duplicates, non-HTML) do not use the page budget, but are capped.
                while queue and job.processed + len(job.errors) < config.max_pages and job.skipped < config.max_pages * 4:
                    url, depth = queue.popleft()
                    job.current_url = url
                    try:
                        if not await self.allowed(url):
                            job.skipped += 1
                            continue
                        final_url, status, headers, html, _ = await self.request(url)
                        if final_url in visited:
                            job.skipped += 1
                            continue
                        visited.add(final_url)
                        if status != 200:
                            raise CrawlError(f'Página indisponível (HTTP {status}).')
                        content_type = next((v for k, v in headers.items() if k.lower() == 'content-type'), '')
                        if 'html' not in content_type.lower():
                            job.skipped += 1
                            continue
                        lowered = html.lower()
                        protected = ('cf-chl-', 'g-recaptcha', 'h-captcha', 'captcha challenge', 'verify you are human', 'id="paywall"')
                        if any(marker in lowered for marker in protected):
                            raise CrawlError('Página protegida; nenhum mecanismo de proteção será contornado.')
                        document, links, size = extract(html, final_url)
                        soup = BeautifulSoup(html, 'lxml')
                        if size < 180 and soup.find('script'):
                            if self.browser_enabled:
                                try:
                                    html = await self.render(final_url)
                                    document, links, size = extract(html, final_url)
                                except Exception as exc:
                                    raise CrawlError('Renderização JavaScript falhou; conteúdo incompleto não foi entregue.') from exc
                            else:
                                raise CrawlError('Página pode depender de JavaScript; habilite Chromium no servidor.')
                        if size == 0:
                            raise CrawlError('Nenhum conteúdo relevante encontrado.')
                        doc_bytes = len(document['markdown'].encode())
                        if job.result_bytes + doc_bytes > MAX_RESULTS:
                            job.warnings.append('Resultado excederia 16 MiB. Execução interrompida sem truncar documentos; reduza o escopo.')
                            raise CrawlError('Limite de memória dos resultados atingido.')
                        job.documents.append(document)
                        job.result_bytes += doc_bytes
                        job.processed += 1
                        seen.add(final_url)
                        for link in links:
                            enqueue(link, depth + 1)
                    except Exception as exc:
                        job.errors.append(dict(url=url, message=str(exc)[:350] or type(exc).__name__))
                        if 'Limite de memória' in str(exc):
                            break
                if queue:
                    job.warnings.append('Execução encerrada no limite configurado; existem páginas não processadas.')
                job.status = 'completed'
        except Exception as exc:
            job.status = 'failed'
            job.errors.append(dict(url=job.current_url or config.url, message=str(exc)[:350]))
        finally:
            job.current_url = ''
            job.finished_at = time.time()
