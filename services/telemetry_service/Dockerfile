FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY services/telemetry_service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --requirement /app/requirements.txt
COPY services/telemetry_service /app/services/telemetry_service
COPY data/geodesy /app/data/geodesy
COPY backend/geodesy /app/backend/geodesy
RUN useradd --create-home --uid 10001 tsm && mkdir -p /var/lib/tsm/telemetry && chown -R tsm:tsm /var/lib/tsm
USER tsm
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
CMD ["uvicorn", "services.telemetry_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]
