"""Zespół agentów (BA6): liczby jak z niezależnego przeliczenia, brak danych = brak dowodu,
nic z przyszłości, głosy zgodne z kontraktem i bez wpływu na dziennik."""

from __future__ import annotations

import itertools
import json
import math
import os
import statistics
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator

from goatcash.brain._impl import team
from goatcash.brain._impl.live import BTC, HOUR_MS, MINUTE_MS, Snapshot
from goatcash.brain._impl.news import Known, NewsRecord
from goatcash.brain._impl.tape import PairTape, Row, Tape, TapeError, parse_tape, read_tape
from goatcash.brain._impl.team import (
    AGENTS,
    NOTHING_AGAINST,
    Missing,
    Reading,
    Sources,
    evidence_document,
    next_macro,
    readings,
    skeptic,
    stance,
    team_document,
)
from goatcash.brain.api import Regime
from goatcash.stream.api import CONTRACT, FLOW, TAPE_FILE, TAPE_VERSION

D = Decimal
ETH = "ETH-USDT"
DAY = 20_800
NOW = DAY * 86_400_000 + 12 * HOUR_MS + 2_500  # 2,5 s po pełnej minucie
END = NOW // MINUTE_MS * MINUTE_MS
CONTRACTS = Path(__file__).resolve().parents[4] / "packages" / "contracts" / "decision"
SCHEMA = Draft202012Validator(
    json.loads((CONTRACTS / "desk-evidence.v1.schema.json").read_text("utf-8"))
)


def candles(prices: list[float], *, end: int = END) -> pl.DataFrame:
    first = end - len(prices) * MINUTE_MS
    ts = [first + i * MINUTE_MS for i in range(len(prices))]
    return pl.DataFrame(
        {
            "ts_ms": ts,
            "open": prices,
            "high": prices,
            "low": prices,
            "close": prices,
            "known_at_ms": [t + MINUTE_MS + 2_000 for t in ts],
        }
    )


def wave(base: float, last: float, n: int = 1_500) -> list[float]:
    """Drobne, znane wahanie i ruch o `last` w ostatnich 60 minutach."""
    out = [base * (1 + 0.0004 * (i % 2)) for i in range(n - 60)]
    return out + [base * (1 + last * (i + 1) / 60) for i in range(60)]


def flow_rows(n: int = 60, **override: float | None) -> tuple[Row, ...]:
    rows: list[Row] = []
    for i in range(n):
        values: dict[str, float | None] = {
            "buy": 3.0 + i % 3,
            "sell": 1.0 + i % 2,
            "vwap": 2000.0 + i,
            "imbalance": 0.2,
            "spread_bps": 1.5,
        } | override
        rows.append((END - (n - i) * MINUTE_MS, tuple(values[c] for c in FLOW)))
    return tuple(rows)


def contract_rows(n: int = 60, **override: float | None) -> tuple[Row, ...]:
    rows: list[Row] = []
    for i in range(n):
        values: dict[str, float | None] = {
            "funding_rate": 0.0001,
            "open_interest": 1_000.0 + i,
            "mark_price": 2004.0,
            "index_price": 2000.0,
        } | override
        at = END - (n - 1 - i) * MINUTE_MS + 400
        rows.append((at, tuple(values[c] for c in CONTRACT)))
    return tuple(rows)


def told(
    strength: int,
    lean: Literal["up", "down"] | None,
    coins: tuple[str, ...] = (ETH,),
    published_ms: int = NOW - HOUR_MS,
) -> Known:
    record = NewsRecord(
        trust="press",
        coins=coins,
        event="market",
        lean=lean,
        strength=strength,
        urgent=False,
        agree=5,
    )
    return Known(published_ms, record)


