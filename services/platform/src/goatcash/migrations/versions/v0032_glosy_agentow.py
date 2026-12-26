"""Głosy agentów Mózgu AI przy okazjach (E21b, BA6; `docs/mozg-ai/zespol-i-ekran.md`).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-25

- `brain_evidence`: głosy przy jednej okazji, związane z numerem i sumą wpisu dziennika. Tylko do
  dopisywania. Dopisuje je mózg po zapisaniu decyzji, więc wpis dziennika zawsze już istnieje.
- `brain_team`: ostatni odczyt każdej pary do ekranu; wiersz jest nadpisywany, historii tu nie ma.
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

_UP = """
ALTER TABLE brain_ledger ADD CONSTRAINT brain_ledger_entry UNIQUE (portfolio, seq, digest);

CREATE TABLE brain_evidence (
    portfolio    text NOT NULL,
    seq          bigint NOT NULL,
    card         smallint NOT NULL CHECK (card BETWEEN 0 AND 999),
    digest       text NOT NULL,
    body         jsonb NOT NULL CHECK (octet_length(body::text) BETWEEN 2 AND 65536),
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (portfolio, seq, card),
    FOREIGN KEY (portfolio, seq, digest) REFERENCES brain_ledger (portfolio, seq, digest)
);

CREATE FUNCTION brain_evidence_frozen() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'brain_evidence: głosy agentów są tylko do dopisywania';
END $$;
CREATE TRIGGER brain_evidence_frozen BEFORE UPDATE OR DELETE ON brain_evidence
    FOR EACH ROW EXECUTE FUNCTION brain_evidence_frozen();
CREATE TRIGGER brain_evidence_no_truncate BEFORE TRUNCATE ON brain_evidence
    FOR EACH STATEMENT EXECUTE FUNCTION brain_evidence_frozen();

CREATE TABLE brain_team (
    symbol       text PRIMARY KEY CHECK (symbol ~ '^[A-Z0-9]{2,15}-USDT$'),
    as_of        timestamptz NOT NULL,
    body         jsonb NOT NULL CHECK (octet_length(body::text) BETWEEN 2 AND 65536)
);

GRANT SELECT ON brain_evidence, brain_team TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE brain_team;
DROP TABLE brain_evidence;
DROP FUNCTION brain_evidence_frozen();
ALTER TABLE brain_ledger DROP CONSTRAINT brain_ledger_entry;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
