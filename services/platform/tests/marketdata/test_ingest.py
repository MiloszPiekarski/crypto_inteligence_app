"""Pobieranie, luki i raport danych (kryterium G4p: 100% luk opisanych, kompletność ≥ 99,9%).

Scenariusz na atrapach dwóch giełd: giełda nie udostępnia kilku świec (luka po stronie
giełdy), część świec „gubimy” sami (luka nasza: usunięte z magazynu po zapisie), jedna
świeca giełdy jest błędna (odrzucona przez DQ). Raport musi opisać każdą brakującą świecę.
"""

from __future__ import annotations

from dataclasses import replace
from typing import cast

import pytest
from md_helpers import FakeSource, gbm_series, mirror

from goatcash.marketdata._impl.dq import GAP_EXCHANGE, GAP_OURS, OHLC_INCONSISTENT, DqEvent
from goatcash.marketdata._impl.store import BACKFILL_JOB
from goatcash.marketdata._impl.universe import Asset, Universe
from goatcash.marketdata.api import (
    HOUR_MS,
    Ingest,
    InMemoryStore,
    MarketStore,
    instrument_report,
    load_universe,
)

H = HOUR_MS
START = 1_672_531_200_000  # 2023-01-01T00:00:00Z
HOURS = 1500
NOW = START + HOURS * H + 10 * 60_000


def universe(symbols: tuple[str, ...] = ("BTC",)) -> Universe:
    return Universe(
        start_ms=START,
        timeframe="1h",
        exchanges=("okx", "bybit"),
        quote=Asset("USDT", "Tether", "tether"),
        bases=tuple(Asset(s, s, s.lower()) for s in symbols),
    )


def scenario(
    store: MarketStore | None = None,
) -> tuple[Ingest, InMemoryStore, dict[str, set[int]]]:
    """Scenariusz wspólny z testem na Postgresie (`test_pgstore.py`)."""
    okx = gbm_series(HOURS, seed=11, t0=START)
    bybit = mirror(okx, exchange="bybit", seed=12)
    # Bybit: para notowana dopiero od 50. godziny (przed nią giełda nic nie udostępnia).
    bybit = bybit[50:]
    exchange_missing = {
        "okx": {START + i * H for i in (300, 301, 302, 900)},
        "bybit": {START + 700 * H},
    }
    bad_ts = START + 1200 * H
    okx = [replace(c, high=c.low / 2) if c.ts_ms == bad_ts else c for c in okx]
    target = store if store is not None else InMemoryStore()
    ing = Ingest(
        store=target,
        sources={
            "okx": FakeSource("okx", okx, missing=exchange_missing["okx"]),
            "bybit": FakeSource("bybit", bybit, missing=exchange_missing["bybit"]),
        },  # pyright: ignore[reportArgumentType]
        universe=universe(),
        producer="ingest@test",
        now_ms=lambda: NOW,
        window_ms=400 * H,
    )
    ing.setup_instruments()
    return ing, target, exchange_missing  # pyright: ignore[reportReturnType]


