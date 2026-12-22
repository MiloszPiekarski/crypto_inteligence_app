"""Endpoint ścieżek przyszłości (E19b, S3): kształt odpowiedzi, za mało historii, walidacja."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from api_data import NAMES, QUOTE, _series  # pyright: ignore[reportPrivateUsage]
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS, InMemoryReader, asset_public_id
from goatcash.signals.api import PATH_LEVELS, TOUCH_GRID, load_regime_check

T0 = 1_760_000_000_000 // HOUR_MS * HOUR_MS


def _client() -> TestClient:
    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    refs = _series("BTC", start, 45 * 24, rng) + _series("ETH", start, 10 * 24, rng)
    reader = InMemoryReader(QUOTE, NAMES, refs, {})
    return TestClient(create_app(reader))


def _get(client: TestClient, url: str, **params: Any) -> tuple[int, Any]:
    r = cast(Response, client.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]
    return r.status_code, r.json()


def test_future_endpoint() -> None:
    client = _client()
    code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon="7d")
    assert code == 200
    assert body["horizon_hours"] == 168
    assert body["step_hours"] == 4
    assert len(body["steps"]) == 43
    assert len(body["paths"]) == 100
    assert [q["p"] for q in body["quantiles"]] == list(PATH_LEVELS)
    assert [t["move"] for t in body["touch"]] == list(TOUCH_GRID)
    assert "nie prognoza kierunku" in body["note"]
    assert body["disclaimer"]
    code, _ = _get(client, f"/v1/assets/{asset_public_id('ETH')}/future")
    assert code == 404  # 10 dni historii: za mało
    code, _ = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon="2d")
    assert code == 422


def test_future_check_equals_measured_report() -> None:
    """Audyt W2, recenzja S24 i S27c: liczby „sprawdzone na danych” przy wykresie = wynik pomiaru
    po rekalibracji zapisany w repo (`docs/praca/raport-sygnaly-s27c/ocena_sciezek2.json`),
    przeliczony skryptem `ml/sygnaly/s27c_sprawdzenie.py`, nie wpisany ręcznie."""
    import importlib.util  # noqa: PLC0415

    root = Path(__file__).resolve().parents[4]
    spec = importlib.util.spec_from_file_location(
        "s27c_sprawdzenie", root / "ml/sygnaly/s27c_sprawdzenie.py"
    )
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ev = json.loads(
        (root / "docs/praca/raport-sygnaly-s27c/ocena_sciezek2.json").read_text("utf-8")
    )
    client = _client()
    for horizon, hours in (("24h", "24"), ("7d", "168")):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        want = mod.checked(ev, hours)
        c = body["checked"]
        for k in ("cases", "pairs", "coverage_90", "coverage_50", "touch_mean_abs_error",
                  "down_underestimate_max", "up_underestimate_max", "rare_predicted",
                  "rare_realized"):  # fmt: skip
            assert c[k] == want[k], k
        assert (c["period_from"], c["period_to"]) == (want["period"]["from"], want["period"]["to"])
        # przed rekalibracją pasmo 90% obejmowało 87% / 85%; po: w ±3 pkt od obietnicy
        assert abs(c["coverage_90"] - 0.9) <= 0.03
        assert body["recalibrated"] is True


def _shown(c: dict[str, Any]) -> dict[str, dict[str, Any]]:
    kinds = (
        ("bands", "dwustronne"), ("floors", "nie_ponizej"), ("ceilings", "nie_powyzej"),
        ("touch_floors", "nie_dotknie_ponizej"), ("touch_ceilings", "nie_dotknie_powyzej"),
    )  # fmt: skip
    return {f"{k}_{b['level']}": b for kind, k in kinds for b in c[kind]}


def _rule(level: float, e: dict[str, Any]) -> bool:
    # reguła S27 liczona niezależnie od kodu (`reliable`): całość, lata, przedział
    return (
        round(level - e["coverage"], 9) <= 0.01
        and round(level - min(e["by_year"].values()), 9) <= 0.05
        and round(level - e["ci_low"], 9) <= 0.02
    )


def test_confident_forecast_equals_walk_forward_report() -> None:
    """S8 i S10 (recenzja S10a): pokazane prognozy w API = te, które w sprawdzeniu walk-forward
    zapisanym w repo trzymały pewność w bieżącym koszyku wahań; pokrycie, najgorszy rok i liczba
    miesięcy z raportu; pozostałe policzone w `omitted`; 30 dni w tym samym koszyku."""
    raw = json.loads(
        (
            Path(__file__).resolve().parents[4] / "docs/praca/raport-sygnaly/pasma-conformal.json"
        ).read_text("utf-8")
    )
    client = _client()
    for horizon, hours in (("24h", "24h"), ("7d", "168h")):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        c = body["confident"]
        regime = c["volatility_regime"]
        assert regime in ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie")
        for part, key in ((c, hours), (c["month"], "720h")):
            wf = raw[key]["walk_forward"][regime]
            shown = _shown(part)
            for k, e in wf.items():
                level = float(k.rsplit("_", 1)[1])
                assert (k in shown) == _rule(level, e), (key, k)
                if k in shown:
                    b = shown[k]
                    assert b["measured"] == e["coverage"]
                    assert b["worst_year"] == min(e["by_year"].values())
                    assert b["months"] == e["months"]
            assert part["omitted"] == 11 - len(shown)
            if key == "720h":
                assert part["months"] == max(e["months"] for e in wf.values())
        for b in c["bands"]:
            assert b["low"] < body["price"] < b["high"]
        for b in c["floors"] + c["touch_floors"]:
            assert b["low"] < body["price"]
        for b in c["ceilings"] + c["touch_ceilings"]:
            assert body["price"] < b["high"]
    # 30 dni: w żadnym koszyku nic nie przechodzi reguły (raport S10a)
    for regime in ("bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"):
        wm = raw["720h"]["walk_forward"][regime]
        assert not any(_rule(float(k.rsplit("_", 1)[1]), e) for k, e in wm.items())


class _BrokenFunding:
    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        raise RuntimeError("baza niedostępna")


def _funding_rows(last: int) -> dict[tuple[str, str, str], list[tuple[int, float]]]:
    """100 dni rozliczeń co 8 h dla 8 par (kalibracja na żywo) i BTC ze stawką niską na końcu."""
    import numpy as np  # noqa: PLC0415

    rng = np.random.default_rng(4)
    out: dict[tuple[str, str, str], list[tuple[int, float]]] = {}
    for k, base in enumerate(["BTC", "P1", "P2", "P3", "P4", "P5", "P6", "P7"]):
        ts = [last - i * 8 * HOUR_MS for i in range(300)][::-1]
        kind = rng.choice(3, len(ts), p=[0.2, 0.35, 0.45])
        rates = [
            float(rng.uniform(-2e-4, -1e-6))
            if c == 0
            else 1e-4
            if c == 2
            else float(rng.uniform(1e-6, 9.9e-5))
            for c in kind
        ]
        if k == 0:
            rates[-1], rates[-2] = 5e-5, 1e-4
        out[(base, QUOTE, "bybit")] = list(zip(ts, rates, strict=True))
    return out


def test_future_funding_forecast() -> None:
    """S10b: pole `funding` = prognoza usługi z kalibracją na żywo (ta sama procedura co test),
    z czytnika rozliczeń i zegara aplikacji; null bez czytnika, po minięciu rozliczenia i przy
    błędzie odczytu (wykres działa)."""
    from datetime import UTC, datetime  # noqa: PLC0415

    from goatcash.signals.api import (  # noqa: PLC0415
        FundingService,
        InMemoryFundingReader,
        load_funding,
    )

    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    refs = _series("BTC", start, 45 * 24, rng)
    last = T0 - T0 % (8 * HOUR_MS)
    rows = _funding_rows(last)
    now = datetime.fromtimestamp((last + HOUR_MS) / 1000, UTC)
    url = f"/v1/assets/{asset_public_id('BTC')}/future"

    def client(funding: Any, at: datetime = now) -> TestClient:
        reader = InMemoryReader(QUOTE, NAMES, refs, {})
        return TestClient(create_app(reader, funding_reader=funding, clock=lambda: at))

    code, body = _get(client(InMemoryFundingReader(rows)), url)
    assert code == 200
    f = body["funding"]
    want = FundingService(InMemoryFundingReader(rows), load_funding(), QUOTE).forecast(
        "BTC", last + HOUR_MS
    )
    assert want is not None
    assert f is not None
    assert f["regime"] == "niski"
    assert f["last_rate"] == 5e-5
    assert f["interval_hours"] == 8
    assert f["next_at"].startswith(
        datetime.fromtimestamp((last + 8 * HOUR_MS) / 1000, UTC).strftime("%Y-%m-%dT%H:%M")
    )
    assert [(b["level"], b["low"], b["high"]) for b in f["bands"]] == [
        (b.level, b.low, b.high) for b in want.bands
    ]
    assert f["bands"]
    assert (f["sign"] is None) == (want.sign is None)
    assert f["sign_omitted"] == want.sign_omitted
    assert f["omitted"] == want.omitted
    # bez czytnika, rozliczenie minęło, błąd bazy: null, a wykres nadal działa
    assert _get(client(None), url)[1]["funding"] is None
    late = datetime.fromtimestamp((last + 8 * HOUR_MS + 60_000) / 1000, UTC)
    assert _get(client(InMemoryFundingReader(rows), late), url)[1]["funding"] is None
    code, body = _get(client(_BrokenFunding()), url)
    assert code == 200
    assert body["funding"] is None


def test_confident_forecast_on_fomc_day_uses_macro_filter() -> None:
    """Krok S13 (decyzja S31, recenzja S13): ostatnia świeca 6 h przed decyzją Fed (29.10.2025,
    18:00 UTC): 24 h i 7 dni pokazują tylko prognozy, które przechodzą regułę S27 w swoim
    koszyku i w dni z publikacją w tym samym koszyku (pomiar z raportu S13), z pokryciem
    i najgorszym rokiem z dni z publikacją; `macro_event` = FOMC."""
    root = Path(__file__).resolve().parents[4]
    raw = json.loads((root / "docs/praca/raport-sygnaly/pasma-conformal.json").read_text("utf-8"))
    s13 = json.loads((root / "docs/praca/raport-sygnaly-s13/przyczyny-s13.json").read_text("utf-8"))
    fomc = 1_761_760_800_000  # 2025-10-29T18:00:00Z
    end = fomc - 6 * HOUR_MS
    rng = random.Random(7)
    refs = _series("BTC", end - 45 * 24 * HOUR_MS, 45 * 24, rng)
    client = TestClient(create_app(InMemoryReader(QUOTE, NAMES, refs, {})))
    for horizon, hours in (("24h", "24h"), ("7d", "168h")):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        c = body["confident"]
        assert c["macro_event"] == {"kind": "FOMC", "at": "2025-10-29T18:00:00Z"}
        assert c["macro_unknown"] is False
        regime = c["volatility_regime"]
        wf = raw[hours]["walk_forward"][regime]
        event = s13["makro"]["pasma"][hours]["by_bucket"][regime]
        shown = _shown(c)
        hidden_by_event = 0
        for k, e in wf.items():
            level = float(k.rsplit("_", 1)[1])
            me: dict[str, Any] | None = event.get(k, {}).get("z_publikacja")
            ok = _rule(level, e) and me is not None and _rule(level, me)
            hidden_by_event += _rule(level, e) and not ok
            assert (k in shown) == ok, (hours, k)
            if ok:
                assert me is not None
                assert shown[k]["measured"] == me["coverage"]
                assert shown[k]["worst_year"] == min(me["by_year"].values())
        assert c["omitted"] == 11 - len(shown)
        assert c["macro_omitted"] == hidden_by_event


def test_macro_config_equals_s13_report() -> None:
    """Pomiar dni z publikacją w konfiguracji pakietu (24 h i 7 dni, każdy koszyk) = wynik
    skryptu S13 zapisany w repo."""
    from importlib.resources import files  # noqa: PLC0415

    root = Path(__file__).resolve().parents[4]
    s13 = json.loads((root / "docs/praca/raport-sygnaly-s13/przyczyny-s13.json").read_text("utf-8"))
    cfg = json.loads(files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8"))
    for hours in ("24", "168"):
        got = cfg["horizons"][hours]["macro"]["by_bucket"]
        want = s13["makro"]["pasma"][f"{hours}h"]["by_bucket"]
        assert set(got) == set(want)
        for regime, per in want.items():
            assert got[regime]["walk_forward"] == {
                k: v["z_publikacja"] for k, v in per.items() if "z_publikacja" in v
            }


def test_live_guard_hides_forecast_and_shows_live_results() -> None:
    """S14 (decyzja S32): prognoza wyłączona przez strażnika dziennika znika z odpowiedzi
    (`live_omitted`, część `omitted`), pozostałe niosą wynik na żywo z 90 dni; bez dziennika
    pola na żywo są puste (null)."""
    from goatcash.signals.api import InMemorySignalStore, LiveStat  # noqa: PLC0415

    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    refs = _series("BTC", start, 45 * 24, rng) + _series("ETH", start, 10 * 24, rng)
    plain = TestClient(create_app(InMemoryReader(QUOTE, NAMES, refs, {})))
    _, before = _get(plain, f"/v1/assets/{asset_public_id('BTC')}/future")
    c0 = before["confident"]
    shown = _shown(c0)
    assert shown, "test potrzebuje choć jednej pokazanej prognozy"
    hidden, kept = sorted(shown)[0], sorted(shown)[1:]
    assert all(b["live_cases"] is None for b in shown.values())
    sig = InMemorySignalStore()
    sig.guard = {
        (24, hidden): LiveStat(
            cases=300, hits=240, days=80, first_ms=T0 - 90 * 86_400_000, off=True
        ),
        **{(24, k): LiveStat(cases=200, hits=185, days=70, first_ms=T0, off=False) for k in kept},
        (168, hidden): LiveStat(cases=10, hits=1, days=3, first_ms=T0, off=True),  # inny horyzont
    }
    client = TestClient(create_app(InMemoryReader(QUOTE, NAMES, refs, {}), signal_reader=sig))
    code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future")
    assert code == 200
    c = body["confident"]
    now = _shown(c)
    assert set(now) == set(kept)
    assert c["live_omitted"] == 1
    assert c["omitted"] == c0["omitted"] + 1
    for k in kept:
        assert (now[k]["live_cases"], now[k]["live_hits"], now[k]["live_days"]) == (200, 185, 70)
        assert now[k]["low"] == shown[k]["low"]
        assert now[k]["high"] == shown[k]["high"]


class _BrokenGuard:
    """Czytnik sygnałów, którego stan strażnika prognoz nie da się odczytać (baza)."""

    calls = 0

    def forecast_guard(self) -> dict[Any, Any]:
        _BrokenGuard.calls += 1
        raise RuntimeError("baza niedostępna")


def test_unreadable_live_guard_hides_confident_forecasts() -> None:
    """Recenzja S14, W1: bez stanu strażnika (błąd odczytu, nic w pamięci) API nie pokazuje
    żadnej prognozy z pewnością, bo mogłaby to być prognoza wyłączona; flaga mówi dlaczego,
    a kolejne żądania nie pytają bazy przez minutę."""
    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    refs = _series("BTC", start, 45 * 24, rng) + _series("ETH", start, 10 * 24, rng)
    plain = TestClient(create_app(InMemoryReader(QUOTE, NAMES, refs, {})))
    _, before = _get(plain, f"/v1/assets/{asset_public_id('BTC')}/future")
    shown = len(_shown(before["confident"]))
    assert shown > 0
    assert before["confident"]["live_unavailable"] is False
    app = create_app(
        InMemoryReader(QUOTE, NAMES, refs, {}), signal_reader=cast(Any, _BrokenGuard())
    )
    client = TestClient(app)
    _BrokenGuard.calls = 0
    for _ in range(3):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future")
        assert code == 200
        c = body["confident"]
        assert c["live_unavailable"] is True
        assert _shown(c) == {}
        assert c["omitted"] == before["confident"]["omitted"] + shown
    assert _BrokenGuard.calls == 1


def test_ledger_records_equal_api_response() -> None:
    """Recenzja S14, D6: zapisy dziennika z godziny decyzji = prognozy z odpowiedzi API
    (`GET /assets/{id}/future`, 24 h i 7 dni, z sekcją 30 dni) dla tych samych świec,
    porównane z JSON-em odpowiedzi, a nie przez wspólne funkcje."""
    from goatcash.signals.api import (  # noqa: PLC0415
        Bar,
        ForecastJob,
        InMemoryForecastStore,
        InMemorySignalStore,
    )

    made = 1_760_011_200_000  # 2025-10-09 12:00 UTC, siatka 6 h
    rng = random.Random(5)
    refs = _series("BTC", made - 45 * 24 * HOUR_MS, 45 * 24, rng)
    client = TestClient(create_app(InMemoryReader(QUOTE, NAMES, refs, {})))
    bars = [Bar(r.ts_ms, float(r.open), float(r.high), float(r.low), float(r.close)) for r in refs]
    ledger = InMemoryForecastStore()
    job = ForecastJob(ledger, InMemorySignalStore({("BTC", QUOTE): bars}), ["BTC"], quote=QUOTE)
    job.run(made + 5 * 60_000)
    got = {(s.record.horizon_h, s.record.key): (s.record.low, s.record.high) for s in ledger.rows}
    want: dict[tuple[int, str], tuple[float | None, float | None]] = {}
    for horizon, hours in (("24h", 24), ("7d", 168)):
        code, body = _get(client, f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon)
        assert code == 200
        c = body["confident"]
        parts = [(hours, c)] + ([(720, c["month"])] if hours == 24 and c["month"] else [])
        for h, part in parts:
            for k, b in _shown(part).items():
                want[(h, k)] = (b["low"], b["high"])
    assert want
    assert got == want


def _load_script(name: str) -> Any:
    import importlib.util  # noqa: PLC0415

    root = Path(__file__).resolve().parents[4]
    spec = importlib.util.spec_from_file_location(name, root / f"ml/sygnaly/{name}.py")
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_regime_check_equals_measured_report() -> None:
    """S27e: wynik w stanach rynku w konfiguracji = pomiar na etykietach z walk-forward
    (`docs/praca/raport-sygnaly-s27e/ocena_stany.json`) przeliczony skryptem, nie ręcznie;
    `reliable` tylko przy pokryciu w ±3 pkt i błędzie szans ≤ 3 pkt."""
    mod = _load_script("s27e_sprawdzenie")
    root = Path(__file__).resolve().parents[4]
    ev = json.loads((root / "docs/praca/raport-sygnaly-s27e/ocena_stany.json").read_text("utf-8"))
    # recenzja 21.12.2026, K2: także etykiety produkcyjnego HMM, gorszy z dwóch pomiarów
    prod = json.loads(
        (root / "docs/praca/raport-sygnaly-s27e/ocena_stany_prod.json").read_text("utf-8")
    )
    for hours in (24, 168):
        want = mod.by_regime(ev, str(hours), prod)
        for regime, cell in want.items():
            got = load_regime_check(hours, regime)
            assert got is not None
            assert (got.days, got.coverage_90, got.touch_max_abs_error, got.reliable) == (
                cell["days"], cell["coverage_90"], cell["touch_max_abs_error"], cell["reliable"]
            )  # fmt: skip
            assert got.reliable == (
                abs(got.coverage_90 - 0.9) <= 0.03 and got.touch_max_abs_error <= 0.03
            )
    # stany, w których test liczb nie potwierdził: trend wzrostowy, wysoka zmienność, kryzys
    # i (na etykietach produkcji, K2) rynek boczny
    for hours in (24, 168):
        for regime in ("trend_up", "high_volatility", "crisis", "range"):
            got = load_regime_check(hours, regime)
            assert got is not None
            assert not got.reliable
    assert load_regime_check(24, None) is None
    assert load_regime_check(24, "nieznany") is None


@dataclass
class _Agent:
    name: str


@dataclass
class _Evidence:
    agent: _Agent
    status: str
    as_of: datetime
    regime_view: str | None


class _Analysis:
    def __init__(self, evidence: list[_Evidence]) -> None:
        self.evidence = evidence

    def latest_evidence(self, asset: str, horizon: str | None) -> list[_Evidence]:
        return self.evidence if asset == "BTC" and horizon == "1d" else []


def test_future_regime_check_from_fresh_regime_evidence() -> None:
    rng = random.Random(5)
    start = T0 - 45 * 24 * HOUR_MS
    reader = InMemoryReader(QUOTE, NAMES, _series("BTC", start, 45 * 24, rng), {})
    now = datetime(2026, 12, 21, 12, tzinfo=UTC)

    def body(evidence: list[_Evidence], horizon: str = "7d") -> Any:
        app = create_app(reader, analysis_reader=cast(Any, _Analysis(evidence)), clock=lambda: now)
        code, b = _get(
            TestClient(app), f"/v1/assets/{asset_public_id('BTC')}/future", horizon=horizon
        )
        assert code == 200
        return b["regime_check"]

    fresh = _Evidence(_Agent("regime"), "active", now - timedelta(hours=1), "trend_up")
    rc = body([fresh])
    assert rc["regime"] == "trend_up"
    assert rc["reliable"] is False
    assert rc["coverage_90"] == load_regime_check(168, "trend_up").coverage_90  # type: ignore[union-attr]
    calm = _Evidence(_Agent("regime"), "active", now - timedelta(hours=1), "trend_down")
    assert body([calm])["reliable"] is True
    # recenzja W4: bez świeżej oceny stanu nie „wynik ogólny”, tylko stan nieznany i bez szans
    unknown = {"regime": None, "days": None, "coverage_90": None, "touch_max_abs_error": None,
               "reliable": False}  # fmt: skip
    stale = _Evidence(_Agent("regime"), "active", now - timedelta(hours=3), "trend_up")
    assert body([stale]) == unknown
    other = _Evidence(_Agent("risk"), "active", now - timedelta(hours=1), None)
    assert body([other]) == unknown