def sources(**change: Any) -> Sources:
    pair = PairTape(
        flow_rows(),
        contract_rows(),
        ((END - 30 * MINUTE_MS, (50_000.0, 0.0)), (END - 2 * MINUTE_MS, (0.0, 10_000.0))),
    )
    snap = Snapshot(
        now_ms=NOW,
        instruments=(),
        minutes={ETH: candles(wave(2_000, 0.02)), BTC: candles(wave(60_000, -0.015))},
        hours={},
        funding={
            ETH: pl.DataFrame(
                {
                    "ts_ms": [END - 12 * HOUR_MS, END - 8 * HOUR_MS, END - 4 * HOUR_MS],
                    "value": [0.0001, 0.0002, 0.0003],
                }
            )
        },
        turnover={ETH: (D(1), D(48_000_000))},
        stable=None,
        outage=None,
    )
    base = Sources(
        snap,
        Tape(END + 500, END - 10 * HOUR_MS, {("okx", ETH): pair, ("bybit", ETH): pair}),
        "",
        Regime("calm_up", D("0.8"), END, "rg"),
        lambda now: ("FOMC", now + 90 * MINUTE_MS),
        (
            told(3, "down"),
            told(1, "up"),
            told(2, None),
            told(3, "down", coins=("SOL-USDT",)),
            told(3, "down", published_ms=NOW - 24 * HOUR_MS),
        ),
        {
            "fng": {DAY - 1: 30.0, DAY: 24.9},
            "stable_usd": {DAY - 1: 303e9, DAY - 8: 300e9, DAY - 7: 1e9},
        },
    )
    return replace(base, **change)


def by_agent(found: tuple[Reading | Missing, ...]) -> dict[str, Reading | Missing]:
    return {r.agent: r for r in found}


def value(found: Reading | Missing) -> Reading:
    assert isinstance(found, Reading), found
    return found


def test_numbers_match_an_independent_recount() -> None:
    got = {k: value(v) for k, v in by_agent(readings(sources(), ETH)).items()}
    assert list(got) == list(AGENTS)

    prices = wave(2_000, 0.02)
    steps = [math.log(b / a) for a, b in itertools.pairwise(prices)][-1_440:]
    sigma = statistics.pstdev(steps)
    assert got["trend"].value == pytest.approx(
        math.log(prices[-1] / prices[-241]) / (sigma * math.sqrt(240))
    )
    btc = wave(60_000, -0.015)
    assert got["bitcoin"].value == pytest.approx((btc[-1] / btc[-61] - 1) * 100)

    buys, sells = [3 + i % 3 for i in range(60)], [1 + i % 2 for i in range(60)]
    assert got["flow"].value == pytest.approx(
        100 * (sum(buys) - sum(sells)) / (sum(buys) + sum(sells))
    )
    volumes = [b + s for b, s in zip(buys, sells, strict=True)]
    average = sum((2000 + i) * v for i, v in enumerate(volumes)) / sum(volumes)
    assert got["vwap"].value == pytest.approx((2059 / average - 1) * 100)
    assert got["book"].value == pytest.approx(20)
    assert got["spread"].value == pytest.approx(1.5)
    # rozliczenie co 4 h, więc 0,03% za 4 h to 0,06% za 8 h
    assert got["funding"].value == pytest.approx(0.06)
    assert got["open_interest"].value == pytest.approx((1_059 / 1_000 - 1) * 100)
    assert got["basis"].value == pytest.approx(20)
    # 40 000 $ przewagi zlikwidowanych długich przy 2 mln $ obrotu na godzinę
    assert got["liquidations"].value == pytest.approx(2)
    assert got["macro"].value == pytest.approx(1.5)
    assert {k: v.lean for k, v in got.items()} == {
        "trend": "up",
        "vwap": "up",
        "bitcoin": "down",
        "regime": "up",
        "book": "up",
        "flow": "up",
        "spread": "none",
        "funding": "down",
        "open_interest": "up",
        "basis": "down",
        "liquidations": "down",
        "macro": "caution",
        "news": "down",
        "mood": "none",
        "stablecoins": "up",
    }
    assert (got["news"].value, got["mood"].value) == (-2, 24.9)
    assert got["news"].text == (
        "Newsy o tej walucie z ostatniej doby: 3, przeważają złe."  # czwarty jest o SOL
    )
    assert "skrajny strach" in got["mood"].text
    assert got["stablecoins"].value == pytest.approx(1)
    assert got["stablecoins"].as_of_ms == DAY * 86_400_000
    assert "spot OKX i Bybit" in got["flow"].source
    assert got["liquidations"].source == "likwidacje Bybit"


