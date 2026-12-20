"""Wersje świec ceny referencyjnej `candles_ref_versions` (E4-16, rozmowa 03 ścieżki produktu).

Revision ID: 0024
Poprzednia: 0023
Utworzono: 2026-12-19 (numer 0024 po scaleniu #403 z 0023)

Upsert ceny referencyjnej nadpisuje wartości i `ingested_at` (`marketdata/_impl/pgstore.py`),
więc odtworzenie „jak wiedzieliśmy wtedy” (`MarketView(as_of, known_at)`) sprzed poprawki
widziało lukę zamiast wcześniejszej wersji świecy (ograniczenie opisane w `docs/gates/G5p.md`;
decyzja właściciela 1.12.2026: wersje świec w ścieżce produktu, razem z testem live vs replay).

`candles_ref_versions`: każda wersja świecy (pierwszy zapis i każda zmiana wartości) z chwilą
zapisu `version_at` = `candles_ref.ingested_at` tej wersji; tylko do dopisywania. Wersję dopisuje
wyzwalacz na `candles_ref` (jak `ext_daily_values` w 0017), więc żaden zapis ceny referencyjnej
jej nie omija; funkcja wyzwalacza działa z prawami właściciela schematu, a konta procesów mają
na tej tabeli tylko odczyt (wersji nie da się dopisać ani zmienić inaczej niż zapisem ceny).
Świeca znana w chwili T = wersja z największym `version_at` ≤ T. Chwilę zapisu `ingested_at`
(i wersji) ustawia baza (`now()`, wyzwalacz `candles_ref_stamp`), nie konto procesu.
`version_at` to początek transakcji zapisu, a dane są widoczne po jej zatwierdzeniu; zapisy
ingest są krótkie (autocommit, jedna partia), więc ta różnica to ułamki sekundy.

Istniejące wiersze `candles_ref` dostają po jednej wersji z ich `ingested_at` (wcześniejszych
wersji baza nie przechowywała; to jest dokładnie stan, który replay widział dotąd).

W dół: tabela i wyzwalacze usunięte, `candles_ref` bez zmian.
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE candles_ref_versions (
    -- bez kluczy obcych: wiersze powstają tylko z `candles_ref` (ta ma klucze do `assets`),
    -- a klucz obcy blokowałby usunięcie aktywa przez historię, której nie da się usunąć
    asset_id       bigint NOT NULL,
    quote_asset_id bigint NOT NULL,
    timeframe      text NOT NULL,
    ts             timestamptz NOT NULL,
    open           numeric NOT NULL,
    high           numeric NOT NULL,
    low            numeric NOT NULL,
    close          numeric NOT NULL,
    volume         numeric NOT NULL CHECK (volume >= 0),
    sources        text[] NOT NULL,
    source         text NOT NULL,
    version_at     timestamptz NOT NULL,
    PRIMARY KEY (asset_id, quote_asset_id, timeframe, ts, version_at)
);

-- Wersje z wcześniejszych transakcji są niezmienne. Wyjątek: wersja zapisana w tej samej
-- transakcji (ta sama chwila `now()`), gdy świeca zmienia się w niej drugi raz; wtedy wersja
-- tej chwili dostaje ostatnią wartość, czyli dokładnie stan widoczny po zatwierdzeniu.
CREATE FUNCTION candles_ref_versions_only_insert() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.version_at = now()
       AND (NEW.asset_id, NEW.quote_asset_id, NEW.timeframe, NEW.ts, NEW.version_at)
           = (OLD.asset_id, OLD.quote_asset_id, OLD.timeframe, OLD.ts, OLD.version_at) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'candles_ref_versions: historia wersji tylko do dopisywania';
END $$;
CREATE TRIGGER candles_ref_versions_only_insert BEFORE UPDATE OR DELETE ON candles_ref_versions
    FOR EACH ROW EXECUTE FUNCTION candles_ref_versions_only_insert();

-- każda nowa wersja (pierwszy zapis i zmiana wartości) trafia do historii z chwilą jej zapisu;
-- funkcja z prawami właściciela schematu: konta procesów nie mają żadnego prawa zapisu do
-- historii wersji, więc wersji nie da się dopisać ani zmienić inaczej niż zapisem ceny
CREATE FUNCTION candles_ref_history() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
    IF TG_OP = 'INSERT'
       OR (NEW.open, NEW.high, NEW.low, NEW.close, NEW.volume, NEW.sources, NEW.source)
          IS DISTINCT FROM
          (OLD.open, OLD.high, OLD.low, OLD.close, OLD.volume, OLD.sources, OLD.source) THEN
        INSERT INTO candles_ref_versions (asset_id, quote_asset_id, timeframe, ts, open, high,
            low, close, volume, sources, source, version_at)
        VALUES (NEW.asset_id, NEW.quote_asset_id, NEW.timeframe, NEW.ts, NEW.open, NEW.high,
            NEW.low, NEW.close, NEW.volume, NEW.sources, NEW.source, NEW.ingested_at)
        -- druga zmiana w tej samej transakcji: zostaje ostatnia wartość
        ON CONFLICT (asset_id, quote_asset_id, timeframe, ts, version_at) DO UPDATE SET
            open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
            close = EXCLUDED.close, volume = EXCLUDED.volume, sources = EXCLUDED.sources,
            source = EXCLUDED.source
        -- ta sama wersja zapisana ponownie (np. odtworzenie z kopii): bez zmiany
        WHERE (candles_ref_versions.open, candles_ref_versions.high, candles_ref_versions.low,
               candles_ref_versions.close, candles_ref_versions.volume,
               candles_ref_versions.sources, candles_ref_versions.source)
              IS DISTINCT FROM (EXCLUDED.open, EXCLUDED.high, EXCLUDED.low, EXCLUDED.close,
                                EXCLUDED.volume, EXCLUDED.sources, EXCLUDED.source);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER candles_ref_history AFTER INSERT OR UPDATE ON candles_ref
    FOR EACH ROW EXECUTE FUNCTION candles_ref_history();

-- Chwila zapisu z bazy, nie od konta procesu (niezależna recenzja E4-16, ustalenie 1): konto
-- inne niż superużytkownik nie ustawi `ingested_at` (a więc chwili wersji) w przeszłości ani
-- w przyszłości; przy UPDATE bez zmiany wartości chwila zostaje stara. Superużytkownik
-- (migracje, naprawy danych, testy) może podać chwilę jawnie.
CREATE FUNCTION candles_ref_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT'
       OR (NEW.open, NEW.high, NEW.low, NEW.close, NEW.volume, NEW.sources, NEW.source)
          IS DISTINCT FROM
          (OLD.open, OLD.high, OLD.low, OLD.close, OLD.volume, OLD.sources, OLD.source) THEN
        NEW.ingested_at := now();
    ELSE
        NEW.ingested_at := OLD.ingested_at;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER candles_ref_stamp BEFORE INSERT OR UPDATE ON candles_ref
    FOR EACH ROW EXECUTE FUNCTION candles_ref_stamp();
REVOKE ALL ON FUNCTION candles_ref_history() FROM PUBLIC;

INSERT INTO candles_ref_versions (asset_id, quote_asset_id, timeframe, ts, open, high, low,
    close, volume, sources, source, version_at)
SELECT asset_id, quote_asset_id, timeframe, ts, open, high, low, close, volume, sources, source,
       ingested_at
FROM candles_ref;

GRANT SELECT ON candles_ref_versions TO goatcash_app;
GRANT SELECT ON candles_ref_versions TO goatcash_readonly;
"""

DOWN = """
DROP TRIGGER candles_ref_stamp ON candles_ref;
DROP FUNCTION candles_ref_stamp();
DROP TRIGGER candles_ref_history ON candles_ref;
DROP FUNCTION candles_ref_history();
DROP TABLE candles_ref_versions;
DROP FUNCTION candles_ref_versions_only_insert();
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
