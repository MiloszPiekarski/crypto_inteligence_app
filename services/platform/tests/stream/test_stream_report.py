"""Raport 7 dni zbierania danych (krok M1, PR c; bramka G20a).

Archiwum i historia budowane w teście z niezależnie znanymi liczbami: dziury w świecach
WebSocket (jedna uzupełniona z REST, jedna nie, jedna młodsza niż pobranie REST), jedna
niezgodna świeca, opóźnienia, CPU, bajty na dzień, pary w latach.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from goatcash.stream._impl.archive import DiskUsage, RawArchive
from goatcash.stream._impl.history import month_entry, save_manifest, write_month
from goatcash.stream._impl.parse import (
    BYBIT_LINEAR_URL,
    BYBIT_SPOT_URL,
    OKX_BUSINESS_URL,
    OKX_PUBLIC_URL,
)
from goatcash.stream._impl.report import build_report, host_load, render_markdown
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


NOW = T0 + DAY + 3 * MIN  # okno 1 dnia: pierwsza minuta T0 + 3 min, ostatnia T0 + DAY
FIRST, LAST = T0 + 3 * MIN, T0 + DAY
WINDOW = list(range(FIRST, LAST + MIN, MIN))


def build_archive(root: Path, okx_minutes: list[int], bybit_minutes: list[int]) -> None:
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    for t in okx_minutes:
        archive.add("okx", OKX_BUSINESS_URL, t + MIN + 200, okx_candle(t))
    for t in bybit_minutes:
        received = t + MIN + 200
        archive.add("bybit", BYBIT_SPOT_URL, received, bybit_kline(t, received - 300))
    for i in range(60):
        stats = {
            "ts_ms": T0 + (i + 3) * MIN,
            "process_cpu_pct": float(i + 1),
            "host_cpu_pct": 10.0,
            "rss_mb": 100.0 + i,
            "latency_p99_ms": 400,
        }
        if i >= 30:  # minuty z pomiarem pętli zdarzeń (starsze go nie mają)
            stats["loop_lag_ms_max"] = float(i - 29)
            stats["archive_flush_ms_max"] = 5.0
        archive.add("stats", STATS_URL, T0 + (i + 3) * MIN, json.dumps(stats))
    archive.flush(T0, force=True)


def write_history(root: Path, rows_minutes: list[int], fetched: int, odd: int | None) -> None:
    from goatcash.stream._impl.history import Series  # noqa: PLC0415

    directory = Series("okx", "spot", "BTC-USDT").directory(root / "history")
    rows = [(t, 100.0, 101.0, 99.0, 100.5 if t == odd else 100.0, 2.0, 200.0) for t in rows_minutes]
    write_month(directory, "2026-12", rows, fetched)
    save_manifest(
        directory,
        {"months": {"2026-12": month_entry(rows, T0, T0 + 31 * DAY, fetched - 2 * MIN, fetched)}},
    )


def test_report_counts_gaps_over_whole_window_rest_fill_mismatch_cpu_and_space(
    tmp_path: Path,
) -> None:
    root = tmp_path / "stream"
    gap_filled, gap_open, gap_new = WINDOW[10], WINDOW[20], WINDOW[-5]
    okx = [t for t in WINDOW if t not in (gap_filled, gap_open, gap_new)]
    build_archive(root, okx, WINDOW)
    fetched = WINDOW[-30]  # historia pobrana 27 minut przed końcem okna: żyje
    # REST ma tylko świece zamknięte przed pobraniem minus margines 2 min (jak `stream-history`)
    rest = [t for t in WINDOW if t + 3 * MIN <= fetched and t != gap_open]
    write_history(root, rest, fetched, WINDOW[30])
    report = build_report(
        root,
        Feed(symbols=("BTC-USDT",), stables=()),
        now_ms=NOW,
        days=1,
        volume_bytes=10**12,
        used_bytes=4 * 10**11,
        latency_every=1,
    )
    okx_row = next(c for c in report["candles"] if c["exchange"] == "okx")
    assert (okx_row["present"], okx_row["expected"], okx_row["gaps"]) == (
        len(WINDOW) - 3,
        len(WINDOW),
        3,
    )
    assert (okx_row["filled_from_rest"], okx_row["unfilled"], okx_row["waiting_for_rest"]) == (
        1,
        1,
        1,
    )
    assert okx_row["mismatches"] == 1
    assert okx_row["comparable"] == okx_row["compared"]
    bybit_row = next(c for c in report["candles"] if c["exchange"] == "bybit")
    assert (bybit_row["gaps"], bybit_row["comparable"]) == (0, 0)  # brak historii Bybit
    assert report["latency_p50_ms"] == 300
    assert report["latency_p99_ms"] == 400
    assert report["process_cpu_p95"] == 58.0
    assert report["rss_max_mb"] == 159.0
    assert (report["loop_lag_max_ms"], report["archive_flush_max_ms"]) == (30.0, 5.0)
    assert report["loop_lag_p99_ms"] == 30.0
    assert report["history"]["pairs_by_year"] == {"okx:spot:2026": 1}
    assert report["full_days"] == []  # 60 minut statystyk to nie pełny dzień
    verdict = report["verdict"]
    assert verdict["no_unfilled_candle_gaps"] is False
    assert verdict["ws_equals_rest"] is False  # niezgodność OKX i brak porównania Bybit
    assert verdict["latency_p99_under_5s"] is True
    assert verdict["week_of_data"] is False
    assert verdict["archive_readable"] is True
    text = render_markdown(report)
    assert f"| okx | BTC-USDT | spot | {len(WINDOW) - 3}/{len(WINDOW)} | 3 | 1 | 1 | 1 |" in text


def test_missing_or_stopped_series_count_as_gaps_to_window_end(tmp_path: Path) -> None:
    """Para bez żadnej świecy i para urwana w połowie: dziury do końca okna, nieuzupełnione,
    gdy historii nie ma (dawniej znikały z raportu albo „czekały na REST” w nieskończoność)."""
    root = tmp_path / "stream"
    half = WINDOW[: len(WINDOW) // 2]
    build_archive(root, half, [])
    report = build_report(
        root, Feed(symbols=("BTC-USDT",), stables=("USDC-USDT",)), now_ms=NOW, days=1
    )
    rows = {(c["exchange"], c["symbol"]): c for c in report["candles"]}
    assert set(rows) == {
        ("okx", "BTC-USDT"),
        ("okx", "USDC-USDT"),
        ("bybit", "BTC-USDT"),
        ("bybit", "USDC-USDT"),
    }
    assert rows[("okx", "BTC-USDT")]["unfilled"] == len(WINDOW) - len(half)
    assert rows[("bybit", "USDC-USDT")]["unfilled"] == len(WINDOW)
    assert rows[("okx", "BTC-USDT")]["waiting_for_rest"] == 0
    assert report["verdict"]["no_unfilled_candle_gaps"] is False


def test_stale_history_does_not_hide_gaps(tmp_path: Path) -> None:
    """Historia zatrzymana dzień wcześniej: dziury po jej ostatnim pobraniu są nieuzupełnione."""
    root = tmp_path / "stream"
    gap = WINDOW[-10]
    build_archive(root, [t for t in WINDOW if t != gap], [])
    write_history(root, WINDOW[:5], NOW - 2 * DAY, None)
    report = build_report(root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1)
    okx_row = next(c for c in report["candles"] if c["exchange"] == "okx")
    assert (okx_row["unfilled"], okx_row["waiting_for_rest"]) == (1, 0)


def test_projection_includes_space_already_used(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    report = build_report(
        root,
        Feed(symbols=("BTC-USDT",), stables=()),
        now_ms=NOW,
        days=1,
        volume_bytes=100,
        used_bytes=90,
    )
    # bez pełnego dnia pracy nie ma przyrostu, więc ani prognozy, ani zaliczenia
    assert report["projection_12m_pct"] is None
    assert report["verdict"]["projection_12m_under_70pct"] is None


def test_damaged_member_and_bad_line_are_reported_not_hidden(tmp_path: Path) -> None:
    import gzip  # noqa: PLC0415

    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    (path,) = (root / "okx").rglob("*.jsonl.gz")
    good = gzip.compress(b'{"url":"u","received_at_ms":1,"raw":"x"}\n')
    bad_utf8 = gzip.compress(b"\xff\xfe nie json\n")
    path.write_bytes(path.read_bytes() + bad_utf8 + good[: len(good) // 2] + good)
    report = build_report(root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1)
    assert report["damaged_files"]
    assert report["bad_lines"] == 1
    assert report["verdict"]["archive_readable"] is False
    okx_row = next(c for c in report["candles"] if c["exchange"] == "okx")
    assert okx_row["present"] == 5  # wiersze przed uszkodzeniem odczytane


def test_report_maps_old_okx_port_and_skips_books(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    old = OKX_BUSINESS_URL.replace(":443", ":8443")
    archive.add("okx", old, FIRST + MIN + 1, okx_candle(FIRST))
    archive.add_book("okx", "BTC-USDT", FIRST, FIRST + 5, [("1", "1")], [("2", "1")])
    archive.flush(T0, force=True)
    report = build_report(
        root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1, latency_every=1
    )
    assert report["parse_errors"] == {}
    assert next(c for c in report["candles"] if c["exchange"] == "okx")["present"] == 1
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


def test_cli_report_require_pass_fails_unless_every_criterion_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dowód G20a (`stream-report.yml`): zielony przebieg tylko przy zaliczonym raporcie."""
    from goatcash.stream import __main__ as cli  # noqa: PLC0415
    from goatcash.stream._impl import report as rep  # noqa: PLC0415

    args = ["report", "--root", str(tmp_path), "--days", "7"]
    assert cli.main([*args, "--require-pass"]) == 1
    assert "niespełnione kryteria" in capsys.readouterr().out
    real = rep.build_report

    def all_true(*a: Any, **k: Any) -> dict[str, Any]:
        report = real(*a, **k)
        report["verdict"] = dict.fromkeys(report["verdict"], True)
        return report

    monkeypatch.setattr(rep, "build_report", all_true)
    assert cli.main([*args, "--require-pass"]) == 0
    assert rep.passed({"verdict": {"a": True, "b": None}}) is False
    assert rep.passed({"verdict": {}}) is False


