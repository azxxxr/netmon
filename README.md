# NetMon — система мониторинга сетевой активности в реальном времени

Курсовая работа по дисциплине «Настройка и администрирование сервисного программного обеспечения».
Автор: Чернышев Н. М., группа ИКБО-15-25, РТУ МИРЭА.

## Архитектура

```
                 ┌──────────── сеть netmon (bridge / overlay) ─────────────┐
 браузер ──:80──▶│ proxy (nginx, 2 реплики)                                │
                 │   ├── /               → grafana:3000                    │
                 │   ├── /prometheus/    → prometheus:9090                 │
                 │   ├── /alertmanager/  → alertmanager:9093               │
                 │   └── /collector/     → collector:8000                  │
                 │                                                         │
                 │ prometheus ──опрос каждые 5 с──▶ collector, node-exporter│
                 │      │                            grafana, alertmanager  │
                 │      └──оповещения──▶ alertmanager ──webhook──▶ collector │
                 │ traffic-gen ──запросы и нагрузка──▶ proxy                │
                 └─────────────────────────────────────────────────────────┘
 collector и node-exporter читают /proc узла (смонтирован как /host/proc)
```

| № | Контейнер | Образ | Назначение |
|---|-----------|-------|------------|
| 1 | collector | собственный (Python 3.12) | Сбор сетевой статистики из `/proc/1/net`: трафик по интерфейсам, пакеты, ошибки, TCP-соединения по состояниям, топ удалённых адресов. Метрики для Prometheus, веб-страница с графиком в реальном времени, приём оповещений |
| 2 | node-exporter | prom/node-exporter:v1.8.2 | Системные метрики узла (CPU, память) |
| 3 | prometheus | prom/prometheus:v2.55.1 + конфиг | Сбор и хранение метрик, правила оповещений |
| 4 | alertmanager | prom/alertmanager:v0.27.0 + конфиг | Группировка и доставка оповещений |
| 5 | grafana | grafana/grafana:11.3.0 + дашборд | Визуализация |
| 6 | proxy | nginx:1.27-alpine + конфиг | Единая точка входа, маршрутизация |
| 7 | traffic-gen | alpine:3.20 + curl | Генерация трафика для демонстрации |

## Требования

- macOS (Intel или Apple Silicon), Docker Desktop 4.x.
- В Docker Desktop → Settings → Resources выделить не меньше 4 ГБ памяти.
- Для Kubernetes: Settings → Kubernetes → **Enable Kubernetes**, тип кластера **kubeadm** (в нём кластер видит образы, собранные локально).
- Порты 80, 5001 и 30080 должны быть свободны.

## 1. Быстрый запуск (Docker Compose)

```bash
docker compose up -d --build
./scripts/smoke-test.sh            # проверка
```

Остановка: `docker compose down` (с удалением данных: `docker compose down -v`).

## 2. Кластер Docker Swarm

```bash
docker compose down                # освободить порт 80, если был запущен Compose
./scripts/swarm-up.sh              # init → registry → build → push → stack deploy
./scripts/smoke-test.sh
docker stack services netmon       # список сервисов и реплик
docker stack ps netmon             # задачи (контейнеры) кластера
```

Удаление: `./scripts/swarm-down.sh`.

Демонстрация отказоустойчивости:

```bash
docker ps --filter name=netmon_proxy     # две реплики прокси
docker rm -f <id одной из реплик>        # «уронить» реплику
docker stack ps netmon --filter name=netmon_proxy   # Swarm поднял новую
```

## 3. Kubernetes (Docker Desktop)

```bash
./scripts/k8s-up.sh
./scripts/smoke-test.sh http://localhost:30080
kubectl -n netmon get pods,svc
```

Удаление: `./scripts/k8s-down.sh`.

Демонстрация самовосстановления: `kubectl -n netmon delete pod -l app=proxy --wait=false` и сразу `kubectl -n netmon get pods -w`.

## 4. CI/CD (GitHub Actions)

1. Создайте репозиторий на GitHub и отправьте проект:
   ```bash
   git init && git add -A && git commit -m "NetMon: первая версия"
   git branch -M main
   git remote add origin git@github.com:<логин>/netmon.git
   git push -u origin main
   ```