def test_news_and_daily_data_are_silent_when_old_or_missing() -> None:
    def heard(**change: Any) -> dict[str, Reading | Missing]:
        return by_agent(readings(sources(**change), ETH))

    off = "analiza newsów wyłączona: brak rekordów z ostatniej doby"
    old, future = (told(3, "down", published_ms=NOW + d) for d in (-24 * HOUR_MS, 1))
    assert heard(news=(old, future))["news"] == Missing("news", off)
    quiet = value(heard(news=(told(3, "down", coins=("SOL-USDT",)),))["news"])
    assert (quiet.value, quiet.lean) == (0, "none")
    assert quiet.text == "W ostatniej dobie nie było newsa o tej walucie."

    for daily in ({}, {"fng": {DAY + 1: 50.0}, "stable_usd": {DAY + 1: 1.0}}):
        got = heard(daily=daily)
        for agent in ("mood", "stablecoins"):
            assert got[agent] == Missing(agent, "brak danych dziennych w bazie")
    series = {DAY - 4: 1.0, DAY - 11: 1.0}
    got = heard(daily={"fng": series, "stable_usd": series})
    assert got["mood"] == Missing("mood", "dane dzienne sprzed 4 dni")
    assert isinstance(heard(daily={"fng": {DAY - 3: 50.0}})["mood"], Reading)
    # dziura siedem dni wcześniej: nie bierzemy sąsiedniego dnia
    holed = heard(daily={"stable_usd": {DAY - 1: 303e9, DAY - 7: 300e9}})["stablecoins"]
    assert holed == Missing("stablecoins", "brak podaży stablecoinów sprzed 7 dni")
    names = [
        value(heard(daily={"fng": {DAY: float(v)}})["mood"]).text for v in (24, 25, 45, 55, 74, 75)
    ]
    assert [t.split(": ")[1].split(" (")[0] for t in names] == [
        "skrajny strach",
        "strach",
        "równowaga",
        "chciwość",
        "chciwość",
        "skrajna chciwość",
    ]


def test_vwap_is_not_fooled_by_two_steady_prices() -> None:
    """Dwie giełdy ze stałą, ale różną ceną: żadna nie oddaliła się od swojej średniej."""
    base = sources()
    assert base.tape is not None
    pairs = {
        ("okx", ETH): PairTape(flow_rows(vwap=2_000.0), (), ()),
        ("bybit", ETH): PairTape(flow_rows(vwap=2_004.0), (), ()),
    }
    got = value(
        by_agent(readings(replace(base, tape=replace(base.tape, pairs=pairs)), ETH))["vwap"]
    )
    assert (got.value, got.lean) == (pytest.approx(0, abs=1e-9), "none")


def test_absurd_number_is_no_evidence() -> None:
    """Cena indeksu bliska zeru to zepsute dane, a nie premia kontraktu."""
    base = sources()
    assert base.tape is not None
    pair = PairTape(flow_rows(), contract_rows(index_price=1e-200), ())
    changed = replace(base, tape=replace(base.tape, pairs={("bybit", ETH): pair}))
    got = by_agent(readings(changed, ETH))["basis"]
    assert got == Missing("basis", "wynik poza rozsądnym zakresem")


def test_two_exchanges_count_equally_and_the_older_time_wins() -> None:
    base = sources()
    assert base.tape is not None
    okx = PairTape(flow_rows(imbalance=0.5), contract_rows())
    late = PairTape(flow_rows(imbalance=-0.1)[:-1], contract_rows())
    tape = replace(base.tape, pairs={("okx", ETH): okx, ("bybit", ETH): late})
    got = value(by_agent(readings(replace(base, tape=tape), ETH))["book"])
    assert got.value == pytest.approx(20)
    assert got.as_of_ms == END - MINUTE_MS


TAPE_AGENTS = {"vwap", "book", "flow", "spread", "open_interest", "basis", "liquidations"}


def no_calendar(_now: int) -> None:
    return None


