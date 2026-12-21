"""Publiczny interfejs modułu alerts: powiadomienia o sygnałach na Telegram i poranny brief
(ADR-0011, etap E19c, pkt 3); od E13 (rozmowa 08 ścieżki produktu) reguły alertów
użytkowników, ewaluator z histerezą, dostarczenia dokładnie raz i kanały (eksporty E13 na
końcu, granica z E19c: `docs/produkt/stan/08.md`)."""

# E13: reguły i kanały użytkowników (rozmowa 08; nazwy E13 bez kolizji z E19c)
from goatcash.alerts._impl.channels import (
    PUSH_HOSTS,
    email_sender,
    push_endpoint_ok,
    senders_from_env,
    telegram_channel_sender,
    vapid_public_key,
    web_push_sender,
)
from goatcash.alerts._impl.delivery import (
    CHANNEL_KINDS,
    CHANNEL_MAX_FAILURES,
    AlertStore,
    Channel,
    ChannelKind,
    Claimed,
    GoneError,
    InMemoryAlertStore,
    Message,
    Outcome,
    PermanentError,
    TransientError,
    backoff_ms,
)
from goatcash.alerts._impl.delivery import MAX_ATTEMPTS as DELIVERY_MAX_ATTEMPTS
from goatcash.alerts._impl.delivery import deliver as deliver_alerts
from goatcash.alerts._impl.engine import RunStats, run_rules
from goatcash.alerts._impl.evaluator import (
    Evaluator,
    NewsItem,
    RuleState,
    Snapshot,
    Triggered,
    evaluate_rule,
)
from goatcash.alerts._impl.guard import (
    GROUP_MIN,
    Notice,
    Plan,
    Settings,
    digest_due,
    digest_notice,
    market_anomalies,
    plan,
    quiet_until,
    system_notices,
)
from goatcash.alerts._impl.job import (
    DATABASE_URL_ENV,
    ENABLED_ENV,
    AlertsJob,
    TickStats,
    alerts_enabled,
    alerts_job_from_env,
    evaluate_all,
)
from goatcash.alerts._impl.messages import render, render_all
from goatcash.alerts._impl.notify import (
    BRIEF_HOUR_UTC,
    CHAT_ENV,
    DISCLAIMER,
    MAX_ATTEMPTS,
    TOKEN_ENV,
    InMemoryNotificationStore,
    NotificationStore,
    Pending,
    PostgresNotificationStore,
    Sender,
    TransientSendError,
    brief_message,
    carry_message,
    deliver,
    enqueue_brief,
    enqueue_carry,
    enqueue_signals,
    expires_ms,
    sender_from_env,
    signal_message,
    telegram_sender,
)
from goatcash.alerts._impl.rules import (
    RULE_TYPES,
    Condition,
    Rule,
    RuleError,
    describe,
    needs_asset,
    parse_condition,
)
from goatcash.alerts._impl.source import PostgresSnapshotSource
from goatcash.alerts._impl.store import PostgresAlertStore
from goatcash.alerts._impl.telegram import TelegramBot, code_hash

__all__ = [
    "BRIEF_HOUR_UTC",
    "CHAT_ENV",
    "DISCLAIMER",
    "MAX_ATTEMPTS",
    "TOKEN_ENV",
    "InMemoryNotificationStore",
    "NotificationStore",
    "Pending",
    "PostgresNotificationStore",
    "Sender",
    "TransientSendError",
    "brief_message",
    "carry_message",
    "deliver",
    "enqueue_brief",
    "enqueue_carry",
    "enqueue_signals",
    "expires_ms",
    "sender_from_env",
    "signal_message",
    "telegram_sender",
]

# E13 (rozmowa 08): osobna lista, bez przestawiania eksportów E19c
__all__ += [
    "CHANNEL_KINDS",
    "CHANNEL_MAX_FAILURES",
    "DELIVERY_MAX_ATTEMPTS",
    "PUSH_HOSTS",
    "RULE_TYPES",
    "AlertStore",
    "Channel",
    "ChannelKind",
    "Claimed",
    "Condition",
    "Evaluator",
    "GoneError",
    "InMemoryAlertStore",
    "Message",
    "NewsItem",
    "Outcome",
    "PermanentError",
    "PostgresAlertStore",
    "Rule",
    "RuleError",
    "RuleState",
    "RunStats",
    "Snapshot",
    "TransientError",
    "Triggered",
    "backoff_ms",
    "deliver_alerts",
    "describe",
    "email_sender",
    "evaluate_rule",
    "needs_asset",
    "parse_condition",
    "push_endpoint_ok",
    "render",
    "render_all",
    "run_rules",
    "senders_from_env",
    "telegram_channel_sender",
    "vapid_public_key",
    "web_push_sender",
]

# E13 PR 2 (rozmowa 08): zalew, cisza, podsumowanie, monitoring, zadanie workera
__all__ += [
    "DATABASE_URL_ENV",
    "ENABLED_ENV",
    "GROUP_MIN",
    "AlertsJob",
    "Notice",
    "Plan",
    "PostgresSnapshotSource",
    "Settings",
    "TelegramBot",
    "TickStats",
    "alerts_enabled",
    "alerts_job_from_env",
    "code_hash",
    "digest_due",
    "digest_notice",
    "evaluate_all",
    "market_anomalies",
    "plan",
    "quiet_until",
    "system_notices",
]
