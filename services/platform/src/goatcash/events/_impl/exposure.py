"""Mapa powiązań (graf ekspozycji, E10a-4; roadmapa E10a pkt 4): podmiot zdarzenia → aktywa
uniwersum z wagą wpływu.

Źródła wag (`config/exposure.yaml`): bezpośredni podmiot (`entities`, np. fundacja sieci →
jej token, waga 1) i kategoria podmiotu (`categories`, np. emitent stablecoina → cały rynek
`*`). Aktywa wskazane wprost w zdarzeniu (np. token sieci przy jej awarii) mają wagę 1.
Waga aktywa to maksimum wag ze wszystkich dróg (nie suma: dwie drogi do tego samego aktywa
nie podwajają wpływu). Konfiguracja z aktywem spoza uniwersum albo wagą spoza [0, 1] to błąd
wczytania.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, cast

import yaml

ALL = "*"


@dataclass(frozen=True, slots=True)
class ExposureMap:
    universe: tuple[str, ...]
    categories: Mapping[str, Mapping[str, float]]
    entities: Mapping[str, Mapping[str, float]]

    def exposure(
        self,
        *,
        entities: Iterable[str] = (),
        categories: Iterable[str] = (),
        assets: Iterable[str] = (),
    ) -> dict[str, float]:
        """Aktywa z wagą wpływu (>0), od największej wagi (remis: kolejność uniwersum)."""
        out: dict[str, float] = {}

        def put(asset: str, weight: float) -> None:
            targets = self.universe if asset == ALL else (asset,)
            for a in targets:
                if a in self.universe and weight > out.get(a, 0.0):
                    out[a] = weight

        for e in entities:
            for a, w in self.entities.get(e, {}).items():
                put(a, w)
        for c in categories:
            for a, w in self.categories.get(c, {}).items():
                put(a, w)
        for a in assets:
            put(a, 1.0)
        order = {a: i for i, a in enumerate(self.universe)}
        return dict(sorted(out.items(), key=lambda kv: (-kv[1], order[kv[0]])))


def _weights(raw: Any, universe: Sequence[str], where: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for asset, w in cast(Mapping[str, Any], raw or {}).items():
        if asset != ALL and asset not in universe:
            raise ValueError(f"exposure.yaml: {where}: aktywo {asset} spoza uniwersum")
        weight = float(w)
        if not 0 < weight <= 1:
            raise ValueError(f"exposure.yaml: {where}: waga {asset} poza (0, 1]")
        out[str(asset)] = weight
    return out


def parse_exposure(doc: Mapping[str, Any], universe: Sequence[str]) -> ExposureMap:
    cats = cast(Mapping[str, Any], doc.get("categories") or {})
    ents = cast(Mapping[str, Any], doc.get("entities") or {})
    return ExposureMap(
        universe=tuple(universe),
        categories={str(k): _weights(v, universe, f"kategoria {k}") for k, v in cats.items()},
        entities={str(k): _weights(v, universe, f"podmiot {k}") for k, v in ents.items()},
    )


def load_exposure(universe: Sequence[str]) -> ExposureMap:
    text = files("goatcash.events").joinpath("config/exposure.yaml").read_text("utf-8")
    return parse_exposure(cast(Mapping[str, Any], yaml.safe_load(text)), universe)