def without(what: str) -> Sources:
    base = sources()
    assert base.tape is not None
    snap, tape = base.snap, base.tape
    pair = tape.pairs["okx", ETH]

    def taped(flow: tuple[Row, ...], contracts: tuple[Row, ...]) -> Sources:
        p = PairTape(flow, contracts, pair.liquidations)
        return replace(base, tape=replace(tape, pairs={("okx", ETH): p, ("bybit", ETH): p}))

    cases: dict[str, Any] = {
        "tape": lambda: replace(base, tape=None, tape_problem="brak pliku"),
        "pair": lambda: replace(base, tape=replace(tape, pairs={})),
        "short": lambda: taped(flow_rows(10), contract_rows(10)),
        "old": lambda: taped(flow_rows()[:-4], contract_rows()[:-5]),
        "nulls": lambda: taped(
            flow_rows(**dict.fromkeys(FLOW)), contract_rows(**dict.fromkeys(CONTRACT))
        ),
        "candles": lambda: replace(base, snap=replace(snap, minutes={})),
        "old_candles": lambda: replace(
            base,
            snap=replace(snap, minutes={s: f.head(-4) for s, f in snap.minutes.items()}),
        ),
        "hole": lambda: replace(
            base,
            snap=replace(
                snap,
                minutes={s: pl.concat([f.head(-31), f.tail(30)]) for s, f in snap.minutes.items()},
            ),
        ),
        "flat": lambda: replace(
            base, snap=replace(snap, minutes={s: candles([5.0] * 1_500) for s in snap.minutes})
        ),
        "funding": lambda: replace(base, snap=replace(snap, funding={})),
        "old_funding": lambda: replace(
            base, snap=replace(snap, funding={ETH: snap.funding[ETH].head(1)})
        ),
        "turnover": lambda: replace(base, snap=replace(snap, turnover={ETH: (D(1), None)})),
        "regime": lambda: replace(base, regime=None),
        "macro": lambda: replace(base, macro=no_calendar),
    }
    return cases[what]()


@pytest.mark.parametrize(
    ("what", "silent"),
    [
        ("tape", TAPE_AGENTS),
        ("pair", TAPE_AGENTS),
        ("short", TAPE_AGENTS),
        ("old", TAPE_AGENTS),
        ("nulls", TAPE_AGENTS),
        ("candles", {"trend", "bitcoin", "vwap", "open_interest"}),
        ("old_candles", {"trend", "bitcoin", "vwap", "open_interest"}),
        ("hole", {"trend", "bitcoin", "vwap", "open_interest"}),
        ("flat", {"trend", "bitcoin", "vwap", "open_interest"}),
        ("funding", {"funding"}),
        ("old_funding", {"funding"}),
        ("turnover", {"liquidations"}),
        ("regime", {"regime"}),
        ("macro", {"macro"}),
    ],
)
def test_no_data_means_no_number_and_a_reason(what: str, silent: set[str]) -> None:
    found = by_agent(readings(without(what), ETH))
    missing = {name for name, r in found.items() if isinstance(r, Missing)}
    assert missing == silent
    assert all(
        r.reason and "błąd" not in r.reason for r in found.values() if isinstance(r, Missing)
    )


def test_ninety_percent_of_the_window_is_enough_and_less_is_not() -> None:
    base = sources()
    assert base.tape is not None
    for gone, speaks in ((6, True), (7, False)):
        rows = flow_rows()[: 60 - gone - 1] + flow_rows()[-1:]
        pair = PairTape(rows, contract_rows())
        got = by_agent(
            readings(replace(base, tape=replace(base.tape, pairs={("okx", ETH): pair})), ETH)
        )
        assert isinstance(got["flow"], Reading) is speaks


def test_later_data_changes_nothing() -> None:
    base = sources()
    assert base.tape is not None
    before = readings(base, ETH)
    pair = base.tape.pairs["okx", ETH]
    future_flow = (END, tuple(9e6 for _ in FLOW))
    later = PairTape(
        (*pair.flow, future_flow),
        (*pair.contracts, (NOW + 1, tuple(9e6 for _ in CONTRACT))),
        (*pair.liquidations, (END, (9e9, 0.0))),
    )
    minutes = {
        s: pl.concat([f, candles([9e6] * 3, end=END + 3 * MINUTE_MS)])
        for s, f in base.snap.minutes.items()
    }
    funding = {
        ETH: pl.concat([base.snap.funding[ETH], pl.DataFrame({"ts_ms": [NOW + 1], "value": [0.9]})])
    }
    after = replace(
        base,
        snap=replace(base.snap, minutes=minutes, funding=funding),
        tape=replace(base.tape, pairs={("okx", ETH): later, ("bybit", ETH): later}),
    )
    assert readings(after, ETH) == before
    assert all(r.as_of_ms <= NOW for r in before if isinstance(r, Reading))
    future = replace(base, regime=Regime("down", D("0.8"), NOW + 1, "rg"))
    assert isinstance(by_agent(readings(future, ETH))["regime"], Missing)