def test_backfill_report_describes_every_missing_candle() -> None:
    ing, store, exchange_missing = scenario()
    ing.backfill_pair("BTC-USDT")
    # Luka nasza: świece zapisane, a potem utracone (np. błąd zapisu w innej wersji kodu).
    lost = {START + i * H for i in (100, 101, 1400)}
    for ts in lost:
        del store.candles[("okx", "BTC-USDT", ts)]
    before = instrument_report(store, "okx", "BTC-USDT", NOW)
    assert set(before.unexplained) == lost | exchange_missing["okx"]  # detektor jeszcze nie działał

    parts = ing.repair_gaps("BTC-USDT", "okx")
    ing.repair_gaps("BTC-USDT", "bybit")
    kinds = sorted((p.kind, (p.end_ms - p.start_ms) // H) for p in parts)
    # Luki: 100-101 (nasza, 2), 300-302 (giełdy, 3), 900 (giełdy, 1), 1400 (nasza, 1).
    # 1200: giełda ma świecę, ale błędną; DQ odrzucił ją przy pobieraniu (zdarzenie odrzucenia),
    # więc detektor jej nie odpytuje ponownie (audyt E4, ustalenie 3), a raport liczy ją osobno.
    assert kinds == [("exchange", 1), ("exchange", 3), ("ours", 1), ("ours", 2)]

    okx = instrument_report(store, "okx", "BTC-USDT", NOW)
    assert okx.unexplained == ()
    assert okx.expected == HOURS
    assert okx.exchange_missing == 4
    assert okx.rejected == 1
    assert okx.stored == HOURS - 4 - 1
    assert okx.completeness == (HOURS - 5) / (HOURS - 4)
    assert not okx.stale

    bybit = instrument_report(store, "bybit", "BTC-USDT", NOW)
    assert bybit.first_ts_ms == START + 50 * H  # oczekiwane od pierwszej świecy giełdy
    assert bybit.expected == HOURS - 50
    assert bybit.unexplained == ()
    assert bybit.exchange_missing == 1
    assert bybit.completeness == 1.0

    events = {(e.exchange, e.kind) for e in store.dq_events}
    assert {("okx", GAP_EXCHANGE), ("okx", GAP_OURS), ("okx", OHLC_INCONSISTENT)} <= events


def test_known_exchange_gaps_and_rejected_candles_are_not_requeried() -> None:
    """Luki giełdy starsze niż 7 dni i świece odrzucone przez DQ: bez zapytań co cykl."""
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    ing.repair_gaps("BTC-USDT", "okx")
    source = cast(FakeSource, ing.sources["okx"])
    calls, events = source.calls, len(store.dq_events)
    assert ing.repair_gaps("BTC-USDT", "okx") == []
    assert source.calls == calls
    assert len(store.dq_events) == events  # bez powtórzonych zdarzeń


def test_recent_exchange_gap_is_rechecked_and_filled_when_candle_appears() -> None:
    """Świeca udostępniona przez giełdę z opóźnieniem trafia do bazy (audyt E4, ustalenie 2)."""
    ing, store, _ = scenario()
    late = START + (HOURS - 5) * H  # w ostatnich 7 dniach
    source = cast(FakeSource, ing.sources["okx"])
    source.missing.add(late)
    ing.backfill_pair("BTC-USDT")
    ing.repair_gaps("BTC-USDT", "okx")
    gap_events = len([e for e in store.dq_events if e.kind == GAP_EXCHANGE])
    assert ("okx", "BTC-USDT", late) not in store.candles
    assert ing.repair_gaps("BTC-USDT", "okx") == []  # nadal brak: bez nowego zdarzenia
    assert len([e for e in store.dq_events if e.kind == GAP_EXCHANGE]) == gap_events
    source.missing.discard(late)  # giełda udostępnia świecę później
    parts = ing.repair_gaps("BTC-USDT", "okx")
    assert [(p.kind, p.start_ms) for p in parts] == [("ours", late)]
    assert ("okx", "BTC-USDT", late) in store.candles
    report = instrument_report(store, "okx", "BTC-USDT", NOW)
    assert late not in report.unexplained
    assert report.exchange_missing == 4  # 300-302 i 900; późna świeca już zapisana


def test_repaired_candles_get_reference_price_from_both_sources() -> None:
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    ts = START + 600 * H
    del store.candles[("okx", "BTC-USDT", ts)]
    del store.refs[("BTC", "USDT", ts)]
    ing.repair_gaps("BTC-USDT", "okx")
    ref = store.refs[("BTC", "USDT", ts)]
    assert ref.sources == ("bybit", "okx")
    assert ref.source == "median"


def test_reference_for_every_good_candle_time() -> None:
    """F-06 (ścieżka pracy): cena referencyjna dla 100% chwil z poprawną świecą."""
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    good_ts = {ts for (_, _, ts) in store.candles} - {ts for (_, _, ts) in store.flagged}
    assert {ts for (_, _, ts) in store.refs} >= good_ts
    single = [r for r in store.refs.values() if r.source == "single"]
    assert all(len(r.sources) == 1 for r in single)
    assert len(single) >= 50  # pierwsze 50 h: tylko OKX


def test_outbox_only_for_last_day() -> None:
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    payload_ts = {str(ev.payload["ts"]) for _, ev, _ in store.outbox}
    assert 0 < len(store.outbox) <= 2 * 24
    assert all(p.startswith("2023-03-") for p in payload_ts)


def test_setup_requires_pair_on_both_exchanges() -> None:
    ing, _, _ = scenario()
    ing.universe = universe(("BTC", "ETH"))
    with pytest.raises(RuntimeError, match="ETH-USDT"):
        ing.setup_instruments()


def test_report_without_data_is_stale_and_empty() -> None:
    report = instrument_report(InMemoryStore(), "okx", "BTC-USDT", NOW)
    assert report.stale
    assert report.expected == 0


def test_checkpoint_written_with_window() -> None:
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    cp = store.checkpoint(BACKFILL_JOB, "BTC-USDT")
    assert cp is not None
    assert cp.cursor_ms == START + HOURS * H


def test_universe_file_has_20_pairs_on_usdt() -> None:
    u = load_universe()
    assert len(u.symbols) == 20
    assert all(s.endswith("-USDT") for s in u.symbols)
    assert u.exchanges == ("okx", "bybit")
    assert u.start_ms == START
    assert len({a.coingecko_id for a in u.bases}) == 20


def _level_shift_run(hourly: bool) -> InMemoryStore:
    """OKX spada trwale o 20% w godzinie 600, Bybit w tym czasie milczy 150 h (audyt E4, 1)."""
    okx = gbm_series(900, seed=31, t0=START)
    shift = START + 600 * H
    okx = [
        replace(c, open=c.open * 8 / 10, high=c.high * 8 / 10, low=c.low * 8 / 10,
                close=c.close * 8 / 10)
        if c.ts_ms >= shift else c
        for c in okx
    ]  # fmt: skip
    bybit = mirror(okx, exchange="bybit", seed=32)  # po powrocie Bybit też na nowym poziomie
    silent = {START + i * H for i in range(600, 750)}
    store = InMemoryStore()
    clock = {"now": START + 900 * H + 10 * 60_000}
    ing = Ingest(
        store=store,
        sources={
            "okx": FakeSource("okx", okx),
            "bybit": FakeSource("bybit", [c for c in bybit if c.ts_ms not in silent]),
        },  # pyright: ignore[reportArgumentType]
        universe=universe(),
        producer="ingest@test",
        now_ms=lambda: clock["now"],
        window_ms=1000 * H,
    )
    ing.setup_instruments()
    if hourly:  # historia do godziny 500 naraz, potem co godzinę jak proces na żywo
        clock["now"] = START + 500 * H + 10 * 60_000
        ing.backfill_pair("BTC-USDT")
        for hour in range(501, 901):
            clock["now"] = START + hour * H + 10 * 60_000
            ing.backfill_pair("BTC-USDT")
    else:
        ing.backfill_pair("BTC-USDT")
    return store


def test_dq_verdict_does_not_depend_on_batching() -> None:
    """Werdykt DQ i cena referencyjna są takie same co godzinę i w jednej partii."""
    batch, hourly = _level_shift_run(hourly=False), _level_shift_run(hourly=True)
    assert hourly.flagged == batch.flagged
    assert hourly.refs == batch.refs
    # nowy poziom ceny uznany po kilku świecach, a nie oznaczony przez całą ciszę Bybit
    okx_flagged = {ts for ex, _, ts in batch.flagged if ex == "okx"}
    assert 0 < len(okx_flagged) <= 5
    shifted = [ts for (_, _, ts) in batch.refs if START + 600 * H <= ts < START + 750 * H]
    assert len(shifted) >= 145


def test_report_window_counts_only_recent_candles() -> None:
    """Kryterium G4: kompletność za ostatnie 30 dni (audyt E4, ustalenie 7); braki z ostatnich
    dni nie rozmywają się w długiej historii."""
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    ing.repair_gaps("BTC-USDT", "okx")
    end = START + HOURS * H
    since = end - 720 * H
    lost = {since + i * H for i in range(5)}  # 5 świec utraconych w ostatnich 30 dniach
    for ts in lost:
        store.dq_events.append(DqEvent("okx", "BTC-USDT", ts, OHLC_INCONSISTENT, "rejected", {}))
        del store.candles[("okx", "BTC-USDT", ts)]
    full = instrument_report(store, "okx", "BTC-USDT", NOW)
    recent = instrument_report(store, "okx", "BTC-USDT", NOW, since_ms=since)
    assert recent.expected == 720
    # w oknie (godziny 780–1500) są też luka giełdy 900 i odrzucona świeca 1200 ze scenariusza:
    # dostępne 720 - 1 = 719, zapisane 719 - 1 - 5 = 713
    assert recent.exchange_missing == 1
    assert recent.completeness == pytest.approx(713 / 719)
    assert full.completeness > recent.completeness


def test_report_window_start_not_on_full_hour_is_aligned() -> None:
    """Okno od chwili w środku godziny (np. teraz - 30 dni): te same świece co od pełnej
    godziny w górę; bez wyrównania wszystkie oczekiwane chwile byłyby przesunięte."""
    ing, store, _ = scenario()
    ing.backfill_pair("BTC-USDT")
    end = START + HOURS * H
    aligned = instrument_report(store, "bybit", "BTC-USDT", NOW, since_ms=end - 100 * H)
    shifted = instrument_report(store, "bybit", "BTC-USDT", NOW, since_ms=end - 100 * H - 1234)
    assert aligned.expected == shifted.expected == 100
    assert shifted.completeness == aligned.completeness
