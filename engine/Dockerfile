FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
WORKDIR /app
COPY engine/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium && chmod -R a+rX /opt/browsers
COPY engine /app/engine
RUN useradd --create-home crawler
USER crawler
EXPOSE 8000
CMD ["uvicorn", "engine.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
