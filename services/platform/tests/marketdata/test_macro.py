"""Dane dodatkowe E4-7: TVL DefiLlama i makro FRED (bez sieci).

- parsery: tylko dni zakończone, brak wartości FRED („.”) pominięty, nie interpolowany;
  nieoczekiwany nagłówek FRED = błąd (zmiana formatu widoczna);
- zadanie: pierwsze pobranie serii zapisuje całą historię (także gdy źródło ma już inne serie,
  np. stablecoiny S17), kolejne tylko 30 ostatnich dni; błąd jednej serii nie zatrzymuje
  pozostałych; pobieranie co 6 h albo gdy brakuje wczorajszego dnia.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from goatcash.marketdata._impl.external import DailyRow, KlineRow
from goatcash.marketdata._impl.macro import (
    DAY_MS,
    FRED_SERIES,
    LLAMA_SERIES,
    MacroJob,
    defillama_tvl,
    fred_csv,
)

NOW = int(datetime(2026, 12, 20, 10, 0, tzinfo=UTC).timestamp() * 1000)
TODAY = NOW - NOW % DAY_MS


def day_s(days_ago: int) -> int:
    return (TODAY - days_ago * DAY_MS) // 1000


def iso(days_ago: int) -> str:
    return datetime.fromtimestamp(day_s(days_ago), UTC).date().isoformat()


def test_defillama_only_finished_days() -> None:
    raw = [{"date": day_s(d), "tvl": 100.0 + d} for d in (0, 1, 2)]
    rows = defillama_tvl(raw, "tvl_total", NOW)
    assert [r.day_ms for r in rows] == [TODAY - DAY_MS, TODAY - 2 * DAY_MS]
    assert all(r.source == "defillama" and r.series == "tvl_total" for r in rows)


def test_fred_skips_missing_and_today() -> None:
    text = f"observation_date,DGS10\n{iso(3)},4.10\n{iso(2)},.\n{iso(1)},4.20\n{iso(0)},4.30\n"
    rows = fred_csv(text, "DGS10", NOW)
    assert [(r.day_ms, r.value) for r in rows] == [
        (TODAY - 3 * DAY_MS, 4.10),
        (TODAY - DAY_MS, 4.20),
    ]


def test_fred_unexpected_header_is_an_error() -> None:
    with pytest.raises(ValueError, match="nagłówek"):
        fred_csv("DATE,VALUE\n2026-12-01,1\n", "DGS10", NOW)


class Store:
    """`ExternalStore` w pamięci (jak `ext_daily`: nowa wartość tylko przy różnicy)."""

    def __init__(self, existing: Sequence[DailyRow] = ()) -> None:
        self.rows = {(r.source, r.series, r.asset, r.day_ms): r.value for r in existing}
        self.writes: list[int] = []

    def last_kline(self, source: str, base: str, quote: str) -> int | None:
        return None

    def write_klines(self, rows: Sequence[KlineRow]) -> int:
        return 0

    def last_day(self, source: str) -> int | None:
        days = [k[3] for k in self.rows if k[0] == source]
        return max(days) if days else None

    def write_daily(self, rows: Sequence[DailyRow]) -> tuple[int, int]:
        self.writes.append(len(rows))
        new = revised = 0
        for r in rows:
            key = (r.source, r.series, r.asset, r.day_ms)
            if key not in self.rows:
                new += 1
            elif self.rows[key] != r.value:
                revised += 1
            self.rows[key] = r.value
        return new, revised


def payloads(days: int, *, fail: str | None = None) -> tuple[Any, Any]:
    def get_json(url: str) -> Any:
        if fail and fail in url:
            raise ConnectionError("test")
        return [{"date": day_s(d), "tvl": 1e9 + d} for d in range(days, 0, -1)]

    def get_text(url: str) -> str:
        series = url.split("id=")[1].split("&", maxsplit=1)[0]
        body = "".join(f"{iso(d)},{d / 10}\n" for d in range(days, 0, -1))
        return f"observation_date,{series}\n{body}"

    return get_json, get_text


def test_first_run_keeps_full_history_even_if_source_has_other_series() -> None:
    stable = DailyRow("defillama", "stablecoins_usd", "", TODAY - DAY_MS, 2e11)
    store = Store([stable])
    get_json, get_text = payloads(400)
    MacroJob(store, get_json, get_text).run(NOW, log=lambda _: None)
    tvl = [k for k in store.rows if k[1] == "tvl_total"]
    assert len(tvl) == 400  # cała historia, choć `defillama` miała już wiersze S17
    assert {k[1] for k in store.rows if k[0] == "fred"} == set(FRED_SERIES)


def test_next_runs_only_last_30_days_and_due_every_6h() -> None:
    store = Store()
    get_json, get_text = payloads(400)
    job = MacroJob(store, get_json, get_text)
    job.run(NOW, log=lambda _: None)
    first = list(store.writes)
    job.run(NOW + 3_600_000, log=lambda _: None)  # po godzinie: nic do pobrania
    assert store.writes == first
    job.run(NOW + 6 * 3_600_000, log=lambda _: None)
    later = store.writes[len(first) :]
    per_source_days = 30
    assert later == [per_source_days * len(LLAMA_SERIES), per_source_days * len(FRED_SERIES)]


def test_one_series_failure_does_not_stop_others() -> None:
    store = Store()
    get_json, get_text = payloads(10, fail="/Solana")
    result = MacroJob(store, get_json, get_text).run(NOW, log=lambda _: None)
    assert set(result.failed) == {"defillama:tvl_solana"}
    assert {k[1] for k in store.rows if k[0] == "defillama"} == {"tvl_total", "tvl_ethereum"}
    assert len([k for k in store.rows if k[0] == "fred"]) == 10 * len(FRED_SERIES)
