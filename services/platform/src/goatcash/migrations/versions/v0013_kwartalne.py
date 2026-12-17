"""Kontrakty kwartalne: premia kontraktu z datą wygaśnięcia względem spot (krok S12a, S28).

Revision ID: 0013
Poprzednia: 0012
Utworzono: 2026-12-15

Tabela `futures_basis`: co godzinę zamknięcie świecy 1 h spot i kontraktu kwartalnego USDT-M
(np. `BTCUSDT_270326` na Binance) dla tej samej chwili `ts` (początek świecy), z datą
wygaśnięcia kontraktu. Zapis kontem ingest bez nadpisywania; odczyt kontem api (plan
„kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia”).
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE futures_basis (
    exchange       text NOT NULL CHECK (exchange IN ('binance')),
    contract       text NOT NULL CHECK (contract ~ '^[A-Z0-9]{2,15}USDT_[0-9]{6}$'),
    asset_id       bigint NOT NULL REFERENCES assets,
    quote_asset_id bigint NOT NULL REFERENCES assets,
    expiry         timestamptz NOT NULL,
    ts             timestamptz NOT NULL,
    spot           double precision NOT NULL CHECK (spot > 0),
    future         double precision NOT NULL CHECK (future > 0),
    source         text NOT NULL,
    ingested_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (exchange, contract, ts),
    CHECK (expiry > ts)
);
CREATE INDEX futures_basis_ts ON futures_basis (ts DESC);
GRANT SELECT ON futures_basis TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE futures_basis;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
