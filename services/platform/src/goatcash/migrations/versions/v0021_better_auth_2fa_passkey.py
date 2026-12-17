"""Better Auth: TOTP (wtyczka `twoFactor`) i passkeys (`@better-auth/passkey`) w panelu.

Revision ID: 0021
Poprzednia: 0020
Utworzono: 2026-12-17

Rozmowa 02 ścieżki produktu (pełny E6, punkty E6-1 i E6-2 inwentaryzacji). Tabele
`two_factor` i `passkey` są z v0001 (schemat Better Auth 1.x z 2026-11); wtyczki w wersji
z `apps/web/package.json` (1.7.27) wymagają dodatkowo:
- `two_factor`: `verified` (domyślnie true), `failedVerificationCount` (domyślnie 0),
  `lockedUntil` (blokada po nieudanych kodach) oraz indeksów `secret` i `userId`;
- `passkey`: indeksów `userId` i `credentialID`.
Zgodność sprawdza `auth-schema-drift` (ADR-0004 pkt 5).
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE two_factor
    ADD COLUMN verified boolean DEFAULT true,
    ADD COLUMN "failedVerificationCount" integer DEFAULT 0,
    ADD COLUMN "lockedUntil" timestamptz;
CREATE INDEX two_factor_secret ON two_factor (secret);
CREATE INDEX two_factor_user_id ON two_factor ("userId");
CREATE INDEX passkey_user_id ON passkey ("userId");
CREATE INDEX passkey_credential_id ON passkey ("credentialID");
"""

DOWN = """
DROP INDEX passkey_credential_id;
DROP INDEX passkey_user_id;
DROP INDEX two_factor_user_id;
DROP INDEX two_factor_secret;
ALTER TABLE two_factor
    DROP COLUMN "lockedUntil",
    DROP COLUMN "failedVerificationCount",
    DROP COLUMN verified;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
