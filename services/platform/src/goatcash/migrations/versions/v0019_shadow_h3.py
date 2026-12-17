"""Hipoteza H3 w trybie cienia: podaż stablecoinów, long BTC i ETH na 7 dni (krok S20, decyzja S38).

Revision ID: 0019
Poprzednia: 0018
Utworzono: 2026-12-17

`shadow_ledger` dla H3 (`stablecoin_7d_s19`, wersja preregistracji `cien-2026-12-17a`,
`docs/praca/preregistracja-s20.md`):
- decyzja codziennie o 00:00 UTC (zapis w godzinie decyzji, CHECK z 0016), dwie nogi long:
  BTC i ETH z wynikiem = wzrost podaży stablecoinów, bez modelu i bez par wykluczonych;
- trzymanie 168 h, koszt 0,30% na pozycję;
- bez nakładania: druga decyzja H3 bliżej niż 168 h od innej jest odrzucana (wyzwalacz).

Rozliczenie (wyzwalacz):
- wejście = otwarcie świecy Binance godzinę po decyzji, wyjście = zamknięcie świecy otwartej
  168 h po decyzji (`ext_klines`);
- wynik = średni zwrot nóg − koszt;
- najwcześniej 169 h po decyzji, `void` najwcześniej dobę później.

H1 i H2 bez zmian. Funkcję wyzwalacza składamy z tekstu migracji 0018 (te same fragmenty
i jedno miejsce wstawienia sprawdzone przy imporcie), więc H1 i H2 nie mogą się tu po cichu
zmienić.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def _m18() -> ModuleType:
    path = Path(__file__).with_name("v0018_shadow_h2.py")
    spec = importlib.util.spec_from_file_location("goatcash_migration_0018", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("migracja 0019: brak pliku migracji 0018")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_M18 = _m18()

_H3_INSERT = """
        -- H3 (S20): dwie nogi long, BTC i ETH, wynik = wzrost podaży stablecoinów (liczba
        -- w rozsądnych granicach); bez nakładania z inną decyzją H3 (168 h w obie strony;
        -- ta sama chwila to powtórny zapis: rozstrzyga UNIQUE i ON CONFLICT DO NOTHING,
        -- recenzja S20, D1)
        IF NEW.hypothesis = 'stablecoin_7d_s19' THEN
            IF (SELECT array_agg(p->>'asset' ORDER BY p->>'asset')
                  FROM jsonb_array_elements(NEW.picks) p) IS DISTINCT FROM ARRAY['BTC', 'ETH']
               OR EXISTS (SELECT FROM jsonb_array_elements(NEW.picks) p
                          WHERE p->>'side' <> 'long'
                             OR (p->>'score')::double precision <= -1
                             OR (p->>'score')::double precision >= 10)
            THEN
                RAISE EXCEPTION 'shadow_ledger: decyzja H3 niezgodna z preregistracją';
            END IF;
            IF EXISTS (SELECT FROM shadow_ledger s
                       WHERE s.hypothesis = 'stablecoin_7d_s19'
                         AND s.made_at > NEW.made_at - INTERVAL '168 hours'
                         AND s.made_at < NEW.made_at + INTERVAL '168 hours'
                         AND s.made_at <> NEW.made_at) THEN
                RAISE EXCEPTION 'shadow_ledger: decyzje H3 nie mogą się nakładać';
            END IF;
        END IF;
