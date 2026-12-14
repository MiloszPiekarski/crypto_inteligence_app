# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
"""Model sygnałów (E19a, pkt 2–4; testy.md 3b, G19a): kalibracja, artefakt bez pickle,
sygnał i szum, brak zaglądania w przyszłość (cechy przekrojowe i walk-forward), katalog typów."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sklearn.isotonic import IsotonicRegression

from goatcash.signals.api import (
    EXTRA,
    RANK_COLS,
    ArtifactError,
    Backtest,
    Status,
    calibrate,
    cross_section,
    fit,
    load_model,
    load_types,
    parse,
    reasons,
    save_model,
    status,
    walk_forward,
)

DAY = 86_400_000
HOUR = 3_600_000


@settings(max_examples=60, deadline=None)
@given(
    raw=st.lists(st.floats(0, 1), min_size=5, max_size=80),
    y=st.lists(st.integers(0, 1), min_size=5, max_size=80),
    probe=st.lists(st.floats(-0.5, 1.5), min_size=1, max_size=30),
)
def test_calibration_equals_sklearn_isotonic(
    raw: list[float], y: list[int], probe: list[float]
) -> None:
    """Artefakt trzyma progi izotoniczne; interpolacja daje to samo co `IsotonicRegression`."""
    n = min(len(raw), len(y))
    x_arr, y_arr = np.asarray(raw[:n]), np.asarray(y[:n], dtype=np.float64)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(x_arr, y_arr)
    mine = calibrate(
        np.asarray(probe), np.asarray(iso.X_thresholds_), np.asarray(iso.y_thresholds_)
    )
    np.testing.assert_allclose(mine, iso.predict(np.asarray(probe)), atol=1e-12)


def _panel(n_times: int, n_pairs: int, seed: int, *, edge: float) -> dict[str, Any]:
    """Panel (czas × para) z cechą `x0`, która przy `edge` > 0 przesuwa szansę celu."""
    rng = np.random.default_rng(seed)
    as_of = np.repeat(np.arange(n_times, dtype=np.int64) * 4 * HOUR + 1_690_000_000_000, n_pairs)
    as_of -= as_of % HOUR
    x = rng.normal(size=(as_of.shape[0], 4))
    p = 1 / (1 + np.exp(-edge * x[:, 0]))
    y = (rng.random(as_of.shape[0]) < p).astype(np.int8)
    known = as_of + DAY
    valid = np.ones(as_of.shape[0], dtype=bool)
    return {"x": x, "y": y, "as_of": as_of, "known": known, "valid": valid}


def test_signal_and_noise_through_walk_forward() -> None:
    """Seria z wbudowaną przewagą: sygnały ≥ 0,60 trafiają ≥ 60%; czysty szum: < 1% kandydatów
    z pewnością ≥ 0,60 (kalibracja nie wymyśla przewagi)."""
    first = 1_690_000_000_000 + 200 * DAY
    sig = _panel(2400, 20, 1, edge=2.5)
    p = walk_forward(
        sig["x"], sig["y"], sig["as_of"], sig["known"], sig["valid"],
        first_fold_ms=first, min_train=5000, threads=2,
    )  # fmt: skip
    ok = np.isfinite(p)
    chosen = ok & (p >= 0.6)
    assert chosen.sum() > 100
    assert sig["y"][chosen].mean() >= 0.6
    noise = _panel(2400, 20, 2, edge=0.0)
    q = walk_forward(
        noise["x"], noise["y"], noise["as_of"], noise["known"], noise["valid"],
        first_fold_ms=first, min_train=5000, threads=2,
    )  # fmt: skip
    ok = np.isfinite(q)
    assert ok.sum() > 1000
    assert (q[ok] >= 0.6).mean() < 0.01


def test_walk_forward_does_not_see_later_labels_or_rows() -> None:
    """Zmiana etykiet i cech po początku foldu (i etykiet znanych w embargu) nie zmienia
    prognoz tego foldu bit w bit."""
    first = 1_690_000_000_000 + 200 * DAY
    d = _panel(1800, 10, 3, edge=1.5)
    p = walk_forward(
        d["x"], d["y"], d["as_of"], d["known"], d["valid"],
        first_fold_ms=first, min_train=3000, threads=1,
    )  # fmt: skip
    fold_end = first + 91 * DAY
    later = d["known"] + DAY > first  # etykiety niedostępne dla pierwszego foldu
    y2, x2 = d["y"].copy(), d["x"].copy()
    y2[later] = 1 - y2[later]
    x2[d["as_of"] >= fold_end] += 5.0
    q = walk_forward(
        x2, y2, d["as_of"], d["known"], d["valid"], first_fold_ms=first, min_train=3000, threads=1
    )
    in_fold = (d["as_of"] >= first) & (d["as_of"] < fold_end)
    assert np.isfinite(p[in_fold]).all()
    np.testing.assert_array_equal(p[in_fold], q[in_fold])


def test_cross_section_uses_only_rows_of_the_same_moment() -> None:
    rng = np.random.default_rng(7)
    names = (*RANK_COLS, "other")
    as_of = np.repeat(np.array([0, HOUR, 2 * HOUR], dtype=np.int64), 5)
    pair_idx = np.tile(np.arange(5, dtype=np.int64), 3)
    x = rng.normal(size=(15, len(names)))
    full, out_names = cross_section(as_of, pair_idx, x, names, 0)
    assert out_names == (*names, *EXTRA)
    x2 = x.copy()
    x2[as_of == 2 * HOUR] *= 100  # „przyszłość” względem 0 i 1 h
    full2, _ = cross_section(as_of, pair_idx, x2, names, 0)
    early = as_of < 2 * HOUR
    np.testing.assert_array_equal(full[early], full2[early])
    # ranga: najmniejsza wartość = 1/5, największa = 1; BTC (para 0) jako kontekst każdego wiersza
    first = full[:5, len(names)]
    assert sorted(first.tolist()) == pytest.approx([0.2, 0.4, 0.6, 0.8, 1.0])
    btc_ret = full[:5, len(names) + len(RANK_COLS)]
    assert (btc_ret == x[0, 0]).all()


def test_artifact_roundtrip_and_integrity(tmp_path: Path) -> None:
    d = _panel(800, 10, 5, edge=2.0)
    names = ("a", "b", "c", "d")
    model = fit(d["x"], d["y"], d["as_of"], d["known"], d["valid"], feature_names=names, threads=1)
    sha = save_model(model, tmp_path / "m", meta={"type": "H24_k1"})
    loaded = load_model(tmp_path / "m", expected_sha256=sha)
    assert loaded.feature_names == names
    np.testing.assert_array_equal(model.predict(d["x"][:200]), loaded.predict(d["x"][:200]))
    assert not list((tmp_path / "m").glob("*.pkl"))
    with pytest.raises(ArtifactError, match="przypięty"):
        load_model(tmp_path / "m", expected_sha256="0" * 64)
    cal = tmp_path / "m" / "calibration.json"
    data = json.loads(cal.read_text())
    data["y"][-1] = 1.0 if data["y"][-1] != 1.0 else 0.99
    cal.write_text(json.dumps(data))
    with pytest.raises(ArtifactError, match=r"calibration\.json"):
        load_model(tmp_path / "m")


def test_types_from_s0_are_all_disabled() -> None:
    """Stan po S0: każdy typ `wyłączony` (status w pliku = wynik strażnika), bez modeli."""
    cfg = load_types()
    assert len(cfg.types) == 12
    assert cfg.enabled == ()
    assert all(t.status is Status.DISABLED and t.model is None for t in cfg.types)


def _doc(**override: Any) -> dict[str, Any]:
    t = {
        "key": "H24_k1",
        "side": "long",
        "hours": 24,
        "k": 1.0,
        "walk_forward": {"n": 200, "hit_rate": 0.62, "mean_net": 0.01, "months": 10,
                         "months_positive": 7, "mean_p": 0.64},
        "status": "testowy",
        "model": {"artifact_id": "H24_k1_long_x", "manifest_sha256": "a" * 64},
    }  # fmt: skip
    t.update(override)
    period = {"from": "2024-01-01", "to": "2026-12-04"}
    return {"version": "t", "source": "t", "period": period, "types": [t]}


def test_types_status_cannot_be_switched_by_hand() -> None:
    assert parse(_doc()).enabled[0].status is Status.TEST
    with pytest.raises(ValueError, match="wynik strażnika"):
        parse(_doc(status="potwierdzony"))
    weak = {"n": 200, "hit_rate": 0.5, "mean_net": 0.01, "months": 10, "months_positive": 7}
    with pytest.raises(ValueError, match="wynik strażnika"):
        parse(_doc(walk_forward=weak))  # trafność < 55%: tylko „wyłączony”
    with pytest.raises(ValueError, match="bez przypiętego modelu"):
        parse(_doc(model=None))
    with pytest.raises(ValueError, match="64 znaki"):
        parse(_doc(model={"artifact_id": "x", "manifest_sha256": "zz"}))
    with pytest.raises(ValueError, match="key"):
        parse(_doc(key="H48_k1"))


def test_derivative_features_are_point_in_time(tmp_path: Path) -> None:
    """OI z chwili ts jest dostępne od ts + 1 h (opóźnienie publikacji); zmiana wartości po
    chwili wiersza nie zmienia jego cech."""
    import polars as pl  # noqa: PLC0415

    from goatcash.signals._impl.report import derivative_features  # noqa: PLC0415

    t0 = 1_700_000_000_000 // (4 * HOUR) * (4 * HOUR)
    raw = [(kind, t0 + i * 4 * HOUR, 100.0 + i) for i in range(60) for kind in ("oi", "ls", "fr")]

    def frame(cut: int | None) -> pl.DataFrame:
        return pl.DataFrame(
            {
                "base": ["BTC"] * len(raw),
                "kind": [k for k, _, _ in raw],
                "ts": [t for _, t, _ in raw],
                "value": [1e9 if cut is not None and t > cut else v for _, t, v in raw],
            }
        )

    path = tmp_path / "d.parquet"
    frame(None).write_parquet(path)
    as_of = np.array([t0 + 50 * 4 * HOUR, t0 + 50 * 4 * HOUR + HOUR], dtype=np.int64)
    x, names = derivative_features(path, ["BTC/USDT"], np.zeros(2, dtype=np.int64), as_of)
    i = names.index("oi_chg_4h")
    # w chwili ts punkt 50 jeszcze niedostępny (dopiero od ts + 1 h): zmiana 48 → 49
    assert x[0, i] == pytest.approx(np.log(149) - np.log(148))
    assert x[1, i] == pytest.approx(np.log(150) - np.log(149))
    frame(t0 + 50 * 4 * HOUR).write_parquet(path)  # zmiana wartości po chwili wierszy
    x2, _ = derivative_features(path, ["BTC/USDT"], np.zeros(2, dtype=np.int64), as_of)
    np.testing.assert_array_equal(x, x2)


def test_report_policy_matches_live_selection() -> None:
    """Audyt 13.12.2026, ustalenie 10: walk-forward liczy sygnały jak worker (jedna transakcja
    na parę do wyjścia, najwyżej 3 naraz, pierwszeństwo wyższej pewności)."""
    from goatcash.signals._impl.report import policy_mask  # noqa: PLC0415

    as_of = np.array([0, 0, 0, 0, 0, HOUR, HOUR, 5 * HOUR], dtype=np.int64)
    pair = np.array([0, 1, 2, 3, 4, 0, 4, 0], dtype=np.int64)
    p = np.array([0.9, 0.8, 0.7, 0.65, 0.5, 0.95, 0.99, 0.61])
    exit_ms = np.array([5 * HOUR, 2 * HOUR, 9 * HOUR, 9 * HOUR, 0, 9, 9 * HOUR, 9 * HOUR])
    chosen = policy_mask(p, pair, as_of, exit_ms, 0.6)
    # t=0: trzy najpewniejsze (pary 0, 1, 2); para 3 poza limitem; para 4 poniżej progu
    # t=1 h: para 0 zajęta, limit 3 pełny (para 1 wychodzi dopiero w 2 h)
    # t=5 h: para 0 wyszła w 5 h, para 1 w 2 h: wolne miejsce
    assert chosen.tolist() == [True, True, True, False, False, False, False, True]


def test_reasons_match_status_on_every_boundary() -> None:
    """Audyt W1: powody wyłączenia = te same progi co strażnik (pusta krotka ⇔ nie wyłączony)."""
    base = {"n": 30, "hit_rate": 0.6, "mean_net": 1e-6, "months": 6, "months_positive": 4,
            "mean_p": 0.64}  # fmt: skip
    cases = [
        ({}, ()),
        ({"n": 29}, ("za_malo_sygnalow",)),
        ({"months": 5, "months_positive": 3}, ("za_malo_miesiecy",)),
        ({"months_positive": 3}, ("za_malo_miesiecy_z_zyskiem",)),
        ({"hit_rate": 0.59}, ("trafnosc_ponizej_progu",)),
        ({"mean_p": 0.66}, ("pewnosc_zawyzona",)),
        ({"mean_net": 0.0}, ("wynik_niedodatni",)),
        ({"n": 13, "hit_rate": 0.846, "mean_p": 0.95, "months": 4, "months_positive": 3},
         ("za_malo_sygnalow", "za_malo_miesiecy", "pewnosc_zawyzona")),
    ]  # fmt: skip
    for override, want in cases:
        wf = Backtest(**(base | override))  # type: ignore[arg-type]
        assert reasons(wf) == want, override
        assert (status(wf, []) is Status.DISABLED) == bool(want), override


def test_types_json_equals_production_policy_report() -> None:
    """Audyt 14.12.2026, B1: liczby typów na stronie = raport `python -m goatcash.signals
    report` z polityką z produkcji zapisany w repo, nie wklejone z innego przebiegu."""
    root = Path(__file__).resolve().parents[4] / "docs/praca/raport-sygnaly/polityka"
    doc = json.loads((root / "wyniki.json").read_text("utf-8"))
    results = doc["results"]
    cfg = load_types()
    period = (date.fromisoformat(doc["period"]["from"]), date.fromisoformat(doc["period"]["to"]))
    assert (cfg.period_from, cfg.period_to) == period
    assert cfg.period_from == date(2024, 1, 1)  # pierwszy fold walk-forward
    assert len(cfg.types) == len(results)
    for t in cfg.types:
        r = results[f"{t.key}_{t.side}"]["thresholds"]["0.6"]
        wf = t.walk_forward
        assert wf.n == r["n"], t.key
        assert wf.hit_rate == pytest.approx(r["hit"], abs=1e-6)
        assert wf.mean_net == pytest.approx(r["mean_net"], abs=1e-8)
        assert (wf.months, wf.months_positive) == (r["months"], r["months_pos"])
        assert wf.mean_p == pytest.approx(r["mean_p"], abs=1e-6)
