"""Hipoteza H2 w trybie cienia: modele miesięczne i decyzje dzienne (krok S18, decyzje S34, S35).

Revision ID: 0018
Poprzednia: 0017
Utworzono: 2026-12-16

`shadow_models`: model H2 na miesiąc (LightGBM jako tekst, kalibracja izotoniczna, lista
cech, skrót SHA-256 treści), trenowany przez worker w tym miesiącu na wynikach znanych przed
jego początkiem; jeden na miesiąc, zapis raz (wyzwalacz blokuje UPDATE i DELETE), bez
dopisywania modeli dla minionych miesięcy (CHECK z chwilą zapisu).

`shadow_ledger` dla H2 (`short_24h_s15`, wersja preregistracji `cien-2026-12-16c`): decyzja
codziennie o 06:00 UTC (zapis do 07:00, czyli przed wejściem po otwarciu świecy 07:00),
trzymanie 24 h, koszt 0,30% na pozycję, każda noga short z pewnością ≥ 0,55, model z tabeli
`shadow_models` z miesiąca decyzji. Rozliczenie (wyzwalacz): wejście = otwarcie świecy
Binance 07:00, wyjście = zamknięcie świecy 06:00 dnia następnego (`ext_klines`, te same
świece co trening), wynik dnia = −średni zwrot nóg − koszt; najwcześniej 25 h po decyzji,
`void` najwcześniej dobę później. H1 bez zmian (bez modelu).
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

_STAMP_COMMON = """
CREATE OR REPLACE FUNCTION shadow_ledger_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    want double precision;
BEGIN
    IF TG_OP = 'INSERT' THEN
        -- każda noga: aktywo, strona long/short, wynik rankingu, bez powtórzeń; H1: 4 long
        -- i 4 short (kształt tablicy i liczbę nóg sprawdza CHECK)
        IF jsonb_typeof(NEW.picks) <> 'array' THEN
            RETURN NEW;  -- kształt sprawdza CHECK
        END IF;
        IF (
            EXISTS (SELECT FROM jsonb_array_elements(NEW.picks) p
                    WHERE jsonb_typeof(p) <> 'object'
                       OR NOT (p ? 'asset' AND p ? 'side' AND p ? 'score')
                       OR p->>'side' NOT IN ('long', 'short')
                       OR jsonb_typeof(p->'score') <> 'number'
                       OR (p->>'asset') !~ '^[A-Z0-9]{2,15}$')
            OR (SELECT count(DISTINCT p->>'asset') FROM jsonb_array_elements(NEW.picks) p)
               <> jsonb_array_length(NEW.picks)
            OR (NEW.hypothesis = 'momentum_ranking_7d' AND jsonb_array_length(NEW.picks) = 8
                AND (SELECT count(*) FROM jsonb_array_elements(NEW.picks) p
                     WHERE p->>'side' = 'long') <> 4)) THEN
            RAISE EXCEPTION 'shadow_ledger: niepoprawne nogi decyzji';
        END IF;
"""

_STAMP_H2_INSERT = """
        -- H2 (S18): same shorty z pewnością od progu preregistracji do 1, model tej hipotezy
        -- i wersji z miesiąca decyzji
        IF NEW.hypothesis = 'short_24h_s15' THEN
            IF EXISTS (SELECT FROM jsonb_array_elements(NEW.picks) p
                       WHERE p->>'side' <> 'short'
                          OR (p->>'score')::double precision < 0.55
                          OR (p->>'score')::double precision > 1)
               OR NOT EXISTS (SELECT FROM shadow_models m
                              WHERE m.model_id = NEW.model_id
                                AND m.hypothesis = NEW.hypothesis
                                AND m.config_version = NEW.config_version
                                AND m.month
                                    = date_trunc('month', NEW.made_at AT TIME ZONE 'UTC')::date)
            THEN
                RAISE EXCEPTION 'shadow_ledger: decyzja H2 niezgodna z preregistracją';
            END IF;
        END IF;
