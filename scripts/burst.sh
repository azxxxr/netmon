#!/usr/bin/env bash
# Создаёт всплеск сетевого трафика, чтобы сработало оповещение HighNetworkTraffic.
# Использование: ./scripts/burst.sh [BASE_URL] [секунды]
BASE=${1:-http://localhost}
DURATION=${2:-60}
echo "Генерация трафика через $BASE в течение $DURATION с..."
end=$((SECONDS + DURATION))
while [ $SECONDS -lt $end ]; do
  for i in 1 2 3 4; do
    curl -s -o /dev/null "$BASE/collector/api/payload?mb=100" &
  done
  wait
done
echo "Готово. Оповещение появится в Grafana и на http://localhost/collector/"
