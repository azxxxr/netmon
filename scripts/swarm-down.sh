#!/usr/bin/env bash
# Удаление стека NetMon из Swarm (тома с данными сохраняются)
set -euo pipefail
source "$(dirname "$0")/common.sh"
docker stack rm "$STACK"
echo "Стек удалён. Выйти из режима Swarm: docker swarm leave --force"
