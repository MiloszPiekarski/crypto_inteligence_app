"""Mapa powiązań (G10a `events-verifier`, E10a-4): konfiguracja zgodna z uniwersum, waga
aktywa = maksimum dróg, kategoria „cały rynek”, aktywa wskazane wprost."""

from __future__ import annotations

import pytest

from goatcash.events.api import parse_exposure, universe_exposure

U = ("BTC", "ETH", "SOL")


def test_production_config_matches_universe() -> None:
    m = universe_exposure()
    assert len(m.universe) == 20
    assert m.exposure(entities=["Ethereum Foundation"]) == {"ETH": 1.0}
    market = m.exposure(categories=["stablecoin_issuer"])
    assert set(market) == set(m.universe)
    assert set(market.values()) == {0.6}


def test_max_of_paths_not_sum() -> None:
    m = parse_exposure({"categories": {"etf_issuer": {"BTC": 0.8}, "regulator_us": {"*": 0.5}}}, U)
    got = m.exposure(categories=["etf_issuer", "regulator_us"])
    assert got == {"BTC": 0.8, "ETH": 0.5, "SOL": 0.5}


def test_explicit_assets_weight_one_and_unknown_ignored() -> None:
    m = parse_exposure({"categories": {"layer1_outage": {}}}, U)
    assert m.exposure(categories=["layer1_outage", "nieznana"], assets=["SOL", "XYZ"]) == {
        "SOL": 1.0
    }


@pytest.mark.parametrize(
    ("doc", "error"),
    [
        ({"entities": {"X": {"DOGE": 1.0}}}, "spoza uniwersum"),
        ({"entities": {"X": {"BTC": 1.5}}}, "poza"),
        ({"categories": {"c": {"BTC": 0}}}, "poza"),
    ],
)
def test_bad_config_rejected(doc: dict[str, object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        parse_exposure(doc, U)
