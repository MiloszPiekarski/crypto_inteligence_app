"""Limity okna przesuwnego w Valkey per użytkownik i per IP (rozszerzenie 07.12.2026, G6p2).

Algorytm: dziennik zdarzeń w zbiorze uporządkowanym (ZSET, wynik = czas w ms) na klucz
`rl:<zakres>:<akcja>:<id>`. Jeden skrypt Lua dla wszystkich reguł zapytania (np. per
użytkownik i per IP) atomowo usuwa wpisy starsze niż okno, liczy pozostałe i dopisuje nowe
wpisy **tylko wtedy, gdy żadna reguła nie jest przekroczona**: odrzucone zapytanie nie
zużywa limitu w żadnej regule i nie wydłuża blokady.

Identyfikator użytkownika i adres IP są w kluczu jako skrót SHA-256 bez soli: to
**pseudonimizacja**, nie anonimizacja (skrót adresu IPv4 da się odwrócić przeglądem całej
przestrzeni adresów; recenzja B, ustalenie 12), ale w Valkey nie ma danych osobowych wprost.
Liczniki wygasają same z oknem limitu (usunięcie konta ich nie kasuje: recenzja B,
ustalenie 3). Adres IPv6 liczony jest w prefiksie /64 (jedno łącze ma zwykle całą sieć /64,
więc limit na pojedynczy adres łatwo obejść), a dodatkowo reguła `net` liczy prefiks /48
z wyższym limitem (typowy przydział to /56 albo /48, czyli 256 albo 65 536 sieci /64;
recenzja B, ustalenie 6). Ostateczną ochroną kosztu modelu językowego jest dzienny budżet
warstwy llm (G10p).
"""

from __future__ import annotations

import hashlib
import ipaddress
import math
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, cast

Scope = Literal["user", "ip", "net"]
Action = Literal["chat", "generator", "backtest", "backtest_job", "account", "read"]
ACTIONS: tuple[Action, ...] = ("chat", "generator", "backtest", "backtest_job", "account", "read")
IPV6_PREFIX = 64
IPV6_NET_PREFIX = 48

# KEYS: klucze reguł; ARGV: teraz (ms), znacznik wpisu, potem pary (okno ms, limit).
# Wynik: lista trójek (dozwolone 0/1, liczba wpisów w oknie po zapytaniu, najstarszy wpis ms).
SCRIPT = """
local now = tonumber(ARGV[1])
local member = ARGV[2]
local counts = {}
local oldest = {}
local allowed = 1
for i, key in ipairs(KEYS) do
  local window = tonumber(ARGV[1 + 2 * i])
  local limit = tonumber(ARGV[2 + 2 * i])
  redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
  local count = redis.call('ZCARD', key)
  counts[i] = count
  local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  oldest[i] = tonumber(first[2] or now)
  if count >= limit then allowed = 0 end
end
local out = {}
for i, key in ipairs(KEYS) do
  local window = tonumber(ARGV[1 + 2 * i])
  if allowed == 1 then
    redis.call('ZADD', key, now, member)
    redis.call('PEXPIRE', key, window)
    counts[i] = counts[i] + 1
  end
  out[#out + 1] = allowed
  out[#out + 1] = counts[i]
  out[#out + 1] = oldest[i]
end
return out
"""


class Valkey(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> object: ...
    def delete(self, *names: str) -> object: ...


@dataclass(frozen=True, slots=True)
class Rule:
    action: Action
    scope: Scope
    limit: int
    window_s: int

    @property
    def policy(self) -> str:
        """Nazwa polityki w nagłówkach `RateLimit-Policy` i `RateLimit`."""
        return f"{self.action}-{self.scope}"


@dataclass(frozen=True, slots=True)
class Usage:
    rule: Rule
    remaining: int
    reset_s: int  # sekundy do zwolnienia najstarszego miejsca w oknie


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    usage: tuple[Usage, ...]

    @property
    def retry_after_s(self) -> int:
        """Najdłuższe czekanie spośród reguł, które blokują (0, gdy zapytanie przeszło)."""
        blocked = [u.reset_s for u in self.usage if u.remaining == 0]
        return 0 if self.allowed else max(blocked, default=1)


def subject(scope: Scope, value: str) -> str:
    return hashlib.sha256(f"{scope}:{value}".encode()).hexdigest()[:32]


def ip_subject(address: str) -> str:
    """Adres IP do klucza limitu: IPv4 cały, IPv6 prefiks /64; niepoprawny bez zmian."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.IPv6Network(f"{ip}/{IPV6_PREFIX}", strict=False))
    return str(ip)


def net_subject(address: str) -> str | None:
    """Sieć /48 adresu IPv6 (reguła `net`); None dla IPv4 i adresu niepoprawnego (tam reguła
    `ip` wystarcza)."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    if not isinstance(ip, ipaddress.IPv6Address) or ip.ipv4_mapped is not None:
        return None
    return str(ipaddress.IPv6Network(f"{ip}/{IPV6_NET_PREFIX}", strict=False))


def key(rule: Rule, who: str) -> str:
    if rule.scope == "ip":
        value = ip_subject(who)
    elif rule.scope == "net":
        value = net_subject(who) or who
    else:
        value = who
    return f"rl:{rule.scope}:{rule.action}:{subject(rule.scope, value)}"


def user_keys(user_id: str) -> list[str]:
    """Wszystkie klucze limitów użytkownika (testy: liczniki bez identyfikatora wprost)."""
    return [f"rl:user:{a}:{subject('user', user_id)}" for a in ACTIONS]


def check(client: Valkey, rules: Sequence[tuple[Rule, str]], now_ms: int) -> Decision:
    """Sprawdza i (gdy wszystkie reguły pozwalają) zapisuje jedno zapytanie."""
    if not rules:
        return Decision(allowed=True, usage=())
    keys = [key(rule, who) for rule, who in rules]
    args: list[str | int] = [now_ms, f"{now_ms}-{secrets.token_hex(8)}"]
    for rule, _ in rules:
        args += [rule.window_s * 1000, rule.limit]
    raw = cast(list[object], client.eval(SCRIPT, len(keys), *keys, *args))
    values = [int(float(cast(str, v))) for v in raw]
    usage: list[Usage] = []
    allowed = True
    for i, (rule, _) in enumerate(rules):
        ok, count, oldest = values[3 * i : 3 * i + 3]
        allowed = allowed and bool(ok)
        reset_ms = oldest + rule.window_s * 1000 - now_ms
        usage.append(Usage(rule, max(0, rule.limit - count), max(0, math.ceil(reset_ms / 1000))))
    return Decision(allowed=allowed, usage=tuple(usage))


def headers(decision: Decision) -> dict[str, str]:
    """Nagłówki z draftu IETF „RateLimit header fields for HTTP” (wersja z polami
    strukturalnymi: `q` limit, `w` okno, `r` pozostało, `t` sekundy do zwolnienia)."""
    if not decision.usage:
        return {}
    policy = ", ".join(
        f'"{u.rule.policy}";q={u.rule.limit};w={u.rule.window_s}' for u in decision.usage
    )
    state = ", ".join(f'"{u.rule.policy}";r={u.remaining};t={u.reset_s}' for u in decision.usage)
    out = {"RateLimit-Policy": policy, "RateLimit": state}
    if not decision.allowed:
        out["Retry-After"] = str(decision.retry_after_s)
    return out
