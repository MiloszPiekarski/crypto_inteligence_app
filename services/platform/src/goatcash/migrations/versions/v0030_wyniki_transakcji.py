"""Wspólna tabela wyników transakcji `trade_outcomes` (E11a-1, rozmowa 06) i konto uczenia.

Revision ID: 0030
Poprzednia: 0029
Utworzono: 2026-12-21 (numer do przenumerowania przy scaleniu, docs/produkt/koordynacja.md)

`trade_outcomes`: zbiór uczący decyzji z backtestów (E11), paper tradingu (M6) i Ledgera
sygnałów (E19), w jednym kształcie (`goatcash.learning.api.TradeOutcome`): źródło, strategia,
para, strona, chwila decyzji (otwarcie świecy wejścia) i wyjścia, reżim, cechy z chwili decyzji
(obiekt JSON liczb, sprawdzany wyzwalaczem), zwrot po kosztach i etykieta (1 zysk/TP,
−1 strata/SL, 0). Tylko do dopisywania (wyzwalacze na wiersz i na TRUNCATE): wynik transakcji
się nie zmienia. Chwilę zapisu ustawia baza.

`goatcash_learning` (NOLOGIN, rola grupowa jak w 0001): SELECT i INSERT tylko na
`trade_outcomes`, żadnego prawa zapisu gdzie indziej, w szczególności do tabel limitów ryzyka
(E11a-6, F-24: granice uczenia; kontrakt import-linter to druga warstwa). Od procesu uczenia
(25.12.2026, stan 06, decyzja 22) ta sama rola jest kontem logowania procesu: logowanie, hasło
i jawną listę uprawnień (zamiast tych z migracji) nadaje `ensure-writer-role.sh learning`.

W dół: tabela, funkcja i rola usunięte.
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE trade_outcomes (
    outcome_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source       text NOT NULL CHECK (source IN ('backtest', 'paper', 'signal_ledger')),
    strategy_id  text NOT NULL CHECK (strategy_id ~ '^[a-z0-9][a-z0-9._-]{0,79}$'),
    pair         text NOT NULL CHECK (pair ~ '^[A-Z0-9]{2,15}/[A-Z0-9]{2,15}$'),
    side         text NOT NULL CHECK (side IN ('long', 'short')),
    decision_at  timestamptz NOT NULL,
    exit_at      timestamptz NOT NULL CHECK (exit_at >= decision_at),
    regime       text NOT NULL
                 CHECK (regime IN ('wzrostowy', 'spadkowy', 'boczny', 'brak_historii')),
    features     jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(features) = 'object'),
    net_return   double precision NOT NULL CHECK (net_return > -10 AND net_return < 100),
    label        smallint NOT NULL CHECK (label IN (-1, 0, 1)),
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, strategy_id, pair, side, decision_at)
);
CREATE INDEX trade_outcomes_strategy ON trade_outcomes (strategy_id, decision_at);

CREATE FUNCTION trade_outcomes_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        -- cechy: obiekt JSON liczb (nazwa cechy → wartość z chwili decyzji)
        -- wyzwalacz BEFORE działa przed CHECK: wartość nie-obiekt zostawia ograniczeniu CHECK
        IF jsonb_typeof(NEW.features) = 'object'
           AND EXISTS (SELECT FROM jsonb_each(NEW.features) e
                       WHERE jsonb_typeof(e.value) <> 'number') THEN
            RAISE EXCEPTION 'trade_outcomes: cechy to obiekt JSON liczb';
        END IF;
        IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
            NEW.created_at := clock_timestamp();
        END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'trade_outcomes: wyniki transakcji tylko do dopisywania';
END $$;
CREATE TRIGGER trade_outcomes_append_only BEFORE INSERT OR UPDATE OR DELETE ON trade_outcomes
    FOR EACH ROW EXECUTE FUNCTION trade_outcomes_append_only();
CREATE TRIGGER trade_outcomes_no_truncate BEFORE TRUNCATE ON trade_outcomes
    FOR EACH STATEMENT EXECUTE FUNCTION trade_outcomes_append_only();

DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'goatcash_learning') THEN
        CREATE ROLE goatcash_learning NOLOGIN;
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO goatcash_learning;
GRANT SELECT, INSERT ON trade_outcomes TO goatcash_learning;
GRANT SELECT ON trade_outcomes TO goatcash_readonly;
"""

# Rola usuwana w dół także wtedy, gdy istniała przed migracją (rola tej migracji, od decyzji 22
# stanu 06 także konto logowania procesu uczenia z hasłem ze skryptu wdrożenia). DROP OWNED zdejmuje uprawnienia
# nadane roli w tej bazie także poza tą migracją.
_DOWN = """
DROP TABLE trade_outcomes;
DROP FUNCTION trade_outcomes_append_only();
DROP OWNED BY goatcash_learning;
DROP ROLE IF EXISTS goatcash_learning;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
