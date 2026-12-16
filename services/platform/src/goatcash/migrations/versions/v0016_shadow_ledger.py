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

Po niezależnej recenzji S16: chwila decyzji co do sekundy (ułamek sekundy nie obejdzie
UNIQUE, W2; to samo dla `forecast_ledger` z migracji 0015), H1 przypięta w bazie (koszt 0,30%
na stronę, 4 + 4 nogi, wersja preregistracji; D1), nogi rozliczenia zgodne z decyzją, a wynik
policzony z nóg tym samym wzorem co kod (wyzwalacz; D1), pary bez pełnych świec w chwili
decyzji zapisane (`excluded`, W3).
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
    config_version  text NOT NULL
                    CHECK (config_version ~ '^cien-[0-9]{4}-[0-9]{2}-[0-9]{2}[a-z]?$'),
    made_at         timestamptz NOT NULL,
    hold_h          integer NOT NULL CHECK (hold_h IN (24, 168)),
    cost            double precision NOT NULL CHECK (cost >= 0 AND cost < 0.05),
    picks           jsonb NOT NULL
                    CHECK (CASE WHEN jsonb_typeof(picks) = 'array'
                                THEN jsonb_array_length(picks) BETWEEN 1 AND 40 ELSE false END),
    status          text NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'hit', 'miss', 'void')),
    net             double precision,
    legs            jsonb CHECK (legs IS NULL OR jsonb_typeof(legs) = 'array'),
    excluded        jsonb NOT NULL DEFAULT '[]'::jsonb
                    CHECK (CASE WHEN jsonb_typeof(excluded) = 'array'
                                THEN jsonb_array_length(excluded) <= 40 ELSE false END),
    settled_at      timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (hypothesis, made_at),
    -- pełna godzina co do ułamka sekundy (numeric, bez zaokrąglenia; recenzja S16, W2)
    CHECK (extract(epoch FROM made_at) % 3600 = 0),
    -- H1: poniedziałek 00:00 UTC (1970-01-05 to poniedziałek: 345600 s po początku epoki),
    -- parametry z preregistracji (recenzja S16, D1)
    CHECK (hypothesis <> 'momentum_ranking_7d'
           OR ((extract(epoch FROM made_at) - 345600) % 604800 = 0 AND hold_h = 168
               AND cost = 0.003
               AND CASE WHEN jsonb_typeof(picks) = 'array'
                        THEN jsonb_array_length(picks) = 8 ELSE false END
               AND config_version = 'cien-2026-12-16b')),
    -- zapis w godzinie decyzji (bez dopisywania wstecz i z przyszłości)
    CHECK (created_at >= made_at AND created_at < made_at + INTERVAL '1 hour'),
    CHECK ((status = 'open') = (settled_at IS NULL)),
    CHECK ((status IN ('hit', 'miss')) = (net IS NOT NULL)),
    CHECK ((status IN ('hit', 'miss')) = (legs IS NOT NULL)),
    CHECK (CASE WHEN legs IS NULL THEN true
                WHEN jsonb_typeof(legs) = 'array' AND jsonb_typeof(picks) = 'array'
                THEN jsonb_array_length(legs) = jsonb_array_length(picks) ELSE false END),
    CHECK (status <> 'hit' OR net > 0),
    CHECK (status <> 'miss' OR net <= 0),
    CHECK (settled_at IS NULL OR settled_at >= made_at + make_interval(hours => hold_h)),
    CHECK (status <> 'void'
           OR settled_at >= made_at + make_interval(hours => hold_h) + INTERVAL '1 day')
);
CREATE INDEX shadow_ledger_open ON shadow_ledger (made_at) WHERE status = 'open';

CREATE FUNCTION shadow_ledger_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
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
CREATE TRIGGER shadow_ledger_stamp BEFORE INSERT OR UPDATE ON shadow_ledger
    FOR EACH ROW EXECUTE FUNCTION shadow_ledger_stamp();

GRANT SELECT ON shadow_ledger TO goatcash_readonly;

-- dziennik prognoz (0015): chwila decyzji co do ułamka sekundy (recenzja S16, W2)
ALTER TABLE forecast_ledger ADD CONSTRAINT forecast_ledger_made_exact
    CHECK (extract(epoch FROM made_at) % 21600 = 0);
"""

_DOWN = """
ALTER TABLE forecast_ledger DROP CONSTRAINT forecast_ledger_made_exact;
DROP TABLE shadow_ledger;
DROP FUNCTION shadow_ledger_stamp();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
