"""Dziennik sygnałów „kontrakt z datą wygaśnięcia” (krok S26b; audyt 19.12.2026, F2).

Revision ID: 0026
Poprzednia: 0025 (numer bierze PR scalony pierwszy; #435 i #445 też planują 0026, więc ten
scalony później przenumeruje swoją, `docs/produkt/koordynacja.md`, „Migracje Alembic”)
Utworzono: 2026-12-21

Tabela `quarterly_ledger`: pierwszy sygnał każdego kontraktu (kup spot, sprzedaj kontrakt,
trzymaj do wygaśnięcia; `signals/_impl/quarterly.py`) zapisany przed faktem: z cen świecy
zamkniętej w `as_of`, najpóźniej 2 h po niej i przed wygaśnięciem (chwila zapisu z zegara bazy,
wyzwalacz). Rozliczenie po wygaśnięciu: zamknięcie spotu i kontraktu na świecy kończącej się
w chwili wygaśnięcia i wynik (`realized`) albo `void`, gdy cen brak. Rozliczony wpis się nie
zmienia. Zapis kontem workera, odczyt kontem api.
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE quarterly_ledger (
    entry_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    exchange       text NOT NULL CHECK (exchange IN ('binance', 'deribit')),
    contract       text NOT NULL CHECK (contract ~ '^[A-Z0-9_-]{4,40}$'),
    base           text NOT NULL CHECK (base ~ '^[A-Z0-9]{2,15}$'),
    contract_type  text NOT NULL CHECK (contract_type IN ('linear', 'inverse')),
    expiry_at      timestamptz NOT NULL,
    as_of          timestamptz NOT NULL,
    spot           double precision NOT NULL CHECK (spot > 0),
    future         double precision NOT NULL CHECK (future > 0),
    days           double precision NOT NULL CHECK (days > 0 AND days < 400),
    locked         double precision NOT NULL CHECK (locked > -1 AND locked < 1),
    annual         double precision NOT NULL CHECK (annual > -10 AND annual < 10),
    cost           double precision NOT NULL CHECK (cost >= 0 AND cost < 0.05),
    status         text NOT NULL CHECK (status IN ('open', 'settled', 'void')),
    spot_exit      double precision CHECK (spot_exit IS NULL OR spot_exit > 0),
    future_exit    double precision CHECK (future_exit IS NULL OR future_exit > 0),
    realized       double precision CHECK (realized IS NULL OR (realized > -1 AND realized < 1)),
    settled_at     timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (exchange, contract),
    CHECK (expiry_at > as_of),
    -- zapis przed faktem: najpóźniej 2 h po zamknięciu świecy z cenami i przed wygaśnięciem
    CHECK (created_at >= as_of AND created_at < as_of + interval '2 hours'
           AND created_at < expiry_at),
    CHECK ((status = 'open') = (settled_at IS NULL)),
    CHECK (settled_at IS NULL OR settled_at >= expiry_at),
    CHECK ((status = 'settled')
           = (spot_exit IS NOT NULL AND future_exit IS NOT NULL AND realized IS NOT NULL)),
    CHECK (status = 'settled' OR (spot_exit IS NULL AND future_exit IS NULL AND realized IS NULL))
);
CREATE INDEX quarterly_ledger_open ON quarterly_ledger (expiry_at) WHERE status = 'open';

CREATE FUNCTION quarterly_ledger_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- chwile zapisu i rozliczenia z zegara bazy w chwili instrukcji (jak dziennik wahań S27b);
    -- konto superużytkownika (testy migracji, naprawy) może podać je samo
    IF TG_OP = 'INSERT' THEN
        IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
            NEW.created_at := clock_timestamp();
        END IF;
        IF NEW.status <> 'open' OR NEW.settled_at IS NOT NULL THEN
            RAISE EXCEPTION 'quarterly_ledger: wpis zapisuje się bez rozliczenia';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'quarterly_ledger: rozliczony wpis się nie zmienia';
    END IF;
    IF (NEW.exchange, NEW.contract, NEW.base, NEW.contract_type, NEW.expiry_at, NEW.as_of,
        NEW.spot, NEW.future, NEW.days, NEW.locked, NEW.annual, NEW.cost, NEW.created_at)
       IS DISTINCT FROM
       (OLD.exchange, OLD.contract, OLD.base, OLD.contract_type, OLD.expiry_at, OLD.as_of,
        OLD.spot, OLD.future, OLD.days, OLD.locked, OLD.annual, OLD.cost, OLD.created_at) THEN
        RAISE EXCEPTION 'quarterly_ledger: treść wpisu się nie zmienia';
    END IF;
    IF NEW.status NOT IN ('settled', 'void') THEN
        RAISE EXCEPTION 'quarterly_ledger: rozliczenie to wynik albo void';
    END IF;
    NEW.settled_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER quarterly_ledger_stamp BEFORE INSERT OR UPDATE ON quarterly_ledger
    FOR EACH ROW EXECUTE FUNCTION quarterly_ledger_stamp();

GRANT SELECT ON quarterly_ledger TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE quarterly_ledger;
DROP FUNCTION quarterly_ledger_stamp();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
