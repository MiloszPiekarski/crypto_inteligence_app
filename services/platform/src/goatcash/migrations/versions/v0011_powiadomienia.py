"""Powiadomienia o sygnałach i poranny brief (ADR-0011, etap E19c, pkt 3; krok S5).

Revision ID: 0011
Poprzednia: 0010
Utworzono: 2026-12-13

Tabela `notifications`: jedno powiadomienie na zdarzenie (klucz `event_key`: zmiana statusu
sygnału `signal:<uuid>:<status>` albo brief dnia `brief:<data>`), treść zapisana razem
z kluczem (zapis przed wysyłką) i termin ważności (`expires_at`: nieaktualnego planu nie
wysyłamy). Worker przejmuje wiersz (`claimed_at`) przed wysłaniem i zapisuje `sent_at` po
odpowiedzi Telegrama; błąd przejściowy (sieć, 429, 5xx) zwalnia wiersz do ponowienia
(`attempts`, najwyżej 5 prób). Podwójne zdarzenie i restart workera dają jeden wiersz
(test „podwójne zdarzenie i restart workera”, testy.md 3b, G19c); restart po przejęciu,
a przed wysłaniem, zostawia wiersz przejęty bez wysyłki (najwyżej raz, nie dokładnie raz).
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE notifications (
    notification_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_key text NOT NULL UNIQUE CHECK (
        event_key ~ '^(signal:[0-9a-f-]{36}:[a-z_]+|brief:[0-9]{4}-[0-9]{2}-[0-9]{2})$'
    ),
    channel text NOT NULL CHECK (channel IN ('telegram')),
    body text NOT NULL CHECK (length(body) BETWEEN 1 AND 4000),
    created_at timestamptz NOT NULL DEFAULT now(),
    claimed_at timestamptz,
    sent_at timestamptz,
    error text CHECK (length(error) <= 500),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 10),
    expires_at timestamptz,
    CHECK (sent_at IS NULL OR claimed_at IS NOT NULL)
);
CREATE INDEX notifications_pending ON notifications (created_at) WHERE claimed_at IS NULL;
"""

_DOWN = """
DROP TABLE notifications;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