"""

_H3_LEGS = """
        IF NEW.hypothesis = 'stablecoin_7d_s19' THEN
            -- H3: wynik = średni zwrot nóg − koszt; ceny ze świec Binance (wejście: otwarcie
            -- świecy godzinę po decyzji, wyjście: zamknięcie świecy otwartej 168 h po niej)
            SELECT avg((v->>'ret')::double precision) - NEW.cost
              INTO want FROM jsonb_array_elements(NEW.legs) v;
            IF want IS NULL OR abs(NEW.net - want) > 1e-9 THEN
                RAISE EXCEPTION 'shadow_ledger: wynik niezgodny z nogami';
            END IF;
            IF EXISTS (
                SELECT FROM jsonb_array_elements(NEW.legs) l
                LEFT JOIN assets a ON a.symbol = l->>'asset'
                LEFT JOIN ext_klines k1 ON k1.source = 'binance' AND k1.quote = 'USDT'
                     AND k1.asset_id = a.asset_id AND k1.ts = NEW.made_at + INTERVAL '1 hour'
                LEFT JOIN ext_klines k2 ON k2.source = 'binance' AND k2.quote = 'USDT'
                     AND k2.asset_id = a.asset_id AND k2.ts = NEW.made_at + INTERVAL '168 hours'
                WHERE k1.open IS DISTINCT FROM (l->>'entry')::double precision
                   OR k2.close IS DISTINCT FROM (l->>'exit')::double precision) THEN
                RAISE EXCEPTION 'shadow_ledger: ceny rozliczenia H3 niezgodne ze świecami';
            END IF;
        END IF;
"""

# koniec bloku nóg w funkcji z 0018: tu wstawiamy H3 (jedno wystąpienie, sprawdzane niżej)
_ANCHOR = """
    END IF;
    END IF;
    IF NEW.status <> 'open' THEN
"""
if _M18._STAMP_LEGS.count(_ANCHOR) != 1:  # tekst migracji 0018 się nie zmienia
    raise RuntimeError("migracja 0019: miejsce wstawienia H3 w funkcji z 0018 niejednoznaczne")

_STAMP_18 = _M18._STAMP_COMMON + _M18._STAMP_H2_INSERT + _M18._STAMP_UPDATE_NEW + _M18._STAMP_LEGS
_STAMP_19 = (
    _M18._STAMP_COMMON
    + _M18._STAMP_H2_INSERT
    + _H3_INSERT
    + _M18._STAMP_UPDATE_NEW
    + _M18._STAMP_LEGS.replace(_ANCHOR, _H3_LEGS + _ANCHOR)
)

_UP = (
    """
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_hypothesis_check;
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_hypothesis_check
    CHECK (hypothesis IN ('momentum_ranking_7d', 'short_24h_s15', 'stablecoin_7d_s19'));
-- H3: 00:00 UTC, parametry z preregistracji S20
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_h3
    CHECK (hypothesis <> 'stablecoin_7d_s19'
           OR (extract(epoch FROM made_at) % 86400 = 0 AND hold_h = 168 AND cost = 0.003
               AND config_version = 'cien-2026-12-17a' AND excluded = '[]'::jsonb
               AND CASE WHEN jsonb_typeof(picks) = 'array'
                        THEN jsonb_array_length(picks) = 2 ELSE false END));
-- H3: rozliczenie po zamknięciu ostatniej świecy okna (169 h po decyzji), void dobę później
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_h3_settle
    CHECK (hypothesis <> 'stablecoin_7d_s19' OR settled_at IS NULL
           OR (settled_at >= made_at + INTERVAL '169 hours'
               AND (status <> 'void' OR settled_at >= made_at + INTERVAL '193 hours')));
"""
    + _STAMP_19
)

_DOWN = (
    """
DO $$
BEGIN
    -- cofnięcie zostawiłoby decyzje H3 bez kontroli wyzwalacza i CHECK
    IF EXISTS (SELECT FROM shadow_ledger WHERE hypothesis = 'stablecoin_7d_s19') THEN
        RAISE EXCEPTION 'shadow_ledger: są decyzje H3, cofnięcie migracji 0019 je osieroci';
    END IF;
END $$;
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_h3_settle;
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_h3;
ALTER TABLE shadow_ledger DROP CONSTRAINT shadow_ledger_hypothesis_check;
ALTER TABLE shadow_ledger ADD CONSTRAINT shadow_ledger_hypothesis_check
    CHECK (hypothesis IN ('momentum_ranking_7d', 'short_24h_s15'));
"""
    + _STAMP_18
)


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
