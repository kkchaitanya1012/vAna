# Build from the repository root: docker build -f services/api/Dockerfile .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/services/api
COPY services/api/requirements.txt .
RUN pip install -r requirements.txt
COPY config /app/config
COPY services/api /app/services/api
RUN useradd --uid 10001 --no-create-home vana && mkdir -p /data && chown vana /data
USER vana
ENV DATABASE_URL=sqlite+aiosqlite:////data/vana.db AUDIO_DIR=/data/audio
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
