FROM nginx:1.27-alpine
# Шаблон обрабатывается envsubst при старте контейнера
COPY templates /etc/nginx/templates
# Адреса сервисов по умолчанию (Docker Compose / Swarm).
# В Kubernetes переопределяются полными DNS-именами.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    GRAFANA_UPSTREAM=grafana:3000 \
    PROMETHEUS_UPSTREAM=prometheus:9090 \
    ALERTMANAGER_UPSTREAM=alertmanager:9093 \
    COLLECTOR_UPSTREAM=collector:8000
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -qO- http://127.0.0.1/nginx-health || exit 1
