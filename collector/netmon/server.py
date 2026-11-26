"""HTTP-сервер коллектора.

Маршруты:
  GET  /               — веб-страница с графиком трафика в реальном времени
  GET  /metrics        — метрики для Prometheus
  GET  /health         — проверка работоспособности
  GET  /api/stats      — текущий снимок статистики (JSON)
  GET  /api/history    — история суммарной скорости (JSON)
  GET  /api/payload?mb=N — отдаёт N мегабайт данных (для генерации нагрузки)
  POST /alerts         — приём оповещений от Alertmanager (webhook)
  GET  /api/alerts     — последние полученные оповещения
"""

import collections
import json
import logging
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from .metrics import NetworkCollector
from .sampler import Sampler

log = logging.getLogger("netmon.server")
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
MAX_PAYLOAD_MB = 200


class AlertStore:
    """Хранит последние оповещения, присланные Alertmanager."""

    def __init__(self, size=50):
        self.items = collections.deque(maxlen=size)
        self.total = 0
        self._lock = threading.Lock()

    def add(self, payload):
        with self._lock:
            for alert in payload.get("alerts", []):
                self.total += 1
                self.items.appendleft({
                    "received": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "status": alert.get("status"),
                    "name": alert.get("labels", {}).get("alertname"),
                    "severity": alert.get("labels", {}).get("severity"),
                    "summary": alert.get("annotations", {}).get("summary"),
                })
                log.warning("Оповещение: %s [%s] %s",
                            alert.get("labels", {}).get("alertname"),
                            alert.get("status"),
                            alert.get("annotations", {}).get("summary"))

    def list(self):
        with self._lock:
            return list(self.items)


def make_handler(sampler, alerts):
    class Handler(BaseHTTPRequestHandler):
        server_version = "netmon-collector/1.0"

        def log_message(self, fmt, *args):       # тише стандартного вывода
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code=200):
            self._send(code, json.dumps(data, ensure_ascii=False))

        def do_GET(self):
            url = urlparse(self.path)
            path = url.path
            if path == "/metrics":
                self._send(200, generate_latest(REGISTRY), CONTENT_TYPE_LATEST)
            elif path == "/health":
                age = time.time() - sampler.get()["timestamp"]
                ok = age < sampler.interval * 10
                self._json({"status": "ok" if ok else "stale",
                            "mode": sampler.mode,
                            "last_sample_age_s": round(age, 2)},
                           200 if ok else 503)
            elif path == "/api/stats":
                self._json(sampler.get())
            elif path == "/api/history":
                self._json(sampler.get_history())
            elif path == "/api/alerts":
                self._json(alerts.list())
            elif path == "/api/payload":
                self._payload(parse_qs(url.query))
            elif path in ("/", "/index.html"):
                with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if urlparse(self.path).path != "/alerts":
                self._json({"error": "not found"}, 404)
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                alerts.add(json.loads(self.rfile.read(length) or b"{}"))
            except json.JSONDecodeError:
                self._json({"error": "bad json"}, 400)
                return
            self._json({"status": "accepted"})

        def _payload(self, query):
            """Отдаёт поток данных, чтобы создать заметный сетевой трафик."""
            try:
                mb = min(max(int(query.get("mb", ["1"])[0]), 1), MAX_PAYLOAD_MB)
            except ValueError:
                mb = 1
            chunk = os.urandom(1024 * 1024)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(mb * len(chunk)))
            self.end_headers()
            for _ in range(mb):
                self.wfile.write(chunk)

    return Handler


def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    sampler = Sampler(
        proc_net_dir=os.getenv("PROC_NET_DIR") or None,
        interval=float(os.getenv("SAMPLE_INTERVAL", "1")),
        anomaly_bps=float(os.getenv("ANOMALY_THRESHOLD_BPS", "5000000")),
        scan_all_netns=os.getenv("SCAN_ALL_NETNS", "1") == "1",
    )
    alerts = AlertStore()
    REGISTRY.register(NetworkCollector(sampler, alerts))
    sampler.start()

    port = int(os.getenv("PORT", "8000"))
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(sampler, alerts))
    httpd.daemon_threads = True

    def shutdown(*_):
        log.info("Остановка коллектора")
        sampler.stop()
        threading.Thread(target=httpd.shutdown).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    log.info("Коллектор слушает порт %d", port)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
