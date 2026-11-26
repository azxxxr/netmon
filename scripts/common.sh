# Общие переменные для скриптов
export REGISTRY=${REGISTRY:-localhost:5001}
export TAG=${TAG:-1.0}
export STACK=${STACK:-netmon}
SERVICES="collector prometheus alertmanager grafana proxy traffic-gen"
cd "$(dirname "$0")/.." || exit 1
