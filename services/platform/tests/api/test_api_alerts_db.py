"""Alerty użytkowników na prawdziwym Postgresie (E13, rozmowa 08): `PostgresAlertUserStore`
kontem `goatcash_users` z prawdziwego `ensure-writer-role.sh users`.

- te same testy co na magazynie w pamięci (`test_api_alerts.py`): CRUD reguł i kanałów,
  walidacja, limity, 0 IDOR, zmiana warunku kasuje stan reguły, kod Telegrama (w bazie tylko
  skrót, jednorazowy, wygasły nieważny, limit 5), ustawienia, skrzynka, wypisanie;
- lista uprawnień w skrypcie wystarcza kodowi API (każda operacja kontem `goatcash_users`),
  a konto nie ma więcej (`test_api_account_db.py`, lista zakazanych zapytań);
- kod powiązania zużyty dwoma połączeniami naraz wiąże najwyżej jeden czat; limit reguł
  trzyma się przy dwóch połączeniach naraz (blokada doradcza).
Marker `db` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL`.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import auth_data as ad
import psycopg
import pytest
import test_api_alerts as ta
from alembic import command
from alembic.config import Config
from api_data import backtest_data, clock, reader
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.alerts.api import (
    MAX_RULES_PER_USER,
    AlertsTooManyError,
    PostgresAlertUserStore,
    link_code_hash,
    parse_condition,
)
from goatcash.http_api.app import create_app
from goatcash.users.api import PostgresAccountStore

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = ROOT / "services/platform"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
KEYS = ta.KEYS


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as conn:
            for symbol in ad.ASSET_SYMBOLS:
                conn.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
        yield url


@pytest.fixture(scope="module")
def users_url(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    return writer_account(db_url, tmp_path_factory.mktemp("compose"), "users")


def admin(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


class PgHooks:
    """Podmiany atrap `test_api_alerts` (stan reguły, wyłączenie kanału, zdarzenia, kody)
    na zapisy w bazie kontem administratora (jak worker)."""

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url

    def seed_state(self, client: ad.Api, rule_id: int) -> None:
        admin(
            self.db_url,
            "INSERT INTO alert_rule_state (alert_rule_id, state) VALUES (%s, '{\"armed\": false}')",
            (rule_id,),
        )

    def disable(self, client: ad.Api, public_id: UUID) -> None:
        admin(
            self.db_url,
            "UPDATE notification_channels SET disabled_at = now(), failures = 5, "
            "disabled_reason = '5 nieudanych wysyłek z rzędu' WHERE public_id = %s",
            (public_id,),
        )

    def failures(self, client: ad.Api, public_id: UUID) -> int:
        rows = admin(
            self.db_url,
            "SELECT failures FROM notification_channels WHERE public_id = %s",
            (public_id,),
        )
        return int(rows[0][0])

    def seed_events(self, client: ad.Api, user_id: str, n: int) -> list[int]:
        rule = admin(
            self.db_url,
            "INSERT INTO alert_rules (public_id, user_id, condition) "
            'VALUES (%s, %s, \'{"type": "flip"}\') RETURNING alert_rule_id',
            (uuid.uuid4(), user_id),
        )[0][0]
        ids: list[int] = []
        for i in range(n):
            msgs = {
                "pl": {"title": f"Alert {i}", "body": "treść", "link": None},
                "en": {
                    "title": f"Alert {i} en",
                    "body": "body",
                    "link": "https://app.goatcash.app",
                },
            }
            row = admin(
                self.db_url,
                "INSERT INTO alert_events (alert_rule_id, user_id, triggered_at, dedup_key, "
                "payload, messages) VALUES (%s, %s, %s, %s, '{}', %s) RETURNING alert_event_id",
                (
                    rule,
                    user_id,
                    clock() + timedelta(minutes=i),
                    f"k-{uuid.uuid4()}",
                    json.dumps(msgs),
                ),
            )
            ids.append(int(row[0][0]))
        return ids

    def stored_codes(self, client: ad.Api) -> dict[str, Any]:
        rows = admin(self.db_url, "SELECT code_hash, user_id, expires_at FROM telegram_link_codes")
        return {str(r[0]): (r[1], r[2]) for r in rows}

    def set_language(self, user_id: str, language: str) -> None:
        admin(
            self.db_url, "UPDATE profiles SET language = %s WHERE user_id = %s", (language, user_id)
        )


@pytest.fixture
def pg(db_url: str, users_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[ad.Api]:
    admin(db_url, 'DELETE FROM "user"')
    for u in (ad.ALICE, ad.BOB):
        admin(
            db_url,
            'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s)',
            (u, u, f"{u}@example.test"),
        )
    accounts = PostgresAccountStore.from_url(users_url)
    alerts = PostgresAlertUserStore.from_url(users_url)
    app = create_app(
        reader(),
        backtest_data=backtest_data(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=accounts,
        alert_users=alerts,
    )
    app.state.alerts_unsubscribe_secret = ta.SECRET
    hooks = PgHooks(db_url)
    monkeypatch.setattr(ta, "seed_state", hooks.seed_state)
    monkeypatch.setattr(ta, "disable", hooks.disable)
    monkeypatch.setattr(ta, "failures", hooks.failures)
    monkeypatch.setattr(ta, "seed_events", hooks.seed_events)
    monkeypatch.setattr(ta, "stored_codes", hooks.stored_codes)
    client = ad.Api(app)
    for who in (ta.A, ta.B):  # profil (język skrzynki) jak po pierwszym logowaniu
        assert client.get("/v1/me", headers=who).status_code == 200
    yield client
    alerts.close()
    accounts.close()


def test_rules_on_postgres(pg: ad.Api) -> None:
    ta.test_rule_crud(pg)
    ta.test_create_rule_returns_location_and_no_store(pg)
    ta.test_news_rule_may_cover_watchlist_but_others_need_asset(pg)


@pytest.mark.parametrize(("body", "fragment"), ta.INVALID_RULES)
def test_invalid_rule_on_postgres(pg: ad.Api, body: dict[str, Any], fragment: str) -> None:
    ta.test_invalid_rule_is_422_in_polish(pg, body, fragment)


def test_rule_limit_on_postgres(pg: ad.Api) -> None:
    ta.test_rule_limit_is_409_per_account(pg)


def test_condition_change_clears_state_on_postgres(pg: ad.Api) -> None:
    ta.test_condition_change_clears_rule_state(pg)


def test_channels_on_postgres(pg: ad.Api) -> None:
    ta.test_channels_email_and_web_push(pg)


def test_channel_limit_on_postgres(pg: ad.Api) -> None:
    ta.test_channel_limit_is_409(pg)


def test_enable_channel_on_postgres(pg: ad.Api) -> None:
    ta.test_enable_resets_disabled_channel(pg)


def test_email_verified_from_account_on_postgres(pg: ad.Api, db_url: str) -> None:
    admin(db_url, 'UPDATE "user" SET "emailVerified" = true WHERE id = %s', (ad.BOB,))
    assert ta.email_channel(pg, ta.B)["verified"] is True
    assert ta.email_channel(pg, ta.A)["verified"] is False


def test_telegram_codes_on_postgres(pg: ad.Api, monkeypatch: pytest.MonkeyPatch) -> None:
    ta.test_link_code_is_stored_only_as_hash(pg, monkeypatch)


def test_telegram_codes_single_use_and_limit_on_postgres(pg: ad.Api) -> None:
    ta.test_link_code_is_single_use_and_links_telegram(pg)
    ta.test_expired_or_unknown_link_code_is_invalid(pg)


def test_telegram_code_limit_on_postgres(pg: ad.Api) -> None:
    ta.test_link_codes_limited_to_five_active(pg)


def test_telegram_relink_on_postgres(pg: ad.Api) -> None:
    ta.test_relinking_disabled_telegram_enables_it(pg)


def test_settings_and_inbox_on_postgres(pg: ad.Api, db_url: str) -> None:
    ta.test_settings_defaults_and_roundtrip(pg)
    ids = ta.seed_events(pg, ad.ALICE, 3)
    ta.seed_events(pg, ad.BOB, 2)
    first = pg.get("/v1/alerts/inbox?limit=2", headers=ta.A).json()
    assert [i["id"] for i in first["items"]] == ids[::-1][:2]
    assert first["items"][0]["title"] == "Alert 2"
    PgHooks(db_url).set_language(ad.ALICE, "en")
    item = pg.get("/v1/alerts/inbox?limit=1", headers=ta.A).json()["items"][0]
    assert (item["title"], item["link"]) == ("Alert 2 en", "https://app.goatcash.app")
    r = pg.post("/v1/alerts/inbox/read", json={"ids": [ids[0]]}, headers=ta.A)
    assert r.json() == {"updated": 1}
    assert pg.post("/v1/alerts/inbox/read", json={"all": True}, headers=ta.A).json() == {
        "updated": 2
    }
    assert all(i["read_at"] is None for i in ta.inbox_items(pg, ta.B))


def test_unsubscribe_on_postgres(pg: ad.Api) -> None:
    ta.test_unsubscribe_disables_only_that_email_channel(pg)


def test_unsubscribe_bad_tokens_on_postgres(pg: ad.Api) -> None:
    ta.test_unsubscribe_rejects_bad_and_forged_tokens(pg)
    ta.test_unsubscribe_only_email_and_existing(pg)


def test_zero_idor_on_postgres(pg: ad.Api) -> None:
    assert ta.idor_violations(pg) == []


def test_token_of_unknown_user_cannot_write(pg: ad.Api) -> None:
    ghost = ad.bearer(ad.token(KEYS, "u-nie-istnieje"))
    body = {"asset": "BTC", "condition": ta.PRICE}
    assert pg.post("/v1/alerts/rules", json=body, headers=ghost).status_code == 401
    assert pg.post("/v1/alerts/telegram/link-code", headers=ghost).status_code == 401
    assert pg.post("/v1/alerts/channels", json={"kind": "email"}, headers=ghost).status_code == 401
    push = ta.web_push(ta.PUSH)
    assert pg.post("/v1/alerts/channels", json=push, headers=ghost).status_code == 401
    assert pg.put("/v1/alerts/settings", json={}, headers=ghost).status_code == 401


def test_link_code_consumed_once_under_race(users_url: str, db_url: str, pg: ad.Api) -> None:
    """Dwa połączenia zużywają ten sam kod naraz: dokładnie jedno powiązanie."""
    code = ta.link_code(pg, ta.A)["code"]
    stores = [PostgresAlertUserStore.from_url(users_url) for _ in range(2)]
    results: list[str | None] = []
    barrier = threading.Barrier(2)

    def use(i: int) -> None:
        barrier.wait()
        results.append(stores[i].consume_link_code(code, str(1000 + i), clock()))

    threads = [threading.Thread(target=use, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for s in stores:
        s.close()
    assert sorted(results, key=str) == sorted([ad.ALICE, None], key=str)
    chats = admin(db_url, "SELECT count(*) FROM notification_channels WHERE kind = 'telegram'")
    assert chats[0][0] == 1
    used = admin(
        db_url,
        "SELECT used_at IS NOT NULL FROM telegram_link_codes WHERE code_hash = %s",
        (link_code_hash(code),),
    )
    assert used == [(True,)]


def test_rule_limit_holds_under_concurrency(users_url: str, db_url: str, pg: ad.Api) -> None:
    admin(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, condition) "
        'SELECT gen_random_uuid(), %s, \'{"type": "flip"}\' FROM generate_series(1, %s)',
        (ad.ALICE, MAX_RULES_PER_USER - 1),
    )
    stores = [PostgresAlertUserStore.from_url(users_url) for _ in range(2)]
    errors: list[Exception] = []
    barrier = threading.Barrier(2)
    cond = parse_condition({"type": "flip"})

    def add(i: int) -> None:
        barrier.wait()
        try:
            stores[i].create_rule(ad.ALICE, "BTC", cond, 600, True)
        except AlertsTooManyError as exc:
            errors.append(exc)

    threads = [threading.Thread(target=add, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for s in stores:
        s.close()
    assert len(errors) == 1
    count = admin(db_url, "SELECT count(*) FROM alert_rules WHERE user_id = %s", (ad.ALICE,))
    assert count[0][0] == MAX_RULES_PER_USER
