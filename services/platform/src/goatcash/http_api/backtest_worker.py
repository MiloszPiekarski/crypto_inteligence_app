"""Proces workera kolejki backtestów (E11-7): `python -m goatcash.http_api.backtest_worker`,
usługa `backtest-worker` na stagingu. Logika w `backtest_jobs` (testy jednostkowe); tu tylko
konfiguracja z env, sygnały i pętla."""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import redis

from goatcash.http_api import backtest_jobs
from goatcash.http_api.app import backtests_from_env, reader_from_env

log = logging.getLogger("goatcash.api.backtest_worker")
RECLAIM_EVERY_S = 60.0
RETRY_S = 5.0
HEARTBEAT = Path("/tmp/goatcash-backtest-worker.heartbeat")  # noqa: S108 (healthcheck w Compose)


def clock() -> datetime:
    return datetime.now(UTC)


def main() -> None:  # pragma: no cover (proces na stagingu; logika w backtest_jobs i testach)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ["GOATCASH_VALKEY_URL"]
    timeout = backtest_jobs.BLOCK_MS / 1000 + 5  # dłużej niż XREADGROUP BLOCK
    client = redis.Redis.from_url(url, socket_timeout=timeout)  # pyright: ignore[reportUnknownMemberType]
    valkey = cast(backtest_jobs.JobValkey, client)
    store, source = reader_from_env(), backtests_from_env()
    if store is None or source is None:
        raise SystemExit("GOATCASH_DATABASE_URL nie jest ustawione")
    consumer = f"{socket.gethostname()}-{os.getpid()}"
    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    while not stop:
        try:
            backtest_jobs.ensure_group(valkey)
            break
        except redis.RedisError as exc:
            log.warning("Valkey niedostępny (%s) przy starcie", type(exc).__name__)
            time.sleep(RETRY_S)
    log.info("worker backtestów %s gotowy", consumer)
    last_reclaim = 0.0
    while not stop:
        HEARTBEAT.touch()
        try:
            if time.monotonic() - last_reclaim > RECLAIM_EVERY_S:
                backtest_jobs.reclaim_stale(valkey, consumer, clock)
                last_reclaim = time.monotonic()
            backtest_jobs.work_once(valkey, consumer, store=store, source=source, clock=clock)
        except redis.RedisError as exc:
            # awaria Valkey: czekanie zamiast pętli restartów kontenera (recenzja, ustalenie 4)
            log.warning(
                "Valkey niedostępny (%s); ponowna próba za %s s", type(exc).__name__, RETRY_S
            )
            time.sleep(RETRY_S)


if __name__ == "__main__":  # pragma: no cover
    main()
