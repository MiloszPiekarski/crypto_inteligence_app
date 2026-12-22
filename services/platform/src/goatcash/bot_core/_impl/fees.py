"""Tabela prowizji maker/taker per giełda i rynek (Mózg AI, krok M2, decyzja M46).

Jedno miejsce na stawki zamiast stałych rozsianych po kodzie. Każdy wpis ma źródło i datę
sprawdzenia; poziom VIP 0 (zwykły użytkownik, bez rabatu za token giełdy). Stawki zmieniamy
tylko z nowym źródłem i datą (test pilnuje, że każdy wpis je ma).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from goatcash.bot_core._impl.book import Liquidity, Market


@dataclass(frozen=True, slots=True)
class FeeRate:
    exchange: str
    market: Market
    maker: Decimal  # ułamek wartości (0.001 = 0,1%); ujemny = rabat
    taker: Decimal
    source: str  # adres strony giełdy
    checked_on: str  # RRRR-MM-DD
    note: str = ""


class FeeTable:
    def __init__(self, rates: list[FeeRate]) -> None:
        self._rates: dict[tuple[str, Market], FeeRate] = {}
        for rate in rates:
            key = (rate.exchange, rate.market)
            if key in self._rates:
                raise ValueError(f"powtórzona stawka {key}")
            if not rate.source.startswith("https://") or len(rate.checked_on) != 10:  # noqa: PLR2004
                raise ValueError(f"stawka {key} bez źródła albo daty sprawdzenia")
            self._rates[key] = rate

    def rate(self, exchange: str, market: Market) -> FeeRate:
        try:
            return self._rates[exchange, market]
        except KeyError:
            raise KeyError(f"brak stawki prowizji dla {exchange} {market}") from None

    def fee(
        self, exchange: str, market: Market, liquidity: Liquidity, notional: Decimal
    ) -> Decimal:
        """Prowizja w walucie kwotowania od wartości `notional` (cena × ilość)."""
        rate = self.rate(exchange, market)
        return notional * (rate.maker if liquidity == "maker" else rate.taker)

    @property
    def rates(self) -> list[FeeRate]:
        return list(self._rates.values())


# Sprawdzone 20.12.2026 (decyzja M46). OKX: strony okx.com otwarte wprost. Bybit: strony
# bybit.com są niedostępne z sesji asystenta, wartości z fragmentów oficjalnych stron w wynikach
# wyszukiwarki; do potwierdzenia przy pierwszym dostępie (karta M2, otwarte sprawy).
DEFAULT_FEES = FeeTable(
    [
        FeeRate(
            "okx",
            "spot",
            Decimal("0.001"),
            Decimal("0.002"),
            "https://www.okx.com/en-us/help/important-notice-upcoming-spot-fee-adjustment-eea",
            "2026-12-20",
            "EEA (konto właściciela w Polsce), od 25.09.2026; poza EEA Regular 0,08% / 0,10%"
            " (https://www.okx.com/en-us/help/updates-to-global-fee-framework): bierzemy"
            " wariant droższy",
        ),
        FeeRate(
            "okx",
            "perp",
            Decimal("0.0002"),
            Decimal("0.0005"),
            "https://www.okx.com/en-us/help/updates-to-global-fee-framework",
            "2026-12-20",
            "Regular, kontrakty USDT; dostępność kontraktów dla konta EEA do potwierdzenia",
        ),
        FeeRate(
            "bybit",
            "spot",
            Decimal("0.001"),
            Decimal("0.001"),
            "https://www.bybit.com/en/help-center/article/Trading-Fee-Structure",
            "2026-12-20",
            "VIP 0; z wyników wyszukiwarki (bybit.com niedostępny z sesji)",
        ),
        FeeRate(
            "bybit",
            "perp",
            Decimal("0.0002"),
            Decimal("0.00055"),
            "https://www.bybit.com/en/fee/futures",
            "2026-12-20",
            "VIP 0, grupa G1 (BTC, ETH, SOL, XRP); altcoiny i zmiany z 12.2026 niepotwierdzone",
        ),
    ]
)
