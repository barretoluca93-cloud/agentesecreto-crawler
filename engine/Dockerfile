FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
WORKDIR /app
# Build context is the engine/ folder (EasyPanel "Build path: /engine").
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium && chmod -R a+rX /opt/browsers
COPY . /app/engine
RUN useradd --create-home crawler
USER crawler
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/livez', timeout=4)" || exit 1
CMD ["uvicorn", "engine.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
