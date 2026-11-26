#!/usr/bin/env bash
# Развёртывание NetMon в кластере Docker Swarm
set -euo pipefail
source "$(dirname "$0")/common.sh"

echo "==> 1. Инициализация Swarm"
if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]; then
  # Обычно Docker сам выбирает адрес узла. Если у машины несколько адресов
  # (например, Docker Desktop на macOS), указываем 127.0.0.1 явно.
  docker swarm init 2>/dev/null || docker swarm init --advertise-addr 127.0.0.1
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

echo "==> 6. Ожидание запуска всех реплик (до 180 с)"
for i in $(seq 1 36); do
  # строки вида "1/1", "2/2": считаем сервисы, где запущено меньше, чем нужно
  pending=$(docker stack services "$STACK" --format '{{.Replicas}}' \
    | awk -F'[/ ]' '$1 != $2' | wc -l | tr -d ' ')
  [ "$pending" -eq 0 ] && break
  sleep 5
done
docker stack services "$STACK"
if [ "$pending" -ne 0 ]; then
  echo "ВНИМАНИЕ: не все реплики запущены, задачи стека:"
  docker stack ps "$STACK" --no-trunc
fi
echo
echo "Готово. Откройте http://localhost (Grafana), http://localhost/collector/"
echo "Проверка: ./scripts/smoke-test.sh http://localhost"
