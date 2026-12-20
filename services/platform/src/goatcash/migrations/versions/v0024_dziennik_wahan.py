"""Dziennik prognoz wahań „jutro spokojniej czy burzliwiej” (krok S27b, decyzja S47).

Revision ID: 0024
Poprzednia: 0023
Utworzono: 2026-12-20

Tabela `volatility_ledger`: decyzja dla każdej pary na dzień UTC `target_day`, zapisana przed
faktem (najpóźniej 00:15 UTC tego dnia, preregistracja S27b), z zakresem dnia poprzedniego
(`r_today`), prognozą modelu i twierdzeniem (`side`: −1 „spokojniej”, +1 „burzliwiej”, NULL =
abstencja). Rozliczenie po końcu dnia: zakres dnia `target_day` (`r_next`; brak zakresu = pudło),
trafienie sprawdza baza. Rozliczona decyzja się nie zmienia (wyzwalacz). Zapis kontem workera,
odczyt kontem api.

Recenzja S27b: decyzja, której worker nie zapisał do 00:15 (świece spóźnione, awaria), wchodzi
później jako `late` i liczy się jak pudło, gdy wyszłoby twierdzenie (preregistracja: „później:
void, pudło”); chwile zapisu i rozliczenia ustawia wyzwalacz z `clock_timestamp()` (nie początek
transakcji: długa transakcja otwarta przed 00:15 nie zapisze decyzji po fakcie).
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE volatility_ledger (
    decision_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    config_version  text NOT NULL CHECK (config_version ~ '^s27b-[0-9]{5}$'),
    asset           text NOT NULL CHECK (asset ~ '^[A-Z0-9]{2,15}$'),
    target_day      date NOT NULL,
    made_at         timestamptz NOT NULL,
    r_today         double precision NOT NULL CHECK (r_today > 0 AND r_today < 5),
    xhat            double precision NOT NULL CHECK (xhat > -20 AND xhat < 5),
    side            smallint CHECK (side IN (-1, 1)),
    status          text NOT NULL CHECK (status IN ('open', 'hit', 'miss', 'abstain')),
    late            boolean NOT NULL DEFAULT false,
    r_next          double precision CHECK (r_next IS NULL OR (r_next > 0 AND r_next < 5)),
    settled_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (asset, target_day),
    -- decyzja w pierwszych 15 minutach dnia, którego dotyczy (preregistracja S27b)
    CHECK (late OR (extract(epoch FROM made_at) >= (target_day - DATE '1970-01-01') * 86400
           AND extract(epoch FROM made_at) < (target_day - DATE '1970-01-01') * 86400 + 900)),
    -- zapis przed faktem: chwila zapisu z bazy, nie od workera
    CHECK (late OR (created_at >= made_at
           AND extract(epoch FROM created_at) < (target_day - DATE '1970-01-01') * 86400 + 900)),
    -- spóźniona decyzja: zapis dopiero po końcu dnia prognozy, od razu pudło (twierdzenie) albo
    -- abstencja, bez zakresu (worker uzupełnia brak przy rozliczaniu)
    CHECK (NOT late OR (status IN ('miss', 'abstain') AND r_next IS NULL
           AND extract(epoch FROM created_at) >= (target_day - DATE '1970-01-01' + 1) * 86400)),
    CHECK ((side IS NULL) = (status = 'abstain')),
    CHECK ((status IN ('hit', 'miss')) = (settled_at IS NOT NULL)),
    CHECK (status IN ('open', 'abstain') OR settled_at IS NOT NULL),
    CHECK (settled_at IS NULL
           OR extract(epoch FROM settled_at) >= (target_day - DATE '1970-01-01' + 1) * 86400),
    CHECK (status <> 'hit' OR (r_next IS NOT NULL
           AND ((side = -1 AND r_next < r_today) OR (side = 1 AND r_next > r_today)))),
    CHECK (status <> 'miss' OR r_next IS NULL
           OR (side = -1 AND r_next >= r_today) OR (side = 1 AND r_next <= r_today)),
    CHECK (status <> 'open' OR r_next IS NULL)
);
CREATE INDEX volatility_ledger_open ON volatility_ledger (target_day) WHERE status = 'open';

CREATE FUNCTION volatility_ledger_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- chwile zapisu i rozliczenia z zegara bazy w chwili instrukcji (recenzja S27b, W4); konto
    -- superużytkownika (testy migracji, naprawy) może podać je samo
    IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        IF TG_OP = 'INSERT' THEN
            NEW.created_at := clock_timestamp();
        END IF;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.late THEN
            IF NEW.status NOT IN ('miss', 'abstain') OR NEW.r_next IS NOT NULL
               OR (NEW.status = 'miss') <> (NEW.side IS NOT NULL) THEN
                RAISE EXCEPTION 'volatility_ledger: spóźniona decyzja to pudło albo abstencja';
            END IF;
            IF NEW.status = 'miss' THEN
                NEW.settled_at := clock_timestamp();
            END IF;
            RETURN NEW;
        END IF;
        IF NEW.status NOT IN ('open', 'abstain') OR NEW.r_next IS NOT NULL
           OR NEW.settled_at IS NOT NULL THEN
            RAISE EXCEPTION 'volatility_ledger: decyzja zapisuje się bez rozliczenia';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'volatility_ledger: rozliczona decyzja się nie zmienia';
    END IF;
    IF (NEW.config_version, NEW.asset, NEW.target_day, NEW.made_at, NEW.r_today, NEW.xhat,
        NEW.side, NEW.created_at, NEW.late)
       IS DISTINCT FROM
       (OLD.config_version, OLD.asset, OLD.target_day, OLD.made_at, OLD.r_today, OLD.xhat,
        OLD.side, OLD.created_at, OLD.late) THEN
        RAISE EXCEPTION 'volatility_ledger: treść decyzji się nie zmienia';
    END IF;
    IF NEW.status NOT IN ('hit', 'miss') THEN
        RAISE EXCEPTION 'volatility_ledger: rozliczenie to trafienie albo pudło';
    END IF;
    NEW.settled_at := clock_timestamp();  -- chwila rozliczenia z bazy, nie od workera
    RETURN NEW;
END $$;
CREATE TRIGGER volatility_ledger_stamp BEFORE INSERT OR UPDATE ON volatility_ledger
    FOR EACH ROW EXECUTE FUNCTION volatility_ledger_stamp();

GRANT SELECT ON volatility_ledger TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE volatility_ledger;
DROP FUNCTION volatility_ledger_stamp();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
