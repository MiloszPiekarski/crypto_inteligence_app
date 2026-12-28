"""Agent Data Quality (karta E7, punkt 3 i „Przepływ danych”: DQ → Regime → pozostali).

Kontrola jakości danych pary w chwili `as_of`, uruchamiana przez worker przed agentami
(pierwszy krok orkiestracji). Nie wydaje własnego dowodu: kontrakt Evidence v1 wymaga
`p_up` albo kwantyli, a jakość danych nie jest prognozą. Werdykt blokuje dowody wszystkich
agentów pary (brak dowodu z powodem w logu i licznikach zamiast dowodu z wadliwych danych).

Decyzja asystenta (zgoda ogólna właściciela 16.12.2026): DQ jako krok workera, nie agent
z dowodem; blokują tylko reguły, przy których dane są niepełne:
- luki: więcej niż `max_missing_24h` brakujących świec w ostatnich 24 h;
- martwy rynek: zerowy (albo brakujący) wolumen we wszystkich świecach ostatnich
  `zero_volume_hours` godzin.
Skok ceny o więcej niż `outlier_sigma` odchyleń (zwrot godzinowy względem zmienności
z `sigma_window_hours`) jest tylko flagą w werdykcie: prawdziwe krachy też tak wyglądają,
a wadliwe notowanie jednej giełdy odrzuca już DQ procesu ingest (`marketdata/_impl/dq.py`,
mediana giełd). Kontrola widzi wyłącznie panel obcięty do as_of (point-in-time).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from goatcash.agents._impl.panel import HORIZON_HOURS, PairHistory


@dataclass(frozen=True, slots=True)
class DqThresholds:
    max_missing_24h: int = 2
    zero_volume_hours: int = 24
    outlier_sigma: float = 12.0
    sigma_window_hours: int = 720


@dataclass(frozen=True, slots=True)
class DqVerdict:
    ok: bool
    reasons: tuple[str, ...]
    missing_24h: int
    zero_volume_hours: int
    last_return_sigma: float | None
    flags: tuple[str, ...] = field(default=())


class DataQualityAgent:
    """Werdykt jakości danych pary w wierszu i panelu (wiersz = chwila as_of)."""

    name = "data_quality"
    version = "1.0.0"

    def __init__(self, thresholds: DqThresholds | None = None) -> None:
        self.t = thresholds or DqThresholds()

    def check(self, hist: PairHistory, i: int) -> DqVerdict:
        lo = max(0, i - HORIZON_HOURS + 1)
        recent = hist.close[lo : i + 1]
        missing = int(np.sum(~np.isfinite(recent))) + (HORIZON_HOURS - int(recent.shape[0]))
        reasons: list[str] = []
        flags: list[str] = []
        if missing > self.t.max_missing_24h:
            reasons.append(f"brak {missing} świec w ostatnich 24 h")
        zero_hours = 0
        if hist.volume.shape[0] == hist.n:
            vol = hist.volume[max(0, i - self.t.zero_volume_hours + 1) : i + 1]
            dead = ~(np.isfinite(vol) & (vol > 0))
            zero_hours = int(np.sum(dead))
            if vol.shape[0] == self.t.zero_volume_hours and bool(np.all(dead)):
                reasons.append(f"zerowy wolumen przez {self.t.zero_volume_hours} h")
        sigma_z: float | None = None
        window = hist.close[max(0, i - self.t.sigma_window_hours) : i + 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.diff(np.log(window))
        past = r[:-1][np.isfinite(r[:-1])]
        if r.shape[0] >= 2 and math.isfinite(float(r[-1])) and past.shape[0] >= 24:  # noqa: PLR2004
            sd = float(np.std(past))
            if sd > 0:
                sigma_z = float(r[-1]) / sd
                if abs(sigma_z) > self.t.outlier_sigma:
                    flags.append(f"skok ceny {sigma_z:+.1f} σ")
        return DqVerdict(
            ok=not reasons,
            reasons=tuple(reasons),
            missing_24h=missing,
            zero_volume_hours=zero_hours,
            last_return_sigma=sigma_z,
            flags=tuple(flags),
        )
