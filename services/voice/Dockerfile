# Build from the repository root: docker build -f services/voice/Dockerfile .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/services/voice
COPY sdk/pipecat /app/sdk/pipecat
COPY services/voice/requirements.txt .
RUN pip install -r requirements.txt
COPY config /app/config
COPY services/voice /app/services/voice
RUN useradd --uid 10001 --create-home vana
USER vana
EXPOSE 8100
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8100"]
