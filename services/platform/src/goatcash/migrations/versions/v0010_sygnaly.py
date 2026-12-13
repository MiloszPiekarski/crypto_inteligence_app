"""Ledger sygnałów transakcyjnych (ADR-0011, etap E19a, pkt 7).

Revision ID: 0010
Poprzednia: 0009
Utworzono: 2026-12-13

Tabela `signals`: każdy sygnał zapisany przed faktem (chwila decyzji `as_of`, plan:
strefa wejścia, stop, cele, „zamknij najpóźniej”, pewność, oczekiwany wynik) i rozliczony
po świecach (wejście, wyjście, wynik netto). Warunek właściciela (ADR-0011, pkt 2) jest też
w bazie: pewność ≥ 0,60 i oczekiwany wynik > 0 (CHECK), więc żaden proces nie zapisze
sygnału „około 50%”. Klucz idempotencji: (aktyw, kwotowanie, typ, strona, as_of).

Statusy: `active` (czeka na wejście) → `open` (cena weszła w strefę) → `closed_tp`,
`closed_sl`, `closed_time` albo `invalidated` (bez wejścia w czasie ważności strefy).
Rozliczenie zmienia tylko kolumny rozliczenia (uprawnienia konta worker:
`infra/compose/staging/ensure-writer-role.sh`).
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE signals (
    signal_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_id uuid NOT NULL UNIQUE,
    asset_id bigint NOT NULL REFERENCES assets,
    quote_asset_id bigint NOT NULL REFERENCES assets,
    side text NOT NULL CHECK (side IN ('long', 'short')),
    signal_type text NOT NULL CHECK (signal_type ~ '^H[0-9]+_k[0-9.]+$'),
    model_version text NOT NULL,
    type_status text NOT NULL CHECK (type_status IN ('testowy', 'potwierdzony')),
    as_of timestamptz NOT NULL,
    price double precision NOT NULL CHECK (price > 0),
    entry_low double precision NOT NULL CHECK (entry_low > 0),
    entry_high double precision NOT NULL CHECK (entry_high >= entry_low),
    stop double precision NOT NULL CHECK (stop > 0),
    target1 double precision NOT NULL CHECK (target1 > 0),
    target2 double precision NOT NULL CHECK (target2 > 0),
    entry_valid_until timestamptz NOT NULL CHECK (entry_valid_until > as_of),
    close_by timestamptz NOT NULL CHECK (close_by > as_of),
    confidence double precision NOT NULL CHECK (confidence >= 0.6 AND confidence <= 1),
    expected_net double precision NOT NULL CHECK (expected_net > 0),
    status text NOT NULL DEFAULT 'active'
        CHECK (status IN (
            'active', 'open', 'closed_tp', 'closed_sl', 'closed_time', 'invalidated'
        )),
    entry_at timestamptz,
    entry_price double precision CHECK (entry_price > 0),
    exit_at timestamptz,
    exit_price double precision CHECK (exit_price > 0),
    net double precision,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT signals_side_levels CHECK (
        (side = 'long' AND stop < entry_low AND entry_high <= target1 AND target1 < target2)
        OR (side = 'short' AND target2 < target1 AND target1 <= entry_low AND entry_high < stop)
    ),
    CONSTRAINT signals_settlement CHECK (
        (status = 'active' AND entry_at IS NULL AND exit_at IS NULL AND net IS NULL)
        OR (status = 'open' AND entry_at IS NOT NULL AND exit_at IS NULL AND net IS NULL)
        OR (status = 'invalidated' AND entry_at IS NULL AND exit_at IS NOT NULL AND net IS NULL)
        OR (status IN ('closed_tp', 'closed_sl', 'closed_time')
            AND entry_at IS NOT NULL AND exit_at IS NOT NULL AND net IS NOT NULL)
    )
);
CREATE UNIQUE INDEX signals_key ON signals (asset_id, quote_asset_id, signal_type, side, as_of);
CREATE INDEX signals_status ON signals (status, as_of DESC);
GRANT SELECT ON signals TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE signals;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
