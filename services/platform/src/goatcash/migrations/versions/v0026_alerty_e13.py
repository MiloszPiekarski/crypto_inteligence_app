"""Alerty użytkowników (roadmapa E13, rozmowa 08 ścieżki produktu, ADR-0013).

Revision ID: 0026
Poprzednia: 0025
Utworzono: 2026-12-20

Tabele `alert_rules`, `alert_events`, `deliveries` i `notification_channels` istnieją od v0001,
ale do E13 nic ich nie używało (inwentaryzacja E13-1, E13-3). Migracja tylko dodaje:

- `alert_rules`: `updated_at`, kontrola kształtu warunku (obiekt z polem `type`; pełna
  walidacja w `goatcash.alerts`), zakres okresu wyciszenia, indeks aktywnych reguł po aktywie;
- `alert_rule_state`: stan reguły (histereza, ostatni reżim, ostatnie odpalenie) osobno od
  reguły, więc worker zapisuje stan bez prawa UPDATE na regułach użytkownika;
- `alert_events`: właściciel (`user_id`, skrzynka w aplikacji), treść w językach
  (`messages`), `read_at`;
- `deliveries`: dzierżawa (`lease_until`), termin kolejnej próby (`next_attempt_at`),
  `created_at` (opóźnienie dostarczenia do bramki G13), indeks oczekujących;
- `notification_channels`: licznik kolejnych błędów, wyłączenie z powodem, język;
- `alert_settings`: ciche godziny w strefie czasowej użytkownika, limit na godzinę,
  podsumowanie dzienne (zakres 5 i 6);
- `telegram_link_codes`: jednorazowe kody powiązania czatu Telegrama (skrót SHA-256 kodu,
  nie sam kod), `alert_cursor`: ostatnia przetworzona aktualizacja Bot API.

Uprawnienia kont (worker, users) nadaje `infra/compose/staging/ensure-writer-role.sh` przy
wdrożeniu. Tabele z danymi użytkowników nie trafiają do `goatcash_readonly`, a SELECT na
`alert_rules` i `alert_events` z v0001 jest odbierany (reguły i treść alertów mają właściciela).
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_UP = """
ALTER TABLE alert_rules ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE alert_rules ADD CONSTRAINT alert_rules_condition_shape
    CHECK (jsonb_typeof(condition) = 'object' AND condition ? 'type'
           AND pg_column_size(condition) <= 2048);
ALTER TABLE alert_rules ADD CONSTRAINT alert_rules_cooldown_range
    CHECK (cooldown BETWEEN interval '1 minute' AND interval '7 days');
CREATE INDEX alert_rules_active_asset ON alert_rules (asset_id) WHERE active;
CREATE INDEX alert_rules_user ON alert_rules (user_id);

CREATE TABLE alert_rule_state (
    alert_rule_id bigint PRIMARY KEY REFERENCES alert_rules ON DELETE CASCADE,
    state         jsonb NOT NULL CHECK (jsonb_typeof(state) = 'object'),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE alert_events ADD COLUMN user_id text REFERENCES "user" ON DELETE CASCADE;
UPDATE alert_events e SET user_id = r.user_id FROM alert_rules r
    WHERE r.alert_rule_id = e.alert_rule_id;
ALTER TABLE alert_events ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE alert_events ADD COLUMN messages jsonb NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(messages) = 'object' AND pg_column_size(messages) <= 16384);
ALTER TABLE alert_events ADD COLUMN read_at timestamptz;
ALTER TABLE alert_events ADD CONSTRAINT alert_events_dedup_key_len
    CHECK (length(dedup_key) BETWEEN 1 AND 200);
CREATE INDEX alert_events_inbox ON alert_events (user_id, triggered_at DESC);

ALTER TABLE deliveries ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE deliveries ADD COLUMN lease_until timestamptz;
ALTER TABLE deliveries ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE deliveries ADD CONSTRAINT deliveries_sent_has_time
    CHECK (status <> 'sent' OR sent_at IS NOT NULL);
ALTER TABLE deliveries ADD CONSTRAINT deliveries_error_len CHECK (length(last_error) <= 500);
CREATE INDEX deliveries_pending ON deliveries (next_attempt_at) WHERE status = 'pending';

