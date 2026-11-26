FROM grafana/grafana:11.3.0
COPY provisioning /etc/grafana/provisioning
# Дашборды кладём в /etc/grafana, а не в /var/lib/grafana: на /var/lib/grafana
# подключён том с данными, который перекрыл бы новую версию файла из образа
COPY dashboards /etc/grafana/dashboards
ENV GF_SECURITY_ADMIN_USER=admin \
    GF_AUTH_ANONYMOUS_ENABLED=true \
    GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer \
    GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH=/etc/grafana/dashboards/netmon.json \
    GF_USERS_DEFAULT_LANGUAGE=ru-RU \
    GF_ANALYTICS_REPORTING_ENABLED=false \
    GF_ANALYTICS_CHECK_FOR_UPDATES=false
EXPOSE 3000
