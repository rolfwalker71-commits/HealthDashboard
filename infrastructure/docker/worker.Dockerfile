# Wird ausschliesslich in GitHub Actions gebaut (linux/amd64). Build-Kontext: Repository-Wurzel.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY services/api/pyproject.toml ./
COPY services/api/health_api ./health_api
RUN pip install . && useradd --system --uid 10001 --no-create-home app
USER 10001
CMD ["arq", "health_api.worker.WorkerSettings"]
