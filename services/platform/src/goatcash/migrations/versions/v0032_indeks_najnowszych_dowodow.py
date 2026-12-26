"""Indeks najnowszego dowodu każdego agenta dla aktywa (E7, rozmowa 04; beta10 25.12.2026).

Revision ID: 0032
Poprzednia: 0031
Utworzono: 2026-12-26

Odczyt „ostatni dowód każdego agenta i horyzontu dla aktywa” (`EvidenceReader.latest`, API
analizy) zajmował w powtórce beta10 64% czasu zapytań api: `DISTINCT ON` z jedynym pasującym
indeksem `evidence_asset_as_of (asset_id, as_of DESC)` czyta i sortuje całą historię aktywa
(Postgres 17 nie przeskakuje po indeksie). Z tym indeksem zapytanie przez LATERAL robi jedno
krótkie trafienie w indeks na parę (agent, horyzont). Tylko dodaje indeks (koordynacja, pkt 4).
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX evidence_latest ON evidence (asset_id, agent_id, horizon, as_of DESC)")


def downgrade() -> None:
    op.execute("DROP INDEX evidence_latest")