def test_broken_agent_does_not_silence_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_sources: Sources, _symbol: str) -> Reading:
        raise ZeroDivisionError

    monkeypatch.setattr(team, "AGENTS", {**AGENTS, "trend": broken})
    found = by_agent(readings(sources(), ETH))
    assert found["trend"] == Missing("trend", "błąd obliczeń")
    assert sum(isinstance(r, Reading) for r in found.values()) == len(AGENTS) - 1


def test_bitcoin_does_not_confirm_itself() -> None:
    assert by_agent(readings(sources(), BTC))["bitcoin"] == Missing(
        "bitcoin", "okazja dotyczy samego Bitcoina"
    )


def reading(lean: team.Lean, strength: float, agent: str = "trend") -> Reading:
    return Reading(agent, 1.0, "%", lean, strength, "test", NOW, f"zdanie {agent}")


def test_stance_depends_on_the_direction() -> None:
    assert [
        (stance(reading(lean, 1), "long"), stance(reading(lean, 1), "short"))
        for lean in ("up", "down", "none", "caution")
    ] == [
        ("supports", "opposes"),
        ("opposes", "supports"),
        ("neutral", "neutral"),
        ("opposes", "opposes"),
    ]


def test_skeptic_takes_the_strongest_objection_and_invents_none() -> None:
    found = [
        reading("up", 9, "trend"),
        reading("down", 2, "flow"),
        reading("caution", 3, "macro"),
        Missing("book", "brak"),
    ]
    assert skeptic("long", found) == {
        "agent": "macro",
        "text": "zdanie macro",
        "against": 2,
        "unknown": ["book"],
    }
    assert skeptic("short", found)["agent"] == "trend"
    calm = skeptic("long", found[:1])
    assert (calm["agent"], calm["text"], calm["against"]) == (None, NOTHING_AGAINST, 0)


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(0, 10**6),
    move=st.floats(-0.5, 0.5),
    imbalance=st.floats(-1, 1),
    volumes=st.tuples(st.floats(0, 1e9), st.floats(0, 1e9)),
    contract=st.tuples(st.floats(0, 1e12), st.floats(0, 1e6), st.floats(0, 1e6)),
    known=st.integers(0, 60),
    side=st.sampled_from(("long", "short")),
)
def test_every_document_follows_the_contract(  # noqa: PLR0913, PLR0917
    seed: int,
    move: float,
    imbalance: float,
    volumes: tuple[float, float],
    contract: tuple[float, float, float],
    known: int,
    side: Any,
) -> None:
    base = sources()
    assert base.tape is not None
    pair = PairTape(
        flow_rows(known, imbalance=imbalance, buy=volumes[0], sell=volumes[1]),
        contract_rows(
            known, open_interest=contract[0], mark_price=contract[1], index_price=contract[2]
        ),
        ((END - MINUTE_MS, volumes),),
    )
    names = ("calm_up", "hot_up", "range", "down", "panic")
    changed = replace(
        base,
        snap=replace(base.snap, minutes={ETH: candles(wave(1 + seed, move))}),
        tape=replace(base.tape, pairs={("bybit", ETH): pair}),
        regime=Regime(names[seed % 5], D("0.5"), END, "rg"),
    )
    found = readings(changed, ETH)
    assert [r.agent for r in found] == list(AGENTS)
    document = json.loads(json.dumps(evidence_document(ETH, side, found, NOW), allow_nan=False))
    SCHEMA.validate(document)  # pyright: ignore[reportUnknownMemberType]
    assert len(document["votes"]) + len(document["missing"]) == len(AGENTS)
    assert all(v["as_of_ms"] <= document["as_of_ms"] for v in document["votes"])
    assert not any(w in json.dumps(document).lower() for w in ("kup ", "sprzedaj ", "pewno"))
    assert all("błąd" not in m["reason"] for m in document["missing"])
    assert team_document(ETH, found, NOW)["readings"] == [
        {k: v for k, v in vote.items() if k != "stance"} for vote in document["votes"]
    ]


def test_contract_rejects_broken_votes() -> None:
    good = evidence_document(ETH, "long", readings(sources(), ETH), NOW)
    SCHEMA.validate(good)  # pyright: ignore[reportUnknownMemberType]
    votes = good["votes"]
    for bad in (
        {**good, "probability": 0.7},
        {**good, "direction": "up"},
        {**good, "votes": [{**votes[0], "agent": "guru"}]},
        {**good, "votes": [{**votes[0], "stance": "buy"}]},
        {**good, "votes": [{**votes[0], "text": "x" * 301}]},
        {k: v for k, v in good.items() if k != "skeptic"},
    ):
        assert not SCHEMA.is_valid(bad), bad  # pyright: ignore[reportUnknownMemberType]
    agents = json.loads((CONTRACTS / "desk-evidence.v1.schema.json").read_text("utf-8"))["$defs"]
    assert agents["agent"]["enum"] == list(AGENTS)


