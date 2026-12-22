"""Ochrona przed zalewem, ciche godziny, grupowanie, podsumowanie dzienne i alerty systemowe
(roadmapa E13, zakres 5–7; inwentaryzacja E13-5, E13-6, E13-7).

Zasady (decyzja asystenta, zgoda ogólna właściciela 16.12.2026, `docs/produkt/stan/08.md`, D6):

- **grupowanie:** gdy jeden przebieg odpala dla użytkownika co najmniej `GROUP_MIN` alertów,
  każdy zostaje w skrzynce w aplikacji, a na kanały idzie jedno powiadomienie zbiorcze
  (`kind = group`) z listą (najwyżej `GROUP_LIST` pozycji i „oraz N więcej”);
- **limit na godzinę:** użytkownik dostaje na kanały najwyżej `hourly_limit` powiadomień
  utworzonych w ostatnich 60 minutach (ustawienia, domyślnie 10). Gdy alerty przebiegu
  dobiłyby do limitu, idą jednym zbiorczym „limit osiągnięty” (liczy się jako jedno); po
  wyczerpaniu limitu alerty są tylko w aplikacji;
- **ciche godziny:** w strefie czasowej użytkownika (`quiet_from`–`quiet_to`, także przez
  północ) alerty są tylko w aplikacji, a na koniec ciszy wychodzi jedno powiadomienie
  „alerty z czasu ciszy” na okno ciszy.
  Alert systemowy dla administratora i podsumowanie dzienne nie czekają;
- **podsumowanie dzienne:** raz na lokalny dzień o `digest_hour` (gdy włączone): liczba
  alertów z ostatniej doby według typu i stan aktywów z watchlisty (reżim, kierunek oceny);
- **alerty systemowe** (monitoring rynku dla zespołu): krach (co najmniej `CRASH_SHARE`
  aktywów w reżimie kryzysu albo z anomalią) i zatrzymanie danych (najnowsza cena starsza niż
  `STALE_DATA_MS`), raz na godzinę na typ, do administratorów (`profiles.role = 'admin'`).

Wszystko tutaj jest czyste (bez bazy i zegara): dane wejściowe podaje przebieg workera.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from goatcash.alerts._impl.delivery import Message
from goatcash.alerts._impl.evaluator import Snapshot, Triggered
from goatcash.alerts._impl.messages import DISCLAIMER, REGIME_NAMES, render

GROUP_MIN = 3
GROUP_LIST = 10
DEFAULT_HOURLY_LIMIT = 10
CRASH_SHARE = 0.3
CRASH_MIN_ASSETS = 10
STALE_DATA_MS = 30 * 60_000
HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
UP, DOWN = 0.55, 0.45  # jak FLIP_MARGIN ewaluatora


@dataclass(frozen=True, slots=True)
class Settings:
    timezone: str = "Europe/Warsaw"
    quiet_from: int | None = None
    quiet_to: int | None = None
    hourly_limit: int = DEFAULT_HOURLY_LIMIT
    digest: bool = False
    digest_hour: int = 7
    language: str = "pl"


@dataclass(frozen=True, slots=True)
class Notice:
    """Zdarzenie bez jednej reguły: grupa, limit, podsumowanie, alert systemowy."""

    user_id: str
    kind: str  # group | digest | system
    dedup_key: str
    at_ms: int
    messages: Mapping[str, Message]
    not_before_ms: int | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    """Co wysłać: zdarzenia reguł bez wysyłki (tylko w aplikacji), termin wysyłki po ciszy
    i dodatkowe powiadomienia zbiorcze."""

    in_app_only: frozenset[str] = frozenset()
    not_before: Mapping[str, int] = field(default_factory=dict[str, int])
    notices: tuple[Notice, ...] = ()


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Europe/Warsaw")


def quiet_until(s: Settings, now_ms: int) -> int | None:
    """Koniec ciszy (ms UTC), jeśli `now_ms` w niej wypada; cisza przez północ (22–7) też."""
    if s.quiet_from is None or s.quiet_to is None or s.quiet_from == s.quiet_to:
        return None
    local = datetime.fromtimestamp(now_ms / 1000, UTC).astimezone(_zone(s.timezone))
    h = local.hour
    inside = (
        s.quiet_from <= h < s.quiet_to
        if s.quiet_from < s.quiet_to
        else h >= s.quiet_from or h < s.quiet_to
    )
    if not inside:
        return None
    end = local.replace(hour=s.quiet_to, minute=0, second=0, microsecond=0)
    if end <= local:
        end += timedelta(days=1)
    return int(end.timestamp() * 1000)


def _group_message(lang: str, items: Sequence[Triggered], *, limit_hit: int | None) -> Message:
    pl = lang == "pl"
    lines = [render(t, lang).body.split("\n")[0] for t in items[:GROUP_LIST]]
    more = len(items) - GROUP_LIST
    if more > 0:
        lines.append(f"oraz {more} więcej w aplikacji" if pl else f"and {more} more in the app")
    if limit_hit is not None:
        title = (
            f"GoatCash: limit {limit_hit} powiadomień na godzinę osiągnięty"
            if pl
            else f"GoatCash: hourly limit of {limit_hit} notifications reached"
        )
        lines.append(
            "Kolejne alerty w tej godzinie są tylko w aplikacji."
            if pl
            else "Further alerts this hour are in the app only."
        )
    else:
        title = f"GoatCash: {len(items)} alertów naraz" if pl else f"GoatCash: {len(items)} alerts"
    return Message(title, "\n".join([*lines, DISCLAIMER[lang]]), "/alerty")


def _quiet_message(lang: str) -> Message:
    if lang == "pl":
        return Message(
            "GoatCash: alerty z czasu ciszy",
            f"W czasie cichych godzin pojawiły się alerty. Są w aplikacji.\n{DISCLAIMER[lang]}",
            "/alerty",
        )
    return Message(
        "GoatCash: alerts during quiet hours",
        f"Alerts arrived during your quiet hours. They are in the app.\n{DISCLAIMER[lang]}",
        "/alerty",
    )


def plan(
    fired: Sequence[Triggered],
    settings: Mapping[str, Settings],
    sent_last_hour: Mapping[str, int],
    now_ms: int,
) -> Plan:
    """Grupowanie, limit na godzinę i ciche godziny dla alertów jednego przebiegu."""
    by_user: dict[str, list[Triggered]] = defaultdict(list)
    for t in fired:
        by_user[t.user_id].append(t)
    in_app: set[str] = set()
    not_before: dict[str, int] = {}
    notices: list[Notice] = []
    for user, items in sorted(by_user.items()):
        s = settings.get(user, Settings())
        limit = max(1, s.hourly_limit)
        used = sent_last_hour.get(user, 0)
        wait = quiet_until(s, now_ms)
        keys = [t.dedup_key for t in items]
        in_app_now = used >= limit or wait is not None or len(items) >= GROUP_MIN
        if in_app_now or used + len(items) >= limit:
            in_app.update(keys)
        if used >= limit:
            continue  # limit już wyczerpany: tylko w aplikacji
        if wait is not None:
            # cisza: alerty tylko w aplikacji, na koniec ciszy jedno powiadomienie na okno
            # ciszy (klucz z końcem okna: kolejne przebiegi w ciszy nic nie dodają; recenzja
            # PR 2, W1: wcześniej wszystkie odłożone wysyłki wychodziły naraz po ciszy)
            msgs = {lang: _quiet_message(lang) for lang in ("pl", "en")}
            notices.append(Notice(user, "group", f"quiet:{user}:{wait}", now_ms, msgs, wait))
            continue
        if len(items) >= GROUP_MIN or used + len(items) >= limit:
            # grupa liczy się jako jedno powiadomienie; gdy dobija do limitu, mówi o tym
            # (recenzja PR 2, U4); klucz bez `used`, więc powtórka przebiegu go nie dubluje (U9)
            hit = limit if used + 1 >= limit else None
            msgs = {lang: _group_message(lang, items, limit_hit=hit) for lang in ("pl", "en")}
            notices.append(Notice(user, "group", f"{items[0].dedup_key}:group", now_ms, msgs))
    return Plan(frozenset(in_app), not_before, tuple(notices))


# --- podsumowanie dzienne ---


def digest_due(s: Settings, now_ms: int) -> str | None:
    """Lokalna data podsumowania, jeśli teraz jest jego godzina (raz na dzień przez klucz)."""
    if not s.digest:
        return None
    local = datetime.fromtimestamp(now_ms / 1000, UTC).astimezone(_zone(s.timezone))
    return local.strftime("%Y-%m-%d") if local.hour == s.digest_hour else None


def _direction(p: float | None, lang: str) -> str:
    if p is None or not math.isfinite(p):
        return "—"
    if p >= UP:
        return "wzrost" if lang == "pl" else "up"
    if p <= DOWN:
        return "spadek" if lang == "pl" else "down"
    return "bez kierunku" if lang == "pl" else "no direction"


def digest_notice(
    user: str,
    day: str,
    now_ms: int,
    alert_kinds_24h: Mapping[str, int],
    watchlist: Sequence[Snapshot],
) -> Notice:
    msgs: dict[str, Message] = {}
    for lang in ("pl", "en"):
        pl = lang == "pl"
        total = sum(alert_kinds_24h.values())
        lines = [
            (f"Alerty z ostatniej doby: {total}" if pl else f"Alerts in the last 24 h: {total}")
            + (
                " (" + ", ".join(f"{k}: {n}" for k, n in sorted(alert_kinds_24h.items())) + ")"
                if total
                else ""
            )
        ]
        for snap in list(watchlist)[:20]:
            regime = REGIME_NAMES[lang].get(snap.regime or "", snap.regime or "—")
            lines.append(f"- {snap.asset}: {regime}, {_direction(snap.p_up, lang)}")
        lines.append(DISCLAIMER[lang])
        title = f"GoatCash: podsumowanie {day}" if pl else f"GoatCash: daily summary {day}"
        msgs[lang] = Message(title, "\n".join(lines), "/alerty")
    return Notice(user, "digest", f"digest:{user}:{day}", now_ms, msgs)


# --- monitoring rynku dla zespołu ---


def market_anomalies(snaps: Sequence[Snapshot], now_ms: int) -> list[tuple[str, str]]:
    """Anomalie (typ, opis) z migawek całego rynku: krach i zatrzymanie danych."""
    out: list[tuple[str, str]] = []
    if not snaps:
        return [("dane", "brak jakichkolwiek migawek rynku")]
    newest = max(s.at_ms for s in snaps)
    if now_ms - newest > STALE_DATA_MS:
        minutes = (now_ms - newest) // 60_000
        out.append(("dane", f"najnowsze dane rynku sprzed {minutes} min"))
    bad = [s.asset for s in snaps if s.regime == "crisis" or s.anomaly]
    if len(snaps) >= CRASH_MIN_ASSETS and len(bad) / len(snaps) >= CRASH_SHARE:
        out.append(("krach", f"{len(bad)} z {len(snaps)} aktywów w kryzysie albo z anomalią"))
    return out


def system_notices(
    admins: Sequence[str], anomalies: Sequence[tuple[str, str]], now_ms: int
) -> list[Notice]:
    hour = now_ms // HOUR_MS
    out: list[Notice] = []
    for kind, text in anomalies:
        msgs = {
            lang: Message(
                f"GoatCash (system): {kind}",
                f"{text}\n{DISCLAIMER[lang]}",
                "/panel",
            )
            for lang in ("pl", "en")
        }
        out += [Notice(a, "system", f"system:{kind}:{a}:{hour}", now_ms, msgs) for a in admins]
    return out


def count_kinds(kinds: Sequence[str]) -> dict[str, int]:
    return dict(Counter(kinds))
