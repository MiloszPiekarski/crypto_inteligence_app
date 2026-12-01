# ccxt nie ma plików typów (jak w marketdata/sources.py).
# pyright: reportMissingTypeStubs=false
"""Wspólne narzędzia testów agentów (bramka G7p): dane syntetyczne, kasety E4, schemat v1."""

from __future__ import annotations

import json
import math
import random
from collections.abc import Mapping, Sequence
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any, cast

import ccxt
from jsonschema import Draft202012Validator, FormatChecker

from goatcash.agents.api import (
    AgentSpec,
    Evidence,
    Panel,
    load_registry,
)
from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar
from goatcash.marketdata._impl.cassette import Cassette, ReplaySession
from goatcash.marketdata._impl.record import SERIES_PAIRS, series_window
from goatcash.marketdata._impl.sources import SOURCES, RetryPolicy
from goatcash.marketdata.api import HOUR_MS, Candle, RefCandle, reference_candles

H = HOUR_MS
DAY = 24 * H
T0 = 1_704_067_200_000  # 2024-01-01T00:00:00Z
ROOT = Path(__file__).resolve().parents[4]
EVIDENCE_SCHEMA = ROOT / "packages" / "contracts" / "evidence" / "evidence.v1.schema.json"
MD_FIXTURES = Path(__file__).resolve().parents[1] / "marketdata" / "fixtures"
BTC = Pair("BTC", "USDT")
ETH = Pair("ETH", "USDT")
SOL = Pair("SOL", "USDT")


