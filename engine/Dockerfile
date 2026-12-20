# Official Playwright image: Chromium and its system libraries are preinstalled,
# so the build never downloads a browser. Keep its tag equal to `playwright` in requirements.txt.
FROM mcr.microsoft.com/playwright/python:v1.66.1-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
WORKDIR /app
# Build context is the engine/ folder (EasyPanel "Build path: /engine").
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r requirements.txt
COPY . /app/engine
USER pwuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/livez', timeout=4)" || exit 1
CMD ["python3", "-m", "uvicorn", "engine.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