ALTER TABLE notification_channels ADD COLUMN failures integer NOT NULL DEFAULT 0
    CHECK (failures >= 0);
ALTER TABLE notification_channels ADD COLUMN disabled_at timestamptz;
ALTER TABLE notification_channels ADD COLUMN disabled_reason text
    CHECK (length(disabled_reason) <= 200);
ALTER TABLE notification_channels ADD COLUMN language text NOT NULL DEFAULT 'pl'
    CHECK (language IN ('pl', 'en'));
ALTER TABLE notification_channels ADD CONSTRAINT notification_channels_address_len
    CHECK (length(address) BETWEEN 1 AND 1024);

CREATE TABLE alert_settings (
    user_id      text PRIMARY KEY REFERENCES "user" ON DELETE CASCADE,
    timezone     text NOT NULL DEFAULT 'Europe/Warsaw' CHECK (length(timezone) BETWEEN 1 AND 64),
    quiet_from   smallint CHECK (quiet_from BETWEEN 0 AND 23),
    quiet_to     smallint CHECK (quiet_to BETWEEN 0 AND 23),
    hourly_limit smallint NOT NULL DEFAULT 10 CHECK (hourly_limit BETWEEN 1 AND 60),
    digest       boolean NOT NULL DEFAULT false,
    digest_hour  smallint NOT NULL DEFAULT 7 CHECK (digest_hour BETWEEN 0 AND 23),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    CHECK ((quiet_from IS NULL) = (quiet_to IS NULL))
);

CREATE TABLE telegram_link_codes (
    code_hash  text PRIMARY KEY CHECK (code_hash ~ '^[0-9a-f]{64}$'),
    user_id    text NOT NULL REFERENCES "user" ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    used_at    timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (expires_at > created_at)
);
CREATE INDEX telegram_link_codes_user ON telegram_link_codes (user_id);

CREATE TABLE alert_cursor (
    name  text PRIMARY KEY CHECK (name IN ('telegram_updates')),
    value bigint NOT NULL
);

-- v0001 dał goatcash_readonly SELECT na alert_rules i alert_events (pętla GRANTS); od E13
-- mają właściciela i treść alertów, więc to dane użytkowników jak notification_channels
-- (recenzja PR 1, W3)
REVOKE SELECT ON alert_rules, alert_events FROM goatcash_readonly;
"""

_DOWN = """
GRANT SELECT ON alert_rules, alert_events TO goatcash_readonly;
DROP TABLE alert_cursor;
DROP TABLE telegram_link_codes;
DROP TABLE alert_settings;
ALTER TABLE notification_channels DROP CONSTRAINT notification_channels_address_len;
ALTER TABLE notification_channels DROP COLUMN language;
ALTER TABLE notification_channels DROP COLUMN disabled_reason;
ALTER TABLE notification_channels DROP COLUMN disabled_at;
ALTER TABLE notification_channels DROP COLUMN failures;
DROP INDEX deliveries_pending;
ALTER TABLE deliveries DROP CONSTRAINT deliveries_error_len;
ALTER TABLE deliveries DROP CONSTRAINT deliveries_sent_has_time;
ALTER TABLE deliveries DROP COLUMN next_attempt_at;
ALTER TABLE deliveries DROP COLUMN lease_until;
ALTER TABLE deliveries DROP COLUMN created_at;
DROP INDEX alert_events_inbox;
ALTER TABLE alert_events DROP CONSTRAINT alert_events_dedup_key_len;
ALTER TABLE alert_events DROP COLUMN read_at;
ALTER TABLE alert_events DROP COLUMN messages;
ALTER TABLE alert_events DROP COLUMN user_id;
DROP TABLE alert_rule_state;
DROP INDEX alert_rules_user;
DROP INDEX alert_rules_active_asset;
ALTER TABLE alert_rules DROP CONSTRAINT alert_rules_cooldown_range;
ALTER TABLE alert_rules DROP CONSTRAINT alert_rules_condition_shape;
ALTER TABLE alert_rules DROP COLUMN updated_at;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