2. Пайплайн `.github/workflows/ci-cd.yml` запустится автоматически. Этапы: тесты → деплой и проверка в Compose, Swarm и Kubernetes (kind) → публикация образов.
3. Для публикации в Docker Hub добавьте секреты `DOCKERHUB_USERNAME` и `DOCKERHUB_TOKEN` (Settings → Secrets and variables → Actions). Без них этап публикации пропускается, остальные проходят.

## Адреса

| Адрес | Что открывается |
|-------|-----------------|
| http://localhost/ | Grafana, дашборд «NetMon». Вход: `admin` / `netmon`, просмотр без входа |
| http://localhost/collector/ | Страница коллектора с графиком в реальном времени |
| http://localhost/collector/metrics | Метрики в формате Prometheus |
| http://localhost/prometheus/ | Prometheus (Status → Targets, Alerts) |
| http://localhost/alertmanager/ | Alertmanager |

В Kubernetes вместо `localhost` используйте `localhost:30080`.

## Демонстрация оповещения

```bash
./scripts/burst.sh http://localhost 60
```

Через 20–40 секунд в Prometheus (Alerts) правило `HighNetworkTraffic` перейдёт в состояние FIRING. Alertmanager передаст оповещение в коллектор, и оно появится на странице `/collector/` и на дашборде («Активные оповещения»). После окончания нагрузки придёт оповещение со статусом resolved.

Второй сценарий — недоступность сервиса: `docker compose stop node-exporter`, через ~20 с сработает `ServiceDown`.

## Ограничение macOS

Docker Desktop запускает контейнеры внутри легковесной виртуальной машины Linux. Коллектор и node-exporter видят сетевые интерфейсы этой машины (`eth0`, `docker0`, `veth*`, мосты), а не интерфейсы macOS. Поэтому на графиках виден трафик между контейнерами и трафик, проходящий через Docker (запросы из браузера, `burst.sh`). На Linux-сервере те же контейнеры без изменений показывают сеть всего сервера.

## Скриншоты для отчёта (глава 3)

1. `docker compose build` — успешная сборка образов (вывод терминала).
2. Docker Desktop → Containers — 7 запущенных контейнеров.
3. `./scripts/swarm-up.sh` — вывод с `docker node ls` и `docker stack services netmon` (видны 2/2 у proxy и `global` у node-exporter).
4. `docker network inspect netmon_netmon` — overlay-сеть и подключённые контейнеры.
5. Демонстрация отказоустойчивости в Swarm (удалили реплику — появилась новая).
6. Prometheus → Status → Targets — все 5 целей UP.
7. Дашборд Grafana в обычном режиме.
8. Дашборд Grafana во время `burst.sh` — всплеск на графике.
9. Prometheus → Alerts — `HighNetworkTraffic` в состоянии FIRING.
10. Страница `/collector/` с графиком и полученными оповещениями.
11. `./scripts/smoke-test.sh` — все проверки пройдены.
12. `kubectl -n netmon get pods,svc` — поды в Kubernetes.
13. GitHub → Actions — успешный запуск пайплайна (все этапы зелёные).
14. Docker Hub — опубликованные образы (если настроены секреты).

## Структура проекта

```
netmon/
├── collector/              # собственный коллектор (Python)
│   ├── netmon/
│   │   ├── procnet.py      # разбор /proc/net/dev, tcp, udp
│   │   ├── sampler.py      # фоновый опрос, расчёт скоростей
│   │   ├── metrics.py      # экспорт метрик Prometheus
│   │   ├── server.py       # HTTP-сервер и API
│   │   └── static/index.html
│   ├── tests/              # модульные тесты (pytest)
│   └── Dockerfile          # многоэтапная сборка: тесты → образ
├── prometheus/             # prometheus.yml, alert.rules.yml, Dockerfile
├── alertmanager/           # alertmanager.yml, Dockerfile
├── grafana/                # provisioning, дашборд, Dockerfile
├── proxy/                  # шаблон конфигурации nginx, Dockerfile
├── traffic-gen/            # генератор нагрузки
├── k8s/                    # манифесты Kubernetes + kustomization
├── scripts/                # swarm-up/down, k8s-up/down, smoke-test, burst
├── .github/workflows/      # CI/CD
└── docker-compose.yml      # Compose и Swarm
```
