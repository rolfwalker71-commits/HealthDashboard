# Wird ausschliesslich in GitHub Actions gebaut (linux/amd64). Build-Kontext: Repository-Wurzel.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY services/api/pyproject.toml ./
COPY services/api/health_api ./health_api
RUN pip install . && useradd --system --uid 10001 --no-create-home app
COPY services/api/alembic ./alembic
COPY services/api/alembic.ini ./
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"
CMD ["uvicorn", "health_api.asgi:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
