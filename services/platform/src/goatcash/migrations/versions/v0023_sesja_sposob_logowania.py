"""Better Auth: sposób logowania sesji (`session.amr`) dla wymogu 2FA roli administratora.

Revision ID: 0023
Poprzednia: 0022
Utworzono: 2026-12-19

Rozmowa 02 ścieżki produktu, audyt 19.12.2026 (A1): ADR-0004 pkt 6 wymaga 2FA dla roli
`admin`, a API i panel sprawdzały tylko rolę. Panel zapisuje w sesji, jak powstała (`haslo`,
`totp`, `passkey`, `google`, `link`, `inne`; pole dodatkowe sesji Better Auth z `input: false`,
ustawia je wyłącznie hak bazy panelu z trasy endpointu), a token JWT przenosi tę wartość do
API (`amr`). Kolumna bez wartości domyślnej (przy logowaniu panel ustala wartość z trasy);
sesje sprzed migracji dostają `inne`, czyli słabe logowanie (administrator loguje się
ponownie; recenzja silnego logowania, R1). Zgodność sprawdza `auth-schema-drift`
(ADR-0004 pkt 5). Uprawnienia panelu do `session` są na całą tabelę (`ensure-writer-role.sh`).
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE session ADD COLUMN amr text;
UPDATE session SET amr = 'inne';
"""

DOWN = """
ALTER TABLE session DROP COLUMN amr;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