"""

_STAMP_UPDATE_OLD = """
        RETURN NEW;
    END IF;
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'shadow_ledger: rozliczona decyzja się nie zmienia';
    END IF;
    IF (NEW.hypothesis, NEW.config_version, NEW.made_at, NEW.hold_h, NEW.cost, NEW.picks,
        NEW.excluded, NEW.created_at)
       IS DISTINCT FROM
       (OLD.hypothesis, OLD.config_version, OLD.made_at, OLD.hold_h, OLD.cost, OLD.picks,
        OLD.excluded, OLD.created_at) THEN
        RAISE EXCEPTION 'shadow_ledger: treść decyzji się nie zmienia';
    END IF;
"""

_STAMP_UPDATE_NEW = """
        RETURN NEW;
    END IF;
    IF OLD.status <> 'open' THEN
        RAISE EXCEPTION 'shadow_ledger: rozliczona decyzja się nie zmienia';
    END IF;
    IF (NEW.hypothesis, NEW.config_version, NEW.made_at, NEW.hold_h, NEW.cost, NEW.picks,
        NEW.excluded, NEW.created_at, NEW.model_id)
       IS DISTINCT FROM
       (OLD.hypothesis, OLD.config_version, OLD.made_at, OLD.hold_h, OLD.cost, OLD.picks,
        OLD.excluded, OLD.created_at, OLD.model_id) THEN
        RAISE EXCEPTION 'shadow_ledger: treść decyzji się nie zmienia';
    END IF;
"""

_STAMP_LEGS = """
    -- zagnieżdżone IF: PL/pgSQL nie gwarantuje kolejności AND, a długość tablicy wymaga tablicy
    IF jsonb_typeof(NEW.legs) = 'array' AND NEW.net IS NOT NULL THEN
    IF jsonb_array_length(NEW.legs) = jsonb_array_length(NEW.picks) THEN
        -- nogi rozliczenia = nogi decyzji (te same aktywa i strony, w tej kolejności),
        -- zwrot = wyjście / wejście − 1 (brak, liczba i znak wyniku: CHECK)
        IF EXISTS (SELECT FROM jsonb_array_elements(NEW.legs) WITH ORDINALITY l(v, i)
                   JOIN jsonb_array_elements(NEW.picks) WITH ORDINALITY p(v, i) USING (i)
                   WHERE l.v->>'asset' IS DISTINCT FROM p.v->>'asset'
                      OR l.v->>'side' IS DISTINCT FROM p.v->>'side'
                      OR jsonb_typeof(l.v->'entry') <> 'number'
                      OR jsonb_typeof(l.v->'exit') <> 'number'
                      OR jsonb_typeof(l.v->'ret') <> 'number'
                      OR (l.v->>'entry')::double precision <= 0
                      OR (l.v->>'exit')::double precision <= 0
                      OR abs((l.v->>'exit')::double precision / (l.v->>'entry')::double precision
                             - 1 - (l.v->>'ret')::double precision) > 1e-9) THEN
            RAISE EXCEPTION 'shadow_ledger: nogi rozliczenia niezgodne z decyzją';
        END IF;
        IF NEW.hypothesis = 'momentum_ranking_7d' THEN
            -- H1: średnia long − średnia short − 2 · koszt
            SELECT avg((v->>'ret')::double precision) FILTER (WHERE v->>'side' = 'long')
                   - avg((v->>'ret')::double precision) FILTER (WHERE v->>'side' = 'short')
                   - 2 * NEW.cost
              INTO want FROM jsonb_array_elements(NEW.legs) v;
            IF want IS NULL OR abs(NEW.net - want) > 1e-9 THEN
                RAISE EXCEPTION 'shadow_ledger: wynik niezgodny z nogami';
            END IF;
        END IF;
        IF NEW.hypothesis = 'short_24h_s15' THEN
            -- H2: wynik dnia = −średni zwrot nóg − koszt; ceny ze świec Binance (wejście:
            -- otwarcie świecy godzinę po decyzji, wyjście: zamknięcie świecy 24 h po niej)
            SELECT -avg((v->>'ret')::double precision) - NEW.cost
              INTO want FROM jsonb_array_elements(NEW.legs) v;
            IF want IS NULL OR abs(NEW.net - want) > 1e-9 THEN
                RAISE EXCEPTION 'shadow_ledger: wynik niezgodny z nogami';
            END IF;
            IF EXISTS (
                SELECT FROM jsonb_array_elements(NEW.legs) l
                LEFT JOIN assets a ON a.symbol = l->>'asset'
                LEFT JOIN ext_klines k1 ON k1.source = 'binance' AND k1.quote = 'USDT'
                     AND k1.asset_id = a.asset_id AND k1.ts = NEW.made_at + INTERVAL '1 hour'
                LEFT JOIN ext_klines k2 ON k2.source = 'binance' AND k2.quote = 'USDT'
                     AND k2.asset_id = a.asset_id AND k2.ts = NEW.made_at + INTERVAL '24 hours'
                WHERE k1.open IS DISTINCT FROM (l->>'entry')::double precision
                   OR k2.close IS DISTINCT FROM (l->>'exit')::double precision) THEN
                RAISE EXCEPTION 'shadow_ledger: ceny rozliczenia H2 niezgodne ze świecami';
            END IF;
        END IF;
    END IF;
    END IF;
    IF NEW.status <> 'open' THEN
        NEW.settled_at := now();  -- chwila rozliczenia z bazy, nie od workera
    END IF;
    RETURN NEW;
