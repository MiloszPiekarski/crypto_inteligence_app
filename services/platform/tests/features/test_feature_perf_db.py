"""E5-5: wydajność liczenia cech `fs-1` dla 150 par po zamknięciu świecy (≤ 60 s, Docker).

Cykl workera po zamknięciu godziny BTC liczy cechy wszystkich par USDT. Okno zakotwiczone
`fs-1` sprawia, że koszt cyklu nie zależy od długości historii (na żywo czytane są tylko
świece okna: blok 30 dni plus rozgrzewka 60 dni), więc test ładuje 150 par po 2400 godzin
(więcej niż najdłuższe okno, 2160 godzin) i mierzy pełny cykl na koncie `goatcash_worker`:
odczyt świec z Postgresa, dane spoza świec (`PostgresExoSource`) i obliczenia.

Pomiar na pełnej historii od 2019 r. (150 × 61 000 godzin, ok. 9 mln świec) jest w stanie
rozmowy 03 (`docs/produkt/stan/03.md`); ten test pilnuje, żeby nikt nie wrócił do czytania
całej historii przy każdej godzinie.

Poprawność odczytu z oknem: `ref_bars_since` z bazy = świece z pełnego odczytu od tej chwili,
a cechy liczone z bazy = cechy z tych samych świec w pamięci (bit w bit).
"""

from __future__ import annotations

import io
import math
import struct
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest
from fs_helpers import H
from test_feature_db import (
    ACCOUNT,
    db_url,  # noqa: F401  # pyright: ignore[reportUnusedImport]  (fikstura pytest)
    worker_account,  # noqa: F401  # pyright: ignore[reportUnusedImport]  (fikstura pytest)
)

from goatcash.features._impl.exogenous import FS1_BLOCK_MS, FS1_WARMUP_MS
from goatcash.features._impl.pgstore import PostgresExoSource
from goatcash.features.api import (
    InMemoryExoSource,
    InMemoryRefSource,
    MarketView,
    Pair,
    PostgresRefSource,
    features_at,
)

pytestmark = pytest.mark.db

PAIRS = 150
HOURS = 2400
LIMIT_S = 60.0
T0 = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
QUOTE = "USDT"
SYMBOLS = ["BTC", *(f"P{i:03d}" for i in range(PAIRS - 1))]


def _series(k: int) -> list[tuple[int, float, float, float, float, float]]:
    """Deterministyczna seria (bez losowości): ts, open, high, low, close, volume."""
    out: list[tuple[int, float, float, float, float, float]] = []
    close = 100.0 + k
    for i in range(HOURS):
        open_ = close
        close = open_ * math.exp(
            0.01 * math.sin(0.37 * i + k) + 0.002 * math.cos(1.3 * i * (k + 1))
        )
        high = max(open_, close) * 1.002
        low = min(open_, close) * 0.998
        out.append((T0 + i * H, open_, high, low, close, 10.0 + (i * 7 + k) % 990))
    return out


@pytest.fixture(scope="module")
def universe(db_url: str) -> Iterator[str]:  # noqa: F811
    with psycopg.connect(db_url, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE feature_values, feature_sets, candles_ref, candles_ref_versions, "
            "event_outbox, instruments, assets RESTART IDENTITY CASCADE"
        )
        for symbol in [QUOTE, *SYMBOLS]:
            admin.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
        ids = dict(admin.execute("SELECT symbol, asset_id FROM assets").fetchall())
        for k, symbol in enumerate(SYMBOLS):
            buf = io.StringIO()
            for ts, o, h, lo, c, v in _series(k):
                stamp = datetime.fromtimestamp(ts / 1000, tz=UTC).isoformat()
                seen = datetime.fromtimestamp((ts + 2 * H) / 1000, tz=UTC).isoformat()
                buf.write(
                    f"{ids[symbol]}\t{ids[QUOTE]}\t1h\t{stamp}\t{o!r}\t{h!r}\t{lo!r}\t{c!r}\t"
                    f"{v!r}\t{{okx}}\tagg\t{seen}\n"
                )
            with admin.cursor().copy(
                "COPY candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, "
                "close, volume, sources, source, ingested_at) FROM STDIN"
            ) as copy:
                copy.write(buf.getvalue())
        admin.execute("ANALYZE candles_ref")
    yield db_url
    with psycopg.connect(db_url, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE candles_ref, candles_ref_versions, instruments, assets "
            "RESTART IDENTITY CASCADE"
        )


def _worker(url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(ACCOUNT[url], autocommit=True)


AS_OF = T0 + HOURS * H


def test_window_read_matches_full_read(universe: str) -> None:
    src = PostgresRefSource(_worker(universe))
    pair = Pair("P007", QUOTE)
    since = AS_OF - 500 * H
    full = src.ref_bars(pair, close_until_ms=AS_OF, known_at_ms=None)
    window = src.ref_bars_since(pair, since_ms=since, close_until_ms=AS_OF, known_at_ms=None)
    assert len(full) == HOURS
    assert list(window) == [b for b in full if b.ts_ms >= since]
    # replay: świeca zapisana 2 h po zamknięciu, więc z `known_at = AS_OF` ostatniej nie ma
    known = src.ref_bars_since(pair, since_ms=since, close_until_ms=AS_OF, known_at_ms=AS_OF)
    assert [(b.ts_ms, b.close) for b in known] == [(b.ts_ms, b.close) for b in window][:-1]
    later = src.ref_bars_since(
        pair, since_ms=since, close_until_ms=AS_OF, known_at_ms=AS_OF + 2 * H
    )
    assert [(b.ts_ms, b.close) for b in later] == [(b.ts_ms, b.close) for b in window]


def test_database_features_equal_memory_features(universe: str) -> None:
    src = PostgresRefSource(_worker(universe))
    chosen = [Pair("BTC", QUOTE), Pair("P042", QUOTE)]
    mem = InMemoryRefSource(
        {p: src.ref_bars(p, close_until_ms=AS_OF, known_at_ms=None) for p in chosen}
    )
    for pair in chosen:
        db = features_at(MarketView(src, AS_OF), pair, InMemoryExoSource())
        ram = features_at(MarketView(mem, AS_OF), pair, InMemoryExoSource())
        assert db.data_cutoff_ms == ram.data_cutoff_ms == AS_OF
        for name, value in ram.values.items():
            assert struct.pack("<d", db.values[name]) == struct.pack("<d", value), name
            assert db.statuses[name] == ram.statuses[name]


def test_fs1_cycle_for_150_pairs_within_60_s(universe: str) -> None:
    assert HOURS * H > FS1_BLOCK_MS + FS1_WARMUP_MS  # historia dłuższa niż najdłuższe okno
    src = PostgresRefSource(_worker(universe))
    exo = PostgresExoSource(_worker(universe))
    pairs = src.pairs()
    assert len(pairs) == PAIRS
    start = time.monotonic()
    view = MarketView(src, AS_OF)
    vectors = [features_at(view, pair, exo) for pair in pairs]
    elapsed = time.monotonic() - start
    print(f"E5-5: cykl fs-1 dla {len(pairs)} par: {elapsed:.1f} s (limit {LIMIT_S:.0f} s)")
    assert all(v.data_cutoff_ms == AS_OF for v in vectors)
    assert all(v.statuses["ret_log_1h"] == "ok" for v in vectors)
    assert elapsed <= LIMIT_S
