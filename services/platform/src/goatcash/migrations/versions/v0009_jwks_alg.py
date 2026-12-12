"""Kolumny `alg` i `crv` w `jwks` (rozszerzenie 07.12.2026, G6p2 `auth-schema-drift`).

Revision ID: 0009
Poprzednia: 0008
Utworzono: 2026-12-07

Wtyczka `jwt` Better Auth (1.7, ADR-0004) zapisuje przy kluczu algorytm i krzywą (`alg`,
`crv`; obie opcjonalne). Tabela `jwks` z migracji 0001 ich nie miała, a tabele Better Auth
tworzy tylko Alembic (bez `better-auth migrate`, ADR-0004 pkt 5), więc panel nie zapisałby
pierwszego klucza. Rozbieżność wykryła kontrola `auth-schema-drift` (`getMigrations` na bazie
po `alembic upgrade head`). Kolumny dopuszczają NULL (jak w schemacie wtyczki), więc migracja
działa także na tabeli z kluczami; w dół usuwa obie kolumny.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE jwks ADD COLUMN alg text, ADD COLUMN crv text")


def downgrade() -> None:
    op.execute("ALTER TABLE jwks DROP COLUMN crv, DROP COLUMN alg")
