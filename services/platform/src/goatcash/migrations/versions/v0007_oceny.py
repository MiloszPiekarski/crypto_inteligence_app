"""Oceny aktywów po fuzji (roadmapa E9, zakres w ścieżce pracy 6; decyzja właściciela P9).

Revision ID: 0007
Poprzednia: 0006
Utworzono: 2026-12-03

Migracja 0001 odwzorowała tabelę `assessments` z modelu danych E2 (kierunek, kwantyle,
reżim, dowody, wersja fuzji), ale bez tego, czego wymaga ocena E9 (karta E9, decyzje
właściciela 03.12.2026):

- `quote_asset_id`: para aktywów jak w dowodach (0006);
- `p_up` może być NULL: brak oceny kierunku, gdy agent potrzebny do oceny łącznej nie ma
  aktualnego dowodu (reguła awaryjna P3); ocena ryzyka i kwantyle i tak powstają;
- metoda oceny (`fusion` albo `best_agent`, reguła awaryjna) i agent reguły awaryjnej;
- ocena ryzyka: poziom (`niskie`, `podwyższone`, `wysokie`) i powody, wersja reguł
  (`goatcash/fusion/config/risk.yaml`);
- komunikaty ostrzegawcze i podpowiedzi (wypełnione szablony) z wersją szablonów;
- niezgoda agentów (liczba agentów, rozrzut, dywergencja Jensena-Shannona) i brakujący agenci
  (adnotacja „Ocena bez agenta …”);
- kwantyle z pięcioma kluczami kontraktu (recenzja kont E9, U3: zły wiersz nie przejdzie);
- unikalny klucz idempotencji (aktyw, kwotowanie, horyzont, as_of, wersja fuzji): ponowne
  przetworzenie zdarzenia nie dubluje oceny.

Informacja o braku porady nie jest kolumną: API dokłada ją do każdej odpowiedzi z oceną
z jednego źródła (`config/messages.yaml`). Tabela `assessments` jest pusta do E9 (nic do niej
nie pisało), więc migracja wymaga pustej tabeli (jak 0004 i 0006) i może dodać kolumny NOT
NULL. W dół też wymaga pustej tabeli (decyzja właściciela 03.12.2026 po recenzji kont E9, U5):
kolumny E9 (ryzyko, komunikaty, para) nie mieszczą się w schemacie 0006, a migracja nie
kasuje danych po cichu; najpierw jawny `DELETE FROM assessments` (oceny da się odtworzyć,
worker liczy je co godzinę).
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_REQUIRE_EMPTY = """
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM assessments) THEN
        RAISE EXCEPTION 'assessments ma dane: migracja 0007 wymaga pustej tabeli';
    END IF;
END $$;
"""

_UP = """
ALTER TABLE assessments
    ADD COLUMN quote_asset_id bigint NOT NULL REFERENCES assets,
    ALTER COLUMN p_up DROP NOT NULL,
    ADD COLUMN method text NOT NULL CHECK (method IN ('fusion', 'best_agent')),
    ADD COLUMN source_agent text,
    ADD COLUMN risk_level text NOT NULL
        CHECK (risk_level IN ('niskie', 'podwyższone', 'wysokie')),
    ADD COLUMN risk_reasons jsonb NOT NULL CHECK (jsonb_typeof(risk_reasons) = 'array'),
    ADD COLUMN messages jsonb NOT NULL
        CHECK (jsonb_typeof(messages) = 'array' AND jsonb_array_length(messages) >= 1),
    ADD COLUMN disagreement jsonb CHECK (jsonb_typeof(disagreement) = 'object'),
    ADD COLUMN missing_agents text[] NOT NULL,
    ADD COLUMN rules_version integer NOT NULL CHECK (rules_version >= 1),
    ADD COLUMN templates_version integer NOT NULL CHECK (templates_version >= 1),
    ADD CONSTRAINT assessments_horizon CHECK (horizon IN ('1h', '4h', '1d', '7d')),
    ADD CONSTRAINT assessments_evidence CHECK (cardinality(evidence_ids) >= 1),
    ADD CONSTRAINT assessments_source
        CHECK ((method = 'best_agent') = (source_agent IS NOT NULL)),
    ADD CONSTRAINT assessments_quantiles
        CHECK (quantiles IS NULL OR quantiles ?& array['q05', 'q25', 'q50', 'q75', 'q95']);
CREATE UNIQUE INDEX assessments_key
    ON assessments (asset_id, quote_asset_id, horizon, as_of, fusion_version);
"""

_REQUIRE_DOWN = """
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM assessments) THEN
        RAISE EXCEPTION 'assessments ma dane: migracja 0007 w dół wymaga pustej tabeli '
            '(kolumny E9 ocen nie mieszczą się w schemacie 0006, nie kasujemy ich po cichu)';
    END IF;
END $$;
"""

_DOWN = """
DROP INDEX assessments_key;
ALTER TABLE assessments
    DROP CONSTRAINT assessments_quantiles,
    DROP CONSTRAINT assessments_source,
    DROP CONSTRAINT assessments_evidence,
    DROP CONSTRAINT assessments_horizon,
    DROP COLUMN templates_version,
    DROP COLUMN rules_version,
    DROP COLUMN missing_agents,
    DROP COLUMN disagreement,
    DROP COLUMN messages,
    DROP COLUMN risk_reasons,
    DROP COLUMN risk_level,
    DROP COLUMN source_agent,
    DROP COLUMN method,
    ALTER COLUMN p_up SET NOT NULL,
    DROP COLUMN quote_asset_id;
"""


def upgrade() -> None:
    op.execute(_REQUIRE_EMPTY)
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_REQUIRE_DOWN)
    op.execute(_DOWN)
