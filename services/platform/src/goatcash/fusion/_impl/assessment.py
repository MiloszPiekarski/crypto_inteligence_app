"""Ocena aktywa z dowodów agentów (roadmapa E9, ścieżka pracy, punkty 1–5).

Wejście: dowody agentów dla (aktyw, `as_of`, horyzont 24 h), status DQ, parametry fuzji
(z walk-forward, `FusionParams`), reguły ryzyka i szablony. **Świeżość:** ocena w chwili
`as_of` używa wyłącznie dowodów z tym samym `as_of`; dowód z wcześniejszej chwili jest
pomijany, a agent trafia do adnotacji „Ocena bez agenta …” (G9p: nigdy z nieaktualnym
dowodem). Bez żadnego aktualnego dowodu oceny nie ma.

Ocena kierunku (`p_up`) zależy od decyzji z walk-forward (`method`):
- `fusion`: rdzeń z wag i kalibracja izotoniczna (`core.FusionModel`); gdy wagi są niepuste,
  a żaden ważony agent nie ma aktualnego dowodu: brak oceny kierunku (null);
- `best_agent` (reguła awaryjna, decyzja P3): `p_up` najlepszego agenta (wybranego regułą P1,
  a bez agenta z przewagą: `baseline_freq`); bez jego aktualnego dowodu: null.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, cast

from goatcash.fusion._impl.core import (
    INTERVAL_KEYS,
    Disagreement,
    FusionModel,
    Quantiles5,
    apply_offsets,
    disagreement,
    median_quantiles,
)
from goatcash.fusion._impl.messages import Message, Templates, number, percent
from goatcash.fusion._impl.risk import RiskAssessment, RiskInputs, RiskRules, assess_risk

HORIZON = "1d"
# Punkty odniesienia: nie wchodzą do fuzji (kandydaci P1), do niezgody agentów ani do werdyktu
# kierunku; od E7 pełnego także `baseline_persistence` (kierunek jak ostatnio) i `baseline_vol`
# (same kwantyle).
BASELINES: tuple[str, ...] = (
    "baseline_50",
    "baseline_freq",
    "baseline_persistence",
    "baseline_vol",
)
REFERENCE = "baseline_freq"
RISK_AGENT = "risk"
REGIME_AGENT = "regime"
# Próg właściciela (ADR-0011 pkt 2, decyzja S21 z 14.12.2026): ocena kierunku i liczba szansy
# tylko przy co najmniej 60% w którąś stronę; bliżej 50% jest „brak przewagi” bez liczby.
SHOW_MIN = 0.60
COIN_FLIP = (round(1 - SHOW_MIN, 10), SHOW_MIN)  # przedział otwarty (40%, 60%)
NO_EDGE_HINT = "metoda_czestosc"
Method = Literal["fusion", "best_agent"]
Direction = Literal["up", "down", "no_edge"]


@dataclass(frozen=True, slots=True)
class FusionParams:
    """Parametry fuzji z walk-forward (zapis w repo z hashem danych, jak `params.json` E7)."""

    data_hash: str
    cutoff: str  # granica danych, ISO 8601 UTC
    code_version: str
    run: str
    method: Method
    best_agent: str
    weights: Mapping[str, float]
    iso_x: tuple[float, ...]
    iso_y: tuple[float, ...]
    quantile_weights: Mapping[str, float]
    climatology: Quantiles5
    quantile_offsets: Mapping[str, float]
    thresholds: Mapping[str, float]
    threshold_period: str  # okres rozgrzewki, z którego są progi (UTC)
    extra: Mapping[str, Any] = field(default_factory=dict[str, Any])

    @property
    def model(self) -> FusionModel:
        return FusionModel(dict(self.weights), self.iso_x, self.iso_y)

    def to_json(self) -> dict[str, Any]:
        doc = asdict(self)
        doc["weights"] = dict(sorted(self.weights.items()))
        doc["quantile_weights"] = dict(sorted(self.quantile_weights.items()))
        doc["version"] = self.version
        return doc

    def dumps(self) -> str:
        return json.dumps(self.to_json(), sort_keys=True, indent=2, ensure_ascii=False) + "\n"

    @property
    def version(self) -> str:
        """Wersja fuzji: skrót treści parametrów (bez opisu przebiegu)."""
        body = asdict(self)
        body.pop("run")
        body.pop("extra")
        text = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return "f-" + hashlib.sha256(text.encode()).hexdigest()[:16]

    @classmethod
    def loads(cls, text: str) -> FusionParams:
        doc = cast(dict[str, Any], json.loads(text))
        expected = doc.pop("version", None)
        clim = [float(v) for v in doc["climatology"]]
        params = cls(
            data_hash=str(doc["data_hash"]),
            cutoff=str(doc["cutoff"]),
            code_version=str(doc["code_version"]),
            run=str(doc["run"]),
            method=cast(Method, doc["method"]),
            best_agent=str(doc["best_agent"]),
            weights={str(k): float(v) for k, v in doc["weights"].items()},
            iso_x=tuple(float(v) for v in doc["iso_x"]),
            iso_y=tuple(float(v) for v in doc["iso_y"]),
            quantile_weights={str(k): float(v) for k, v in doc["quantile_weights"].items()},
            climatology=(clim[0], clim[1], clim[2], clim[3], clim[4]),
            quantile_offsets={k: float(doc["quantile_offsets"][k]) for k in INTERVAL_KEYS},
            thresholds={str(k): float(v) for k, v in doc["thresholds"].items()},
            threshold_period=str(doc["threshold_period"]),
            extra=cast(dict[str, Any], doc.get("extra") or {}),
        )
        if params.method not in ("fusion", "best_agent"):
            raise ValueError(f"nieznana metoda fuzji {params.method!r}")
        if expected is not None and expected != params.version:
            raise ValueError(f"wersja fuzji {expected} ≠ skrót treści {params.version}")
        return params


@dataclass(frozen=True, slots=True)
class EvidenceIn:
    """Dowód agenta potrzebny ocenie (bez treści `facts`)."""

    agent: str
    evidence_id: str
    as_of_ms: int
    horizon: str
    p_up: float | None
    quantiles: Quantiles5 | None
    regime_view: str | None


@dataclass(frozen=True, slots=True)
class Assessment:
    asset: str
    horizon: str
    as_of_ms: int
    p_up: float | None
    method: Method
    source_agent: str | None  # agent reguły awaryjnej (method = best_agent)
    quantiles: Quantiles5 | None
    regime: str | None
    disagreement: Disagreement | None
    risk: RiskAssessment
    messages: tuple[Message, ...]
    missing_agents: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    fusion_version: str
    templates_version: int
    disclaimer: str


def risk_var(quantiles: Quantiles5 | None) -> float | None:
    """VaR 95% na 24 h z kwantyli agenta Ryzyko: −q05 zwrotu logarytmicznego (P5).

    Jedna definicja dla oceny na żywo i dla progów z walk-forward (audyt E9, P2)."""
    return None if quantiles is None else -quantiles[0]


def simple_return(log_return: float) -> float:
    """Zwrot prosty exp(x) − 1 ze zwrotu logarytmicznego (E12b, decyzja D13 po obserwacji O3
    trzeciego audytu E9): komunikaty pokazują ludziom zwrot prosty, a reguły ryzyka, progi
    i kwantyle w API zostają w zwrotach logarytmicznych (funkcja ściśle rosnąca, więc
    „powyżej progu” znaczy to samo w obu skalach)."""
    return math.expm1(log_return)


def simple_loss(var_log: float) -> float:
    """Strata prosta 1 − exp(−v) dla VaR wyrażonego jako −q05 zwrotu logarytmicznego."""
    return -math.expm1(-var_log)


def agents_disagreement(p_up: Mapping[str, float]) -> Disagreement | None:
    """Niezgoda agentów (P6): `p_up` agentów bez punktów odniesienia, w kolejności nazw.

    Jedna definicja dla oceny na żywo i dla progów z walk-forward (audyt E9, P2)."""
    return disagreement([v for a, v in sorted(p_up.items()) if a not in BASELINES])


def fresh_evidence(evidence: Sequence[EvidenceIn], as_of_ms: int) -> dict[str, EvidenceIn]:
    """Dowody z chwili oceny (horyzont 24 h), jeden na agenta; starsze są pomijane."""
    out: dict[str, EvidenceIn] = {}
    for e in evidence:
        if e.horizon != HORIZON or e.as_of_ms != as_of_ms:
            continue
        if e.agent in out:
            raise ValueError(f"dwa dowody agenta {e.agent} z tej samej chwili")
        if e.p_up is not None and not (0.0 <= e.p_up <= 1.0 and math.isfinite(e.p_up)):
            raise ValueError(f"{e.agent}: p_up poza [0, 1]")
        out[e.agent] = e
    return out


def _direction(
    params: FusionParams, p: Mapping[str, float]
) -> tuple[float | None, str | None, list[str]]:
    """(p_up, agent reguły awaryjnej, agenci potrzebni do kierunku, których brakuje)."""
    if params.method == "fusion":
        weighted = sorted(a for a, w in params.weights.items() if w > 0.0)
        if weighted and not any(a in p for a in weighted):
            return None, None, weighted
        return params.model.predict(p), None, []
    best = params.best_agent
    if best not in p:
        return None, best, [best]
    return p[best], best, []


def edge_shown(p_up: float | None) -> bool:
    """Czy szansę wzrostu wolno pokazać liczbą (decyzja S21, ADR-0011 pkt 2): co najmniej 60%
    w którąś stronę (`p_up` ≥ 0,6 albo ≤ 0,4). Ta sama reguła co `szansaDoPokazania`
    w `apps/web/lib/sygnaly.ts`; NaN i brak oceny: nie."""
    return p_up is not None and math.isfinite(p_up) and max(p_up, 1.0 - p_up) >= SHOW_MIN


# Audyt 19.12.2026 (C3, decyzja S46): agenci, których przewaga kierunku jest potwierdzona na
# żywo. Dziś żaden (karty agentów: Brier na żywo 0,248–0,267 wobec 0,250 częstości; fuzja wybiera
# częstość). Z tej listy korzystają werdykt kierunku (reguła awaryjna z jednym agentem), dane
# dla modelu językowego (`llm/_impl/narrator.py`) i panel (`apps/web/lib/sygnaly.ts`,
# `AGENCI_Z_PRZEWAGA`, ten sam zbiór, pilnuje test). Dopisanie agenta wymaga dowodu: test
# istotności z dniem jako obserwacją, nie parą.
DIRECTION_PROVEN: frozenset[str] = frozenset()


def direction_verdict(
    p_up: float | None, method: str, source_agent: str | None, message_ids: Iterable[str]
) -> Direction | None:
    """Werdykt kierunku w 24 h do pokazania (decyzja właściciela 09.12.2026).

    Strona (`up`/`down`) tylko wtedy, gdy ocena łączna ma przewagę zmierzoną w walk-forward
    i nie jest blisko rzutu monetą; inaczej `no_edge` („brak przewagi”), a nie strona
    wynikająca z samego położenia `p_up` względem 50%:
    - None: brak oceny kierunku (`p_up` null);
    - `no_edge`: ocena równa punktowi odniesienia (reguła awaryjna z `baseline_*` albo
      komunikat `metoda_czestosc`: żaden agent nie przewidywał lepiej niż częstość wzrostów)
      albo `p_up` w przedziale otwartym `COIN_FLIP` (komunikat „blisko rzutu monetą”;
      decyzja S21: poniżej 60% w każdą stronę);
    - `no_edge` także przy regule awaryjnej z agentem spoza `DIRECTION_PROVEN` (decyzja S46);
    - `up`/`down`: `p_up` ≥ 60% / ≤ 40% (`edge_shown`).
    Liczone z pól zapisanej oceny (bez migracji): API, Narrator, Adwokat i czat używają tej
    samej reguły.
    """
    if p_up is None:
        return None
    baseline = method == "best_agent" and source_agent in BASELINES
    # audyt 19.12.2026 (C3; recenzja S26, W4; decyzja S46): reguła awaryjna z jednym agentem
    # daje stronę tylko, gdy przewaga tego agenta jest potwierdzona na żywo
    unproven = method == "best_agent" and not baseline and source_agent not in DIRECTION_PROVEN
    if baseline or unproven or NO_EDGE_HINT in set(message_ids) or not edge_shown(p_up):
        return "no_edge"
    return "up" if p_up > 0.5 else "down"  # noqa: PLR2004


def _quantiles(params: FusionParams, fresh: Mapping[str, EvidenceIn]) -> Quantiles5 | None:
    weights = {a: w for a, w in params.quantile_weights.items() if w > 0.0}
    if not weights:
        base: Quantiles5 | None = params.climatology
    else:
        qs = {a: e.quantiles for a, e in fresh.items() if e.quantiles is not None and a in weights}
        base = median_quantiles(qs, weights)
    return None if base is None else apply_offsets(base, params.quantile_offsets)


def _method_hint(params: FusionParams, templates: Templates, source: str | None) -> Message:
    if params.method == "best_agent":
        if source == REFERENCE:
            return templates.render("metoda_czestosc")
        return templates.render("metoda_agent", agent=str(source))
    weighted = sorted(a for a, w in params.weights.items() if w > 0.0)
    if not weighted:
        return templates.render("metoda_czestosc")
    return templates.render("metoda_fuzja", agents=", ".join(weighted))


def _warning(templates: Templates, code: str, fill: Mapping[str, str]) -> Message:
    t = templates.by_id[code]
    names = [n for n in fill if "{" + n + "}" in t.text]
    return templates.render(code, **{n: fill[n] for n in names})


def build_assessment(  # noqa: PLR0913 (wejścia oceny jawnie)
    asset: str,
    as_of_ms: int,
    evidence: Sequence[EvidenceIn],
    dq_status: str | None,
    *,
    params: FusionParams,
    rules: RiskRules,
    templates: Templates,
    expected_agents: Sequence[str],
) -> Assessment | None:
    fresh = fresh_evidence(evidence, as_of_ms)
    if not fresh:
        return None
    p = {a: e.p_up for a, e in fresh.items() if e.p_up is not None}
    p_up, source, lacking = _direction(params, p)
    quantiles = _quantiles(params, fresh)
    regime_ev = fresh.get(REGIME_AGENT)
    regime = None if regime_ev is None else regime_ev.regime_view
    risk_ev = fresh.get(RISK_AGENT)
    var_95 = risk_var(None if risk_ev is None else risk_ev.quantiles)
    dis = agents_disagreement(p)
    risk = assess_risk(
        RiskInputs(dq_status, regime, var_95, None if dis is None else dis.js),
        rules,
        params.thresholds,
    )
    fill = {
        "asset": asset,
        "dq_status": str(dq_status),
        "var_95": percent(simple_loss(var_95)) if var_95 is not None else "–",
        "var_threshold": percent(simple_loss(params.thresholds["var_95"])),
        "spread": number(100.0 * dis.spread, 1) if dis is not None else "–",
    }
    messages = [_warning(templates, r.code, fill) for r in risk.reasons]
    messages.append(_method_hint(params, templates, source))
    if p_up is not None and not edge_shown(p_up):
        messages.append(templates.render("blisko_rzutu_moneta"))
    if quantiles is not None:
        messages.append(
            templates.render(
                "scenariusze",
                q05=percent(simple_return(quantiles[0])),
                q95=percent(simple_return(quantiles[4])),
            )
        )
    missing = sorted(set(expected_agents) - set(fresh))
    messages.extend(templates.render("brak_agenta", agent=a) for a in missing)
    if p_up is None:
        messages.append(templates.render("brak_oceny_kierunku", agent=", ".join(lacking)))
    return Assessment(
        asset=asset,
        horizon=HORIZON,
        as_of_ms=as_of_ms,
        p_up=p_up,
        method=params.method,
        source_agent=source,
        quantiles=quantiles,
        regime=regime,
        disagreement=dis,
        risk=risk,
        messages=tuple(messages),
        missing_agents=tuple(missing),
        evidence_ids=tuple(fresh[a].evidence_id for a in sorted(fresh)),
        fusion_version=params.version,
        templates_version=templates.version,
        disclaimer=templates.disclaimer,
    )
