"""Ocena ryzyka tokenu 0–100 (karta E18, pkt 4).

Pięć składowych, każda jako udział w podaży albo w portfelach (0–1), przeskalowana przez próg
nasycenia (`saturation`: udział, przy którym składowa daje pełne ryzyko) i zważona jawnymi
wagami z `config/weights.json`:

1. największy operator: udział podaży w największej grupie powiązanych portfeli;
2. świeże portfele: odsetek top posiadaczy z krótką historią;
3. podaż otrzymana transferem (a nie kupiona);
4. niesprzedani snajperzy: udział podaży, który pierwsi kupujący nadal trzymają;
5. koncentracja top 20 posiadaczy (bez krzywej, pul, lockerów i spalenia).

Twarde flagi (uprawnienie emisji albo zamrażania nieodwołane, nieznane konto programu wśród
dużych posiadaczy, seryjny twórca) podnoszą ocenę co najmniej do `hard_flags_min_score`.

Skan niepełny (błąd RPC, limit, brak części danych) ma etykietę „niepełny” i nigdy nie dostaje
etykiety niskiego ryzyka: brak danych to nie dowód bezpieczeństwa (tabela „Testy” E18,
„Odporność”). Ocena nie jest prawdopodobieństwem ani „pewnością” (W1, ADR-0012); dopóki
`calibrated` jest fałszem, strona mówi „wagi jawne, nieskalibrowane”.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

CONFIG = Path(__file__).resolve().parent.parent / "config" / "weights.json"

_SUM_TOL = 1e-9

COMPONENTS = (
    "largest_operator",
    "fresh_wallets",
    "transferred_supply",
    "unsold_snipers",
    "top20_concentration",
)

Band = Literal["niskie", "średnie", "wysokie", "niepełny"]

FLAG_TEXT = {
    "mint_authority": "uprawnienie emisji nieodwołane: twórca może dodrukować tokeny",
    "freeze_authority": "uprawnienie zamrażania nieodwołane: twórca może zablokować sprzedaż",
    "unknown_program_holder": "duży posiadacz to nieznane konto programu (np. skarbiec multisig)",
    "serial_creator": "seryjny twórca: wiele premier, mało ukończonych krzywych",
}


@dataclass(frozen=True, slots=True)
class Weights:
    version: str
    calibrated: bool
    weights: dict[str, float]
    saturation: dict[str, float]
    hard_flags_min_score: int
    low_below: int
    high_from: int


def load_weights(path: Path = CONFIG) -> Weights:
    raw = json.loads(path.read_text(encoding="utf-8"))
    w = {k: float(raw["weights"][k]) for k in COMPONENTS}
    s = {k: float(raw["saturation"][k]) for k in COMPONENTS}
    if abs(sum(w.values()) - 1.0) > _SUM_TOL:
        raise ValueError("wagi oceny muszą sumować się do 1")
    if any(v <= 0 or v > 1 for v in s.values()):
        raise ValueError("progi nasycenia w (0, 1]")
    return Weights(
        version=str(raw["version"]),
        calibrated=bool(raw["calibrated"]),
        weights=w,
        saturation=s,
        hard_flags_min_score=int(raw["hard_flags_min_score"]),
        low_below=int(raw["bands"]["low_below"]),
        high_from=int(raw["bands"]["high_from"]),
    )


@dataclass(frozen=True, slots=True)
class Inputs:
    """Surowe udziały 0–1; `None` = nie udało się zmierzyć (skan niepełny)."""

    largest_operator: float | None
    fresh_wallets: float | None
    transferred_supply: float | None
    unsold_snipers: float | None
    top20_concentration: float | None
    flags: tuple[str, ...] = ()
    incomplete_reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Score:
    score: int
    band: Band
    components: dict[str, float | None]
    contributions: dict[str, float]
    flags: tuple[str, ...]
    complete: bool
    incomplete_reasons: tuple[str, ...]
    weights_version: str
    calibrated: bool
    notes: tuple[str, ...] = field(default=())


def _clip01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def score(inputs: Inputs, weights: Weights | None = None) -> Score:
    w = weights or load_weights()
    contributions: dict[str, float] = {}
    components: dict[str, float | None] = {}
    reasons = list(inputs.incomplete_reasons)
    for name in COMPONENTS:
        value = getattr(inputs, name)
        components[name] = value
        if value is None:
            reasons.append(f"brak składowej: {name}")
            # Brak pomiaru liczymy jak pełne ryzyko tej składowej (zachowawczo).
            level = 1.0
        else:
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name}: udział poza [0, 1]: {value}")
            level = _clip01(value / w.saturation[name])
        contributions[name] = 100.0 * w.weights[name] * level
    total = sum(contributions.values())
    flags = tuple(sorted(set(inputs.flags)))
    unknown = [f for f in flags if f not in FLAG_TEXT]
    if unknown:
        raise ValueError(f"nieznane flagi: {unknown}")
    if flags:
        total = max(total, float(w.hard_flags_min_score))
    value = round(min(100.0, total))
    complete = not reasons
    band: Band
    if not complete:
        band = "niepełny"
    elif value >= w.high_from:
        band = "wysokie"
    elif value >= w.low_below:
        band = "średnie"
    else:
        band = "niskie"
    return Score(
        score=value,
        band=band,
        components=components,
        contributions=contributions,
        flags=flags,
        complete=complete,
        incomplete_reasons=tuple(dict.fromkeys(reasons)),
        weights_version=w.version,
        calibrated=w.calibrated,
    )
