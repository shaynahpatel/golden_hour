FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=true

WORKDIR /app

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY golden_hour ./golden_hour
COPY eval ./eval

RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8080

CMD ["uvicorn", "golden_hour.agent_engine_app:web_app", "--host", "0.0.0.0", "--port", "8080"]
