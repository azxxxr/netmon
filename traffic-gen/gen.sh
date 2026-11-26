#!/bin/sh
# Генератор сетевой нагрузки для демонстрации мониторинга.
#   BASE_URL      — адрес прокси (по умолчанию http://proxy)
#   INTERVAL      — пауза между циклами, с
#   PAYLOAD_MB    — объём данных, скачиваемых за цикл (фоновый трафик)
#   BURST_EVERY   — каждый N-й цикл делать всплеск (0 — не делать)
#   BURST_MB      — объём данных во время всплеска
BASE_URL=${BASE_URL:-http://proxy}
INTERVAL=${INTERVAL:-2}
PAYLOAD_MB=${PAYLOAD_MB:-1}
BURST_EVERY=${BURST_EVERY:-0}
BURST_MB=${BURST_MB:-100}

echo "traffic-gen: цель $BASE_URL, интервал ${INTERVAL}s, фон ${PAYLOAD_MB} МБ"
i=0
while true; do
  i=$((i + 1))
  for path in /nginx-health /collector/health /prometheus/-/healthy /alertmanager/-/healthy /api/health; do
    curl -s -o /dev/null -m 5 -w "%{http_code} $path\n" "$BASE_URL$path"
  done
  curl -s -o /dev/null -m 30 "$BASE_URL/collector/api/payload?mb=$PAYLOAD_MB"
  if [ "$BURST_EVERY" -gt 0 ] && [ $((i % BURST_EVERY)) -eq 0 ]; then
    echo "всплеск: ${BURST_MB} МБ"
    curl -s -o /dev/null -m 120 "$BASE_URL/collector/api/payload?mb=$BURST_MB"
  fi
  sleep "$INTERVAL"
done
