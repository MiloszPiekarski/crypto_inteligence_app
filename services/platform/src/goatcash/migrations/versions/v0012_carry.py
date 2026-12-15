"""Carry: premia kontraktów i dziennik sygnałów carry (krok S9, decyzja S25).

Revision ID: 0012
Poprzednia: 0011
Utworzono: 2026-12-15

Tabela `premium_index` (hypertable jak `funding_rates`): premia kontraktu wieczystego względem
indeksu spot ze świecy 1 h (zamknięcie świecy `ts`), z giełdy (`source`). Zapis kontem ingest.

Tabela `carry_signals`: każdy sygnał carry zapisany przed faktem (`created_at` najpóźniej
godzinę po `as_of`) z planem (para, giełda, chwila decyzji, horyzont, pewność ≥ 0,60,
oczekiwany wynik > 0, cena spot i premia przy wejściu) i rozliczony po fakcie z fundingu
i premii przy wyjściu (`funding_sum`, `premium_exit`, `net`). Statusy: `open` → `closed`
albo `invalidated` (brak danych do rozliczenia dobę po terminie). Rozliczenie zamkniętego
sygnału jest niezmienne (wyzwalacz). Klucz idempotencji: (aktyw, kwotowanie, giełda, as_of,
horyzont).

Powiadomienia: klucz zdarzenia także `carry:<uuid>:<status>`.
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE premium_index (
    instrument_id bigint NOT NULL REFERENCES instruments,
    ts            timestamptz NOT NULL,
    premium       double precision NOT NULL CHECK (premium > -1 AND premium < 1),
    source        text NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (instrument_id, ts)
);
SELECT create_hypertable('public.premium_index', by_range('ts', INTERVAL '30 days'));
-- kompresja jak funding_rates w 0001 (ADR-0002, punkt 6: dane starsze niż 90 dni)
ALTER TABLE public.premium_index SET (timescaledb.compress,
    timescaledb.compress_segmentby = 'instrument_id', timescaledb.compress_orderby = 'ts DESC');
SELECT add_compression_policy('public.premium_index', INTERVAL '90 days');
GRANT SELECT ON premium_index TO goatcash_readonly;

CREATE TABLE carry_signals (
    carry_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id uuid NOT NULL UNIQUE,
    asset_id bigint NOT NULL REFERENCES assets,
    quote_asset_id bigint NOT NULL REFERENCES assets,
    exchange text NOT NULL CHECK (exchange IN ('bybit', 'okx')),
    model_version text NOT NULL,
    type_status text NOT NULL CHECK (type_status IN ('testowy', 'potwierdzony')),
    as_of timestamptz NOT NULL,
    hours integer NOT NULL CHECK (hours BETWEEN 8 AND 2160),
    close_by timestamptz NOT NULL CHECK (close_by > as_of),
    confidence double precision NOT NULL CHECK (confidence >= 0.6 AND confidence <= 1),
    expected_net double precision NOT NULL
        CHECK (expected_net > 0 AND expected_net < 'Infinity'),
    price double precision NOT NULL CHECK (price > 0 AND price < 'Infinity'),
    premium_entry double precision NOT NULL CHECK (premium_entry > -1 AND premium_entry < 1),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed', 'invalidated')),
    funding_sum double precision CHECK (funding_sum > -1 AND funding_sum < 1),
    premium_exit double precision CHECK (premium_exit > -1 AND premium_exit < 1),
    net double precision CHECK (net > '-Infinity' AND net < 'Infinity'),
    closed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT carry_written_before CHECK (
        created_at >= as_of AND created_at <= as_of + interval '1 hour'
    ),
    CONSTRAINT carry_settlement CHECK (
        (status = 'open' AND net IS NULL AND closed_at IS NULL)
        OR (status = 'closed' AND net IS NOT NULL AND funding_sum IS NOT NULL
            AND premium_exit IS NOT NULL AND closed_at IS NOT NULL)
        OR (status = 'invalidated' AND net IS NULL AND closed_at IS NOT NULL)
    )
);
CREATE UNIQUE INDEX carry_key ON carry_signals (asset_id, quote_asset_id, exchange, as_of, hours);
CREATE INDEX carry_status ON carry_signals (status, as_of DESC);
CREATE FUNCTION carry_closed_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IN ('closed', 'invalidated') THEN
        RAISE EXCEPTION 'sygnał carry % zamknięty: rozliczenie jest niezmienne', OLD.public_id;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER carry_closed_immutable BEFORE UPDATE ON carry_signals
    FOR EACH ROW EXECUTE FUNCTION carry_closed_immutable();
GRANT SELECT ON carry_signals TO goatcash_readonly;

ALTER TABLE notifications DROP CONSTRAINT notifications_event_key_check;
ALTER TABLE notifications ADD CONSTRAINT notifications_event_key_check CHECK (
    event_key ~ '^((signal|carry):[0-9a-f-]{36}:[a-z_]+|brief:[0-9]{4}-[0-9]{2}-[0-9]{2})$'
);
"""

_DOWN = """
ALTER TABLE notifications DROP CONSTRAINT notifications_event_key_check;
DELETE FROM notifications WHERE event_key LIKE 'carry:%';
ALTER TABLE notifications ADD CONSTRAINT notifications_event_key_check CHECK (
    event_key ~ '^(signal:[0-9a-f-]{36}:[a-z_]+|brief:[0-9]{4}-[0-9]{2}-[0-9]{2})$'
);
DROP TABLE carry_signals;
DROP FUNCTION carry_closed_immutable();
SELECT remove_compression_policy('public.premium_index', if_exists => true);
DROP TABLE premium_index;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
