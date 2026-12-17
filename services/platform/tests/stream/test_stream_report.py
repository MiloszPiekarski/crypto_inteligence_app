"""Raport 7 dni zbierania danych (krok M1, PR c; bramka G20a).

Archiwum i historia budowane w teście z niezależnie znanymi liczbami: dziury w świecach
WebSocket (jedna uzupełniona z REST, jedna nie, jedna młodsza niż pobranie REST), jedna
niezgodna świeca, opóźnienia, CPU, bajty na dzień, pary w latach.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from goatcash.stream._impl.archive import DiskUsage, RawArchive
from goatcash.stream._impl.history import History, month_entry, save_manifest, write_month
from goatcash.stream._impl.parse import BYBIT_SPOT_URL, OKX_BUSINESS_URL
from goatcash.stream._impl.report import build_report, render_markdown
from goatcash.stream._impl.runner import STATS_URL, Collector
from goatcash.stream._impl.sysmeter import SysMeter, read_proc_stat
from goatcash.stream.api import Feed, iter_archive

MIN = 60_000
DAY = 86_400_000
T0 = 1_796_083_200_000  # 2026-12-01 00:00 UTC


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def okx_candle(ts: int, close: str = "100") -> str:
    row = [str(ts), "100", "101", "99", close, "2", "200", "200", "1"]
    return json.dumps({"arg": {"channel": "candle1m", "instId": "BTC-USDT"}, "data": [row]})


def bybit_kline(ts: int, sent: int) -> str:
    data = {
        "start": ts,
        "end": ts + MIN - 1,
        "interval": "1",
        "open": "100",
        "close": "100",
        "high": "101",
        "low": "99",
        "volume": "2",
        "turnover": "200",
        "confirm": True,
        "timestamp": sent,
    }
    return json.dumps({"topic": "kline.1.BTCUSDT", "data": [data], "ts": sent})


def test_report_counts_gaps_rest_fill_mismatch_latency_cpu_and_space(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    minutes = [T0 + i * MIN for i in range(120)]
    gap_filled, gap_open, gap_new = minutes[10], minutes[20], minutes[118]
    for t in minutes:
        received = t + MIN + 200
        if t not in (gap_filled, gap_open, gap_new):
            archive.add("okx", OKX_BUSINESS_URL, received, okx_candle(t))
        archive.add("bybit", BYBIT_SPOT_URL, received, bybit_kline(t, received - 300))
    for i in range(1, 61):
        stats = {"process_cpu_pct": float(i), "host_cpu_pct": 10.0, "rss_mb": 100.0 + i}
        archive.add("stats", STATS_URL, T0 + i * MIN, json.dumps(stats))
    archive.flush(T0, force=True)

    # historia REST: luka 10 jest, luka 20 nie; minuta 30 ma inne zamknięcie (niezgodność);
    # pobranie przed minutą 118, więc luka 118 „czeka na REST”
    history = History(root / "history", disk_usage=plenty)
    from goatcash.stream._impl.history import Series  # noqa: PLC0415

    series = Series("okx", "spot", "BTC-USDT")
    fetched = minutes[100]
    rows = [
        (t, 100.0, 101.0, 99.0, 100.5 if t == minutes[30] else 100.0, 2.0, 200.0)
        for t in minutes[:100]
        if t != gap_open
    ]
    write_month(series.directory(history.root), "2026-12", rows, fetched)
    entry = month_entry(rows, T0, T0 + 31 * DAY, fetched - 2 * MIN, fetched)
    save_manifest(series.directory(history.root), {"months": {"2026-12": entry}})

    report = build_report(
        root,
        Feed(symbols=("BTC-USDT",)),
        now_ms=T0 + 3 * DAY,
        days=7,
        volume_bytes=10**12,
        latency_every=1,
    )
    okx = next(c for c in report["candles"] if c["exchange"] == "okx")
    assert (okx["present"], okx["expected"], okx["gaps"]) == (117, 120, 3)
    assert (okx["filled_from_rest"], okx["unfilled"], okx["waiting_for_rest"]) == (1, 1, 1)
    assert okx["compared"] == 98  # minuty 0–99 bez dwóch luk
    assert okx["mismatches"] == 1
    assert okx["max_rel_diff_ohlc"] > 1e-3
    bybit = next(c for c in report["candles"] if c["exchange"] == "bybit")
    assert (bybit["present"], bybit["gaps"], bybit["compared"]) == (120, 0, 0)
    assert report["latency_p50_ms"] == 300
    assert report["process_cpu_p95"] == 58.0
    assert report["host_cpu_p95"] == 10.0
    assert report["rss_max_mb"] == 160.0
    assert report["history"]["pairs_by_year"] == {"okx:spot:2026": 1}
    assert report["bytes_by_day"]
    verdict = report["verdict"]
    assert verdict["no_unfilled_candle_gaps"] is False
    assert verdict["ws_equals_rest"] is False
    assert verdict["latency_p99_under_5s"] is True
    assert verdict["process_cpu_p95_under_60"] is True
    assert verdict["week_of_data"] is False  # 60 minut statystyk z 7 dni
    text = render_markdown(report)
    assert "| okx | BTC-USDT | spot | 117/120 | 3 | 1 | 1 | 1 |" in text


def test_report_maps_old_okx_port_and_skips_books(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    old = OKX_BUSINESS_URL.replace(":443", ":8443")
    archive.add("okx", old, T0 + MIN + 1, okx_candle(T0))
    archive.add_book("okx", "BTC-USDT", T0, T0 + 5, [("1", "1")], [("2", "1")])
    archive.flush(T0, force=True)
    report = build_report(root, Feed(symbols=("BTC-USDT",)), now_ms=T0 + DAY, latency_every=1)
    assert report["parse_errors"] == {}
    assert report["candles"][0]["present"] == 1
    assert report["messages"] == {"okx": 1}


def test_sysmeter_reports_differences(tmp_path: Path) -> None:
    stat = tmp_path / "stat"
    stat.write_text("cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 1 1 1 1\n")
    assert read_proc_stat(stat) == (200, 1000)
    assert read_proc_stat(tmp_path / "brak") is None
    ticks = iter([(200, 1000), (500, 2000)])
    cpu = iter([1.0, 31.0])
    wall = iter([0.0, 60.0])
    meter = SysMeter(
        process_time=lambda: next(cpu),
        monotonic=lambda: next(wall),
        proc_stat=lambda: next(ticks),
        rss_mb=lambda: 42.0,
    )
    assert meter.sample() == {"process_cpu_pct": None, "host_cpu_pct": None, "rss_mb": 42.0}
    assert meter.sample() == {"process_cpu_pct": 50.0, "host_cpu_pct": 30.0, "rss_mb": 42.0}


def test_minute_stats_go_to_archive_with_cpu(tmp_path: Path) -> None:
    archive = RawArchive(tmp_path, disk_usage=plenty, run_id="1")
    collector = Collector(Feed(symbols=("BTC-USDT",)), archive, lambda: T0)
    collector.minute_stats(T0)
    stats = collector.minute_stats(T0 + MIN)
    assert "process_cpu_pct" in stats
    archive.flush(T0 + MIN, force=True)
    rows = [r for p in tmp_path.rglob("*.jsonl.gz") for r in iter_archive(p)]
    assert [u for u, _, _ in rows] == [STATS_URL, STATS_URL]
    assert json.loads(rows[1][2])["event"] == "stream_stats"


def test_cli_report_prints_markdown_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from goatcash.stream import __main__ as cli  # noqa: PLC0415

    assert cli.main(["report", "--root", str(tmp_path), "--days", "7"]) == 0
    out = capsys.readouterr().out
    assert "# Raport zbierania danych, 7 dni" in out
    body = out.split("---BEGIN-REPORT-JSON---")[1].split("---END-REPORT-JSON---")[0]
    data = json.loads(body)
    assert data["verdict"]["no_unfilled_candle_gaps"] is False  # brak danych to nie zaliczenie
    assert data["verdict"]["latency_p99_under_5s"] is None


def test_cli_report_validates_days(tmp_path: Path) -> None:
    from goatcash.stream import __main__ as cli  # noqa: PLC0415

    with pytest.raises(SystemExit):
        cli.main(["report", "--root", str(tmp_path), "--days", "0"])
