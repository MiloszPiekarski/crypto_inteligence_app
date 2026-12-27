"""Rekordy newsów Mózgu AI (E21b, BA6, część 3; `docs/mozg-ai/zespol-i-ekran.md`).

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-25

`brain_news`: jeden news = jeden rekord z pięciu odpowiedzi modelu. Tylko do dopisywania, bo na jego
podstawie mózg wstrzymuje coina. Konto mózgu tylko czyta: rekordu nie wystawi sobie sam. Konto
zapisujące powstanie razem z usługą na serwerze (budżet W3).
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE brain_news (
    key          text PRIMARY KEY CHECK (key ~ '^[0-9a-f]{64}$'),
    source       text NOT NULL CHECK (source ~ '^[a-z-]{1,40}$'),
    title        text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 300),
    published_at timestamptz NOT NULL,
    received_at  timestamptz NOT NULL CHECK (received_at >= published_at),
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    body         jsonb NOT NULL CHECK (octet_length(body::text) BETWEEN 2 AND 4096)
);
CREATE INDEX brain_news_published ON brain_news (published_at);

CREATE FUNCTION brain_news_frozen() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'brain_news: rekordy newsów są tylko do dopisywania';
END $$;
CREATE TRIGGER brain_news_frozen BEFORE UPDATE OR DELETE ON brain_news
    FOR EACH ROW EXECUTE FUNCTION brain_news_frozen();
CREATE TRIGGER brain_news_no_truncate BEFORE TRUNCATE ON brain_news
    FOR EACH STATEMENT EXECUTE FUNCTION brain_news_frozen();

GRANT SELECT ON brain_news TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE brain_news;
DROP FUNCTION brain_news_frozen();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
