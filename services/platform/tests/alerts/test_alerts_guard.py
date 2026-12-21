"""Ochrona przed zalewem, ciche godziny, grupowanie, podsumowanie i monitoring rynku (E13,
karta E13 „Testy”: zalew, symulacja krachu: 150 aktywów zmienia reżim naraz; bramka G13).

Wartości oczekiwane liczone ręcznie z zasad w `guard.py` (próg grupy 3, limit na godzinę,
cisza w strefie użytkownika), nie z kodu.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from goatcash.alerts.api import (
    GROUP_MIN,
    AlertsJob,
    Channel,
    InMemoryAlertStore,
    Message,
    Rule,
    RuleState,
    Settings,
    Snapshot,
    Triggered,
    digest_due,
    market_anomalies,
    parse_condition,
    plan,
    quiet_until,
)

# 21.12.2026 12:00 UTC = 13:00 w Warszawie
NOON = int(datetime(2026, 12, 21, 12, tzinfo=UTC).timestamp() * 1000)
MIN = 60_000


def trig(user: str, i: int, at: int = NOON) -> Triggered:
    r = Rule(i, f"r-{user}-{i}", user, f"A{i}", parse_condition({"type": "regime"}))
    return Triggered(r, f"A{i}", at, f"r-{user}-{i}:{at}", "regime", "crisis")


def test_quiet_hours_in_user_timezone_including_midnight() -> None:
    s = Settings(timezone="Europe/Warsaw", quiet_from=22, quiet_to=7)
    late = int(datetime(2026, 12, 21, 22, 30, tzinfo=UTC).timestamp() * 1000)  # 23:30 PL
    end = quiet_until(s, late)
    assert end == int(datetime(2026, 12, 22, 6, tzinfo=UTC).timestamp() * 1000)  # 7:00 PL
    early = int(datetime(2026, 12, 22, 5, tzinfo=UTC).timestamp() * 1000)  # 6:00 PL
    assert quiet_until(s, early) == end
    assert quiet_until(s, NOON) is None  # 13:00 PL
    assert quiet_until(Settings(quiet_from=12, quiet_to=14), NOON) == NOON + HOUR
    assert quiet_until(Settings(timezone="Zla/Strefa", quiet_from=12, quiet_to=14), NOON)
    assert quiet_until(Settings(), NOON) is None


HOUR = 3_600_000


def test_quiet_hours_in_app_and_one_notice_at_quiet_end() -> None:
    """Recenzja PR 2, W1: w ciszy alerty tylko w aplikacji, na koniec ciszy jedno
    powiadomienie na okno ciszy (kolejne przebiegi w ciszy dają ten sam klucz)."""
    s = {"u": Settings(quiet_from=12, quiet_to=14)}  # 13:00 PL: w ciszy do 14:00 PL
    p = plan([trig("u", 1)], s, {}, NOON)
    assert p.in_app_only == {trig("u", 1).dedup_key}
    assert p.not_before == {}
    (n,) = p.notices
    assert n.not_before_ms == NOON + HOUR
    assert n.messages["pl"].title == "GoatCash: alerty z czasu ciszy"
    later = plan([trig("u", i, NOON + 10 * MIN) for i in range(2, 9)], s, {}, NOON + 10 * MIN)
    assert later.notices[0].dedup_key == n.dedup_key  # to samo okno ciszy: jeden zapis


def test_quiet_night_does_not_flood_morning() -> None:
    """Symulacja z recenzji: cisza 22–7, limit 10/h, 2 alerty co 10 min przez noc: na kanały
    wychodzi jedno powiadomienie na noc, nie 90 naraz o 7:00."""
    s = {"u": Settings(quiet_from=22, quiet_to=7, hourly_limit=10)}
    start = int(datetime(2026, 12, 21, 21, 0, tzinfo=UTC).timestamp() * 1000)  # 22:00 PL
    keys: set[str] = set()
    for step in range(54):  # 9 h co 10 min
        now = start + step * 10 * MIN
        p = plan([trig("u", 2 * step, now), trig("u", 2 * step + 1, now)], s, {}, now)
        assert p.not_before == {}
        keys |= {n.dedup_key for n in p.notices}
    assert len(keys) == 1


def test_limit_message_when_single_alert_reaches_limit() -> None:
    p = plan([trig("u", 1)], {"u": Settings(hourly_limit=5)}, {"u": 4}, NOON)
    (n,) = p.notices  # recenzja PR 2, U4: ostatnie miejsce w limicie mówi o limicie
    assert "limit 5" in n.messages["pl"].title
    again = plan([trig("u", 1)], {"u": Settings(hourly_limit=5)}, {"u": 3}, NOON)
    assert again.notices == ()


def test_group_key_does_not_depend_on_used() -> None:
    fired = [trig("u", i) for i in range(GROUP_MIN)]
    a = plan(fired, {}, {"u": 0}, NOON).notices[0].dedup_key
    b = plan(fired, {}, {"u": 9}, NOON).notices[0].dedup_key
    assert a == b  # recenzja PR 2, U9


def test_group_when_many_alerts_at_once() -> None:
    fired = [trig("u", i) for i in range(GROUP_MIN)]
    p = plan(fired, {}, {}, NOON)
    assert p.in_app_only == {t.dedup_key for t in fired}  # w aplikacji każdy
    (n,) = p.notices
    assert n.user_id == "u"
    assert n.kind == "group"
    assert n.messages["pl"].title == f"GoatCash: {GROUP_MIN} alertów naraz"
    assert n.messages["pl"].body.endswith("To nie jest porada inwestycyjna.")
    two = plan([trig("v", i) for i in range(GROUP_MIN - 1)], {}, {}, NOON)
    assert two.in_app_only == frozenset()  # poniżej progu: osobno
    assert two.notices == ()


def test_hourly_limit() -> None:
    s = {"u": Settings(hourly_limit=5)}
    p = plan([trig("u", 1)], s, {"u": 5}, NOON)
    assert p.in_app_only == {trig("u", 1).dedup_key}  # limit wyczerpany: tylko w aplikacji
    assert p.notices == ()
    p = plan([trig("u", 1), trig("u", 2)], s, {"u": 4}, NOON)
    assert len(p.notices) == 1  # przekroczyłoby limit: jedno zbiorcze „limit osiągnięty”
    assert "limit 5" in p.notices[0].messages["pl"].title
    p = plan([trig("u", 1), trig("u", 2)], s, {"u": 2}, NOON)
    assert p.in_app_only == frozenset()  # mieszczą się: osobno
    p = plan([trig("u", 1)], s, {"u": 3}, NOON)
    assert p.notices == ()  # mieści się
    assert p.in_app_only == frozenset()


def test_digest_once_per_local_day_at_hour() -> None:
    s = Settings(digest=True, digest_hour=13)  # 13:00 PL = 12:00 UTC
    assert digest_due(s, NOON) == "2026-12-21"
    assert digest_due(s, NOON + HOUR) is None
    assert digest_due(Settings(digest=False, digest_hour=13), NOON) is None


def test_market_anomalies() -> None:
    snaps = [Snapshot(f"A{i}", NOON, regime="crisis" if i < 4 else "range") for i in range(10)]
    assert ("krach", "4 z 10 aktywów w kryzysie albo z anomalią") in market_anomalies(snaps, NOON)
    calm = [Snapshot(f"A{i}", NOON, regime="range") for i in range(10)]
    assert market_anomalies(calm, NOON) == []
    assert [k for k, _ in market_anomalies(calm, NOON + 31 * MIN)] == ["dane"]
    assert market_anomalies([], NOON) == [("dane", "brak jakichkolwiek migawek rynku")]


# --- symulacja krachu przez całe zadanie (pamięć) ---


@dataclass
class FakeStore(InMemoryAlertStore):
    rule_list: list[Rule] = field(default_factory=list[Rule])
    user_settings: dict[str, Settings] = field(default_factory=dict[str, Settings])
    admin_ids: list[str] = field(default_factory=list[str])

    def rules(self) -> list[Rule]:
        return self.rule_list

    def states(self, rule_ids: Sequence[int]) -> dict[int, RuleState]:
        return {i: self.rule_states[i] for i in rule_ids if i in self.rule_states}

    def watchlists(self) -> dict[str, frozenset[str]]:
        return {}

    def settings(self, user_ids: Sequence[str]) -> dict[str, Settings]:
        return {u: self.user_settings.get(u, Settings()) for u in user_ids}

    def digest_users(self) -> list[str]:
        return [u for u, s in self.user_settings.items() if s.digest]

    def admins(self) -> list[str]:
        return self.admin_ids

    def kinds_since(self, user_id: str, since_ms: int) -> dict[str, int]:
        return {}

    def watchlist(self, user_id: str) -> list[str]:
        return []


class Source:
    def __init__(self) -> None:
        self.snaps: list[Snapshot] = []

    def snapshots(self) -> list[Snapshot]:
        return self.snaps


def _job(n_assets: int = 150) -> tuple[FakeStore, Source, AlertsJob, list[tuple[str, str]]]:
    store = FakeStore()
    rid = 0
    for user in ("ciekawski", "spokojny"):
        store.add_channel(Channel(len(store.channels) + 1, user, "telegram", f"tg-{user}"))
    for i in range(n_assets):
        rid += 1
        store.rule_list.append(
            Rule(rid, f"c-{i}", "ciekawski", f"A{i}", parse_condition({"type": "regime"}), 60)
        )
    for i in range(5):
        rid += 1
        store.rule_list.append(
            Rule(rid, f"s-{i}", "spokojny", f"A{i}", parse_condition({"type": "regime"}))
        )
    store.admin_ids = ["admin"]
    store.add_channel(Channel(99, "admin", "telegram", "tg-admin"))
    sent: list[tuple[str, str]] = []

    def send(channel: Channel, message: Message, key: str) -> None:
        sent.append((channel.address, message.title))

    src = Source()
    job = AlertsJob(store, src, {"telegram": send})
    return store, src, job, sent


def test_crash_150_assets_change_regime_at_once() -> None:
    """Karta E13, „Zalew”: 150 aktywów zmienia reżim naraz → limit i grupowanie działają:
    każdy użytkownik dostaje jedno powiadomienie zbiorcze na kanał, alerty są w aplikacji,
    administrator dostaje jeden alert systemowy o krachu; godzina później limit trzyma."""
    store, src, job, sent = _job()
    src.snaps = [Snapshot(f"A{i}", NOON, regime="range") for i in range(150)]
    job.tick(NOON)  # pierwsza obserwacja: tylko stan
    assert sent == []
    src.snaps = [Snapshot(f"A{i}", NOON + MIN, regime="crisis") for i in range(150)]
    stats = job.tick(NOON + MIN)
    assert stats.fired == 155
    by_addr: dict[str, list[str]] = {}
    for addr, title in sent:
        by_addr.setdefault(addr, []).append(title)
    assert by_addr["tg-ciekawski"] == ["GoatCash: 150 alertów naraz"]
    assert by_addr["tg-spokojny"] == ["GoatCash: 5 alertów naraz"]
    assert by_addr["tg-admin"] == ["GoatCash (system): krach"]
    assert sum(1 for k in store.events if k.startswith("c-")) == 150  # w aplikacji każdy
    # powrót i kolejne zmiany w tej samej godzinie: dalej grupowanie i limit (10/h domyślnie)
    for step in range(2, 14):
        regime = "range" if step % 2 == 0 else "crisis"
        src.snaps = [Snapshot(f"A{i}", NOON + step * MIN, regime=regime) for i in range(150)]
        job.tick(NOON + step * MIN)
    per_hour = sum(1 for a, _ in sent if a == "tg-ciekawski")
    assert per_hour <= Settings().hourly_limit
    assert any("limit 10" in t for a, t in sent if a == "tg-ciekawski")
    assert sum(1 for a, _ in sent if a == "tg-admin") == 1  # system raz na godzinę na typ


def test_digest_and_quiet_through_job() -> None:
    store, src, job, sent = _job(n_assets=1)
    store.user_settings["spokojny"] = Settings(digest=True, digest_hour=13)
    src.snaps = [Snapshot("A0", NOON, regime="range")]
    job.tick(NOON)
    titles = [t for a, t in sent if a == "tg-spokojny"]
    assert titles == ["GoatCash: podsumowanie 2026-12-21"]
    job.tick(NOON + MIN)  # ten sam dzień: podsumowanie raz (klucz z datą)
    assert [t for a, t in sent if a == "tg-spokojny"] == titles


def test_job_survives_store_error() -> None:
    store, _src, job, _ = _job(n_assets=1)

    def boom() -> list[Rule]:
        raise RuntimeError("baza niedostępna")

    store.rules = boom  # type: ignore[method-assign]
    stats = job.tick(NOON)
    assert stats.fired == 0


def test_job_only_with_flag_and_alerts_account_url() -> None:
    from goatcash.alerts.api import alerts_job_from_env  # noqa: PLC0415

    assert alerts_job_from_env({}) is None
    assert alerts_job_from_env({"GOATCASH_ALERTS_ENABLED": "1"}) is None  # bez konta alerts
    assert alerts_job_from_env({"GOATCASH_ALERTS_DATABASE_URL": "postgresql://x"}) is None
    job = alerts_job_from_env(
        {"GOATCASH_ALERTS_ENABLED": "1", "GOATCASH_ALERTS_DATABASE_URL": "postgresql://x"}
    )
    assert job is not None  # połączenie leniwe: bez bazy tylko konstrukcja
    assert dict(job.senders) == {}