@cache
def _validator() -> Draft202012Validator:
    schema = json.loads(EVIDENCE_SCHEMA.read_text("utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def schema_errors(document: Mapping[str, Any]) -> list[str]:
    """Błędy walidacji dokumentu schematem `Evidence` v1 z `packages/contracts`."""
    # Przez JSON: dokładnie to, co trafi do bazy, zdarzenia i API.
    doc = json.loads(json.dumps(document))
    return [str(e.message) for e in _validator().iter_errors(doc)]  # pyright: ignore[reportUnknownMemberType]


def validate_contract(document: dict[str, Any]) -> None:
    errs = schema_errors(document)
    if errs:
        raise AssertionError(f"dowód niezgodny z Evidence v1: {errs}")


def check_evidence(ev: Evidence) -> Evidence:
    validate_contract(ev.to_contract())
    return ev


def analog_violations(ev: Evidence) -> list[str]:
    """Analogie z faktów dowodu, których wynik nie był znany w chwili oceny (odstęp < 24 h)
    albo które nie leżą na siatce co 24 h od `as_of`."""
    as_of = round(ev.as_of.timestamp() * 1000)
    as_of -= as_of % H
    bad: list[str] = []
    dates = [str(v).split(" ")[0] for k, v in ev.facts.items() if k.startswith("analog_")]
    if not dates:
        return ["brak analogii w faktach"]
    for d in dates:
        analog = round(datetime.fromisoformat(d.replace("Z", "+00:00")).timestamp() * 1000)
        if analog + DAY > as_of or (as_of - analog) % DAY:
            bad.append(d)
    return bad


def spec(kind: str) -> AgentSpec:
    return next(s for s in load_registry() if s.kind == kind)


def bars_from_returns(  # noqa: PLR0913 (parametry serii testowej)
    returns: Sequence[float],
    *,
    start_ms: int = T0,
    price: float = 100.0,
    wick: float = 0.002,
    seed: int = 0,
    ingest_delay_ms: int = 60_000,
) -> list[RefBar]:
    """Świece z zadanych zwrotów logarytmicznych zamknięcia (poprawne OHLC)."""
    rng = random.Random(seed)
    out: list[RefBar] = []
    close = price
    for i, r in enumerate(returns):
        open_ = close
        close = open_ * math.exp(r)
        high = max(open_, close) * (1 + abs(rng.gauss(0, wick)))
        low = min(open_, close) * (1 - abs(rng.gauss(0, wick)))
        ts = start_ms + i * H
        out.append(
            RefBar(
                ts_ms=ts,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=rng.uniform(100, 1000),
                ingested_at_ms=ts + H + ingest_delay_ms,
            )
        )
    return out


def noise_returns(n: int, *, seed: int, sigma: float = 0.01, drift: float = 0.0) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(drift, sigma) for _ in range(n)]


def trending_returns(  # noqa: PLR0913 (parametry serii testowej)
    n: int,
    *,
    seed: int,
    sigma: float = 0.006,
    drift: float = 0.0012,
    segment_hours: int = 480,
    p_switch: float = 0.5,
) -> list[float]:
    """Zwroty z trwałymi trendami: dryf ±`drift` w odcinkach `segment_hours` godzin.

    Po każdym odcinku kierunek zmienia się z prawdopodobieństwem `p_switch`, więc trend
    trwa długo i jest przewidywalny z nachylenia średnich (historia, na której Trend uczy się
    momentum).
    """
    rng = random.Random(seed)
    sign = 1.0
    out: list[float] = []
    for i in range(n):
        if i and i % segment_hours == 0 and rng.random() < p_switch:
            sign = -sign
        out.append(rng.gauss(sign * drift, sigma))
    return out


def vol_jump_returns(
    n: int, *, seed: int, jump_at: int, factor: float, sigma: float = 0.005
) -> list[float]:
    """Szum o odchyleniu σ do godziny `jump_at`, potem σ · `factor` (skok zmienności)."""
    rng = random.Random(seed)
    return [rng.gauss(0.0, sigma * (factor if i >= jump_at else 1.0)) for i in range(n)]


def source(data: Mapping[Pair, Sequence[RefBar]]) -> InMemoryRefSource:
    return InMemoryRefSource({p: list(b) for p, b in data.items()})


def panel_at(src: InMemoryRefSource, as_of_ms: int, pairs: Sequence[Pair]) -> Panel:
    return Panel.from_view(MarketView(src, as_of_ms), pairs)


def same_content(a: Evidence, b: Evidence) -> bool:
    """Dowody identyczne poza identyfikatorem (bit w bit: porównanie tekstu JSON treści)."""
    return json.dumps(a.content(), sort_keys=True) == json.dumps(b.content(), sort_keys=True)


# ---------------------------------------------------------------- prawdziwe dane (kasety E4)


def _replay(exchange: str, name: str) -> Any:
    cassettes = [
        Cassette.load(MD_FIXTURES / exchange / "instruments.json"),
        Cassette.load(MD_FIXTURES / exchange / f"{name}.json"),
    ]
    client = cast(
        ccxt.Exchange,
        getattr(ccxt, exchange)(
            {"enableRateLimit": False, "options": {"fetchMarkets": {"types": ["spot"]}}}
        ),
    )
    cast(Any, client).session = ReplaySession(cassettes, None)
    recorded = max(
        int(datetime.fromisoformat(c.recorded_at.replace("Z", "+00:00")).timestamp() * 1000)
        for c in cassettes
    )
    return SOURCES[exchange](
        client, retry=RetryPolicy(sleep=lambda _: None), now_ms=lambda: recorded
    )


@cache
def real_series_source() -> InMemoryRefSource:
    """Cena referencyjna (mediana OKX i Bybit, kod E4) z nagranych serii 2000 h z E4.

    Prawdziwe dane: 5 par (BTC, ETH, SOL, DOGE, APT) od 2024-07-01, z lukami po stronie
    giełdy, jeśli były. Ta sama droga co w testach cech (`features/fs_helpers.py`).
    """
    candles: list[Candle] = []
    for exchange in ("okx", "bybit"):
        for symbol in SERIES_PAIRS:
            src = _replay(exchange, f"series_{symbol}")
            candles.extend(src.candles(symbol, "1h", series_window()))
    refs: list[RefCandle] = reference_candles(candles)
    ingested = {(r.base, r.quote, r.ts_ms): r.ts_ms + 2 * H for r in refs}
    return InMemoryRefSource.from_ref_candles(refs, ingested_at_ms=ingested)
