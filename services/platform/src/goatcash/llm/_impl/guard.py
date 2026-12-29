"""Budżet dzienny i wyłącznik obwodu warstwy LLM (ADR-0009 pkt 11 i 12; roadmapa E10 pkt 1).

**Budżet:** koszt liczony w mikrodolarach na grupę budżetu (`narrator` dla Narratora
i Adwokata, `chat`, `generator`) i dzień UTC. Przed wywołaniem bramka **rezerwuje** koszt
najgorszego przypadku (oszacowane tokeny wejścia + `max_tokens` wyjścia po cenach modelu);
rezerwacja przechodzi tylko, gdy wydane + zarezerwowane + nowa ≤ limit (jeden skrypt Lua,
więc równoległe wywołania nie przekroczą limitu). Po odpowiedzi rezerwacja jest
korygowana do kosztu rzeczywistego (z `usage`); po błędzie dostawcy rezerwacja zostaje
(dostawca mógł policzyć tokeny, więc liczymy ostrożnie).

**Wyłącznik obwodu:** `FAILURES_TO_OPEN` kolejnych błędów dostawcy (timeout, 429, 5xx,
połączenie, odrzucone żądanie) otwiera wyłącznik na `OPEN_S` sekund; w tym czasie
wywołań nie ma (szablon albo komunikat). Sukces zeruje licznik błędów. Wyłącznik jest
osobny dla każdego dostawcy (`provider`, E10-3, roadmapa E10 pkt 1 „wyłącznik obwodu per
dostawca”): pusta nazwa to dostawca główny (klucze bez przyrostka, jak przed E10-3),
dostawca zapasowy ma własne klucze, więc awaria jednego nie wyłącza drugiego.

**Brak Valkey** = brak budżetu (rezerwacja odrzucona) i wyłącznik otwarty: bez kontroli
kosztu nie wołamy płatnego modelu (fail-closed).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger("goatcash.llm.guard")

FAILURES_TO_OPEN = 3
OPEN_S = 300
FAILURE_WINDOW_S = 600
DAY_TTL_S = 3 * 24 * 3600
# Klucz budżetu jednego konta (`owner_budget`: „<grupa>:u:<skrót>”) żyje najwyżej dobę od
# ostatniej rezerwacji: polityka prywatności obiecuje, że liczniki po usunięciu konta znikają
# najpóźniej po dobie (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 33). Klucz
# dnia UTC i tak przestaje być używany o północy, więc doba wystarcza.
OWNER_MARK = ":u:"
OWNER_TTL_S = 24 * 3600


# Grupa łącznego budżetu miesięcznego (W3): klucz `llm:budget:__miesiac__:RRRRMM`.
MONTH_GROUP = "__miesiac__"
MONTH_TTL_S = 40 * 24 * 3600


def budget_ttl(group: str) -> int:
    """Czas życia klucza budżetu: doba dla konta, 40 dni dla miesiąca, trzy doby dla roli."""
    if group == MONTH_GROUP:
        return MONTH_TTL_S
    return OWNER_TTL_S if OWNER_MARK in group else DAY_TTL_S


MICRO = 1_000_000

RESERVE = """
local spent = tonumber(redis.call('GET', KEYS[1]) or '0')
local amount = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
if spent + amount > limit then
  return 0
