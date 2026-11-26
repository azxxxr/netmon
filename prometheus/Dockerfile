FROM prom/prometheus:v2.55.1
COPY prometheus.yml alert.rules.yml /etc/prometheus/
# Проверка конфигурации на этапе сборки образа
RUN promtool check config /etc/prometheus/prometheus.yml
EXPOSE 9090
CMD ["--config.file=/etc/prometheus/prometheus.yml", \
     "--storage.tsdb.path=/prometheus", \
     "--storage.tsdb.retention.time=7d", \
     "--web.external-url=/prometheus/", \
     "--web.enable-lifecycle"]
