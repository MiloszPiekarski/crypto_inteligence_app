"""Kontrakty z datą wygaśnięcia Deribit w `futures_basis` (krok S25, decyzja S45).

Revision ID: 0022
Poprzednia: 0021
Utworzono: 2026-12-19

Tabela E19 z migracji 0013 dopuszczała tylko Binance (`exchange = 'binance'`, nazwa
`<PARA>USDT_RRMMDD`). S24 (decyzja S44) potwierdził regułę carry S12a na Deribit, więc
ograniczenia dopuszczają też `deribit` i nazwy kontraktów Deribit `BTC-26MAR27`, `ETH-5JUN27`
(tylko BTC i ETH; Binance bez zmian). Zmiana tylko poszerza ograniczenia własnej tabeli E19
(koordynacja, zasada 4). W dół: wiersze Deribit są usuwane, potem wraca ograniczenie z 0013.
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE futures_basis DROP CONSTRAINT futures_basis_exchange_check;
ALTER TABLE futures_basis DROP CONSTRAINT futures_basis_contract_check;
ALTER TABLE futures_basis ADD CONSTRAINT futures_basis_exchange_check
    CHECK (exchange IN ('binance', 'deribit'));
ALTER TABLE futures_basis ADD CONSTRAINT futures_basis_contract_check
    CHECK ((exchange = 'binance' AND contract ~ '^[A-Z0-9]{2,15}USDT_[0-9]{6}$')
        OR (exchange = 'deribit' AND contract ~ '^(BTC|ETH)-[0-9]{1,2}[A-Z]{3}[0-9]{2}$'));
"""

DOWN = """
DELETE FROM futures_basis WHERE exchange = 'deribit';
ALTER TABLE futures_basis DROP CONSTRAINT futures_basis_contract_check;
ALTER TABLE futures_basis DROP CONSTRAINT futures_basis_exchange_check;
ALTER TABLE futures_basis ADD CONSTRAINT futures_basis_exchange_check
    CHECK (exchange IN ('binance'));
ALTER TABLE futures_basis ADD CONSTRAINT futures_basis_contract_check
    CHECK (contract ~ '^[A-Z0-9]{2,15}USDT_[0-9]{6}$');
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