# --- plik minut ----------------------------------------------------------------------------


def document(**change: Any) -> dict[str, Any]:
    pair = {
        "exchange": "okx",
        "symbol": ETH,
        "flow": [[ts, *row] for ts, row in flow_rows(3)],
        "contracts": [[ts, *row] for ts, row in contract_rows(3)],
        "liquidations": [[END - MINUTE_MS, 1.0, 0.0]],
    }
    base = {"version": TAPE_VERSION, "ts_ms": END + 500, "started_ms": END - 1, "pairs": [pair]}
    return base | change


def changed_pair(**change: Any) -> dict[str, Any]:
    doc = document()
    return doc | {"pairs": [doc["pairs"][0] | change]}


def test_tape_is_read_back() -> None:
    tape = parse_tape(json.dumps(document()).encode(), NOW)
    assert tape.pairs["okx", ETH].flow == flow_rows(3)
    assert tape.pairs["okx", ETH].contracts == contract_rows(3)


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {},
        document(version=2),
        document(ts_ms=NOW + 60_000),
        document(ts_ms=True),
        document(started_ms="x"),
        document(pairs=None),
        document(pairs=document()["pairs"] * 2),
        changed_pair(symbol=7),
        changed_pair(symbol="x" * 99),
        changed_pair(flow={}),
        changed_pair(flow=[[END - 1, 1, 1, 1, 0, 1]]),  # poza siatką minut
        changed_pair(flow=[[END - MINUTE_MS, 1, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, -1, 1, 1, 0, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, "1", 1, 1, 0, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, float("nan"), 1, 1, 0, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, float("inf"), 1, 1, 0, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, True, 1, 1, 0, 1]]),
        changed_pair(flow=[[END - MINUTE_MS, 1, 1, 1, 0, 1]] * 2),
        changed_pair(liquidations=[[i * MINUTE_MS, 1, 1] for i in range(1, 300)]),
        changed_pair(contracts=[[END + 10 * MINUTE_MS, 0, 1, 1, 1]]),
        changed_pair(contracts=[7]),
        changed_pair(contracts=[[]]),
    ],
)
def test_broken_tape_is_refused_whole(bad: Any) -> None:
    with pytest.raises(TapeError):
        parse_tape(json.dumps(bad).encode(), NOW)


@pytest.mark.parametrize("data", [b"", b"{", b"\xff\xfe", b"[" * 100_000, b'{"version": 1}'])
def test_garbage_is_refused(data: bytes) -> None:
    with pytest.raises(TapeError):
        parse_tape(data, NOW)


def test_tape_file_must_be_a_fresh_plain_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / TAPE_FILE
    with pytest.raises(TapeError, match="nie podłączono"):
        read_tape(None, NOW)
    with pytest.raises(TapeError, match="brak pliku"):
        read_tape(tmp_path, NOW)
    path.write_text(json.dumps(document()))
    assert read_tape(tmp_path, NOW).ts_ms == END + 500
    with pytest.raises(TapeError, match="nie odświeża się od 4 min"):
        read_tape(tmp_path, NOW + 4 * MINUTE_MS)
    monkeypatch.setattr("goatcash.brain._impl.tape.MAX_BYTES", 50)
    with pytest.raises(TapeError, match="za duży"):
        read_tape(tmp_path, NOW)
    path.rename(tmp_path / "inny")
    path.symlink_to(tmp_path / "inny")
    with pytest.raises(TapeError, match="brak pliku"):
        read_tape(tmp_path, NOW)
    path.unlink()
    os.mkfifo(path)
    with pytest.raises(TapeError, match="zwykłym plikiem"):
        read_tape(tmp_path, NOW)


def test_calendar_from_the_repository() -> None:
    now = 1_798_156_800_000  # 25.12.2026
    kind, at = next_macro(now) or ("", 0)
    assert kind in {"CPI", "FOMC"}
    assert now < at < now + 45 * 24 * HOUR_MS
    assert next_macro(4_000_000_000_000) is None
