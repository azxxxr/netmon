#!/usr/bin/env bash
# Развёртывание NetMon в Kubernetes (Docker Desktop)
set -euo pipefail
source "$(dirname "$0")/common.sh"

kubectl config use-context docker-desktop >/dev/null 2>&1 || true
kubectl cluster-info

echo "==> Сборка образов (кластер Docker Desktop видит локальные образы)"
docker compose build

echo "==> Применение манифестов"
kubectl apply -k k8s/

echo "==> Ожидание готовности"
for d in collector alertmanager prometheus grafana proxy traffic-gen; do
  kubectl -n netmon rollout status deployment/$d --timeout=180s
done
kubectl -n netmon rollout status daemonset/node-exporter --timeout=120s
kubectl -n netmon get pods,svc -o wide
echo
echo "Готово. Откройте http://localhost:30080"
echo "Проверка: ./scripts/smoke-test.sh http://localhost:30080"
