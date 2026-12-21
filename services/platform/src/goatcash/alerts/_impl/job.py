"""Zadanie alertów w procesie worker (roadmapa E13; podpięcie za flagą, decyzja D5).

`tick(now)` co przebieg pętli workera, ewaluacja najwyżej co `EVAL_EVERY_MS` (bramka G13:
p95 dostarczenia ≤ 60 s):

1. migawki aktywów (`source.py`) → ewaluator z histerezą (reguły indeksowane po aktywie);
2. ochrona przed zalewem (`guard.plan`: grupowanie, limit na godzinę, ciche godziny),
   podsumowania dzienne i alerty systemowe dla administratorów (`guard.py`);
3. zapis zdarzeń, wierszy dostarczeń i stanów w jednej transakcji (`store.record`);
4. wysyłka (`delivery.deliver`) kanałami z kluczami w środowisku.

Włączone tylko z `GOATCASH_ALERTS_ENABLED=1` (tydzień pomiaru G20a: bez nowej pracy
cyklicznej na stagingu do 24.12.2026 16:00 UTC; włącza rozmowa 08 po G20a). Błąd przebiegu
nie zatrzymuje workera (wpis w logu, następny przebieg od zapisanego stanu).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from goatcash.alerts._impl.delivery import AlertStore, Outcome, Sender, deliver
from goatcash.alerts._impl.evaluator import Evaluator, RuleState, Snapshot, Triggered
from goatcash.alerts._impl.guard import (
    DAY_MS,
    Notice,
    Plan,
    Settings,
    digest_due,
    digest_notice,
    market_anomalies,
    plan,
    system_notices,
)
from goatcash.alerts._impl.messages import render_all
from goatcash.alerts._impl.rules import Rule
from goatcash.alerts._impl.telegram import TelegramBot

log = logging.getLogger("goatcash.alerts")
ENABLED_ENV = "GOATCASH_ALERTS_ENABLED"
DATABASE_URL_ENV = "GOATCASH_ALERTS_DATABASE_URL"
EVAL_EVERY_MS = 30_000
POLL_EVERY_MS = 5_000


class JobStore(AlertStore, Protocol):
    def rules(self) -> list[Rule]: ...
    def states(self, rule_ids: Sequence[int]) -> dict[int, RuleState]: ...
    def watchlists(self) -> dict[str, frozenset[str]]: ...
    def settings(self, user_ids: Sequence[str]) -> dict[str, Settings]: ...
    def sent_last_hour(self, user_ids: Sequence[str], now_ms: int) -> dict[str, int]: ...
    def digest_users(self) -> list[str]: ...
    def admins(self) -> list[str]: ...
    def kinds_since(self, user_id: str, since_ms: int) -> dict[str, int]: ...
    def watchlist(self, user_id: str) -> list[str]: ...


class SnapshotSource(Protocol):
    def snapshots(self) -> list[Snapshot]: ...


@dataclass(frozen=True, slots=True)
class TickStats:
    fired: int = 0
    recorded: int = 0
    notices: int = 0
    delivery: Outcome = field(default_factory=Outcome)


def evaluate_all(
    rules: Sequence[Rule],
    states: Mapping[int, RuleState],
    snaps: Sequence[Snapshot],
    watchlists: Mapping[str, frozenset[str]],
) -> tuple[list[Triggered], dict[int, RuleState]]:
    ev = Evaluator(rules, watchlists)
    current = dict(states)
    fired: list[Triggered] = []
    changed: dict[int, RuleState] = {}
    for snap in snaps:
        out, upd = ev.evaluate(snap, current)
        fired += out
        current.update(upd)
        changed.update(upd)
    return fired, changed


@dataclass
class AlertsJob:
    store: JobStore
    source: SnapshotSource
    senders: Mapping[str, Sender]
    last_eval_ms: int = -(10**15)
    bot: TelegramBot | None = None
    last_poll_ms: int = -(10**15)

    def evaluate(self, now_ms: int) -> tuple[int, int, int]:
        snaps = self.source.snapshots()
        rules = self.store.rules()
        states = self.store.states([r.rule_id for r in rules])
        fired, changed = evaluate_all(rules, states, snaps, self.store.watchlists())
        users = sorted({t.user_id for t in fired} | set(self.store.digest_users()))
        settings = self.store.settings(users)
        p = plan(fired, settings, self.store.sent_last_hour(users, now_ms), now_ms)
        extra: list[Notice] = list(p.notices)
        by_asset = {s.asset: s for s in snaps}
        for user in self.store.digest_users():
            day = digest_due(settings.get(user, Settings()), now_ms)
            if day is not None:
                kinds = self.store.kinds_since(user, now_ms - DAY_MS)
                wl = [by_asset[a] for a in self.store.watchlist(user) if a in by_asset]
                extra.append(digest_notice(user, day, now_ms, kinds, wl))
        admins = self.store.admins()
        if admins:
            extra += system_notices(admins, market_anomalies(snaps, now_ms), now_ms)
        full = Plan(p.in_app_only, p.not_before, tuple(extra))
        messages = {t.dedup_key: render_all(t) for t in fired}
        recorded = self.store.record(fired, changed, messages, full)
        return len(fired), recorded, len(extra)

    def tick(self, now_ms: int, clock: Callable[[], int] | None = None) -> TickStats:
        fired = recorded = notices = 0
        if now_ms - self.last_eval_ms >= EVAL_EVERY_MS:
            # czas przebiegu także po błędzie: padnięta baza nie daje przebiegu co sekundę
            # i zalewu logu (recenzja PR 2, U3)
            self.last_eval_ms = now_ms
            try:
                fired, recorded, notices = self.evaluate(now_ms)
            except Exception:
                log.exception("alerty: przebieg reguł")
        if self.bot is not None and now_ms - self.last_poll_ms >= POLL_EVERY_MS:
            self.last_poll_ms = now_ms
            try:
                self.bot.poll(now_ms)
            except Exception:
                log.exception("alerty: bot Telegrama")
        try:
            out = deliver(self.store, self.senders, now_ms, clock=clock)
        except Exception:
            log.exception("alerty: wysyłka")
            out = Outcome()
        return TickStats(fired, recorded, notices, out)


def alerts_enabled(environ: Mapping[str, str] | None = None) -> bool:
    env = environ if environ is not None else os.environ
    return env.get(ENABLED_ENV, "") == "1"


def alerts_job_from_env(environ: Mapping[str, str] | None = None) -> AlertsJob | None:
    """Zadanie dla workera albo None: flaga wyłączona albo brak adresu bazy konta
    `goatcash_alerts` (`GOATCASH_ALERTS_DATABASE_URL`; osobne konto, bo konto workera nie
    widzi danych użytkowników, #155). Połączenia tworzone leniwie (2: magazyn i migawki)."""
    env = environ if environ is not None else os.environ
    if not alerts_enabled(env):
        return None
    url = env.get(DATABASE_URL_ENV, "")
    if not url:
        log.error("alerty: %s=1 bez %s, alerty wyłączone", ENABLED_ENV, DATABASE_URL_ENV)
        return None
    import psycopg  # noqa: PLC0415

    from goatcash.alerts._impl.channels import senders_from_env  # noqa: PLC0415
    from goatcash.alerts._impl.source import PostgresSnapshotSource  # noqa: PLC0415
    from goatcash.alerts._impl.store import PostgresAlertStore  # noqa: PLC0415

    def connect() -> Any:
        # limit czasu zapytania jak w API (5 s): zawieszone zapytanie nie blokuje workera
        return psycopg.connect(url, connect_timeout=5, options="-c statement_timeout=5000")

    senders: dict[str, Sender] = {str(k): v for k, v in senders_from_env(env).items()}
    store = PostgresAlertStore(connect)
    token = env.get("GOATCASH_TELEGRAM_BOT_TOKEN", "").strip()
    bot = TelegramBot(token, store) if token and token.isprintable() else None
    return AlertsJob(store, PostgresSnapshotSource(connect), senders, bot=bot)