END $$;
"""

_STAMP_LEGS_OLD = """
    -- zagnieżdżone IF: PL/pgSQL nie gwarantuje kolejności AND, a długość tablicy wymaga tablicy
    IF jsonb_typeof(NEW.legs) = 'array' AND NEW.net IS NOT NULL THEN
    IF jsonb_array_length(NEW.legs) = jsonb_array_length(NEW.picks) THEN
        -- nogi rozliczenia = nogi decyzji (te same aktywa i strony, w tej kolejności),
        -- zwrot = wyjście / wejście − 1, wynik = średnia long − średnia short − 2 · koszt
        -- (H2 bez nóg long: wynik sprawdzi jej implementacja w S17; brak, liczba i znak
        -- wyniku: CHECK)
        IF EXISTS (SELECT FROM jsonb_array_elements(NEW.legs) WITH ORDINALITY l(v, i)
                   JOIN jsonb_array_elements(NEW.picks) WITH ORDINALITY p(v, i) USING (i)
                   WHERE l.v->>'asset' IS DISTINCT FROM p.v->>'asset'
                      OR l.v->>'side' IS DISTINCT FROM p.v->>'side'
                      OR jsonb_typeof(l.v->'entry') <> 'number'
                      OR jsonb_typeof(l.v->'exit') <> 'number'
                      OR jsonb_typeof(l.v->'ret') <> 'number'
                      OR (l.v->>'entry')::double precision <= 0
                      OR (l.v->>'exit')::double precision <= 0
                      OR abs((l.v->>'exit')::double precision / (l.v->>'entry')::double precision
                             - 1 - (l.v->>'ret')::double precision) > 1e-9) THEN
            RAISE EXCEPTION 'shadow_ledger: nogi rozliczenia niezgodne z decyzją';
        END IF;
        SELECT avg((v->>'ret')::double precision) FILTER (WHERE v->>'side' = 'long')
               - avg((v->>'ret')::double precision) FILTER (WHERE v->>'side' = 'short')
               - 2 * NEW.cost
          INTO want FROM jsonb_array_elements(NEW.legs) v;
        IF NEW.hypothesis = 'momentum_ranking_7d' AND (want IS NULL OR abs(NEW.net - want) > 1e-9)
        THEN
            RAISE EXCEPTION 'shadow_ledger: wynik niezgodny z nogami';
        END IF;
    END IF;
    END IF;
    IF NEW.status <> 'open' THEN
        NEW.settled_at := now();  -- chwila rozliczenia z bazy, nie od workera
    END IF;
    RETURN NEW;
