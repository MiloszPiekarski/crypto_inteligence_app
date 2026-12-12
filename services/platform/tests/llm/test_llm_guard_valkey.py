"""Budżet i wyłącznik warstwy LLM na prawdziwym Valkey (G10p `llm-resilience`, marker `db`).

- rezerwacja kosztu przez skrypt Lua: suma rezerwacji z wielu wątków nigdy nie przekracza
  limitu (równoległe wywołania), klucz dnia wygasa;
- korekta do kosztu rzeczywistego, odczyt wydanych;
- wyłącznik: `FAILURES_TO_OPEN` błędów otwiera go na `OPEN_S` s, sukces zeruje licznik;
- Valkey niedostępny: rezerwacja odrzucona i wyłącznik otwarty (bez kontroli kosztu nie
  wołamy płatnego modelu).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator

import pytest
import redis
from testcontainers.community.redis import RedisContainer

from goatcash.llm.api import FAILURES_TO_OPEN, OPEN_S, ValkeyGuard, budget_key, owner_budget

pytestmark = pytest.mark.db

VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)
DAY = "2026-12-07"


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_VALKEY_URL"):
        yield url
        return
    with RedisContainer(VALKEY_IMAGE) as container:
        host = container.get_container_host_ip()
        yield f"redis://{host}:{container.get_exposed_port(6379)}/0"


@pytest.fixture
def client(valkey_url: str) -> Iterator[redis.Redis]:
    c = redis.Redis.from_url(valkey_url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    c.flushdb()  # pyright: ignore[reportUnknownMemberType]
    yield c
    c.close()


def test_parallel_reservations_never_exceed_limit(client: redis.Redis) -> None:
    guard = ValkeyGuard(client)  # pyright: ignore[reportArgumentType]
    limit, amount, threads = 10_000, 700, 40
    granted: list[bool] = []
    lock = threading.Lock()
    start = threading.Barrier(threads)

    def worker() -> None:
        start.wait()
        ok = guard.reserve("narrator", DAY, amount, limit)
        with lock:
            granted.append(ok)

    pool = [threading.Thread(target=worker) for _ in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    assert sum(granted) == limit // amount  # 14 rezerwacji, reszta odrzucona
    assert guard.spent("narrator", DAY) == (limit // amount) * amount <= limit
    ttl = int(client.ttl(budget_key("narrator", DAY)))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert 0 < ttl <= 3 * 24 * 3600
    assert guard.spent("chat", DAY) == 0  # inna grupa: osobny budżet


def test_settle_corrects_to_actual_cost(client: redis.Redis) -> None:
    guard = ValkeyGuard(client)  # pyright: ignore[reportArgumentType]
    assert guard.reserve("chat", DAY, 5_000, 70_000)
    guard.settle("chat", DAY, 1_200 - 5_000)  # rzeczywisty koszt 1200 µUSD
    assert guard.spent("chat", DAY) == 1_200
    assert guard.reserve("chat", DAY, 68_800, 70_000)
    assert not guard.reserve("chat", DAY, 1, 70_000)


def test_breaker_opens_after_failures_and_success_resets(client: redis.Redis) -> None:
    guard = ValkeyGuard(client)  # pyright: ignore[reportArgumentType]
    for _ in range(FAILURES_TO_OPEN - 1):
        guard.failure()
    guard.success()  # sukces zeruje licznik kolejnych błędów
    for _ in range(FAILURES_TO_OPEN - 1):
        guard.failure()
    assert guard.allow()
    guard.failure()
    assert not guard.allow()
    ttl = int(client.ttl("llm:breaker:open"))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert 0 < ttl <= OPEN_S
    client.delete("llm:breaker:open")  # pyright: ignore[reportUnknownMemberType]
    assert guard.allow()


def test_unreachable_valkey_fails_closed() -> None:
    dead = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    guard = ValkeyGuard(dead)  # pyright: ignore[reportArgumentType]
    assert not guard.reserve("narrator", DAY, 1, 10_000)
    assert not guard.allow()
    assert guard.spent("narrator", DAY) == -1
    guard.failure()  # bez wyjątku
    guard.success()
    guard.settle("narrator", DAY, 5)
    guard.count(DAY, "narrator", "llm")


def test_owner_budget_key_lives_at_most_a_day(client: redis.Redis) -> None:
    """Audyt końcowy rozszerzenia 12.12.2026 (macierz kont, poz. 33): klucz budżetu konta
    (skrót identyfikatora) znika najpóźniej dobę po ostatniej rezerwacji, jak obiecuje polityka
    prywatności; klucz roli zostaje do trzech dób."""
    guard = ValkeyGuard(client)  # pyright: ignore[reportArgumentType]
    owner = owner_budget("chat", "konto-a")
    assert guard.reserve(owner, DAY, 1_000, 14_000)
    assert guard.reserve("chat", DAY, 1_000, 70_000)
    owner_ttl = int(client.ttl(budget_key(owner, DAY)))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    role_ttl = int(client.ttl(budget_key("chat", DAY)))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    assert 0 < owner_ttl <= 24 * 3600
    assert 24 * 3600 < role_ttl <= 3 * 24 * 3600
