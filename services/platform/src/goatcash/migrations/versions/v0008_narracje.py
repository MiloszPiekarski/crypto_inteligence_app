"""Narracje i kontrargumenty do ocen (rozszerzenie 07.12.2026, ADR-0009 pkt 6, bramka G10p).

Revision ID: 0008
Poprzednia: 0007
Utworzono: 2026-12-07

Tabela `narratives` z migracji 0001 (model danych E2) miała treść jako tekst i nie
rozróżniała ról. Narrator i Adwokat diabła (ADR-0009 pkt 6) zapisują wynik w JSON (nagłówek,
podsumowanie, czynniki z identyfikatorami dowodów, ryzyka, kontrargument), więc:

- `role`: `narrator` albo `advocate`;
- `source`: `llm` (tekst modelu po walidatorze) albo `template` (szablon bez modelu:
  brak klucza, budżet, awaria dostawcy, dwa teksty odrzucone przez walidator) i powód szablonu
  (`fallback_reason`);
- `body` jako `jsonb` (obiekt), koszt wywołań w mikrodolarach;
- unikalny klucz (ocena, rola, język): ponowne przetworzenie zdarzenia nie dubluje narracji;
- klucz obcy do oceny z `ON DELETE CASCADE` (w 0001 bez akcji): narracja jest pochodną oceny,
  a wycofanie 0007 zaczyna się od jawnego `DELETE FROM assessments`, które z narracjami
  inaczej by się nie udało.

Do tej migracji nic do `narratives` nie pisało, więc wymaga pustej tabeli (jak 0007), także
w dół (narracje da się odtworzyć: worker generuje je przy kolejnych ocenach).
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

_REQUIRE_EMPTY = """
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM narratives) THEN
        RAISE EXCEPTION 'narratives ma dane: migracja 0008 wymaga pustej tabeli';
    END IF;
END $$;
"""

_UP = """
ALTER TABLE narratives
    ALTER COLUMN body TYPE jsonb USING body::jsonb,
    ADD COLUMN role text NOT NULL CHECK (role IN ('narrator', 'advocate')),
    ADD COLUMN source text NOT NULL CHECK (source IN ('llm', 'template')),
    ADD COLUMN fallback_reason text,
    ADD COLUMN cost_micro_usd integer NOT NULL DEFAULT 0 CHECK (cost_micro_usd >= 0),
    ADD CONSTRAINT narratives_body CHECK (jsonb_typeof(body) = 'object'),
    ADD CONSTRAINT narratives_source CHECK ((source = 'template') = (fallback_reason IS NOT NULL));
CREATE UNIQUE INDEX narratives_key ON narratives (assessment_id, role, language);
ALTER TABLE narratives
    DROP CONSTRAINT narratives_assessment_id_fkey,
    ADD CONSTRAINT narratives_assessment_id_fkey FOREIGN KEY (assessment_id)
        REFERENCES assessments ON DELETE CASCADE;
"""

_DOWN = """
ALTER TABLE narratives
    DROP CONSTRAINT narratives_assessment_id_fkey,
    ADD CONSTRAINT narratives_assessment_id_fkey FOREIGN KEY (assessment_id)
        REFERENCES assessments;
DROP INDEX narratives_key;
ALTER TABLE narratives
    DROP CONSTRAINT narratives_source,
    DROP CONSTRAINT narratives_body,
    DROP COLUMN cost_micro_usd,
    DROP COLUMN fallback_reason,
    DROP COLUMN source,
    DROP COLUMN role,
    ALTER COLUMN body TYPE text USING body::text;
"""


def upgrade() -> None:
    op.execute(_REQUIRE_EMPTY)
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_REQUIRE_EMPTY.replace("migracja 0008", "migracja 0008 w dół"))
    op.execute(_DOWN)
