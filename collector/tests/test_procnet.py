"""Модульные тесты разбора /proc/net (запускаются в CI)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from netmon import procnet  # noqa: E402
from netmon.sampler import Sampler  # noqa: E402

NET_DEV = """Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:  123456     100    0    0    0     0          0         0   123456     100    0    0    0     0       0          0
  eth0: 9876543    5000    2    1    0     0          0         0  1234567    4000    0    3    0     0       0          0
"""

TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:1F40 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1 1 0000000000000000 100 0 0 10 0
   1: 0100007F:1F40 0200A8C0:D431 01 00000000:00000000 00:00000000 00000000     0        0 2 1 0000000000000000 20 4 30 10 -1
"""

TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue
   0: 00000000000000000000000000000000:0050 00000000000000000000000000000000:0000 0A 00000000:00000000
   1: 0000000000000000FFFF00000100007F:0050 0000000000000000FFFF00000500000A:C350 01 00000000:00000000
"""


def test_parse_net_dev():
    data = procnet.parse_net_dev(NET_DEV)
    assert set(data) == {"lo", "eth0"}
    assert data["eth0"]["rx_bytes"] == 9876543
    assert data["eth0"]["rx_errs"] == 2
    assert data["eth0"]["tx_drop"] == 3


def test_parse_tcp_ipv4():
    socks = procnet.parse_sockets(TCP, "tcp")
    assert socks[0].state == "LISTEN" and socks[0].local_port == 8000
    assert socks[1].local_ip == "127.0.0.1"
    assert socks[1].remote_ip == "192.168.0.2"
    assert socks[1].remote_port == 0xD431
    assert socks[1].state == "ESTABLISHED"


def test_parse_tcp_ipv6_mapped():
    socks = procnet.parse_sockets(TCP6, "tcp6")
    assert socks[0].local_ip == "::" and socks[0].state == "LISTEN"
    assert socks[1].local_ip == "127.0.0.1"
    assert socks[1].remote_ip == "10.0.0.5"


def test_sampler_rates(tmp_path):
    (tmp_path / "dev").write_text(NET_DEV)
    (tmp_path / "tcp").write_text(TCP)
    s = Sampler(proc_net_dir=str(tmp_path), anomaly_bps=1000)
    s.sample()
    # увеличиваем счётчик eth0 на 1 МБ и снимаем второй замер
    (tmp_path / "dev").write_text(NET_DEV.replace("9876543", str(9876543 + 1_000_000)))
    snap = s.sample()
    assert snap["rates"]["eth0"]["rx_bytes"] > 0
    assert snap["anomaly"] is True
    assert snap["tcp_states"]["LISTEN"] == 1
    assert snap["listening_ports"] == [8000]
    assert snap["top_remote"] == [("192.168.0.2", 1)]


def test_sockets_from_all_netns(tmp_path):
    """Сокеты из пространств имён разных процессов собираются без дублей."""
    proc = tmp_path / "proc"
    for pid, tcp in (("1", TCP), ("2", TCP), ("3", TCP.replace(" 2 1 ", " 7 1 ").replace("0200A8C0", "0300A8C0"))):
        d = proc / pid / "net"
        d.mkdir(parents=True)
        (d / "dev").write_text(NET_DEV)
        (d / "tcp").write_text(tcp)
    s = Sampler(proc_net_dir=str(proc / "1" / "net"))
    snap = s.sample()
    assert s.scan_all_netns is True
    # процесс 2 дублирует процесс 1 (те же inode), процесс 3 добавляет соединение
    assert snap["tcp_states"]["ESTABLISHED"] == 2
    assert dict(snap["top_remote"]) == {"192.168.0.2": 1, "192.168.0.3": 1}
    assert snap["mode"] == "custom"
