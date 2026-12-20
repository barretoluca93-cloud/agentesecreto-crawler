"""Run one worker: jobs deliberately live only in this process's memory."""
import asyncio
import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from engine.crawler import CrawlRequest, Engine, Job

TTL = 1800
MAX_ACTIVE = 8                     # queued + running executions
MAX_STORED = 40                    # finished executions kept for download
MAX_STORED_BYTES = 256 * 1024 * 1024


def create_app():
    jobs = {}
    tasks = set()
    active = asyncio.Semaphore(2)
    key = os.environ.get('CRAWLER_API_KEY', '')
    if len(key) < 32:
        raise RuntimeError('Defina CRAWLER_API_KEY com pelo menos 32 caracteres no ambiente do servidor.')

    def prune():
        now = time.time()
        for id, job in list(jobs.items()):
            if job.finished_at and now - job.finished_at > TTL:
                del jobs[id]
        # Finished results are evicted oldest first so they never block new executions.
        finished = sorted((j for j in jobs.values() if j.finished_at), key=lambda j: j.finished_at)
        total = sum(j.result_bytes for j in finished)
        while finished and (len(finished) > MAX_STORED or total > MAX_STORED_BYTES):
            oldest = finished.pop(0)
            total -= oldest.result_bytes
            del jobs[oldest.id]

    def active_count():
        return sum(1 for j in jobs.values() if not j.finished_at)

    async def authenticate(x_api_key: str = Header(default='')):
        if not hmac.compare_digest(x_api_key.encode(), key.encode()):
            raise HTTPException(401, 'API Key inválida ou ausente.')
        prune()

    @asynccontextmanager
    async def lifespan(app):
        async def cleanup():
            while True:
                await asyncio.sleep(60)
                prune()
        cleaner = asyncio.create_task(cleanup())
        yield
        cleaner.cancel()
        for task in tasks:
            task.cancel()
        await asyncio.gather(cleaner, *tasks, return_exceptions=True)

    app = FastAPI(title='Agente Secreto Crawler', version='1.0.0', lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    def get_job(id):
        if id not in jobs:
            raise HTTPException(404, 'Execução não encontrada ou expirada. Resultados duram 30 minutos após a conclusão.')
        return jobs[id]

    @app.get('/', include_in_schema=False)
    def root():
        # Opening the domain in a browser should confirm the service, not look like an error.
        return {'service': 'Agente Secreto Crawler', 'status': 'ok', 'docs': 'Envie X-API-Key para /health e /crawl.'}

    @app.get('/livez', include_in_schema=False)
    def livez():
        # Unauthenticated liveness for EasyPanel/Docker; reveals nothing about jobs or config.
        return {'status': 'ok'}

    @app.get('/health', dependencies=[Depends(authenticate)])
    def health():
        return {'status': 'ok', 'browser_enabled': os.environ.get('CRAWLER_BROWSER') == '1', 'retention_seconds': TTL}

    def launch(config):
        prune()
        if active_count() >= MAX_ACTIVE:
            raise HTTPException(503, 'Motor ocupado: 8 execuções em andamento. Tente novamente em alguns minutos.')
        id = secrets.token_urlsafe(32)
        job = Job(id=id, config=config)
        jobs[id] = job
        async def run():
            async with active:
                try:
                    await asyncio.wait_for(Engine(job, browser_enabled=os.environ.get('CRAWLER_BROWSER') == '1').run(), timeout=900)
                except asyncio.TimeoutError:
                    job.status = 'failed'
                    job.warnings.append('Tempo máximo de 15 minutos atingido. Resultados parciais disponíveis, sem truncamento.')
                    job.finished_at = time.time()
        task = asyncio.create_task(run())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return job, task

    @app.post('/crawl', status_code=202, dependencies=[Depends(authenticate)])
    async def start(config: CrawlRequest):
        job, _ = launch(config)
        return job.snapshot()

    @app.post('/crawl/sync', dependencies=[Depends(authenticate)])
    async def start_and_wait(config: CrawlRequest, wait: int = Query(120, ge=5, le=300),
                             max_chars: int | None = Query(None, ge=1000)):
        """One call for AI agents: waits for the crawl and returns the consolidated Markdown."""
        job, task = launch(config)
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=wait)
        except asyncio.TimeoutError:
            body = job.snapshot()
            body['message'] = f'Ainda em andamento após {wait} s. Consulte GET /crawl/{job.id} e depois GET /crawl/{job.id}/markdown.'
            return JSONResponse(body, status_code=202)
        text, omitted = job.markdown(max_chars)
        return dict(id=job.id, url=job.config.url, status=job.status, pages=job.processed,
                    errors=len(job.errors), skipped=job.skipped, warnings=job.warnings,
                    error_details=job.errors[-20:], sources=[d['url'] for d in job.documents],
                    truncated=bool(omitted), omitted_sources=omitted, markdown=text)

    @app.get('/crawl/{id}', dependencies=[Depends(authenticate)])
    def status(id: str):
        return get_job(id).snapshot()

    @app.get('/crawl/{id}/results', dependencies=[Depends(authenticate)])
    def results(id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=50)):
        job = get_job(id)
        docs = job.documents[offset:offset + limit]
        next_offset = offset + len(docs)
        return dict(id=id, status=job.status, documents=docs, total=len(job.documents),
                    next_offset=next_offset if next_offset < len(job.documents) else None)

    @app.get('/crawl/{id}/markdown', response_class=PlainTextResponse, dependencies=[Depends(authenticate)])
    def markdown(id: str, max_chars: int | None = Query(None, ge=1000)):
        job = get_job(id)
        if job.status not in ('completed', 'failed'):
            raise HTTPException(409, 'Aguarde o término da execução antes de obter o consolidado.')
        return PlainTextResponse(job.markdown(max_chars)[0], headers={'Content-Disposition': 'attachment; filename="crawl.md"', 'Cache-Control': 'no-store'})

    @app.middleware('http')
    async def no_cache(request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    return app
