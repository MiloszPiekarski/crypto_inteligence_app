"""Reguły, stan, zdarzenia i dostarczenia alertów w Postgresie (roadmapa E13; migracja 0026).

Konto procesu worker (`goatcash_worker`, uprawnienia w `ensure-writer-role.sh`): odczyt reguł
i kanałów, zapis stanu reguł, zdarzeń i wierszy dostarczeń, UPDATE wyniku wysyłki i licznika
błędów kanału. Reguły zapisuje API kontem `goatcash_users`.

`record` zapisuje zdarzenia, wiersze dostarczeń i stany reguł w jednej transakcji: awaria
w środku cofa wszystko, a powtórzenie po restarcie daje te same klucze zdarzeń
(`ON CONFLICT (dedup_key) DO NOTHING`), więc ani nie gubi, ani nie dubluje alertu. Reguła
usunięta w międzyczasie przez użytkownika jest pomijana (INSERT … SELECT z istniejącej reguły
zamiast błędu klucza obcego, który cofnąłby cały przebieg).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import psycopg

from goatcash.alerts._impl.delivery import (
    CHANNEL_MAX_FAILURES,
    LEASE_MS,
    MAX_AGE_MS,
    Channel,
    ChannelKind,
    Claimed,
    Message,
    disabled_reason,
    pick_message,
)
from goatcash.alerts._impl.evaluator import RuleState, Triggered
from goatcash.alerts._impl.guard import Plan, Settings
from goatcash.alerts._impl.rules import Rule, RuleError, parse_condition
from goatcash.alerts._impl.telegram import LinkResult
from goatcash.alerts._impl.userstore import MAX_CHANNELS_PER_USER

log = logging.getLogger(__name__)


def _ts(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def _messages_json(by_lang: Mapping[str, Message]) -> str:
    return json.dumps(
        {k: {"title": m.title, "body": m.body, "link": m.link} for k, m in by_lang.items()}
    )


def _messages_from(raw: Any) -> dict[str, Message]:
    out: dict[str, Message] = {}
    if not isinstance(raw, dict):
        return out
    for k, v in cast(dict[str, Any], raw).items():
        if not isinstance(v, dict):
            continue
        m = cast(dict[str, Any], v)
        title, body, link = m.get("title"), m.get("body"), m.get("link")
        if isinstance(title, str) and isinstance(body, str):
            out[k] = Message(title, body, link if isinstance(link, str) else None)
    return out


_RULES = """
SELECT r.alert_rule_id, r.public_id, r.user_id, a.symbol, r.condition,
       extract(epoch FROM r.cooldown)::int, coalesce(p.language, 'pl')
