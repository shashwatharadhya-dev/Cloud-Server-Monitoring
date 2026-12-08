import os
import platform
import socket
import threading
import time
from collections import deque
from datetime import datetime, timezone

import psutil


def _utc_timestamp():
    return datetime.now(timezone.utc).isoformat()


def _disk_path():
    """Choose the filesystem containing the backend's working directory."""
    root = os.path.abspath(os.sep)
    working_directory = os.path.abspath(os.getcwd())
    try:
        partitions = psutil.disk_partitions(all=False)
    except (OSError, RuntimeError):
        partitions = []

    matching = []
    for partition in partitions:
        mountpoint = os.path.abspath(partition.mountpoint)
        try:
            if os.path.commonpath([working_directory, mountpoint]) == mountpoint:
                matching.append(mountpoint)
        except ValueError:
            continue
    if matching:
        return max(matching, key=len)
    return root if os.path.exists(root) else working_directory


class ServerMonitor:
    def __init__(self, thresholds, history_limit=60):
        self.thresholds = thresholds
        self._lock = threading.Lock()
        self._history = deque(maxlen=max(1, history_limit))
        self._last_network = psutil.net_io_counters()
        self._last_network_time = time.monotonic()
        self._disk_path = _disk_path()
        psutil.cpu_percent(interval=None)

    def get_metrics(self):
        with self._lock:
            now = time.monotonic()
            network = psutil.net_io_counters()
            elapsed = max(now - self._last_network_time, 0.001)
            upload_speed = max(network.bytes_sent - self._last_network.bytes_sent, 0) / elapsed
            download_speed = max(network.bytes_recv - self._last_network.bytes_recv, 0) / elapsed
            self._last_network = network
            self._last_network_time = now

            memory = psutil.virtual_memory()
            disk = psutil.disk_usage(self._disk_path)
            cpu_percent = psutil.cpu_percent(interval=None)
            uptime_seconds = max(time.time() - psutil.boot_time(), 0)

            metrics = {
                "timestamp": _utc_timestamp(),
                "cpu": {"percent": cpu_percent},
                "memory": {
                    "percent": memory.percent,
                    "total_bytes": memory.total,
                    "available_bytes": memory.available,
                    "used_bytes": memory.used,
                },
                "disk": {
                    "path": self._disk_path,
                    "percent": disk.percent,
                    "total_bytes": disk.total,
                    "used_bytes": disk.used,
                    "free_bytes": disk.free,
                },
                "network": {
                    "upload_bytes_per_sec": upload_speed,
                    "download_bytes_per_sec": download_speed,
                    "bytes_sent": network.bytes_sent,
                    "bytes_received": network.bytes_recv,
                },
                "uptime_seconds": uptime_seconds,
                "health": self._health_status(cpu_percent, memory.percent, disk.percent),
            }
            self._history.append(
                {
                    "timestamp": metrics["timestamp"],
                    "cpu_percent": cpu_percent,
                    "memory_percent": memory.percent,
                    "upload_bytes_per_sec": upload_speed,
                    "download_bytes_per_sec": download_speed,
                }
            )
            return metrics

    def get_system_info(self):
        return {
            "hostname": socket.gethostname(),
            "operating_system": platform.system(),
            "os_release": platform.release(),
            "os_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor() or "Not reported by operating system",
            "python_version": platform.python_version(),
            "boot_time": datetime.fromtimestamp(
                psutil.boot_time(), tz=timezone.utc
            ).isoformat(),
            "disk_path": self._disk_path,
        }

    def get_history(self):
        with self._lock:
            return list(self._history)

    def set_thresholds(self, thresholds):
        with self._lock:
            self.thresholds = dict(thresholds)

    def get_health(self):
        metrics = self.get_metrics()
        return {
            "online": True,
            "status": metrics["health"]["status"],
            "checked_at": metrics["timestamp"],
            "alerts": metrics["health"]["alerts"],
        }

    def _health_status(self, cpu_percent, memory_percent, disk_percent):
        readings = {
            "cpu": ("CPU", cpu_percent),
            "memory": ("RAM", memory_percent),
            "disk": ("Disk", disk_percent),
        }
        alerts = [
            {
                "metric": label,
                "value": round(value, 1),
                "threshold": self.thresholds[key],
                "message": "{} usage is {:.1f}% (threshold: {:.0f}%).".format(
                    label, value, self.thresholds[key]
                ),
            }
            for key, (label, value) in readings.items()
            if value >= self.thresholds[key]
        ]
        return {
            "status": "degraded" if alerts else "healthy",
            "alerts": alerts,
            "thresholds": self.thresholds,
        }