def test_cli_report_validates_days(tmp_path: Path) -> None:
    from goatcash.stream import __main__ as cli  # noqa: PLC0415

    with pytest.raises(SystemExit):
        cli.main(["report", "--root", str(tmp_path), "--days", "0"])


def test_report_counts_news_per_source(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    archive = RawArchive(root, disk_usage=plenty, run_id="2")
    for i in range(3):
        archive.add("news", "news:coindesk", FIRST + i * MIN, json.dumps({"title": str(i)}))
    archive.add("news", "news:okx-announcements", FIRST, json.dumps({"title": "x"}))
    archive.flush(T0, force=True)
    report = build_report(root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1)
    assert report["news"] == {"coindesk": 3, "okx-announcements": 1}
    assert "newsy" in render_markdown(report)


def test_report_checks_liquidation_sampling_per_second(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    archive = RawArchive(root, disk_usage=plenty, run_id="3")

    def okx_liq(ts: int) -> str:
        detail = {"side": "sell", "posSide": "long", "bkPx": "100", "sz": "1", "ts": str(ts)}
        row = {"instId": "BTC-USDT-SWAP", "details": [detail]}
        return json.dumps({"arg": {"channel": "liquidation-orders"}, "data": [row]})

    def bybit_liq(times: list[int]) -> str:
        data = [{"T": t, "s": "BTCUSDT", "S": "Buy", "v": "0.1", "p": "100"} for t in times]
        return json.dumps({"topic": "allLiquidation.BTCUSDT", "data": data, "ts": times[-1]})

    # OKX: dwie sekundy po jednej likwidacji; Bybit: trzy w jednej sekundzie, jedna w innej
    archive.add("okx", OKX_PUBLIC_URL, FIRST + 1_500, okx_liq(FIRST + 1_000))
    archive.add("okx", OKX_PUBLIC_URL, FIRST + 2_500, okx_liq(FIRST + 2_000))
    times = [FIRST + 5_000, FIRST + 5_100, FIRST + 5_900, FIRST + 7_000]
    archive.add("bybit", BYBIT_LINEAR_URL, FIRST + 7_100, bybit_liq(times))
    # ta sama wiadomość po ponownym połączeniu: liczona raz w sprawdzeniu próbkowania
    archive.add("bybit", BYBIT_LINEAR_URL, FIRST + 7_200, bybit_liq(times[-1:]))
    archive.flush(T0, force=True)
    report = build_report(root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1)
    assert report["liquidations"] == {"okx": 2, "bybit": 5}
    assert report["liquidation_sampling"] == {
        "bybit": {
            "count": 4,
            "seconds": 2,
            "max_per_second": 3,
            "multi_seconds": 1,
            "min_gap_ms": 100,
        },
        "okx": {
            "count": 2,
            "seconds": 2,
            "max_per_second": 1,
            "multi_seconds": 0,
            "min_gap_ms": 1_000,
        },
    }
    assert "próbkowanie" in render_markdown(report)


def test_daily_parquet_tables_count_towards_space(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    feed = Feed(symbols=("BTC-USDT",), stables=())
    parquet = tmp_path / "parquet"
    before = build_report(root, feed, now_ms=NOW, days=1, parquet_root=parquet)["bytes_by_day"]
    for table in ("candles_1m", "book_1m"):
        (parquet / table).mkdir(parents=True)
        (parquet / table / "2026-12-01.parquet").write_bytes(b"x" * 1000)
    (parquet / "_done").mkdir()
    (parquet / "_done" / "2026-12-01.json").write_text("{}")
    after = build_report(root, feed, now_ms=NOW, days=1, parquet_root=parquet)["bytes_by_day"]
    assert after["2026-12-01"] == before["2026-12-01"] + 2000


def test_verdict_requires_ws_coverage_no_archive_drops_liquidations_and_history() -> None:
    """Recenzja G20a (uwagi 3–6): kryteria testy.md, których raport wcześniej nie wymuszał."""
    from goatcash.stream._impl import report as rep  # noqa: PLC0415

    candle = {"expected": 10_000, "present": 9_900, "unfilled": 0, "mismatches": 0}
    candle |= {"comparable": 100, "compared": 100}
    now = int(datetime(2026, 12, 24, 2, tzinfo=UTC).timestamp() * 1000)

    def series(exchange: str, symbol: str, first: str, last: str = "2026-12") -> dict[str, Any]:
        return {
            "exchange": exchange,
            "market": "spot",
            "series": symbol,
            "first_month": first,
            "last_month": last,
        }

    history = {
        "series": [series(e, s, "2020-01") for e in ("okx", "bybit") for s in rep.HISTORY_CORE]
    }
    base: dict[str, Any] = {
        "candles": [candle],
        "stats_minutes": 10_080,
        "expected_minutes": 10_080,
        "latency_p99_ms": 900,
        "process_cpu_p95": 20.0,
        "host_cpu_p95": 50.0,
        "projection_12m_pct": 40.0,
        "damaged_files": [],
        "bad_lines": 0,
        "archive_dropped": dict.fromkeys(rep.ARCHIVE_LOSS_KEYS, 0),
        "liquidation_sampling": {"okx": {"count": 5}, "bybit": {"count": 9}},
        "history": history,
        "generated_at": now,
    }
    verdict = rep.verdict(base)
    assert set(verdict) == rep.VERDICT_KEYS
    assert rep.passed({"verdict": verdict})
    # WebSocket martwy przez część tygodnia: REST uzupełnił, ale pokrycie < 99%
    low = rep.verdict({**base, "candles": [{**candle, "present": 9_800}]})
    assert low["ws_coverage_99"] is False
    lost = rep.verdict(
        {**base, "archive_dropped": {**base["archive_dropped"], "archive_dropped_book": 3}}
    )
    assert lost["archive_no_drops"] is False
    no_okx = rep.verdict({**base, "liquidation_sampling": {"bybit": {"count": 9}}})
    assert no_okx["liquidations_on_both_exchanges"] is False
    short = {"series": [*history["series"][1:], series("okx", "BTC-USDT", "2024-01")]}
    assert rep.verdict({**base, "history": short})["history_3y"] is False
    stale = {"series": [*history["series"][1:], series("okx", "BTC-USDT", "2020-01", "2026-09")]}
    assert rep.verdict({**base, "history": stale})["history_3y"] is False
    # brakujący klucz werdyktu nie przechodzi po cichu
    partial = dict(verdict)
    partial.pop("history_3y")
    assert not rep.passed({"verdict": partial})


def test_stats_minutes_count_distinct_minutes(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    archive = RawArchive(root, disk_usage=plenty, run_id="2")  # drugi proces w tych minutach
    for i in range(60):
        stats = {"ts_ms": T0 + (i + 3) * MIN + 500, "process_cpu_pct": 1.0}
        archive.add("stats", STATS_URL, T0 + (i + 3) * MIN + 500, json.dumps(stats))
    archive.flush(T0, force=True)
    report = build_report(root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1)
    assert report["stats_minutes"] == 60


def test_cli_require_pass_needs_full_week(tmp_path: Path) -> None:
    from goatcash.stream import __main__ as cli  # noqa: PLC0415

    with pytest.raises(SystemExit):
        cli.main(["report", "--root", str(tmp_path), "--days", "1", "--require-pass"])


def test_report_lists_parquet_days_from_markers(tmp_path: Path) -> None:
    root = tmp_path / "stream"
    build_archive(root, WINDOW[:5], [])
    parquet = tmp_path / "parquet"
    (parquet / "_done").mkdir(parents=True)
    marker = {"version": 1, "rows": {"candles_1m": 10}, "complete": False, "messages": 5}
    (parquet / "_done" / "2026-12-01.json").write_text(json.dumps(marker))
    (parquet / "_done" / "2026-12-02.json").write_text("{zepsuty")
    report = build_report(
        root, Feed(symbols=("BTC-USDT",), stables=()), now_ms=NOW, days=1, parquet_root=parquet
    )
    days = report["parquet_days"]
    assert days["2026-12-01"]["rows"] == {"candles_1m": 10}
    assert days["2026-12-01"]["complete"] is False
    assert days["2026-12-02"] == {"error": "znacznik nieczytelny"}
    assert "archiwum Parquet" in render_markdown(report)


def test_projection_uses_raw_retention_written_by_compact_service(tmp_path: Path) -> None:
    """Prognoza 12 mies. (G20a) z retencją archiwum surowego (decyzja M42): dni giełd przez
    `raw_keep_days + 1`, a Parquet, statystyki i newsy przez cały rok; polityka tylko świeża,
    zapisana przez działającą usługę, poprawnego typu i nie w trybie próby (recenzja M42)."""
    from goatcash.stream._impl.compact import RETENTION_FILE, prune_raw  # noqa: PLC0415

    root = tmp_path / "stream"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    for i in range(1440):  # pełny dzień statystyk i świec OKX 2026-12-01
        stats = {"ts_ms": T0 + i * MIN, "host_cpu_pct": 10.0, "latency_p99_ms": 100}
        archive.add("stats", STATS_URL, T0 + i * MIN, json.dumps(stats))
        archive.add("okx", OKX_BUSINESS_URL, T0 + i * MIN + 200, okx_candle(T0 + i * MIN))
    archive.flush(T0, force=True)
    parquet = tmp_path / "parquet"
    for table in ("candles_1m", "book_1m"):
        (parquet / table).mkdir(parents=True)
        (parquet / table / "2026-12-01.parquet").write_bytes(b"x" * 1000)
    feed = Feed(symbols=("BTC-USDT",), stables=())
    now = T0 + DAY + 3 * MIN
    exchange = sum(p.stat().st_size for p in (root / "okx").rglob("*.jsonl.gz"))
    stats_bytes = sum(p.stat().st_size for p in (root / "stats").rglob("*.jsonl.gz"))

    def report(keep: int | None, *, dry_run: bool = False, written: int = now) -> dict[str, Any]:
        prune_raw(root, parquet, feed, keep, date(2026, 12, 2), dry_run=dry_run, now_ms=written)
        return build_report(
            root,
            feed,
            now_ms=now,
            days=2,
            volume_bytes=10**9,
            used_bytes=10**6,
            parquet_root=parquet,
        )

    none = report(None)
    assert none["full_days"] == ["2026-12-01"]
    assert none["bytes_per_day"] == exchange + stats_bytes + 2000
    assert none["parquet_bytes_per_day"] == 2000
    assert none["raw_keep_days"] is None
    yearly = 2000 + stats_bytes
    assert none["projection_12m_bytes"] == pytest.approx(10**6 + (exchange + yearly) * 365)
    kept = report(30)
    assert kept["raw_keep_days"] == 30
    assert kept["projection_12m_bytes"] == pytest.approx(10**6 + exchange * 31 + yearly * 365)
    assert "retencja archiwum surowego: 30 dni" in render_markdown(kept)
    # tryb próby i stara polityka (usługa zatrzymana) nie skracają prognozy
    assert report(30, dry_run=True)["projection_12m_bytes"] == none["projection_12m_bytes"]
    stale = report(30, written=now - 4 * 3_600_000)
    assert stale["raw_keep_days"] is None

    def policy(keep: object) -> str:
        return json.dumps({"raw_keep_days": keep, "dry_run": False, "written_at_ms": now})

    for bad in (policy(True), policy(30.0), "[1]"):
        (parquet / RETENTION_FILE).write_text(bad)
        bad_report = build_report(root, feed, now_ms=now, days=2, parquet_root=parquet)
        assert bad_report["raw_keep_days"] is None, bad


def test_busy_hours_rank_hours_with_high_host_cpu() -> None:
    from goatcash.stream._impl.report import busy_hours  # noqa: PLC0415

    stats: list[dict[str, Any]] = [
        {"ts_ms": T0 + i * MIN, "host_cpu_pct": 90.0 if i in (61, 62, 125) else 59.9}
        for i in range(180)
    ]
    stats.append({"ts_ms": T0, "host_cpu_pct": None})
    assert busy_hours(stats) == [
        {"hour": "2026-12-01 01", "minutes": 2, "max": 90.0},
        {"hour": "2026-12-01 02", "minutes": 1, "max": 90.0},
    ]


def test_gap_ranges_merge_consecutive_minutes_longest_first() -> None:
    from goatcash.stream._impl.report import gap_ranges  # noqa: PLC0415

    gaps = [T0 + i * MIN for i in (5, 6, 7, 20, 40, 41)]
    assert gap_ranges(gaps) == [
        [T0 + 5 * MIN, T0 + 7 * MIN],
        [T0 + 40 * MIN, T0 + 41 * MIN],
        [T0 + 20 * MIN, T0 + 20 * MIN],
    ]
    assert gap_ranges(gaps, limit=1) == [[T0 + 5 * MIN, T0 + 7 * MIN]]
    assert gap_ranges([]) == []


def test_host_load_splits_days_back_from_now(tmp_path: Path) -> None:
    now = T0 + 2 * DAY
    archive = RawArchive(tmp_path, disk_usage=plenty)
    for i in range(100):  # starsza doba: 0…99
        archive.add("stats", STATS_URL, T0 + i * MIN, json.dumps({"host_cpu_pct": float(i)}))
    for ts, host in [(now - DAY, 10.0), (now - 1, 70.0), (now, 99.0), (now - 2, None)]:
        archive.add("stats", STATS_URL, ts, json.dumps({"host_cpu_pct": host}))
    for bad in ("{zepsuta", "[]", "null"):
        archive.add("stats", STATS_URL, now - 3, bad)
    archive.flush(now, force=True)
    newest, older = host_load(tmp_path, now, 2)
    assert (newest["minutes"], newest["p95"], newest["over"]) == (2, 70.0, 1)
    assert newest["from_ms"] == now - DAY
    assert (older["minutes"], older["median"], older["p95"], older["over"]) == (100, 50.0, 95.0, 30)


def test_host_load_without_data_says_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from goatcash.stream.__main__ import main  # noqa: PLC0415

    assert main(["load", "--root", str(tmp_path), "--days", "1"]) == 0
    assert "| 0 | None | None | 0 |" in capsys.readouterr().out
