"""Фоновый опрос сетевой статистики и расчёт скоростей в реальном времени."""

import collections
import logging
import os
import threading
import time
from collections import Counter

from . import procnet

log = logging.getLogger("netmon.sampler")


class Sampler:
    """Раз в `interval` секунд читает /proc и считает скорость трафика.

    proc_net_dir — каталог с файлами dev, tcp, udp и т.д.
    По умолчанию берётся сетевое пространство процесса с PID 1
    смонтированного /proc хоста (/host/proc/1/net), то есть сеть
    всей машины, а не только контейнера. Если он недоступен —
    используется собственный /proc/net контейнера.
    """

    def __init__(self, proc_net_dir=None, interval=1.0, history=300,
                 anomaly_bps=5_000_000, top_n=10, scan_all_netns=True):
        self.interval = interval
        self.anomaly_bps = anomaly_bps
        self.top_n = top_n
        self.proc_net_dir, self.mode = self._choose_dir(proc_net_dir)
        # корень /proc узла: /host/proc/1/net -> /host/proc
        self.proc_root = (self.proc_net_dir[:-len("/1/net")]
                          if self.proc_net_dir.endswith("/1/net") else None)
        self.scan_all_netns = scan_all_netns and self.proc_root is not None
        self.history = collections.deque(maxlen=history)
        self._lock = threading.Lock()
        self._prev = None                    # (время, счётчики интерфейсов)
        self.snapshot = self._empty_snapshot()
        self._stop = threading.Event()
        self._thread = None
        self.errors = 0

    # ---------- выбор источника данных ----------
    @staticmethod
    def _choose_dir(preferred):
        candidates = [preferred] if preferred else []
        candidates += ["/host/proc/1/net", "/proc/net"]
        for path in candidates:
            try:
                with open(os.path.join(path, "dev")) as f:
                    f.read(1)
                mode = "host" if path.startswith("/host") else "container"
                if preferred and path == preferred:
                    mode = "custom"
                log.info("Источник статистики: %s (режим %s)", path, mode)
                return path, mode
            except OSError:
                continue
        raise RuntimeError("Не найден ни один каталог со статистикой сети")

    def _read(self, name):
        try:
            with open(os.path.join(self.proc_net_dir, name)) as f:
                return f.read()
        except OSError:
            return ""                            # например, нет IPv6

    def _read_sockets(self):
        """Сокеты TCP/UDP узла.

        Сетевая статистика привязана к сетевому пространству имён, а у каждого
        контейнера оно своё. Поэтому в режиме host перебираются все процессы
        узла, читаются их таблицы сокетов, а дубли (процессы одного
        пространства) отбрасываются по номеру сокета (inode).
        """
        dirs = [self.proc_net_dir]
        if self.scan_all_netns:
            seen_ns = set()
            dirs = []
            for pid in os.listdir(self.proc_root):
                if not pid.isdigit():
                    continue
                try:   # одно пространство имён читаем один раз
                    ns = os.readlink(os.path.join(self.proc_root, pid, "ns", "net"))
                except OSError:
                    ns = None
                if ns is not None:
                    if ns in seen_ns:
                        continue
                    seen_ns.add(ns)
                dirs.append(os.path.join(self.proc_root, pid, "net"))
        sockets, seen = [], set()
        for d in dirs:
            for proto in ("tcp", "tcp6", "udp", "udp6"):
                try:
                    with open(os.path.join(d, proto)) as f:
                        text = f.read()
                except OSError:
                    continue
                for sock in procnet.parse_sockets(text, proto):
                    key = sock.inode if sock.inode != "0" else (
                        sock.proto, sock.local_ip, sock.local_port,
                        sock.remote_ip, sock.remote_port, sock.state)
                    if key in seen:
                        continue
                    seen.add(key)
                    sockets.append(sock)
        return sockets

    @staticmethod
    def _empty_snapshot():
        return {
            "timestamp": 0.0, "mode": "", "all_netns": False, "interfaces": {}, "rates": {},
            "tcp_states": {}, "udp_sockets": 0, "listening_ports": [],
            "top_remote": [], "total_rx_bps": 0.0, "total_tx_bps": 0.0,
            "anomaly": False,
        }

    # ---------- один шаг опроса ----------
    def sample(self):
        now = time.time()
        interfaces = procnet.parse_net_dev(self._read("dev"))

        sockets = self._read_sockets()

        tcp = [s for s in sockets if s.proto.startswith("tcp")]
        udp = [s for s in sockets if s.proto.startswith("udp")]
        tcp_states = Counter(s.state for s in tcp)
        listening = sorted({s.local_port for s in tcp if s.state == "LISTEN"})
        remote = Counter(
            s.remote_ip for s in tcp
            if s.state == "ESTABLISHED" and not procnet.is_unspecified(s.remote_ip)
        )

        rates = {}
        if self._prev:
            prev_time, prev_ifaces = self._prev
            dt = max(now - prev_time, 1e-6)
            for name, cur in interfaces.items():
                old = prev_ifaces.get(name)
                if not old:
                    continue
                rates[name] = {
                    key: max(cur[key] - old[key], 0) / dt
                    for key in ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets")
                }
        self._prev = (now, interfaces)

        # loopback не учитываем в суммарной скорости
        total_rx = sum(r["rx_bytes"] for n, r in rates.items() if n != "lo")
        total_tx = sum(r["tx_bytes"] for n, r in rates.items() if n != "lo")

        snapshot = {
            "timestamp": now,
            "mode": self.mode,
            "all_netns": self.scan_all_netns,
            "interfaces": interfaces,
            "rates": rates,
            "tcp_states": dict(tcp_states),
            "udp_sockets": len(udp),
            "listening_ports": listening,
            "top_remote": remote.most_common(self.top_n),
            "total_rx_bps": total_rx,
            "total_tx_bps": total_tx,
            "anomaly": (total_rx + total_tx) > self.anomaly_bps,
        }
        with self._lock:
            self.snapshot = snapshot
            self.history.append({"t": round(now, 3),
                                 "rx": round(total_rx, 1),
                                 "tx": round(total_tx, 1)})
        return snapshot

    def get(self):
        with self._lock:
            return self.snapshot

    def get_history(self):
        with self._lock:
            return list(self.history)

    # ---------- фоновый поток ----------
    def _loop(self):
        # первый замер уже сделан в start(), поэтому сначала ждём
        while not self._stop.wait(self.interval):
            try:
                self.sample()
            except Exception:                    # опрос не должен падать
                self.errors += 1
                log.exception("Ошибка при опросе статистики")

    def start(self):
        self.sample()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
