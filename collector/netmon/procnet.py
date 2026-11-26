"""Разбор сетевой статистики ядра Linux из файловой системы /proc.

Модуль не зависит от сторонних библиотек: он читает файлы
/proc/<pid>/net/dev, /proc/<pid>/net/tcp(6), /proc/<pid>/net/udp(6)
и превращает их в структуры Python.
"""

import ipaddress
import socket
import struct
from dataclasses import dataclass

# Коды состояний TCP-сокета в /proc/net/tcp (include/net/tcp_states.h)
TCP_STATES = {
    "01": "ESTABLISHED",
    "02": "SYN_SENT",
    "03": "SYN_RECV",
    "04": "FIN_WAIT1",
    "05": "FIN_WAIT2",
    "06": "TIME_WAIT",
    "07": "CLOSE",
    "08": "CLOSE_WAIT",
    "09": "LAST_ACK",
    "0A": "LISTEN",
    "0B": "CLOSING",
    "0C": "NEW_SYN_RECV",
}

# Порядок полей в /proc/net/dev после имени интерфейса
NET_DEV_FIELDS = (
    "rx_bytes", "rx_packets", "rx_errs", "rx_drop",
    "rx_fifo", "rx_frame", "rx_compressed", "rx_multicast",
    "tx_bytes", "tx_packets", "tx_errs", "tx_drop",
    "tx_fifo", "tx_colls", "tx_carrier", "tx_compressed",
)


@dataclass(frozen=True)
class Socket:
    proto: str          # tcp, tcp6, udp, udp6
    local_ip: str
    local_port: int
    remote_ip: str
    remote_port: int
    state: str
    inode: str = "0"    # номер сокета в ядре, уникален в пределах узла


def parse_net_dev(text: str) -> dict:
    """Возвращает {интерфейс: {поле: значение}} из содержимого /proc/net/dev."""
    result = {}
    for line in text.splitlines()[2:]:          # первые две строки — заголовок
        if ":" not in line:
            continue
        name, data = line.split(":", 1)
        values = data.split()
        if len(values) < len(NET_DEV_FIELDS):
            continue
        result[name.strip()] = {
            field: int(value) for field, value in zip(NET_DEV_FIELDS, values)
        }
    return result


def _decode_address(hex_addr: str) -> tuple:
    """Декодирует адрес вида '0100007F:1F90' в ('127.0.0.1', 8080).

    Ядро записывает IP-адрес в порядке байтов хоста (little-endian)
    по 32-битным словам, а порт — в шестнадцатеричном виде.
    """
    ip_hex, port_hex = hex_addr.split(":")
    raw = bytes.fromhex(ip_hex)
    # переставляем байты внутри каждого 32-битного слова
    words = struct.unpack("<" + "I" * (len(raw) // 4), raw)
    packed = struct.pack(">" + "I" * len(words), *words)
    if len(packed) == 4:
        ip = socket.inet_ntop(socket.AF_INET, packed)
    else:
        ip = socket.inet_ntop(socket.AF_INET6, packed)
        mapped = ipaddress.IPv6Address(ip).ipv4_mapped
        if mapped:                               # ::ffff:10.0.0.1 -> 10.0.0.1
            ip = str(mapped)
    return ip, int(port_hex, 16)


def parse_sockets(text: str, proto: str) -> list:
    """Разбирает /proc/net/{tcp,tcp6,udp,udp6} в список Socket."""
    sockets = []
    for line in text.splitlines()[1:]:          # первая строка — заголовок
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            local_ip, local_port = _decode_address(parts[1])
            remote_ip, remote_port = _decode_address(parts[2])
        except (ValueError, struct.error):
            continue
        if proto.startswith("tcp"):
            state = TCP_STATES.get(parts[3].upper(), "UNKNOWN")
        else:
            state = "OPEN"
        inode = parts[9] if len(parts) > 9 else "0"
        sockets.append(Socket(proto, local_ip, local_port,
                              remote_ip, remote_port, state, inode))
    return sockets


def is_unspecified(ip: str) -> bool:
    """True для адресов 0.0.0.0 и ::, которые не являются реальным узлом."""
    try:
        return ipaddress.ip_address(ip).is_unspecified
    except ValueError:
        return True