end
redis.call('INCRBY', KEYS[1], amount)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
return 1
"""


class Valkey(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any: ...
    def incrby(self, name: str, amount: int = 1) -> Any: ...
    def get(self, name: str) -> Any: ...
    def set(self, name: str, value: Any, ex: int | None = None) -> Any: ...
    def delete(self, *names: str) -> Any: ...
    def expire(self, name: str, time: int) -> Any: ...
    def exists(self, *names: str) -> Any: ...
    def incr(self, name: str, amount: int = 1) -> Any: ...


def valkey_client(url: str, *, timeout_s: float) -> Valkey:
    """Klient Valkey budżetu i wyłącznika LLM: limit czasu gniazda i połączenia, **bez
    ponowień** (#461: redis-py 8 domyślnie ponawia do 10 razy, więc przy awarii Valkey jedno
    wywołanie trwało 4–10 s mimo limitu 0,5 s). Brak Valkey i tak kończy się szablonem
    (fail-closed), więc ponowienia tylko opóźniają odpowiedź."""
    import redis  # noqa: PLC0415
    from redis.backoff import NoBackoff  # noqa: PLC0415
    from redis.retry import Retry  # noqa: PLC0415

    return redis.Redis.from_url(  # pyright: ignore[reportUnknownMemberType, reportReturnType]
        url,
        decode_responses=True,
        socket_timeout=timeout_s,
        socket_connect_timeout=timeout_s,
        retry=Retry(NoBackoff(), 0),
    )


class Guard(Protocol):
    def reserve(self, group: str, day: str, micro_usd: int, limit_micro_usd: int) -> bool: ...
    def settle(self, group: str, day: str, delta_micro_usd: int) -> None: ...
    def spent(self, group: str, day: str) -> int: ...
    def allow(self, provider: str = "") -> bool: ...
    def failure(self, provider: str = "") -> None: ...
    def success(self, provider: str = "") -> None: ...
    def count(self, day: str, role: str, outcome: str) -> None: ...


def budget_key(group: str, day: str) -> str:
    return f"llm:budget:{group}:{day}"


BREAKER_OPEN = "llm:breaker:open"
BREAKER_FAILS = "llm:breaker:failures"


def breaker_keys(provider: str = "") -> tuple[str, str]:
    """Klucze wyłącznika (otwarty, licznik błędów): bez przyrostka dla dostawcy głównego."""
    if not provider:
        return BREAKER_OPEN, BREAKER_FAILS
    return f"{BREAKER_OPEN}:{provider}", f"{BREAKER_FAILS}:{provider}"


class ValkeyGuard:
    """Budżet i wyłącznik w Valkey (wspólne dla procesów api i worker)."""

    def __init__(self, client: Valkey) -> None:
        self._r = client

    def reserve(self, group: str, day: str, micro_usd: int, limit_micro_usd: int) -> bool:
        try:
            ok = self._r.eval(
                RESERVE,
                1,
                budget_key(group, day),
                micro_usd,
                limit_micro_usd,
                budget_ttl(group),
            )
        except Exception:
            log.warning("budżet LLM: Valkey niedostępny, wywołanie wstrzymane")
            return False
        return int(ok) == 1

    def settle(self, group: str, day: str, delta_micro_usd: int) -> None:
        if delta_micro_usd == 0:
            return
        try:
            self._r.incrby(budget_key(group, day), delta_micro_usd)
        except Exception:
            log.warning("budżet LLM: korekta nie zapisana (Valkey niedostępny)")

    def spent(self, group: str, day: str) -> int:
        try:
            v = self._r.get(budget_key(group, day))
        except Exception:
            return -1
        return 0 if v is None else int(v)

    def allow(self, provider: str = "") -> bool:
        is_open, _ = breaker_keys(provider)
        try:
            return int(self._r.exists(is_open)) == 0
        except Exception:
            return False

    def failure(self, provider: str = "") -> None:
        is_open, fails = breaker_keys(provider)
        try:
            n = int(self._r.incr(fails))
            self._r.expire(fails, FAILURE_WINDOW_S)
            if n >= FAILURES_TO_OPEN:
                self._r.set(is_open, "1", ex=OPEN_S)
                self._r.delete(fails)
                log.warning(
                    "wyłącznik LLM %s otwarty na %d s po %d błędach dostawcy",
                    provider or "główny",
                    OPEN_S,
                    n,
                )
        except Exception:
            log.warning("wyłącznik LLM: Valkey niedostępny")

    def success(self, provider: str = "") -> None:
        _, fails = breaker_keys(provider)
        try:
            self._r.delete(fails)
        except Exception:
            log.warning("wyłącznik LLM: Valkey niedostępny")

    def count(self, day: str, role: str, outcome: str) -> None:
        key = f"llm:stats:{day}:{role}:{outcome}"
        try:
            self._r.incr(key)
            self._r.expire(key, 30 * 24 * 3600)
        except Exception:
            log.debug("licznik LLM nie zapisany")


@dataclass
class MemoryGuard:
    """Ta sama logika w pamięci (testy jednostkowe, ewaluacja na nagranych odpowiedziach).
    `failures` i `open_until` to wyłącznik dostawcy głównego; zapasowi mają `backup`."""

    budgets: dict[tuple[str, str], int] = field(default_factory=dict[tuple[str, str], int])
    failures: int = 0
    open_until: float = 0.0
    now: float = 0.0
    stats: dict[tuple[str, str, str], int] = field(default_factory=dict[tuple[str, str, str], int])
    # dostawca zapasowy → (kolejne błędy, otwarty do)
    backup: dict[str, tuple[int, float]] = field(default_factory=dict[str, tuple[int, float]])

    def reserve(self, group: str, day: str, micro_usd: int, limit_micro_usd: int) -> bool:
        spent = self.budgets.get((group, day), 0)
        if spent + micro_usd > limit_micro_usd:
            return False
        self.budgets[(group, day)] = spent + micro_usd
        return True

    def settle(self, group: str, day: str, delta_micro_usd: int) -> None:
        self.budgets[(group, day)] = self.budgets.get((group, day), 0) + delta_micro_usd

    def spent(self, group: str, day: str) -> int:
        return self.budgets.get((group, day), 0)

    def allow(self, provider: str = "") -> bool:
        if provider:
            return self.now >= self.backup.get(provider, (0, 0.0))[1]
        return self.now >= self.open_until

    def failure(self, provider: str = "") -> None:
        if provider:
            fails, until = self.backup.get(provider, (0, 0.0))
            fails += 1
            if fails >= FAILURES_TO_OPEN:
                fails, until = 0, self.now + OPEN_S
            self.backup[provider] = (fails, until)
            return
        self.failures += 1
        if self.failures >= FAILURES_TO_OPEN:
            self.open_until = self.now + OPEN_S
            self.failures = 0

    def success(self, provider: str = "") -> None:
        if provider:
            self.backup[provider] = (0, self.backup.get(provider, (0, 0.0))[1])
            return
        self.failures = 0

    def count(self, day: str, role: str, outcome: str) -> None:
        k = (day, role, outcome)
        self.stats[k] = self.stats.get(k, 0) + 1
