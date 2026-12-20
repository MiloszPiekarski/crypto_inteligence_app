"""Historia derywatów do Parquet (krok M1, karta pkt 5; decyzja M45).

Giełdy w teście to symulacje stronicowania według dokumentacji (Bybit: `endTime` włącznie,
200 wierszy od najnowszego; OKX funding: `after` = ściśle starsze, 400; OKX OI: `end`
włącznie, 100, wiersz `[ts, kontrakty, moneta, USD]`). Format pól sprawdzają prawdziwe
odpowiedzi OKX z 19.12.2026 (kasety). Liczby oczekiwane są liczone niezależnie od kodu.
"""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from typing import Any

import pytest

from goatcash.stream._impl.derivs_history import (
    DerivHistory,
    DerivSeries,
    deriv_series_for,
    derivs_report,
    fetch_page,
    read_points,
)
from goatcash.stream._impl.history import HistoryError

FIXTURES = Path(__file__).parent / "fixtures"
H = 3_600_000
T0 = 1_577_836_800_000  # 2020-01-01
NOW = T0 + 3 * 365 * 24 * H  # ok. 3 lata później


class FakeExchange:
    """Symulacja jednego endpointu: wartości co `step` od `first` do `last` włącznie."""

    def __init__(self, first: int, last: int, step: int, *, missing: set[int] | None = None):
        self.ts = [t for t in range(first, last + 1, step) if t not in (missing or set())]
        self.calls: list[dict[str, str]] = []

    def value(self, ts: int) -> float:
        return (ts // H) % 97 / 1e5

    async def __call__(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        self.calls.append(dict(params))
        if "bybit" in url:
            if params["symbol"] == "NIEMAUSDT":
                return {"retCode": 10001, "retMsg": "params error: symbol invalid"}
            end = int(params["endTime"])
            rows = [t for t in reversed(self.ts) if t <= end][: int(params["limit"])]
            if "funding" in url:
                items = [
                    {"fundingRateTimestamp": str(t), "fundingRate": str(self.value(t))}
                    for t in rows
                ]
            else:
                items = [
                    {"timestamp": str(t), "openInterest": str(self.value(t) * 1e6)} for t in rows
                ]
            return {"retCode": 0, "retMsg": "OK", "result": {"list": items}}
        if "funding-rate-history" in url:
            after = int(params["after"])
            rows = [t for t in reversed(self.ts) if t < after][: int(params["limit"])]
            data = [{"fundingTime": str(t), "realizedRate": str(self.value(t))} for t in rows]
            return {"code": "0", "data": data, "msg": ""}
        end = int(params["end"])
        rows = [t for t in reversed(self.ts) if t <= end][: int(params["limit"])]
        data = [[str(t), "1", str(self.value(t) * 1e6), str(self.value(t) * 1e9)] for t in rows]
        return {"code": "0", "data": data, "msg": ""}


@pytest.mark.parametrize(
    ("exchange", "kind", "step"),
    [
        ("bybit", "funding", 8 * H),
        ("bybit", "oi_1h", H),
        ("okx", "funding", 8 * H),
        ("okx", "oi_1d", 24 * H),
    ],
)
def test_full_history_then_only_new_values(
    tmp_path: Path, exchange: str, kind: str, step: int
) -> None:
    async def body() -> None:
        first = T0 + 30 * 24 * H  # kontrakt notowany od 31.01.2020
        fake = FakeExchange(first, NOW - step, step)
        series = DerivSeries(exchange, kind, "BTC-USDT")  # type: ignore[arg-type]
        history = DerivHistory(tmp_path, since_ms=T0, max_pages=10_000)
        added = await history.update(fake, series, NOW)
        expected = len(fake.ts)
        assert added == expected
        points = read_points(series.path(tmp_path))
        assert sorted(points) == fake.ts
        assert all(
            points[t][1] == pytest.approx(fake.value(t) * (1 if kind == "funding" else 1e6))
            for t in fake.ts
        )
        manifest = json.loads(series.manifest_path(tmp_path).read_text())
        assert manifest["earliest_reached"] is True
        assert (manifest["first_ms"], manifest["last_ms"], manifest["rows"]) == (
            first,
            NOW - step,
            expected,
        )
        # nowe wartości: drugi przebieg pobiera jedną stronę i dopisuje dwie wartości
        fake.ts += [NOW, NOW + step]
        fake.calls.clear()
        assert await history.update(fake, series, NOW + step) == 2
        assert len(fake.calls) == 1  # jedna strona: nowe wartości i ostatnia zapisana
        assert sorted(read_points(series.path(tmp_path))) == fake.ts

    asyncio.run(body())


def test_page_limit_resumes_backfill_in_next_pass(tmp_path: Path) -> None:
    async def body() -> None:
        fake = FakeExchange(T0, NOW, 8 * H)
        series = DerivSeries("bybit", "funding", "ETH-USDT")
        history = DerivHistory(tmp_path, since_ms=T0, max_pages=3)
        assert await history.update(fake, series, NOW) == 600  # 3 strony po 200
        assert json.loads(series.manifest_path(tmp_path).read_text())["earliest_reached"] is False
        for _ in range(20):
            await history.update(fake, series, NOW)
        assert sorted(read_points(series.path(tmp_path))) == fake.ts
        assert json.loads(series.manifest_path(tmp_path).read_text())["earliest_reached"] is True

    asyncio.run(body())


def test_values_before_window_start_are_not_kept(tmp_path: Path) -> None:
    async def body() -> None:
        fake = FakeExchange(T0 - 50 * 24 * H, NOW, 24 * H)
        series = DerivSeries("okx", "oi_1d", "BTC-USDT")
        await DerivHistory(tmp_path, since_ms=T0, max_pages=10_000).update(fake, series, NOW)
        assert min(read_points(series.path(tmp_path))) == T0

    asyncio.run(body())


def test_unknown_pair_is_remembered_and_errors_do_not_stop_others(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    async def body() -> None:
        fake = FakeExchange(T0, NOW, 8 * H)

        async def broken(url: str, params: dict[str, str]) -> dict[str, Any]:
            raise HistoryError("HTTP 403")

        history = DerivHistory(tmp_path, since_ms=T0, max_pages=10_000)
        series = [
            DerivSeries("bybit", "funding", "NIEMA-USDT"),
            DerivSeries("okx", "funding", "BTC-USDT"),
            DerivSeries("bybit", "oi_1h", "BTC-USDT"),
        ]
        with caplog.at_level("INFO", logger="goatcash.stream.history"):
            await history.run_pass({"bybit": fake, "okx": broken}, series, lambda: NOW)
        assert history.stats.unknown == {"bybit:funding:NIEMA-USDT"}
        assert history.stats.errors == 1
        assert read_points(series[2].path(tmp_path))  # trzecia seria pobrana mimo błędów
        calls = len(fake.calls)
        await history.run_pass({"bybit": fake, "okx": broken}, series[:1], lambda: NOW)
        assert len(fake.calls) == calls  # nieznana para bez kolejnych zapytań
        assert '"event": "derivs_pass"' in caplog.text

    asyncio.run(body())


def test_real_okx_responses_parse() -> None:
    async def body() -> None:
        funding = json.loads((FIXTURES / "okx-funding-history-20261219.json").read_text())
        oi = json.loads((FIXTURES / "okx-oi-history-1h-20261219.json").read_text())

        async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
            return funding if "funding" in url else oi

        rows = await fetch_page(fetch, DerivSeries("okx", "funding", "BTC-USDT"), NOW)
        expected = [
            (int(r["fundingTime"]), float(r["realizedRate"]), None) for r in funding["data"]
        ]
        assert rows == expected
        assert len(rows) == 5
        rows = await fetch_page(fetch, DerivSeries("okx", "oi_1h", "BTC-USDT"), NOW)
        assert rows == [(int(r[0]), float(r[2]), float(r[3])) for r in oi["data"]]
        # OI w monecie × cena ≈ OI w USD: kolumny nie są zamienione
        assert all(40_000 < usd / coin < 100_000 for _, coin, usd in rows if usd is not None)

    asyncio.run(body())


def test_okx_error_code_raises() -> None:
    async def body() -> None:
        async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
            return {"code": "50011", "msg": "Too Many Requests", "data": []}

        with pytest.raises(HistoryError, match="50011"):
            await fetch_page(fetch, DerivSeries("okx", "funding", "BTC-USDT"), NOW)

    asyncio.run(body())


def test_report_counts_gaps_years_and_staleness(tmp_path: Path) -> None:
    async def body() -> None:
        missing = {T0 + 100 * 8 * H, T0 + 101 * 8 * H}
        fake = FakeExchange(T0, NOW - 8 * H, 8 * H, missing=missing)
        series = DerivSeries("bybit", "funding", "BTC-USDT")
        await DerivHistory(tmp_path, since_ms=T0, max_pages=10_000).update(fake, series, NOW)
        stale = FakeExchange(T0, T0 + 10 * 24 * H, 24 * H)
        old = DerivSeries("okx", "oi_1d", "ETH-USDT")
        await DerivHistory(tmp_path, since_ms=T0, max_pages=10_000).update(stale, old, NOW)
        report = derivs_report(tmp_path, NOW)
        by_key = {(s["exchange"], s["kind"], s["symbol"]): s for s in report["series"]}
        funding = by_key[("bybit", "funding", "BTC-USDT")]
        assert funding["gaps"] == 1  # dwie brakujące stawki obok siebie = jedna luka
        assert funding["step_ms"] == 8 * H
        assert (funding["first_ms"], funding["rows"]) == (T0, len(fake.ts))
        assert funding["stale"] is False
        assert by_key[("okx", "oi_1d", "ETH-USDT")]["stale"] is True
        assert report["pairs_by_year"]["bybit:funding:2020"] == 1
        assert report["pairs_by_year"]["bybit:funding:2022"] == 1

    asyncio.run(body())


def test_series_cover_both_exchanges_and_kinds() -> None:
    series = deriv_series_for(("BTC-USDT", "ETH-USDT"))
    assert {(s.exchange, s.kind) for s in series} == {
        ("bybit", "funding"),
        ("bybit", "oi_1h"),
        ("okx", "funding"),
        ("okx", "oi_1h"),
        ("okx", "oi_1d"),
    }
    assert DerivSeries("okx", "funding", "BTC-USDT").instrument == "BTC-USDT-SWAP"
    assert DerivSeries("bybit", "oi_1h", "BTC-USDT").instrument == "BTCUSDT"


def test_okx_funding_archive_real_file_and_listing(tmp_path: Path) -> None:
    """Archiwum OKX (moduł 3): prawdziwa odpowiedź listy i prawdziwy plik 2024-01 (93 stawki co
    8 h). Plik pobierany raz, REST dociąga tylko ostatnie miesiące."""
    import zipfile as zf  # noqa: PLC0415

    listing = json.loads((FIXTURES / "okx-market-data-history-funding-202401.json").read_text())
    blob = (FIXTURES / "okx-fundingrates-BTC-USDT-SWAP-2024-01.zip").read_bytes()
    with zf.ZipFile(io.BytesIO(blob)) as archive:
        csv_text = archive.read(archive.namelist()[0]).decode()
    expected = {int(line.split(",")[2]): float(line.split(",")[1]) for line in csv_text.split()[1:]}
    asked: list[str] = []

    async def fetch_bytes(url: str, params: dict[str, str]) -> bytes:
        asked.append(url)
        return blob if "2024-01" in url else make_zip([])

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if "market-data-history" in url:
            begin = int(params["begin"])
            return (
                listing
                if begin <= 1704067200000 < int(params["end"])
                else {"code": "0", "data": []}
            )
        return {"code": "0", "data": []}  # REST bez starszych stawek

    async def body() -> None:
        series = DerivSeries("okx", "funding", "BTC-USDT")
        history = DerivHistory(tmp_path, since_ms=T0, fetch_bytes=fetch_bytes)
        later = 1_797_000_000_000  # 2026-12: okno archiwum obejmuje 2024-01
        await history.update(fetch, series, later)
        points = read_points(series.path(tmp_path))
        assert {t: v for t, (_, v, _) in points.items() if t in expected} == expected
        assert len(expected) == 93
        manifest = json.loads(series.manifest_path(tmp_path).read_text())
        assert manifest["archive_done"] is True
        files = len(asked)
        await history.update(fetch, series, later + H)
        assert len(asked) == files  # archiwum pobrane raz

    asyncio.run(body())


def make_zip(
    rows: list[str], name: str = "x.csv", header: str = "instrument_name,funding_rate,funding_time"
) -> bytes:
    buffer = io.BytesIO()
    import zipfile as zf  # noqa: PLC0415

    with zf.ZipFile(buffer, "w") as archive:
        archive.writestr(name, "\n".join([header, *rows]) + "\n")
    return buffer.getvalue()


def test_okx_archive_rejects_foreign_instrument_bad_zip_and_foreign_host() -> None:
    from goatcash.stream._impl.derivs_history import (  # noqa: PLC0415
        okx_funding_archive,
        parse_okx_funding_csv,
    )

    with pytest.raises(HistoryError, match="ETH-USDT-SWAP"):
        parse_okx_funding_csv(make_zip(["ETH-USDT-SWAP,0.0001,1704038400000"]), "BTC-USDT-SWAP")
    assert parse_okx_funding_csv(
        make_zip(["BTC-USDT-SWAP,-0.0001,1704038400000"]), "BTC-USDT-SWAP"
    ) == [(1704038400000, -0.0001, None)]

    def listing(url: str) -> dict[str, Any]:
        group = {"url": url, "filename": "f.zip"}
        return {"code": "0", "data": [{"details": [{"groupDetails": [group]}]}]}

    async def run(url: str, blob: bytes) -> None:
        async def fetch(u: str, params: dict[str, str]) -> dict[str, Any]:
            return listing(url)

        async def fetch_bytes(u: str, params: dict[str, str]) -> bytes:
            return blob

        series = DerivSeries("okx", "funding", "BTC-USDT")
        await okx_funding_archive(fetch, fetch_bytes, series, NOW - 24 * H, NOW)

    ok_url = "https://static.okx.com/cdn/okex/traderecords/swaprates/monthly/202401/f.zip?v=1"
    with pytest.raises(HistoryError, match="nieoczekiwany adres"):
        asyncio.run(run("https://evil.example/f.zip", make_zip([])))
    with pytest.raises(HistoryError, match="BadZipFile"):
        asyncio.run(run(ok_url, b"not a zip"))