FROM alert_rules r
LEFT JOIN assets a ON a.asset_id = r.asset_id
LEFT JOIN profiles p ON p.user_id = r.user_id
WHERE r.active AND p.blocked_at IS NULL  -- konto zablokowane: bez alertów (recenzja PR 2, W6)
ORDER BY r.alert_rule_id
"""


def _fan_out(conn: psycopg.Connection[Any], event_id: int, user_id: str, not_before: int) -> None:
    """Wiersz dostarczenia na każdy zweryfikowany, niewyłączony kanał właściciela."""
    conn.execute(
        "INSERT INTO deliveries (alert_event_id, channel_id, status, next_attempt_at) "
        "SELECT %s, channel_id, 'pending', %s FROM notification_channels "
        "WHERE user_id = %s AND verified AND disabled_at IS NULL AND NOT EXISTS ("
        "SELECT 1 FROM profiles p WHERE p.user_id = %s AND p.blocked_at IS NOT NULL) "
        "ON CONFLICT (alert_event_id, channel_id) DO NOTHING",
        (event_id, _ts(not_before), user_id, user_id),
    )


class PostgresAlertStore:
    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None

    def _c(self) -> psycopg.Connection[Any]:
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
            self._conn.autocommit = True
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()

    # --- reguły i stan ---

    def rules(self) -> list[Rule]:
        """Aktywne reguły; reguła o złym warunku jest pomijana z wpisem w logu (bez treści)."""
        out: list[Rule] = []
        for r in self._c().execute(_RULES).fetchall():
            try:
                cond = parse_condition(r[4])
            except RuleError as exc:
                log.warning("reguła %s pominięta: %s", r[1], exc)
                continue
            lang = str(r[6]) if str(r[6]) in ("pl", "en") else "pl"
            out.append(Rule(int(r[0]), str(r[1]), str(r[2]), r[3], cond, int(r[5]), True, lang))
        return out

    def states(self, rule_ids: Sequence[int]) -> dict[int, RuleState]:
        rows = (
            self._c()
            .execute(
                "SELECT alert_rule_id, state FROM alert_rule_state WHERE alert_rule_id = ANY(%s)",
                (list(rule_ids),),
            )
            .fetchall()
        )
        return {int(r[0]): RuleState.from_json(r[1]) for r in rows}

    def record(
        self,
        fired: Sequence[Triggered],
        states: Mapping[int, RuleState],
        messages: Mapping[str, Mapping[str, Message]],
        plan: Plan | None = None,
    ) -> int:
        new = 0
        quiet: Mapping[str, int] = plan.not_before if plan is not None else {}
        silent = plan.in_app_only if plan is not None else frozenset[str]()
        conn = self._c()
        with conn.transaction():
            for t in fired:
                value = t.value[:300] if isinstance(t.value, str) else t.value
                payload = {"asset": t.asset, "kind": t.kind, "value": value}
                row = conn.execute(
                    "INSERT INTO alert_events "
                    "(alert_rule_id, user_id, triggered_at, dedup_key, payload, messages) "
                    "SELECT alert_rule_id, user_id, %s, %s, %s, %s FROM alert_rules "
                    "WHERE alert_rule_id = %s "
                    "ON CONFLICT (dedup_key) DO NOTHING RETURNING alert_event_id",
                    (
                        _ts(t.at_ms),
                        t.dedup_key,
                        json.dumps(payload),
                        _messages_json(messages.get(t.dedup_key, {})),
                        t.rule.rule_id,
                    ),
                ).fetchone()
                if row is None:
                    continue
                new += 1
                if t.dedup_key not in silent:
                    _fan_out(conn, row[0], t.user_id, quiet.get(t.dedup_key, t.at_ms))
            for n in plan.notices if plan is not None else ():
                row = conn.execute(
                    "INSERT INTO alert_events "
                    "(user_id, kind, triggered_at, dedup_key, payload, messages) "
                    "SELECT id, %s, %s, %s, '{}', %s FROM \"user\" WHERE id = %s "
                    "ON CONFLICT (dedup_key) DO NOTHING RETURNING alert_event_id",
                    (n.kind, _ts(n.at_ms), n.dedup_key, _messages_json(n.messages), n.user_id),
                ).fetchone()
                if row is None:
                    continue
                new += 1
                _fan_out(conn, row[0], n.user_id, n.not_before_ms or n.at_ms)
            for rule_id, st in states.items():
                conn.execute(
                    "INSERT INTO alert_rule_state (alert_rule_id, state, updated_at) "
                    "SELECT alert_rule_id, %s, now() FROM alert_rules WHERE alert_rule_id = %s "
                    "ON CONFLICT (alert_rule_id) DO UPDATE "
                    "SET state = EXCLUDED.state, updated_at = EXCLUDED.updated_at",
                    (json.dumps(st.as_json()), rule_id),
                )
        return new

    # --- dane ochrony przed zalewem, podsumowania i monitoringu (guard.py) ---

    def sent_last_hour(self, user_ids: Sequence[str], now_ms: int) -> dict[str, int]:
        """Zdarzenia z wysyłką (choć jeden wiersz dostarczenia) zapisane w ostatniej godzinie
        (czas bazy; `now_ms` tylko dla zgodności z magazynem w pamięci)."""
        del now_ms
        rows = (
            self._c()
            .execute(
                "SELECT e.user_id, count(DISTINCT e.alert_event_id) FROM alert_events e "
                "JOIN deliveries d ON d.alert_event_id = e.alert_event_id "
                # od chwili zapisu, nie migawki: migawka bywa starsza niż godzina (świeca
                # godzinowa, przerwa workera), a limit dotyczy wysłanych (recenzja PR 2, W2)
                "WHERE e.user_id = ANY(%s) AND e.created_at > now() - interval '1 hour' "
                "GROUP BY e.user_id",
                (list(user_ids),),
            )
            .fetchall()
        )
        return {str(r[0]): int(r[1]) for r in rows}

    def settings(self, user_ids: Sequence[str]) -> dict[str, Settings]:
        rows = (
            self._c()
            .execute(
                "SELECT u.id, s.timezone, s.quiet_from, s.quiet_to, s.hourly_limit, s.digest, "
                "s.digest_hour, coalesce(p.language, 'pl') FROM \"user\" u "
                "LEFT JOIN alert_settings s ON s.user_id = u.id "
                "LEFT JOIN profiles p ON p.user_id = u.id WHERE u.id = ANY(%s)",
                (list(user_ids),),
            )
            .fetchall()
        )
        out: dict[str, Settings] = {}
        for r in rows:
            base = Settings(language=str(r[7]) if r[7] in ("pl", "en") else "pl")
            if r[1] is None:
                out[str(r[0])] = base
                continue
            out[str(r[0])] = Settings(
                str(r[1]),
                None if r[2] is None else int(r[2]),
                None if r[3] is None else int(r[3]),
                int(r[4]),
                bool(r[5]),
                int(r[6]),
                base.language,
            )
        return out

    def digest_users(self) -> list[str]:
        rows = (
            self._c()
            .execute(
                "SELECT s.user_id FROM alert_settings s LEFT JOIN profiles p "
                "ON p.user_id = s.user_id WHERE s.digest AND p.blocked_at IS NULL"
            )
            .fetchall()
        )
        return [str(r[0]) for r in rows]

    def admins(self) -> list[str]:
        rows = (
            self._c()
            .execute("SELECT user_id FROM profiles WHERE role = 'admin' AND blocked_at IS NULL")
            .fetchall()
        )
        return [str(r[0]) for r in rows]

    def kinds_since(self, user_id: str, since_ms: int) -> dict[str, int]:
        rows = (
            self._c()
            .execute(
                "SELECT coalesce(payload->>'kind', kind), count(*) FROM alert_events "
                "WHERE user_id = %s AND triggered_at > %s AND kind IN ('rule', 'system') "
                "GROUP BY 1",
                (user_id, _ts(since_ms)),
            )
            .fetchall()
        )
        return {str(r[0]): int(r[1]) for r in rows}

    def watchlist(self, user_id: str) -> list[str]:
        rows = (
            self._c()
            .execute(
                "SELECT DISTINCT a.symbol FROM watchlists w "
                "CROSS JOIN LATERAL unnest(w.asset_ids) AS x(asset_id) "
                "JOIN assets a ON a.asset_id = x.asset_id WHERE w.user_id = %s ORDER BY 1",
                (user_id,),
            )
            .fetchall()
        )
        return [str(r[0]) for r in rows]

    def watchlists(self) -> dict[str, frozenset[str]]:
        """Watchlisty właścicieli reguł bez aktywa (reguły `news`)."""
        rows = (
            self._c()
            .execute(
                "SELECT w.user_id, array_agg(DISTINCT a.symbol) FROM watchlists w "
                "CROSS JOIN LATERAL unnest(w.asset_ids) AS x(asset_id) "
                "JOIN assets a ON a.asset_id = x.asset_id "
                "WHERE w.user_id IN (SELECT user_id FROM alert_rules "
                "WHERE active AND asset_id IS NULL) GROUP BY w.user_id"
            )
            .fetchall()
        )
        return {str(r[0]): frozenset(str(x) for x in r[1]) for r in rows}

    # --- bot Telegrama (telegram.py) ---

    def telegram_offset(self) -> int:
        row = (
            self._c()
            .execute("SELECT value FROM alert_cursor WHERE name = 'telegram_updates'")
            .fetchone()
        )
        return 0 if row is None else int(row[0])

    def save_telegram_offset(self, offset: int) -> None:
        self._c().execute(
            "INSERT INTO alert_cursor (name, value) VALUES ('telegram_updates', %s) "
            "ON CONFLICT (name) DO UPDATE SET value = EXCLUDED.value",
            (offset,),
        )

    def link_telegram(self, code_hash: str, chat_id: str, now_ms: int) -> LinkResult:
        """Kod ważny i nieużyty → zużyty; czat zweryfikowany albo ponownie włączony. Atomowo
        (UPDATE … WHERE used_at IS NULL: drugi /start z tym samym kodem nic nie robi). Limit
        kanałów konta pod tą samą blokadą doradczą co API (`userstore._upsert`): przy pełnym
        koncie kod jest zużyty, a kanał nie powstaje (recenzja PR 2, W5)."""
        conn = self._c()
        with conn.transaction():
            row = conn.execute(
                "UPDATE telegram_link_codes SET used_at = %s WHERE code_hash = %s "
                "AND used_at IS NULL AND expires_at > %s RETURNING user_id",
                (_ts(now_ms), code_hash, _ts(now_ms)),
            ).fetchone()
            if row is None:
                return "invalid"
            user = str(row[0])
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"notification_channels:{user}",),
            )
            exists = conn.execute(
                "SELECT 1 FROM notification_channels WHERE user_id = %s AND kind = 'telegram' "
                "AND address = %s",
                (user, chat_id),
            ).fetchone()
            if exists is None:
                count = conn.execute(
                    "SELECT count(*) FROM notification_channels WHERE user_id = %s", (user,)
                ).fetchone()
                if count is not None and int(count[0]) >= MAX_CHANNELS_PER_USER:
                    return "full"
                conn.execute(
                    "INSERT INTO notification_channels "
                    "(public_id, user_id, kind, address, verified, language) "
                    "SELECT gen_random_uuid(), %s, 'telegram', %s, true, "
                    "coalesce((SELECT language FROM profiles WHERE user_id = %s), 'pl')",
                    (user, chat_id, user),
                )
            else:
                conn.execute(
                    "UPDATE notification_channels SET disabled_at = NULL, "
                    "disabled_reason = NULL, failures = 0 WHERE user_id = %s "
                    "AND kind = 'telegram' AND address = %s AND disabled_at IS NOT NULL",
                    (user, chat_id),
                )
            return "linked"

    def chat_user(self, chat_id: str) -> str | None:
        row = (
            self._c()
            .execute(
                "SELECT user_id FROM notification_channels WHERE kind = 'telegram' "
                # najstarszy kanał czatu (jednoznacznie, recenzja PR 2, W5)
                "AND address = %s AND verified AND disabled_at IS NULL "
                "ORDER BY channel_id LIMIT 1",
                (chat_id,),
            )
            .fetchone()
        )
        return None if row is None else str(row[0])

    def rule_count(self, user_id: str) -> int:
        row = (
            self._c()
            .execute("SELECT count(*) FROM alert_rules WHERE user_id = %s AND active", (user_id,))
            .fetchone()
        )
        return 0 if row is None else int(row[0])

    def unlink_telegram(self, chat_id: str) -> bool:
        rows = (
            self._c()
            .execute(
                "UPDATE notification_channels SET disabled_at = now(), "
                "disabled_reason = 'wypisany' WHERE kind = 'telegram' AND address = %s "
                "AND disabled_at IS NULL RETURNING channel_id",
                (chat_id,),
            )
            .fetchall()
        )
        return bool(rows)

    # --- dostarczenia ---

    def claim(
        self, limit: int, now_ms: int, kinds: Sequence[ChannelKind], lease_ms: int = LEASE_MS
    ) -> list[Claimed]:
        if not kinds:
            return []
        now = _ts(now_ms)
        rows = (
            self._c()
            .execute(
                "WITH s AS ("
                " SELECT d.delivery_id FROM deliveries d"
                " JOIN notification_channels c ON c.channel_id = d.channel_id"
                " WHERE d.status = 'pending' AND d.next_attempt_at <= %(now)s"
                " AND (d.lease_until IS NULL OR d.lease_until <= %(now)s)"
                " AND c.disabled_at IS NULL AND c.kind = ANY(%(kinds)s)"
                " AND EXISTS (SELECT 1 FROM alert_events e"
                " WHERE e.alert_event_id = d.alert_event_id AND e.triggered_at > %(oldest)s)"
                " ORDER BY d.next_attempt_at, d.delivery_id LIMIT %(limit)s"
                " FOR UPDATE OF d SKIP LOCKED),"
                " u AS (UPDATE deliveries d SET lease_until = %(lease)s, attempts = d.attempts + 1"
                " FROM s WHERE d.delivery_id = s.delivery_id"
                " RETURNING d.delivery_id, d.attempts, d.channel_id, d.alert_event_id)"
                " SELECT u.delivery_id, u.attempts, c.channel_id, c.user_id, c.kind, c.address,"
                " c.language, e.messages, c.public_id FROM u"
                " JOIN notification_channels c ON c.channel_id = u.channel_id"
                " JOIN alert_events e ON e.alert_event_id = u.alert_event_id"
                " ORDER BY u.delivery_id",
                {
                    "now": now,
                    "kinds": list(kinds),
                    "limit": limit,
                    "lease": now + timedelta(milliseconds=lease_ms),
                    "oldest": now - timedelta(milliseconds=MAX_AGE_MS),
                },
            )
            .fetchall()
        )
        out: list[Claimed] = []
        for r in rows:
            ch = Channel(int(r[2]), str(r[3]), r[4], str(r[5]), str(r[6]), str(r[8]))
            msgs = _messages_from(r[7]) or {"pl": Message("GoatCash", "Alert")}
            msg = pick_message(msgs, ch.language)
            out.append(Claimed(int(r[0]), ch, msg, int(r[1]), now_ms + lease_ms))
        return out

    def sent(self, c: Claimed, now_ms: int) -> None:
        conn = self._c()
        with conn.transaction():
            row = conn.execute(
                "UPDATE deliveries SET status = 'sent', sent_at = %s, lease_until = NULL, "
                "last_error = NULL WHERE delivery_id = %s AND status = 'pending' "
                "AND lease_until = %s RETURNING channel_id",
                (_ts(now_ms), c.delivery_id, _ts(c.lease_until_ms)),
            ).fetchone()
            if row is not None:
                conn.execute(
                    "UPDATE notification_channels SET failures = 0 "
                    "WHERE channel_id = %s AND failures <> 0",
                    (row[0],),
                )

    def retry(self, c: Claimed, error: str, next_ms: int) -> None:
        self._c().execute(
            "UPDATE deliveries SET lease_until = NULL, next_attempt_at = %s, last_error = %s "
            "WHERE delivery_id = %s AND status = 'pending' AND lease_until = %s",
            (_ts(next_ms), error[:500], c.delivery_id, _ts(c.lease_until_ms)),
        )

    def failed(self, c: Claimed, error: str, *, gone: bool = False) -> int | None:
        conn = self._c()
        with conn.transaction():
            row = conn.execute(
                "UPDATE deliveries SET status = 'failed', lease_until = NULL, last_error = %s "
                "WHERE delivery_id = %s AND status = 'pending' AND lease_until = %s "
                "RETURNING channel_id",
                (error[:500], c.delivery_id, _ts(c.lease_until_ms)),
            ).fetchone()
            if row is None:
                return None
            off = conn.execute(
                "UPDATE notification_channels c SET failures = c.failures + 1, "
                "disabled_at = CASE WHEN o.was IS NULL "
                " AND (%(gone)s OR c.failures + 1 >= %(max)s) THEN now() ELSE c.disabled_at END, "
                "disabled_reason = CASE WHEN o.was IS NULL "
                " AND (%(gone)s OR c.failures + 1 >= %(max)s) THEN %(reason)s "
                " ELSE c.disabled_reason END "
                "FROM (SELECT channel_id, disabled_at AS was FROM notification_channels "
                " WHERE channel_id = %(id)s FOR UPDATE) o "
                "WHERE c.channel_id = o.channel_id "
                "RETURNING o.was IS NULL AND c.disabled_at IS NOT NULL",
                {
                    "gone": gone,
                    "max": CHANNEL_MAX_FAILURES,
                    "reason": disabled_reason(error, gone=gone),
                    "id": row[0],
                },
            ).fetchone()
            if off is None or not off[0]:
                return None
            # kanał właśnie wyłączony: jego oczekujące wiersze kończą się błędem (bez zalewu
            # starych alertów po ponownym włączeniu kanału; recenzja PR 1, U3)
            conn.execute(
                "UPDATE deliveries SET status = 'failed', lease_until = NULL, "
                "last_error = 'kanał wyłączony' WHERE channel_id = %s AND status = 'pending'",
                (row[0],),
            )
            return int(row[0])
