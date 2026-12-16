"""Nowe darmowe źródła danych dla hipotezy H2 (krok S17, decyzja S35).

Revision ID: 0017
Poprzednia: 0016
Utworzono: 2026-12-16

`ext_klines`: świece 1 h spot Binance (*/USDT, z wolumenem agresorów kupna `taker_buy`)
i Coinbase (BTC-USD, ETH-USD) od 2019 r., zapis raz (bez UPDATE), tylko pełne godziny.

`ext_daily`: dzienne serie Coin Metrics Community (on-chain BTC i ETH), DefiLlama (podaż
stablecoinów) i alternative.me (strach i chciwość), punktowo w czasie: pierwsza wartość
(`first_value`) i chwilę jej zobaczenia (`first_seen_at`) ustawia baza przy zapisie i nie da
się ich zmienić; poprawka źródła zmienia tylko `value`, a chwilę poprawki (`revised_at`)
ustawia wyzwalacz. Worker (S18) bierze do decyzji tylko wartości zobaczone przed nią.

`ext_daily_values`: każda wartość, jaką zobaczyliśmy (pierwsza i każda poprawka), z chwilą
z bazy, tylko do dopisywania (wyzwalacz `ext_daily`); wartość znana w chwili T = ostatni
wiersz z `seen_at` ≤ T (niezależna recenzja S17, W1: sama pierwsza i ostatnia wartość nie
pozwalały odtworzyć stanu po kolejnej poprawce).

Zapis kontem ingest (INSERT bez kolumn chwil, UPDATE tylko `value`), odczyt `goatcash_readonly`.
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE ext_klines (
    source      text NOT NULL CHECK (source IN ('binance', 'coinbase')),
    asset_id    bigint NOT NULL REFERENCES assets (asset_id),
    quote       text NOT NULL CHECK (quote IN ('USDT', 'USD')),
    ts          timestamptz NOT NULL CHECK (extract(epoch FROM ts) % 3600 = 0),
    open        double precision NOT NULL CHECK (open > 0),
    high        double precision NOT NULL,
    low         double precision NOT NULL CHECK (low > 0),
    close       double precision NOT NULL CHECK (close > 0),
    volume      double precision NOT NULL CHECK (volume >= 0),
    taker_buy   double precision CHECK (taker_buy >= 0 AND taker_buy <= volume),
    ingested_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, asset_id, quote, ts),
    CHECK (low <= open AND low <= close AND high >= open AND high >= close),
    CHECK ((source = 'binance') = (quote = 'USDT')),
    CHECK ((source = 'binance') = (taker_buy IS NOT NULL)),
    -- tylko zamknięte świece (koniec świecy najpóźniej w chwili zapisu)
    CHECK (ts + INTERVAL '1 hour' <= ingested_at),
    CHECK (ts >= '2017-01-01 00:00:00+00')
);

CREATE TABLE ext_daily (
    source        text NOT NULL CHECK (source IN ('coinmetrics', 'defillama', 'alternative')),
    series        text NOT NULL CHECK (series ~ '^[A-Za-z0-9_]{1,40}$'),
    asset         text NOT NULL CHECK (asset ~ '^([A-Z0-9]{2,15})?$'),
    day           date NOT NULL CHECK (day >= DATE '2010-01-01'),
    value         double precision NOT NULL
                  CHECK (value <> 'NaN'::float8 AND value > '-Infinity'::float8
                         AND value < 'Infinity'::float8),
    first_value   double precision NOT NULL,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    revised_at    timestamptz,
    PRIMARY KEY (source, series, asset, day),
    -- bez dni z przyszłości; dzień Coin Metrics i DefiLlama zakończony w chwili pierwszego
    -- zapisu, strach i chciwość dnia D publikowany o 00:00 UTC D (recenzja S17, D5)
    CHECK (day <= (first_seen_at AT TIME ZONE 'UTC')::date
           - (CASE WHEN source = 'alternative' THEN 0 ELSE 1 END)),
    CHECK (revised_at IS NULL OR revised_at >= first_seen_at)
);
CREATE INDEX ext_daily_day ON ext_daily (source, day);

CREATE TABLE ext_daily_values (
    source   text NOT NULL,
    series   text NOT NULL,
    asset    text NOT NULL,
    day      date NOT NULL,
    value    double precision NOT NULL,
    seen_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (source, series, asset, day) REFERENCES ext_daily ON DELETE CASCADE
);
CREATE INDEX ext_daily_values_key ON ext_daily_values (source, series, asset, day, seen_at);

CREATE FUNCTION ext_daily_values_only_insert() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ext_daily_values: historia wartości tylko do dopisywania';
END $$;
CREATE TRIGGER ext_daily_values_only_insert BEFORE UPDATE ON ext_daily_values
    FOR EACH ROW EXECUTE FUNCTION ext_daily_values_only_insert();

CREATE FUNCTION ext_daily_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.first_value IS DISTINCT FROM NEW.value OR NEW.revised_at IS NOT NULL THEN
            RAISE EXCEPTION 'ext_daily: pierwsza wartość = wartość przy zapisie';
        END IF;
        RETURN NEW;
    END IF;
    IF (NEW.source, NEW.series, NEW.asset, NEW.day, NEW.first_value, NEW.first_seen_at)
       IS DISTINCT FROM
       (OLD.source, OLD.series, OLD.asset, OLD.day, OLD.first_value, OLD.first_seen_at) THEN
        RAISE EXCEPTION 'ext_daily: pierwsza wartość i chwila jej zobaczenia się nie zmieniają';
    END IF;
    IF NEW.value IS DISTINCT FROM OLD.value THEN
        NEW.revised_at := now();  -- chwila poprawki z bazy, nie od procesu ingest
    ELSE
        NEW.revised_at := OLD.revised_at;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER ext_daily_stamp BEFORE INSERT OR UPDATE ON ext_daily
    FOR EACH ROW EXECUTE FUNCTION ext_daily_stamp();

-- każda nowa wartość (pierwsza i poprawka) trafia do historii z chwilą z bazy
CREATE FUNCTION ext_daily_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.value IS DISTINCT FROM OLD.value THEN
        INSERT INTO ext_daily_values (source, series, asset, day, value)
        VALUES (NEW.source, NEW.series, NEW.asset, NEW.day, NEW.value);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER ext_daily_history AFTER INSERT OR UPDATE ON ext_daily
    FOR EACH ROW EXECUTE FUNCTION ext_daily_history();

GRANT SELECT ON ext_klines, ext_daily, ext_daily_values TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE ext_daily_values;
DROP FUNCTION ext_daily_values_only_insert();
DROP TABLE ext_daily;
DROP FUNCTION ext_daily_history();
DROP FUNCTION ext_daily_stamp();
DROP TABLE ext_klines;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
