#!/usr/bin/env bash
# Развёртывание NetMon в кластере Docker Swarm
set -euo pipefail
source "$(dirname "$0")/common.sh"

echo "==> 1. Инициализация Swarm"
if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]; then
  docker swarm init --advertise-addr 127.0.0.1
fi
docker node ls

echo "==> 2. Локальный реестр образов (Docker Registry) на порту 5001"
if ! docker ps --format '{{.Names}}' | grep -q '^registry$'; then
  docker run -d -p 5001:5000 --restart=always --name registry registry:2
fi

echo "==> 3. Сборка образов"
docker compose build

echo "==> 4. Публикация образов в реестр"
for s in $SERVICES; do
  docker push "$REGISTRY/netmon-$s:$TAG"
done

echo "==> 5. Деплой стека $STACK"
NETWORK_DRIVER=overlay PROXY_REPLICAS=2 docker stack deploy -c docker-compose.yml "$STACK"

echo "==> 6. Сервисы стека"
sleep 5
docker stack services "$STACK"
echo
echo "Готово. Откройте http://localhost (Grafana), http://localhost/collector/"
echo "Проверка: ./scripts/smoke-test.sh http://localhost"
