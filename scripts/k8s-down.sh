#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
kubectl delete -k k8s/ --ignore-not-found
