"""Źródło `fred` w `ext_daily` (E4-7, rozmowa 03 ścieżki produktu).

Revision ID: 0026
Poprzednia: 0025
Utworzono: 2026-12-20

Dane makro z FRED (rentowność obligacji USA, stopa Fed, indeks dolara, VIX, spread 10Y–2Y)
trafiają do tej samej tabeli punktowej w czasie co dane dzienne kroku S17 (`ext_daily`,
migracja 0017: pierwsza wartość i chwila jej zobaczenia ustawiane przez bazę, historia poprawek
w `ext_daily_values`). Migracja tylko poszerza ograniczenie źródła o `fred` (jak 0022 dla
`futures_basis`); TVL z DefiLlama używa istniejącego źródła `defillama`. W dół: wiersze FRED
usunięte (z historią poprawek, `ON DELETE CASCADE`), ograniczenie z 0017 wraca.
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE ext_daily DROP CONSTRAINT ext_daily_source_check;
ALTER TABLE ext_daily ADD CONSTRAINT ext_daily_source_check
    CHECK (source IN ('coinmetrics', 'defillama', 'alternative', 'fred'));
"""

DOWN = """
DELETE FROM ext_daily WHERE source = 'fred';
ALTER TABLE ext_daily DROP CONSTRAINT ext_daily_source_check;
ALTER TABLE ext_daily ADD CONSTRAINT ext_daily_source_check
    CHECK (source IN ('coinmetrics', 'defillama', 'alternative'));
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
