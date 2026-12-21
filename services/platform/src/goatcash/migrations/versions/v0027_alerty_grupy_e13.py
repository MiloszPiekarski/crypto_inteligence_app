"""Alerty E13, część 2: zdarzenia bez reguły (grupa, podsumowanie, system).

Revision ID: 0027
Poprzednia: 0026
Utworzono: 2026-12-21

Ochrona przed zalewem (roadmapa E13, zakres 5) łączy wiele alertów jednego przebiegu w jedno
powiadomienie, podsumowanie dzienne (zakres 6) i wewnętrzne alerty o anomaliach danych i rynku
(zakres 7) nie pochodzą z jednej reguły użytkownika. Zdarzenie dostaje rodzaj (`kind`):
`rule` (z reguły, jak dotąd; reguła wymagana), `group` (zgrupowane alerty przebiegu),
`digest` (podsumowanie dzienne), `system` (anomalia dla administratora).
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

_UP = """
ALTER TABLE alert_events ALTER COLUMN alert_rule_id DROP NOT NULL;
ALTER TABLE alert_events ADD COLUMN kind text NOT NULL DEFAULT 'rule'
    CHECK (kind IN ('rule', 'group', 'digest', 'system'));
ALTER TABLE alert_events ADD CONSTRAINT alert_events_rule_kind
    CHECK (kind <> 'rule' OR alert_rule_id IS NOT NULL);
CREATE INDEX alert_events_user_recent ON alert_events (user_id, created_at DESC);
"""

_DOWN = """
DROP INDEX alert_events_user_recent;
DELETE FROM alert_events WHERE alert_rule_id IS NULL;
ALTER TABLE alert_events DROP CONSTRAINT alert_events_rule_kind;
ALTER TABLE alert_events DROP COLUMN kind;
ALTER TABLE alert_events ALTER COLUMN alert_rule_id SET NOT NULL;
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
