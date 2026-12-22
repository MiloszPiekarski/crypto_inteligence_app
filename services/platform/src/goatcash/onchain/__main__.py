"""Wiersz poleceń skanera Solana (E18).

  python -m goatcash.onchain scan <mint>              skan i dowód OnChainRisk (JSON)
  python -m goatcash.onchain compare <eksplorator.json> [--report plik.md]
                                                      zgodność z eksploratorem (G18)
  python -m goatcash.onchain quality <przypadki.jsonl> [--report plik.md]
                                                      jakość oceny i reguła twórcy (G18)
  python -m goatcash.onchain stream                   strumień premier
                                                      (flaga GOATCASH_ONCHAIN_STREAM=1)

`scan`, `compare` i `stream` potrzebują sieci; `scan` i `compare` także klucza RPC
w `GOATCASH_SOLANA_RPC_URL`. Kod wyjścia 1, gdy raport nie zalicza kryterium G18.
"""

from __future__ import annotations

import sys

from goatcash.onchain._impl.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
