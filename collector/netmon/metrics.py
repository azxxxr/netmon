"""Экспорт собранной статистики в формате Prometheus."""

from prometheus_client.core import (CounterMetricFamily, GaugeMetricFamily,
                                    InfoMetricFamily)


class NetworkCollector:
    """Пользовательский коллектор prometheus_client.

    При каждом запросе /metrics берёт последний снимок из Sampler
    и формирует метрики с префиксом netmon_.
    """

    def __init__(self, sampler, alerts_store):
        self.sampler = sampler
        self.alerts = alerts_store

    def collect(self):
        snap = self.sampler.get()

        yield InfoMetricFamily("netmon_source", "Источник статистики сети",
                               value={"path": self.sampler.proc_net_dir,
                                      "mode": self.sampler.mode})

        counters = {
            "receive_bytes": ("rx_bytes", "Принято байт"),
            "transmit_bytes": ("tx_bytes", "Отправлено байт"),
            "receive_packets": ("rx_packets", "Принято пакетов"),
            "transmit_packets": ("tx_packets", "Отправлено пакетов"),
            "receive_errors": ("rx_errs", "Ошибки приёма"),
            "transmit_errors": ("tx_errs", "Ошибки передачи"),
            "receive_drops": ("rx_drop", "Отброшено входящих пакетов"),
            "transmit_drops": ("tx_drop", "Отброшено исходящих пакетов"),
        }
        for suffix, (field, doc) in counters.items():
            m = CounterMetricFamily(f"netmon_interface_{suffix}", doc,
                                    labels=["interface"])
            for iface, data in snap["interfaces"].items():
                m.add_metric([iface], data[field])
            yield m

        rate = GaugeMetricFamily(
            "netmon_interface_throughput_bytes_per_second",
            "Скорость трафика, рассчитанная коллектором за последний интервал",
            labels=["interface", "direction"])
        for iface, r in snap["rates"].items():
            rate.add_metric([iface, "rx"], r["rx_bytes"])
            rate.add_metric([iface, "tx"], r["tx_bytes"])
        yield rate

        tcp = GaugeMetricFamily("netmon_tcp_connections",
                                "TCP-сокеты по состояниям", labels=["state"])
        for state, count in snap["tcp_states"].items():
            tcp.add_metric([state], count)
        yield tcp

        yield GaugeMetricFamily("netmon_udp_sockets", "Открытые UDP-сокеты",
                                value=snap["udp_sockets"])
        yield GaugeMetricFamily("netmon_listening_ports",
                                "Число TCP-портов в состоянии LISTEN",
                                value=len(snap["listening_ports"]))

        top = GaugeMetricFamily("netmon_remote_connections",
                                "Установленные соединения с удалённым адресом (топ)",
                                labels=["remote_ip"])
        for ip, count in snap["top_remote"]:
            top.add_metric([ip], count)
        yield top

        yield GaugeMetricFamily("netmon_traffic_anomaly",
                                "1, если суммарный трафик выше порога",
                                value=int(snap["anomaly"]))
        yield GaugeMetricFamily("netmon_anomaly_threshold_bytes_per_second",
                                "Порог аномального трафика",
                                value=self.sampler.anomaly_bps)
        yield CounterMetricFamily("netmon_sampler_errors",
                                  "Ошибки фонового опроса",
                                  value=self.sampler.errors)
        yield CounterMetricFamily("netmon_alerts_received",
                                  "Оповещения, полученные от Alertmanager",
                                  value=self.alerts.total)
