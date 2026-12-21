"""Dziennik sygnałów „kontrakt z datą wygaśnięcia” (krok S26b; audyt 19.12.2026, F2).

Revision ID: 0026
Poprzednia: 0025 (numer bierze PR scalony pierwszy; #435 i #445 też planują 0026, więc ten
scalony później przenumeruje swoją, `docs/produkt/koordynacja.md`, „Migracje Alembic”)
Utworzono: 2026-12-21

Tabela `quarterly_ledger`: pierwszy sygnał każdego kontraktu (kup spot, sprzedaj kontrakt,
trzymaj do wygaśnięcia; `signals/_impl/quarterly.py`) zapisany przed faktem: z cen świecy
zamkniętej w `as_of`, najpóźniej 2 h po niej i przed wygaśnięciem (chwila zapisu z zegara bazy,
wyzwalacz). Rozliczenie po wygaśnięciu: zamknięcie spotu i kontraktu na świecy kończącej się
w chwili wygaśnięcia i wynik (`realized`) albo `void`, gdy cen brak. Rozliczenie sprawdza baza
(audyt 21.12.2026, W1): ceny wyjścia bierze wyzwalacz z `futures_basis` (świeca
`ts = expiry_at − 1 h`) i sam liczy wynik (liniowy jak S12a, odwrotny jak S24); `void` dopiero
48 h po wygaśnięciu i tylko bez tej świecy. Rozliczony wpis się nie zmienia. Zapis kontem
workera, odczyt kontem api.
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

CREATE FUNCTION quarterly_ledger_stamp() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
DECLARE
    s double precision;
    f double precision;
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
    -- ceny wyjścia: świeca kończąca się w chwili wygaśnięcia (audyt W1: nie z ręki workera)
    SELECT b.spot, b.future INTO s, f FROM futures_basis b
     WHERE b.exchange = NEW.exchange AND b.contract = NEW.contract
       AND b.ts = NEW.expiry_at - interval '1 hour';
    IF NEW.status = 'settled' THEN
        IF NOT FOUND THEN
            RAISE EXCEPTION 'quarterly_ledger: brak świecy wyjścia w futures_basis';
        END IF;
        NEW.spot_exit := s;
        NEW.future_exit := f;
        NEW.realized := CASE NEW.contract_type
            WHEN 'inverse' THEN NEW.future / NEW.spot * (s / f) - 1 - NEW.cost
            ELSE (s - NEW.spot + NEW.future - f) / NEW.spot - NEW.cost
        END;
    ELSE
        IF FOUND THEN
            RAISE EXCEPTION 'quarterly_ledger: void przy cenach wyjścia';
        END IF;
        IF NEW.settled_at < NEW.expiry_at + interval '48 hours' THEN
            RAISE EXCEPTION 'quarterly_ledger: void dopiero 48 h po wygaśnięciu';
        END IF;
    END IF;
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
