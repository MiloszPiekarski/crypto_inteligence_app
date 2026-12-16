"""Dziennik prognoz na żywo i stan strażnika pewności (krok S14, decyzja S32).

Revision ID: 0015
Poprzednia: 0014
Utworzono: 2026-12-16

`forecast_ledger`: każda prognoza z pewnością (pasma conformal i granice dotknięcia), która
przeszła test, zapisana przez worker w godzinie decyzji (00, 06, 12, 18 UTC), z flagą `shown`
(pokazana na stronie albo ukryta przez strażnika); po terminie rozliczenie na świecach
(`status` hit / miss / void, `observed`). Zapisu nie da się dodać wstecz (CHECK z chwilą
utworzenia), a rozliczonego zmienić (wyzwalacz). Zapis kontem worker (INSERT, SELECT,
UPDATE kolumn rozliczenia).

`forecast_guard`: wynik na żywo każdej prognozy (okno 90 dni) i stan strażnika liczony przez
worker z dziennika; api czyta tylko tę tabelę (SELECT kontem api).
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_KEY = (
    r"'^(dwustronne|nie_ponizej|nie_powyzej|nie_dotknie_ponizej|nie_dotknie_powyzej)"
    r"_0\.[0-9]+$'"
)

_UP = f"""
CREATE TABLE forecast_ledger (
    forecast_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asset_id        bigint NOT NULL REFERENCES assets (asset_id),
    quote_asset_id  bigint NOT NULL REFERENCES assets (asset_id),
    horizon_h       integer NOT NULL CHECK (horizon_h IN (24, 168, 720)),
    forecast_key    text NOT NULL CHECK (forecast_key ~ {_KEY}),
    level           double precision NOT NULL CHECK (level > 0.5 AND level < 1),
    made_at         timestamptz NOT NULL,
    price           double precision NOT NULL CHECK (price > 0),
    low             double precision CHECK (low > 0),
    high            double precision CHECK (high > 0),
    regime          text NOT NULL CHECK (regime IN ('bardzo_niskie', 'niskie', 'zwykle',
                                                    'wysokie', 'bardzo_wysokie')),
    macro           boolean NOT NULL,
    shown           boolean NOT NULL,
    status          text NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'hit', 'miss', 'void')),
    observed        double precision,
    settled_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (asset_id, quote_asset_id, horizon_h, forecast_key, made_at),
    CHECK (low IS NOT NULL OR high IS NOT NULL),
    CHECK (low IS NULL OR high IS NULL OR low < high),
    -- decyzje co 6 h, zapis w godzinie decyzji (bez dopisywania wstecz i z przyszłości)
    CHECK (extract(epoch FROM made_at)::bigint % 21600 = 0),
    CHECK (created_at >= made_at AND created_at < made_at + INTERVAL '1 hour'),
    CHECK ((status = 'open') = (settled_at IS NULL)),
    CHECK (status IN ('open', 'void') OR observed IS NOT NULL),
    CHECK (settled_at IS NULL
           OR settled_at >= made_at + make_interval(hours => horizon_h))
);
CREATE INDEX forecast_ledger_open ON forecast_ledger (made_at) WHERE status = 'open';
CREATE INDEX forecast_ledger_key ON forecast_ledger (horizon_h, forecast_key, made_at);

CREATE FUNCTION forecast_ledger_settle_once() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'forecast_ledger: rozliczony zapis się nie zmienia';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER forecast_ledger_settle_once BEFORE UPDATE ON forecast_ledger
    FOR EACH ROW EXECUTE FUNCTION forecast_ledger_settle_once();

CREATE TABLE forecast_guard (
    horizon_h       integer NOT NULL CHECK (horizon_h IN (24, 168, 720)),
    forecast_key    text NOT NULL CHECK (forecast_key ~ {_KEY}),
    cases           integer NOT NULL CHECK (cases >= 0),
    hits            integer NOT NULL CHECK (hits >= 0 AND hits <= cases),
    days            integer NOT NULL CHECK (days >= 0),
    first_made_at   timestamptz,
    off             boolean NOT NULL,
    updated_at      timestamptz NOT NULL,
    PRIMARY KEY (horizon_h, forecast_key)
);

GRANT SELECT ON forecast_ledger, forecast_guard TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE forecast_guard;
DROP TABLE forecast_ledger;
DROP FUNCTION forecast_ledger_settle_once();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
