# ---------- Этап 1: тесты ----------
FROM python:3.12-slim AS test
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY netmon ./netmon
COPY tests ./tests
RUN python -m pytest -q tests

# ---------- Этап 2: итоговый образ ----------
FROM python:3.12-slim
LABEL org.opencontainers.image.title="netmon-collector" \
      org.opencontainers.image.description="Коллектор сетевой активности для Prometheus"
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=test /app/netmon ./netmon
ENV PYTHONUNBUFFERED=1 \
    PORT=8000 \
    SAMPLE_INTERVAL=1 \
    ANOMALY_THRESHOLD_BPS=5000000
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["python", "-m", "netmon.server"]
