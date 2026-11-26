#!/usr/bin/env bash
# Проверка работоспособности развёрнутой системы.
# Использование: ./scripts/smoke-test.sh [BASE_URL]   (по умолчанию http://localhost)
set -uo pipefail
BASE=${1:-http://localhost}
TIMEOUT=${TIMEOUT:-180}
fail=0

wait_for() {          # wait_for <путь> — ждёт ответа 200
  local path=$1 start=$SECONDS code
  while true; do
    code=$(curl -s -o /dev/null -m 5 -w "%{http_code}" "$BASE$path")
    if [ "$code" = "200" ]; then echo "  [OK]   $path"; return 0; fi
    if [ $((SECONDS - start)) -ge "$TIMEOUT" ]; then
      echo "  [FAIL] $path (код $code)"; fail=1; return 1
    fi
    sleep 3
  done
}

echo "==> Проверка доступности сервисов через proxy ($BASE)"
wait_for /nginx-health
wait_for /collector/health
wait_for /prometheus/-/ready
wait_for /alertmanager/-/ready
wait_for /api/health                 # Grafana

echo "==> Проверка метрик коллектора"
metrics=$(curl -s -m 10 "$BASE/collector/metrics")
if echo "$metrics" | grep -q '^netmon_interface_receive_bytes_total'; then
  echo "  [OK]   метрики netmon_* отдаются"
else
  echo "  [FAIL] метрики коллектора не найдены"; fail=1
fi
if echo "$metrics" | grep -q 'mode="host"'; then
  echo "  [OK]   коллектор читает сетевую статистику узла (режим host)"
else
  echo "  [WARN] коллектор видит только сеть своего контейнера: $(echo "$metrics" | grep '^netmon_source_info')"
fi

echo "==> Проверка целей Prometheus (все должны быть up)"
start=$SECONDS
while true; do
  targets=$(curl -s -m 10 "$BASE/prometheus/api/v1/targets")
  up=$(echo "$targets" | grep -o '"health":"up"' | wc -l | tr -d ' ')
  bad=$(echo "$targets" | grep -oE '"health":"(down|unknown)"' | wc -l | tr -d ' ')
  if [ "$up" -ge 5 ] && [ "$bad" -eq 0 ]; then
    echo "  [OK]   целей в состоянии up: $up"; break
  fi
  if [ $((SECONDS - start)) -ge "$TIMEOUT" ]; then
    echo "  [FAIL] up=$up, down/unknown=$bad"; fail=1; break
  fi
  sleep 5
done

if [ $fail -eq 0 ]; then echo "==> Все проверки пройдены"; else echo "==> Есть ошибки"; fi
exit $fail