END $$;
"""

_UP = (
    """
CREATE TABLE shadow_models (
    model_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hypothesis      text NOT NULL CHECK (hypothesis = 'short_24h_s15'),
    config_version  text NOT NULL CHECK (config_version = 'cien-2026-12-16c'),
    month           date NOT NULL CHECK (extract(day FROM month) = 1),
    features        jsonb NOT NULL
                    CHECK (CASE WHEN jsonb_typeof(features) = 'array'
                                THEN jsonb_array_length(features) BETWEEN 1 AND 200 ELSE false END),
    model           text NOT NULL CHECK (length(model) BETWEEN 100 AND 50000000),
    calibration     jsonb NOT NULL
                    CHECK (jsonb_typeof(calibration) = 'object' AND calibration ?& ARRAY['x', 'y']),
    n_fit           integer NOT NULL CHECK (n_fit >= 1),
    n_cal           integer NOT NULL CHECK (n_cal >= 1),
    sha256          text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (hypothesis, config_version, month),
    -- trening w miesiącu modelu: po jego początku (wyniki znane przed nim) i bez dopisywania
    -- modeli minionych miesięcy; granice w UTC niezależnie od strefy sesji (recenzja S18, D5)
    CHECK (created_at >= (month::timestamp AT TIME ZONE 'UTC')
           AND created_at < ((month + INTERVAL '1 month')::timestamp AT TIME ZONE 'UTC'))
);

CREATE FUNCTION shadow_models_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'shadow_models: zapisany model się nie zmienia';
END $$;
CREATE TRIGGER shadow_models_immutable BEFORE UPDATE OR DELETE ON shadow_models
    FOR EACH ROW EXECUTE FUNCTION shadow_models_immutable();

ALTER TABLE shadow_ledger ADD COLUMN model_id bigint REFERENCES shadow_models (model_id);
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_model
    CHECK ((hypothesis = 'short_24h_s15') = (model_id IS NOT NULL));
-- H2: 06:00 UTC (21600 s po północy), parametry z preregistracji (erratum 2)
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_h2
    CHECK (hypothesis <> 'short_24h_s15'
           OR ((extract(epoch FROM made_at) - 21600) % 86400 = 0 AND hold_h = 24
               AND cost = 0.003 AND config_version = 'cien-2026-12-16c'
               AND CASE WHEN jsonb_typeof(picks) = 'array'
                        THEN jsonb_array_length(picks) <= 40 ELSE false END));
-- H2: rozliczenie po zamknięciu ostatniej świecy okna (25 h po decyzji), void dobę później
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_h2_settle
    CHECK (hypothesis <> 'short_24h_s15' OR settled_at IS NULL
           OR (settled_at >= made_at + INTERVAL '25 hours'
               AND (status <> 'void' OR settled_at >= made_at + INTERVAL '49 hours')));
"""
    + _STAMP_COMMON
    + _STAMP_H2_INSERT
    + _STAMP_UPDATE_NEW
    + _STAMP_LEGS
    + """
GRANT SELECT ON shadow_models TO goatcash_readonly;
"""
)

_DOWN = (
    """
DO $$
BEGIN
    -- cofnięcie usunęłoby modele i powiązania decyzji H2 (recenzja S18, D6)
    IF EXISTS (SELECT FROM shadow_models) THEN
        RAISE EXCEPTION 'shadow_models: są zapisane modele H2, cofnięcie migracji 0018 je usunie';
    END IF;
END $$;
"""
    + _STAMP_COMMON
    + _STAMP_UPDATE_OLD
    + _STAMP_LEGS_OLD
    + """
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_h2_settle;
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_h2;
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_model;
ALTER TABLE shadow_ledger DROP COLUMN model_id;
DROP TABLE shadow_models;
DROP FUNCTION shadow_models_immutable();
"""
)


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
