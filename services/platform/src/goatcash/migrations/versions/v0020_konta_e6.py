"""Konta w pełnym E6: profil ryzyka, blokada, zgody z wersją tekstu, strażnik roli administratora.

Revision ID: 0020
Poprzednia: 0019
Utworzono: 2026-12-17

Rozmowa 02 ścieżki produktu (E6, bramka G6), `docs/produkt/stan/02.md`:
- `profiles.risk_profile` (ostrożny, zrównoważony, dynamiczny; kwestionariusz w E12) i
  `profiles.blocked_at` (blokada konta przez administratora); `display_name` dostaje limit
  60 znaków (pole było w v0001 bez limitu i bez zapisu);
- `consents`: historia odpowiedzi na zgody (rodzaj, wersja tekstu, zgoda albo wycofanie,
  chwila), stan = ostatni wpis rodzaju; usunięcie konta kasuje je kaskadowo (RODO);
- wyzwalacz `profiles_admin_role_guard`: konto `goatcash_users` (proces api) nie nadaje
  i nie odbiera roli `admin` ani nie blokuje administratora (rolę administratora nadaje
  właściciel w bazie); obrona w głąb obok reguły w API (`http_api/admin.py`).
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE profiles
    ADD COLUMN risk_profile text
        CHECK (risk_profile IN ('ostrozny', 'zrownowazony', 'dynamiczny')),
    ADD COLUMN blocked_at timestamptz,
    ADD CONSTRAINT profiles_display_name_len CHECK (char_length(display_name) <= 60);

CREATE TABLE consents (
    consent_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    text NOT NULL REFERENCES "user" ON DELETE CASCADE,
    kind       text NOT NULL CHECK (kind IN ('prywatnosc', 'powiadomienia')),
    version    text NOT NULL CHECK (char_length(version) BETWEEN 1 AND 32),
    granted    boolean NOT NULL,
    at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX consents_user_kind ON consents (user_id, kind, consent_id DESC);

CREATE FUNCTION profiles_admin_role_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'goatcash_users'
       AND ((NEW.role = 'admin') IS DISTINCT FROM (OLD.role = 'admin')
            OR (OLD.role = 'admin' AND NEW.blocked_at IS DISTINCT FROM OLD.blocked_at)) THEN
        RAISE EXCEPTION 'rolę admin i blokadę administratora zmienia tylko właściciel w bazie';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER profiles_admin_role_guard BEFORE UPDATE OF role, blocked_at ON profiles
    FOR EACH ROW EXECUTE FUNCTION profiles_admin_role_guard();
"""

DOWN = """
DROP TRIGGER profiles_admin_role_guard ON profiles;
DROP FUNCTION profiles_admin_role_guard();
DROP TABLE consents;
ALTER TABLE profiles
    DROP CONSTRAINT profiles_display_name_len,
    DROP COLUMN blocked_at,
    DROP COLUMN risk_profile;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
