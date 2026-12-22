"""Toxiproxy w testach degradacji (E15-6, bramka G15): serwer z `make tools` i klient API.

`ToxiproxyServer` uruchamia `toxiproxy-server` (Shopify, przypięta wersja z sumą SHA-256
w `scripts/ci/install-tools.sh`) na pętli zwrotnej; `Proxy` steruje jednym pośrednikiem:
włączenie i wyłączenie (odmowa połączenia), toksyny `latency`, `timeout` (pakiety giną,
połączenie wisi), `reset_peer` (zerwanie) i `bandwidth`.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[4]  # katalog repozytorium


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def binary() -> str | None:
    """`toxiproxy-server` z `.tools/bin` (make tools) albo z PATH."""
    local = ROOT / ".tools" / "bin" / "toxiproxy-server"
    if local.exists():
        return str(local)
    return shutil.which("toxiproxy-server")


class Proxy:
    def __init__(self, api: httpx.Client, name: str, listen_port: int) -> None:
        self._api = api
        self.name = name
        self.port = listen_port

    def enable(self, enabled: bool = True) -> None:
        r = self._api.post(f"/proxies/{self.name}", json={"enabled": enabled})
        r.raise_for_status()

    def toxic(self, kind: str, stream: str = "downstream", **attributes: Any) -> None:
        body = {
            "name": f"{kind}_{stream}",
            "type": kind,
            "stream": stream,
            "attributes": attributes,
        }
        self._api.post(f"/proxies/{self.name}/toxics", json=body).raise_for_status()

    def clear(self) -> None:
        """Bez toksyn i włączony: stan wyjściowy."""
        for t in self._api.get(f"/proxies/{self.name}/toxics").json():
            self._api.delete(f"/proxies/{self.name}/toxics/{t['name']}").raise_for_status()
        self.enable(True)


class ToxiproxyServer:
    def __init__(self) -> None:
        exe = binary()
        if exe is None:
            raise RuntimeError("brak toxiproxy-server: uruchom `make tools`")
        self.port = free_port()
        self._proc = subprocess.Popen(  # noqa: S603 (stała ścieżka z make tools)
            [exe, "-host", "127.0.0.1", "-port", str(self.port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ},
        )
        self.api = httpx.Client(base_url=f"http://127.0.0.1:{self.port}", timeout=5)
        for _ in range(100):
            try:
                self.api.get("/version").raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.05)
        else:
            self.close()
            raise RuntimeError("toxiproxy-server nie wystartował")

    def proxy(self, name: str, upstream: str) -> Proxy:
        port = free_port()
        body = {"name": name, "listen": f"127.0.0.1:{port}", "upstream": upstream, "enabled": True}
        self.api.post("/proxies", json=body).raise_for_status()
        return Proxy(self.api, name, port)

    def close(self) -> None:
        self.api.close()
        self._proc.terminate()
        try:
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.kill()
