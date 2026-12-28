"""Publiczny interfejs modułu common."""

from goatcash.common._impl.version import package_version
from goatcash.common._impl.watchdog import SocketWatchdog, shutdown_socket

__all__ = ["SocketWatchdog", "package_version", "shutdown_socket"]
