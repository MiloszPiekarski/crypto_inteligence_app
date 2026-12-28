"""Detektor reżimu: jaki jest teraz rynek (Mózg AI, moduł 3, krok M4, BA2).

Pięć nazw z jawnych reguł (ADR-0014, BA-19). Model ukrytych stanów, od którego zaczęliśmy, na
prawdziwej historii odmówił uczenia 24 razy na 28, więc odczyt był przez 10% godzin.

Trzy obserwacje całego rynku, liczone z zamkniętych godzin (rynek = mediana coinów):
- trend: log-zwrot z 24 h,
- zmienność: ln pierwiastka z sumy kwadratów zwrotów godzinowych z 24 h,
- funding: ostatnia znana stawka przeliczona na 8 h; może jej nie być.

Miarą ruchu jest zwykły dzień rynku: mediana zmienności z ostatnich 30 dni. Nazwa opisuje to,
co już było (ostatni tydzień i dobę), i niczego nie prognozuje. Gdy ostatnia doba przeczy
tygodniowi albo niedawno był krach, nazwy nie ma (`None`), czyli nie ma nowych pozycji.

`Regime.match` mówi, przez jaką część ostatniej doby rynek miał tę samą nazwę. To nie jest
prawdopodobieństwo trafienia.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

import numpy as np
import numpy.typing as npt

from goatcash.brain._impl.decision import Regime, RegimeName

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]

HOUR_MS = 3_600_000
DAY_HOURS = 24
WEEK = 7  # dni trendu
USUAL_HOURS = 30 * DAY_HOURS  # z tylu godzin bierze się zwykły dzień
MIN_USUAL_HOURS = 20 * DAY_HOURS
MIN_COINS = 5
MIN_SHARE = 0.8  # tyle notowanych coinów musi mieć komplet cen: połowa rynku to nie rynek

# Progi z definicji nazw, ustalone przed pomiarem na prawdziwej historii (BA-19).
PANIC_TREND = math.log(0.92)  # mediana coinów straciła co najmniej 8% w dobę
CALM_FLOOR = math.log(0.95)  # po takiej dobie nie ma „spokoju” ani „boku”, choćby rynek był dziki
TREND = 1.0  # tydzień ma kierunek, gdy ruszył się o tyle zwykłych tygodni
HOT_FUNDING = 0.0002  # dwa razy zwykła stawka 0,01% za 8 h
HOT_VOLATILITY = 1.5  # albo doba o tyle bardziej zmienna niż zwykle
AGAINST = 1.0  # doba przeciw tygodniowi o tyle zwykłych dni przeczy nazwie
TOO_FAR = 2.0  # doba tak duża przeczy rynkowi bocznemu

FEATURES = ("trend", "volatility", "funding")
NAMES: tuple[RegimeName, ...] = ("calm_up", "hot_up", "range", "down")
VERSION = (
    "rg-3-"
    + (
        hashlib.sha256(
            json.dumps(
                {
                    "okna": (DAY_HOURS, WEEK, USUAL_HOURS, MIN_USUAL_HOURS),
                    "coiny": (MIN_COINS, MIN_SHARE),
                    "krach": (PANIC_TREND, CALM_FLOOR),
                    "tydzień": (TREND, HOT_FUNDING, HOT_VOLATILITY),
                    "doba": (AGAINST, TOO_FAR),
                }
            ).encode()
        ).hexdigest()[:12]
    )
)
# Wersja, która spełniła warunki podłączenia na prawdziwej historii. Pętla na żywo używa tylko
# takiej, więc zmiana progów sama wyłącza detektor do następnego pomiaru.
# 26.12.2026: przebieg brain-regime 51945354287, docs/mozg-ai/regime-2026-12-24.md, „Trzeci pomiar”.
MEASURED = "rg-3-c0805f883589"


@dataclass(frozen=True, slots=True)
class Observations:
    """Kolejne godziny bez przerw; `end_ms` = koniec ostatniej. Czas idzie razem z danymi, więc
    starych obserwacji nie da się podać jako świeżych."""

    values: FloatArray  # (T, 3)
    mask: BoolArray  # (T,)
    end_ms: int


def observations(closes: FloatArray, funding: FloatArray, end_ms: int) -> Observations:
    """Obserwacje rynku dla każdej godziny; `end_ms` = koniec ostatniej.

    `closes` i `funding` mają kształt (T, C): wiersze to kolejne godziny bez przerw (brak danych
    = NaN), kolumny to coiny. `funding[t]` to ostatnia stawka znana na końcu godziny t, więc
    rozliczenia wywołujący przenosi do przodu. Wiersz t korzysta tylko z wcześniejszych.
    Coin wchodzi do godziny, gdy ma komplet 25 cen. Obserwacji nie ma poniżej `MIN_COINS`
    takich coinów albo gdy to mniej niż `MIN_SHARE` coinów notowanych w ostatnich 30 dniach.
    """
    if closes.ndim != 2 or closes.shape != funding.shape:  # noqa: PLR2004
        raise ValueError("ceny i funding w kształcie (godziny, coiny)")
    t_len = closes.shape[0]
    out = np.zeros((t_len, len(FEATURES)))
    mask = np.zeros(t_len, dtype=np.bool_)
    good = np.isfinite(closes) & (closes > 0)
    logs = np.log(np.where(good, closes, 1.0))
    for t in range(DAY_HOURS, t_len):
        rows = slice(t - DAY_HOURS, t + 1)
        full = np.all(good[rows], axis=0)
        listed = np.any(good[max(0, t + 1 - USUAL_HOURS) : t + 1], axis=0)
        if int(np.sum(full)) < max(MIN_COINS, MIN_SHARE * int(np.sum(listed))):
            continue
        window = logs[rows][:, full]
        market = np.median(np.diff(window, axis=0), axis=1)
        volatility = math.sqrt(float(np.sum(market**2)))
        if volatility <= 0:
            continue
        rates = funding[t][np.isfinite(funding[t])]
        out[t] = (
            float(np.median(window[-1] - window[0])),
            math.log(volatility),
            float(np.median(rates)) if rates.size >= MIN_COINS else math.nan,
        )
        mask[t] = True
    return Observations(out, mask, end_ms)


def is_panic(observation: FloatArray) -> bool:
    return float(observation[0]) <= PANIC_TREND


def usual_day(obs: Observations) -> float | None:
    """Zwykła dobowa zmienność rynku: mediana z ostatnich 30 dni."""
    seen = obs.mask[-USUAL_HOURS:]
    if int(np.sum(seen)) < MIN_USUAL_HOURS:
        return None
    known: FloatArray = obs.values[-USUAL_HOURS:, 1][seen]
    return math.exp(float(np.median(known)))


def name_at(obs: Observations, row: int, usual: float) -> RegimeName | None:
    """Nazwa w godzinie `row`; `None`, gdy brakuje dnia z tygodnia albo fundingu we wzroście."""
    days = row - DAY_HOURS * np.arange(WEEK)
    if not bool(np.all(obs.mask[days])):
        return None
    moves: FloatArray = obs.values[days, 0]
    week = float(np.sum(moves)) / (usual * math.sqrt(WEEK))
    if week <= -TREND:
        return "down"
    if week < TREND:
        return "range"
    funding = float(obs.values[row, 2])
    if not math.isfinite(funding):
        return None
    hot = funding >= HOT_FUNDING or _wild(obs.values[row], usual)
    return "hot_up" if hot else "calm_up"


def _wild(observation: FloatArray, usual: float) -> bool:
    return math.exp(float(observation[1])) >= HOT_VOLATILITY * usual


def _contradicts(name: RegimeName, observation: FloatArray, usual: float) -> bool:
    """Czy ostatnia doba przeczy nazwie."""
    move = float(observation[0])
    if name == "down":
        return move >= AGAINST * usual
    if move <= CALM_FLOOR:
        return True
    if name == "range":
        return abs(move) >= TOO_FAR * usual or _wild(observation, usual)
    return move <= -AGAINST * usual


def after_crash(obs: Observations) -> bool:
    """Doba po krachu, bez samego krachu: celowo bez nazwy."""
    recent = obs.values[-DAY_HOURS:][obs.mask[-DAY_HOURS:]]
    return any(is_panic(row) for row in recent)


def current_regime(obs: Observations) -> Regime | None:
    """Reżim w ostatniej godzinie `obs` albo `None`, gdy nieznany. Krach nie czeka na historię."""
    size = len(obs.mask)
    if not size or not bool(obs.mask[-1]):
        return None
    if is_panic(obs.values[-1]):
        return Regime("panic", Decimal(1), obs.end_ms, VERSION)
    if after_crash(obs):
        return None
    usual = usual_day(obs)
    name = None if usual is None else name_at(obs, size - 1, usual)
    if usual is None or name is None or _contradicts(name, obs.values[-1], usual):
        return None
    same = sum(name_at(obs, size - 1 - lag, usual) == name for lag in range(DAY_HOURS))
    match = (Decimal(same) / DAY_HOURS).quantize(Decimal("0.0001"), ROUND_FLOOR)
    return Regime(name, match, obs.end_ms, VERSION)
