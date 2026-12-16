"""Dziennik trybu cienia dla preregistrowanych hipotez kierunkowych (krok S16, decyzja S34).

Revision ID: 0016
Poprzednia: 0015
Utworzono: 2026-12-16

`shadow_ledger`: decyzja hipotezy z `config/cien.json` (dla H1: nogi long i short z wynikiem
rankingu) zapisana przez worker w godzinie decyzji, po terminie rozliczona na świecach
(`status` hit / miss / void, wynik po kosztach `net`, zwroty nóg `legs`). Zapisu nie da się
dodać wstecz (CHECK z chwilą utworzenia), a rozliczonego ani treści decyzji zmienić
(wyzwalacz); chwilę rozliczenia ustawia baza, `void` najwcześniej dobę po terminie. H1
tylko w poniedziałek 00:00 UTC z trzymaniem 168 h (preregistracja). Zapis kontem worker
(INSERT bez `created_at`, `status`, `net`, `legs` i `settled_at`, SELECT, UPDATE `status`,
`net` i `legs`); api czyta (SELECT), bo strona pokazuje wynik obserwacji.
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE shadow_ledger (
    decision_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hypothesis      text NOT NULL CHECK (hypothesis IN ('momentum_ranking_7d', 'short_24h_s15')),
    config_version  text NOT NULL CHECK (config_version ~ '^cien-[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
    made_at         timestamptz NOT NULL,
    hold_h          integer NOT NULL CHECK (hold_h IN (24, 168)),
    cost            double precision NOT NULL CHECK (cost >= 0 AND cost < 0.05),
    picks           jsonb NOT NULL CHECK (jsonb_typeof(picks) = 'array'
                                          AND jsonb_array_length(picks) BETWEEN 1 AND 40),
    status          text NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'hit', 'miss', 'void')),
    net             double precision,
    legs            jsonb CHECK (legs IS NULL OR jsonb_typeof(legs) = 'array'),
    settled_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (hypothesis, made_at),
    CHECK (extract(epoch FROM made_at)::bigint % 3600 = 0),
    -- H1: poniedziałek 00:00 UTC (1970-01-05 to poniedziałek: 345600 s po początku epoki)
    CHECK (hypothesis <> 'momentum_ranking_7d'
           OR ((extract(epoch FROM made_at)::bigint - 345600) % 604800 = 0 AND hold_h = 168)),
    -- zapis w godzinie decyzji (bez dopisywania wstecz i z przyszłości)
    CHECK (created_at >= made_at AND created_at < made_at + INTERVAL '1 hour'),
    CHECK ((status = 'open') = (settled_at IS NULL)),
    CHECK ((status IN ('hit', 'miss')) = (net IS NOT NULL)),
    CHECK ((status IN ('hit', 'miss')) = (legs IS NOT NULL)),
    CHECK (status <> 'hit' OR net > 0),
    CHECK (status <> 'miss' OR net <= 0),
    CHECK (settled_at IS NULL OR settled_at >= made_at + make_interval(hours => hold_h)),
    CHECK (status <> 'void'
           OR settled_at >= made_at + make_interval(hours => hold_h) + INTERVAL '1 day')
);
CREATE INDEX shadow_ledger_open ON shadow_ledger (made_at) WHERE status = 'open';

CREATE FUNCTION shadow_ledger_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'shadow_ledger: rozliczona decyzja się nie zmienia';
    END IF;
    IF (NEW.hypothesis, NEW.config_version, NEW.made_at, NEW.hold_h, NEW.cost, NEW.picks,
        NEW.created_at)
       IS DISTINCT FROM
       (OLD.hypothesis, OLD.config_version, OLD.made_at, OLD.hold_h, OLD.cost, OLD.picks,
        OLD.created_at) THEN
        RAISE EXCEPTION 'shadow_ledger: treść decyzji się nie zmienia';
    END IF;
    IF NEW.status <> 'open' THEN
        NEW.settled_at := now();  -- chwila rozliczenia z bazy, nie od workera
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER shadow_ledger_stamp BEFORE UPDATE ON shadow_ledger
    FOR EACH ROW EXECUTE FUNCTION shadow_ledger_stamp();

GRANT SELECT ON shadow_ledger TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE shadow_ledger;
DROP FUNCTION shadow_ledger_stamp();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
