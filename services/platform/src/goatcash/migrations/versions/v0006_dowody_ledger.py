"""Dowody agentów i Forecast Ledger w bazie (roadmapa E7, zakres w ścieżce pracy 1 i 4).

Revision ID: 0006
Poprzednia: 0005
Utworzono: 2026-12-01

Migracja 0001 odwzorowała tabele `evidence` i `forecast_outcomes` z modelu danych E2, ale
bez tego, czego wymaga E7 (karta E7, decyzje właściciela 1.12.2026):

- `evidence.quote_asset_id`: para aktywów jak w cechach (decyzja E5: cena referencyjna nie
  należy do giełdy), więc dowód ma klucz (aktyw, kwotowanie), a nie instrument;
- `evidence.content_hash`: SHA-256 treści dowodu zapisany razem z prognozą (zapis przed
  faktem); Evaluator sprawdza go przed rozliczeniem;
- unikalny klucz idempotencji (agent, wersja agenta, aktyw, kwotowanie, horyzont, as_of)
  (roadmapa E7, zakres 2): ponowne uruchomienie agenta nie dubluje dowodu;
- `forecast_outcomes`: prognoza z samymi kwantylami nie ma Briera ani log-loss (agent
  Ryzyko), więc te kolumny dopuszczają NULL; dochodzi pokrycie przedziałów q05–q95
  i q25–q75, reżim w chwili prognozy (z dowodu agenta Reżim), skrót treści sprawdzony przy
  rozliczeniu i status `unsettleable` (brak ceny w as_of albo w as_of + horyzont: prognoza
  nierozliczalna, liczona osobno, nigdy pomijana po cichu).

Tabele `evidence` i `forecast_outcomes` są puste do E7 (nic do nich nie pisało), więc
migracja wymaga pustych tabel (jak 0004) i może dodać kolumny NOT NULL. W dół: kolumny
i indeksy E7 znikają; wiersze `evidence` zostają (bez pary kwotowania i skrótu), wiersze
`forecast_outcomes` ze statusem `unsettleable` albo bez Briera nie mieszczą się w schemacie
0005 i migracja w dół je odrzuca jawnie (błąd), zamiast je po cichu kasować.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

_REQUIRE_EMPTY = """
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM evidence) OR EXISTS (SELECT 1 FROM forecast_outcomes) THEN
        RAISE EXCEPTION 'evidence albo forecast_outcomes ma dane: '
            'migracja 0006 wymaga pustych tabel';
    END IF;
END $$;
"""

_UP = """
ALTER TABLE evidence
    ADD COLUMN quote_asset_id bigint NOT NULL REFERENCES assets,
    ADD COLUMN content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    ALTER COLUMN asset_id SET NOT NULL,
    ALTER COLUMN invalidation SET NOT NULL,
    ADD CONSTRAINT evidence_forecast CHECK (p_up IS NOT NULL OR quantiles IS NOT NULL);
CREATE UNIQUE INDEX evidence_key
    ON evidence (agent_id, agent_version, asset_id, quote_asset_id, horizon, as_of);
CREATE INDEX evidence_active_as_of ON evidence (as_of) WHERE status = 'active';

ALTER TABLE forecast_outcomes
    ALTER COLUMN brier DROP NOT NULL,
    ALTER COLUMN log_loss DROP NOT NULL,
    ALTER COLUMN outcome_up DROP NOT NULL,
    ALTER COLUMN realized_return DROP NOT NULL,
    ADD COLUMN status text NOT NULL DEFAULT 'settled'
        CHECK (status IN ('settled', 'unsettleable')),
    ADD COLUMN reason text,
    ADD COLUMN covered_90 boolean,
    ADD COLUMN covered_50 boolean,
    ADD COLUMN regime text NOT NULL DEFAULT 'unknown' CHECK (regime IN (
        'trend_up', 'trend_down', 'range', 'high_volatility', 'crisis', 'unknown')),
    ADD COLUMN content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    ADD CONSTRAINT forecast_outcomes_settled CHECK (
        (status = 'settled' AND realized_return IS NOT NULL AND outcome_up IS NOT NULL)
        OR (status = 'unsettleable' AND realized_return IS NULL AND reason IS NOT NULL)
    );
CREATE INDEX forecast_outcomes_settled_at ON forecast_outcomes (settled_at);
"""

_REQUIRE_DOWN = """
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM forecast_outcomes
        WHERE status <> 'settled' OR brier IS NULL OR log_loss IS NULL
    ) THEN
        RAISE EXCEPTION 'forecast_outcomes ma wiersze spoza schematu 0005 (unsettleable albo '
            'bez p_up): migracja w dół ich nie kasuje';
    END IF;
END $$;
"""

_DOWN = """
DROP INDEX forecast_outcomes_settled_at;
ALTER TABLE forecast_outcomes
    DROP CONSTRAINT forecast_outcomes_settled,
    DROP COLUMN content_hash,
    DROP COLUMN regime,
    DROP COLUMN covered_50,
    DROP COLUMN covered_90,
    DROP COLUMN reason,
    DROP COLUMN status,
    ALTER COLUMN realized_return SET NOT NULL,
    ALTER COLUMN outcome_up SET NOT NULL,
    ALTER COLUMN log_loss SET NOT NULL,
    ALTER COLUMN brier SET NOT NULL;
DROP INDEX evidence_active_as_of;
DROP INDEX evidence_key;
ALTER TABLE evidence
    DROP CONSTRAINT evidence_forecast,
    ALTER COLUMN invalidation DROP NOT NULL,
    ALTER COLUMN asset_id DROP NOT NULL,
    DROP COLUMN content_hash,
    DROP COLUMN quote_asset_id;
"""


def upgrade() -> None:
    op.execute(_REQUIRE_EMPTY)
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_REQUIRE_DOWN)
    op.execute(_DOWN)
