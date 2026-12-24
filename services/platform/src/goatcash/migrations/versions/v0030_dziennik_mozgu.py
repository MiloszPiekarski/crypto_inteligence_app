"""Dziennik decyzji Mózgu AI: łańcuch wpisów portfela (E21a, M4, BA2; ADR-0014 BA-11).

Revision ID: 0030
Poprzednia: 0029
Utworzono: 2026-12-24

Tabela `brain_ledger` jest jedynym miejscem, w którym żyje stan strażnika: każdy wpis (cykl
decyzji, nowe ceny, zatrzymanie, zmiana limitu) powstaje z poprzedniego. Baza sama pilnuje:
- numer = poprzedni + 1, a suma poprzedniego wpisu się zgadza. Dwa procesy naraz nie zapiszą
  dwóch następnych wpisów (klucz główny), więc przegrywa ten, który liczył na starym stanie;
- `digest = sha256(prev_digest || '\\n' || body)`;
- wpisu nie da się zmienić ani usunąć, tabeli nie da się wyczyścić (także kontem właściciela
  tabeli, dopóki wyzwalacz działa);
- chwila zapisu z zegara bazy.
Treść (`body`) sprawdza `goatcash.brain` (`ledger.verify`): baza nie zna reguł silnika.
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE brain_ledger (
    portfolio    text NOT NULL CHECK (portfolio IN ('shadow')),
    seq          bigint NOT NULL CHECK (seq >= 1),
    kind         text NOT NULL CHECK (kind ~ '^[a-z_]{1,20}$'),
    prev_digest  text NOT NULL CHECK (prev_digest ~ '^[0-9a-f]{64}$'),
    body         text NOT NULL CHECK (octet_length(body) BETWEEN 2 AND 4194304),
    digest       text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (portfolio, seq),
    CHECK ((seq = 1) = (kind = 'start')),
    CHECK ((seq = 1) = (prev_digest = repeat('0', 64)))
);
CREATE INDEX brain_ledger_created ON brain_ledger (portfolio, created_at DESC);

CREATE FUNCTION brain_ledger_append() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF NEW.digest <> encode(sha256(convert_to(NEW.prev_digest || E'\\n' || NEW.body, 'UTF8')),
                            'hex') THEN
        RAISE EXCEPTION 'brain_ledger: suma wpisu się nie zgadza'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.seq > 1 AND NOT EXISTS (
        SELECT 1 FROM brain_ledger p
         WHERE p.portfolio = NEW.portfolio AND p.seq = NEW.seq - 1 AND p.digest = NEW.prev_digest
    ) THEN
        RAISE EXCEPTION 'brain_ledger: wpis nie wynika z poprzedniego'
            USING ERRCODE = 'serialization_failure';
    END IF;
    NEW.created_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER brain_ledger_append BEFORE INSERT ON brain_ledger
    FOR EACH ROW EXECUTE FUNCTION brain_ledger_append();

CREATE FUNCTION brain_ledger_frozen() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'brain_ledger: dziennik jest tylko do dopisywania';
END $$;
CREATE TRIGGER brain_ledger_frozen BEFORE UPDATE OR DELETE ON brain_ledger
    FOR EACH ROW EXECUTE FUNCTION brain_ledger_frozen();
CREATE TRIGGER brain_ledger_no_truncate BEFORE TRUNCATE ON brain_ledger
    FOR EACH STATEMENT EXECUTE FUNCTION brain_ledger_frozen();

GRANT SELECT ON brain_ledger TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE brain_ledger;
DROP FUNCTION brain_ledger_append();
DROP FUNCTION brain_ledger_frozen();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
