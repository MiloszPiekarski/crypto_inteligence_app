"""Dowód historyczny okazji i conformal ACI (Mózg AI, krok M3, karta M3 pkt 4).

- **Shrinkage** średniego wyniku w R podobnych sygnałów (ta sama rodzina, reżim i kwintyl
  prognozy, M18) do zera: model normalny z priorem N(0, σ²/k), średnia a posteriori =
  Σx / (n + k). Mało sygnałów = wynik blisko zera, nie losowa skrajność.
- **Dolna granica** z bootstrapu stacjonarnego (Politis i Romano 1994; bloki o średniej
  długości `block`, zawijanie): `alpha`-kwantyl średnich bootstrapowych. Przy wielu rodzinach
  korekta Holma: rodzina o i-tej najmniejszej wartości p dostaje poziom alpha / (m − i + 1).
- **Zasada W1 (ADR-0012):** karta A/B tylko przy dolnej granicy oczekiwanego wyniku po
  kosztach > 0 (5. percentyl, czyli pewność przewagi ≥ 95%); tu liczymy tę granicę.
- **ACI** (Gibbs i Candès 2021) na wynikach kwantylowych (CQR): wynik niezgodności
  E = max(dół − y, y − góra); przedział = [dół − q, góra + q], q = kwantyl E z okna
  kalibracji na poziomie 1 − α_t; po każdym **rozliczonym** wyniku α_{t+1} = α_t + gamma (α − błąd),
  wynik nierozliczony nie zmienia niczego (G20c: ACI nie używa nierozliczonych wyników).
- **Zależność w czasie (M63):** odchylenie średniej nie mniejsze niż klasyczne pomnożone przez
  pierwiastek efektu schematu z korelacji wewnątrz okresów zmierzonej na oknie treningu,
  a wartość p i kwantyl z rozkładu t (`with_dependence`).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import NormalDist

import numpy as np
import numpy.typing as npt
from scipy.special import (  # pyright: ignore[reportMissingTypeStubs]
    stdtr,  # pyright: ignore[reportUnknownVariableType]
    stdtrit,  # pyright: ignore[reportUnknownVariableType]
)

FloatArray = npt.NDArray[np.float64]
_NORMAL = NormalDist()


def shrunk_mean(values: Sequence[float], prior_n: float = 30.0) -> float:
    """Średnia a posteriori przy priorze N(0, σ²/prior_n): Σx / (n + prior_n)."""
    if prior_n < 0:
        raise ValueError("prior_n ≥ 0")
    n = len(values)
    if n == 0:
        return 0.0
    return math.fsum(values) / (n + prior_n)


def stationary_bootstrap_means(
    values: Sequence[float], *, block: float = 10.0, reps: int = 10_000, seed: int = 0
) -> FloatArray:
    """Średnie z `reps` prób bootstrapu stacjonarnego (zawijanie na końcu serii)."""
    x = np.asarray(values, dtype=float)
    n = x.size
    if n == 0 or reps < 1 or block < 1:
        raise ValueError("pusta seria albo zły parametr")
    rng = np.random.default_rng(seed)
    p = 1.0 / block
    starts = rng.integers(0, n, size=(reps, n))
    new_block = rng.random(size=(reps, n)) < p
    new_block[:, 0] = True
    idx = np.empty((reps, n), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(new_block[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)
    means: FloatArray = x[idx].mean(axis=1)
    return means


def lower_bound(
    values: Sequence[float],
    *,
    alpha: float = 0.05,
    block: float = 10.0,
    reps: int = 10_000,
    seed: int = 0,
) -> float:
    """`alpha`-kwantyl średnich bootstrapu stacjonarnego (dolna granica średniego wyniku)."""
    if not 0 < alpha < 1:
        raise ValueError("alpha w (0, 1)")
    means = stationary_bootstrap_means(values, block=block, reps=reps, seed=seed)
    return float(np.quantile(means, alpha))


def bootstrap_p_value(means: FloatArray) -> float:
    """Jednostronna wartość p hipotezy „średnia ≤ 0”: udział średnich bootstrapowych ≤ 0."""
    return float(np.mean(means <= 0))


def holm_levels(p_values: Sequence[float], alpha: float = 0.05) -> list[float]:
    """Poziom Holma dla każdej hipotezy (w kolejności wejścia): alpha / (m − ranga + 1),
    ranga po rosnącej wartości p (remis: kolejność wejścia)."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: (p_values[i], i))
    levels = [0.0] * m
    for rank, i in enumerate(order, start=1):
        levels[i] = alpha / (m - rank + 1)
    return levels


def holm_reject(p_values: Sequence[float], alpha: float = 0.05) -> list[bool]:
    """Procedura krokowa Holma: odrzucamy po kolei, dopóki p ≤ alpha / (m − i + 1)."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: (p_values[i], i))
    reject = [False] * m
    for rank, i in enumerate(order, start=1):
        if p_values[i] <= alpha / (m - rank + 1):
            reject[i] = True
        else:
            break
    return reject


@dataclass(slots=True)
class AdaptiveConformal:
    """ACI dla przedziałów kwantylowych; `window` ostatnich rozliczonych wyników niezgodności."""

    alpha: float = 0.2
    gamma: float = 0.005
    window: int = 2_000
    alpha_t: float = field(init=False)
    scores: deque[float] = field(init=False)

    def __post_init__(self) -> None:
        if not 0 < self.alpha < 1 or self.gamma < 0 or self.window < 1:
            raise ValueError("alpha w (0, 1), gamma ≥ 0, okno ≥ 1")
        self.alpha_t = self.alpha
        self.scores = deque(maxlen=self.window)

    def calibrate(self, lows: Sequence[float], highs: Sequence[float], ys: Sequence[float]) -> None:
        for lo, hi, y in zip(lows, highs, ys, strict=True):
            self.scores.append(max(lo - y, y - hi))

    def _q(self) -> float:
        n = len(self.scores)
        if n == 0:
            return math.inf
        level = min(max(1 - self.alpha_t, 0.0), 1.0)
        k = math.ceil((n + 1) * level)
        if k > n:
            return math.inf
        if k < 1:
            return -math.inf
        return float(np.sort(np.asarray(self.scores))[k - 1])

    def interval(self, low: float, high: float) -> tuple[float, float]:
        q = self._q()
        return low - q, high + q

    def settle(self, low: float, high: float, y: float) -> bool:
        """Rozliczony wynik: aktualizacja α_t (na przedziale wydanym przed wynikiem) i okna;
        zwraca, czy y był w przedziale."""
        lo, hi = self.interval(low, high)
        covered = lo <= y <= hi
        self.alpha_t += self.gamma * (self.alpha - (0.0 if covered else 1.0))
        self.scores.append(max(low - y, y - high))
        return covered


# Decyzja M53: rodzinny próg błędu dowodu α = 0,005 (Holm krokowy po wszystkich podzbiorach
# przebiegu: rodzina × para × {bez ML, z ML, różnica}). Przy α = 0,05 (samo W1) symulacja
# zasady 8 dawała ok. 1% przebiegów szumu z fałszywą kartą A/B. Warunek W1 (5. percentyl > 0)
# jest przez to spełniony z naddatkiem. Recenzja G20c (P4): przybliżenie normalne przy ujemnej
# skośności i małym n zawyżało wykrywanie, więc kwantyl z poprawką Cornisha-Fishera na
# skośność rozkładu średnich bootstrapowych i minimum MIN_N epizodów i MIN_BLOCKS bloków.
FAMILY_ALPHA = 0.005
MIN_N = 200  # przy 100 i celu 0,3 R: 1,3% fałszywych (nominalnie 0,5%); od 200: 0,5%
MIN_BLOCKS = 20


@dataclass(frozen=True, slots=True)
class SubsetStat:
    """Średnia podzbioru wyników w R z odchyleniem i skośnością rozkładu bootstrapowego."""

    key: str
    n: int
    mean: float
    sd: float  # odchylenie średniej (bootstrap stacjonarny)
    skew: float  # skośność rozkładu średnich bootstrapowych (poprawka Cornisha-Fishera)
    enough: bool  # n ≥ MIN_N i n / blok ≥ MIN_BLOCKS oraz sd > 0
    df: int = 0  # stopnie swobody rozkładu t (M63: zależność z okna treningu); 0 = normalny

    def _inv(self, level: float) -> float:
        return _student_inv(level, self.df) if self.df > 0 else _NORMAL.inv_cdf(level)

    def _cdf(self, z: float) -> float:
        return _student_cdf(z, self.df) if self.df > 0 else _NORMAL.cdf(z)

    def quantile(self, level: float) -> float:
        """Kwantyl średniej na poziomie `level` z poprawką Cornisha-Fishera (skośność)."""
        z = self._inv(level)
        return self.mean + self.sd * (z + (z * z - 1) * self.skew / 6)

    def p_value(self) -> float:
        """Najmniejszy poziom, przy którym dolna granica > 0 (jednostronnie, „średnia ≤ 0”)."""
        if not self.enough:
            return 1.0
        t = -self.mean / self.sd
        g = self.skew / 6
        if abs(g) < 1e-12:  # noqa: PLR2004 (brak skośności: wzór normalny)
            z = t
        else:
            disc = 1 + 4 * g * (g + t)
            if disc < 0:
                return 1.0 if self.mean <= 0 else 0.0
            # pierwiastek, który przy g → 0 dąży do t (gałąź monotoniczna rozwinięcia)
            z = (-1 + math.sqrt(disc)) / (2 * g)
        return self._cdf(z)


def _student_cdf(z: float, df: int) -> float:
    return float(stdtr(df, z))  # pyright: ignore[reportUnknownArgumentType]


def _student_inv(level: float, df: int) -> float:
    return float(stdtrit(df, level))  # pyright: ignore[reportUnknownArgumentType]


def with_dependence(stat: SubsetStat, *, floor_sd: float, df: int) -> SubsetStat:
    """Dolna granica odchylenia z zależności w czasie zmierzonej przed oknem dowodu (M63):
    odchylenie = max(bootstrap, `floor_sd`), rozkład t z `df` stopniami swobody (niepewność
    samego pomiaru zależności). Skośność bootstrapu przeskalowana do nowego odchylenia
    i nie dodatnia (recenzja M63, P2-b: dodatnia skośność przy ogonie t łagodziłaby próg).
    `df` < 1 (zależności nie dało się zmierzyć) = za mało danych."""
    sd = max(stat.sd, floor_sd)
    scale = (stat.sd / sd) ** 3 if sd > 0 else 0.0
    return SubsetStat(
        stat.key,
        stat.n,
        stat.mean,
        sd,
        min(stat.skew * scale, 0.0),
        stat.enough and df >= 1 and floor_sd > 0,
        max(df, 0),
    )


def _skew(values: FloatArray) -> float:
    c = values - values.mean()
    m2 = float((c**2).mean())
    return float((c**3).mean()) / m2**1.5 if m2 > 0 else 0.0


def subset_stat(  # noqa: PLR0913
    key: str,
    values: Sequence[float],
    *,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
    min_blocks: int = MIN_BLOCKS,
) -> SubsetStat:
    n = len(values)
    if n < 2:  # noqa: PLR2004
        return SubsetStat(key, n, math.fsum(values) / n if n else 0.0, 0.0, 0.0, False)
    boot = stationary_bootstrap_means(values, block=block, reps=reps, seed=seed)
    x = np.asarray(values, dtype=float)
    # bootstrap stacjonarny zaniża odchylenie średniej przy skończonym n (recenzja G20c, P4):
    # nie mniej niż klasyczne s/√n (dla danych niezależnych to jest właściwa wartość)
    sd = max(float(boot.std(ddof=1)), float(x.std(ddof=1)) / math.sqrt(n))
    enough = n >= MIN_N and n / block >= min_blocks and sd > 0
    return SubsetStat(key, n, math.fsum(values) / n, sd, _skew(boot), enough)


@dataclass(frozen=True, slots=True)
class Decision:
    stat: SubsetStat
    p_value: float
    level: float  # poziom Holma (krokowo: po pierwszej porażce zostaje poziom porażki)
    rejected: bool  # hipoteza „średnia ≤ 0” odrzucona (Holm krokowy)
    lower_r: float  # dolna granica na poziomie `level`; NaN, gdy za mało danych


def holm_decisions(stats: Sequence[SubsetStat], alpha: float = FAMILY_ALPHA) -> list[Decision]:
    """Holm krokowy na wszystkich podzbiorach przebiegu naraz: po kolei od najmniejszej
    wartości p, odrzucamy, dopóki p ≤ α / (m − ranga + 1); po pierwszej porażce wszystkie
    dalsze hipotezy zostają nieodrzucone, a ich dolna granica liczona na poziomie porażki
    (nigdy łagodniejszym), więc dodatnia granica zawsze oznacza odrzucenie."""
    m = len(stats)
    pvals = [s.p_value() for s in stats]
    order = sorted(range(m), key=lambda i: (pvals[i], i))
    out: list[Decision | None] = [None] * m
    stopped: float | None = None
    for rank, i in enumerate(order, start=1):
        level = alpha / (m - rank + 1) if stopped is None else stopped
        rejected = stopped is None and pvals[i] <= level and stats[i].enough
        if not rejected and stopped is None:
            stopped = level
        lower = stats[i].quantile(level) if stats[i].enough else math.nan
        if not rejected and lower > 0:  # przy p = poziom zaokrąglenia: bez dodatniej granicy
            lower = min(lower, 0.0)
        out[i] = Decision(stats[i], pvals[i], level, rejected, lower)
    return [d for d in out if d is not None]


@dataclass(frozen=True, slots=True)
class FamilyEvidence:
    n: int
    mean_r: float
    shrunk_r: float
    sd_boot: float  # odchylenie średniej z bootstrapu stacjonarnego (autokorelacja, grube ogony)
    p_value: float  # jednostronna, hipoteza „średnia ≤ 0” (Cornish-Fisher)
    level: float  # poziom Holma (krokowo)
    lower_r: float  # dolna granica na poziomie `level` (A/B tylko, gdy > 0); NaN przy małym n


def families_evidence(  # noqa: PLR0913
    series: Sequence[Sequence[float]],
    *,
    alpha: float = FAMILY_ALPHA,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
    prior_n: float = 30.0,
) -> list[FamilyEvidence]:
    """Dowód dla m podzbiorów naraz: `subset_stat` każdego, Holm krokowy (`holm_decisions`)."""
    stats = [
        subset_stat(str(i), s, block=block, reps=reps, seed=seed + i) for i, s in enumerate(series)
    ]
    return [
        FamilyEvidence(
            n=d.stat.n,
            mean_r=d.stat.mean,
            shrunk_r=shrunk_mean(s, prior_n),
            sd_boot=d.stat.sd,
            p_value=d.p_value,
            level=d.level,
            lower_r=d.lower_r,
        )
        for s, d in zip(series, holm_decisions(stats, alpha), strict=True)
    ]


def _paired_resamples(
    x: FloatArray, m: npt.NDArray[np.bool_], block: float, reps: int, seed: int
) -> tuple[FloatArray, FloatArray]:
    """Próby bootstrapu stacjonarnego pełnej serii (bloki w czasie kalendarza): średnia
    wybranych i średnia całości w każdej próbie (NaN, gdy próba nie ma wybranych)."""
    n = x.size
    rng = np.random.default_rng(seed)
    p = 1.0 / block
    starts = rng.integers(0, n, size=(reps, n))
    new_block = rng.random(size=(reps, n)) < p
    new_block[:, 0] = True
    idx = np.empty((reps, n), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(new_block[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)
    xs, ms = x[idx], m[idx]
    counts = ms.sum(axis=1)
    sel = np.where(counts > 0, (xs * ms).sum(axis=1) / np.maximum(counts, 1), np.nan)
    return sel, xs.mean(axis=1)


def _checked(
    values: Sequence[float], chosen: Sequence[bool]
) -> tuple[FloatArray, npt.NDArray[np.bool_]]:
    x = np.asarray(values, dtype=float)
    m = np.asarray(chosen, dtype=bool)
    if x.size == 0 or m.size != x.size or not m.any():
        raise ValueError("puste wyniki albo brak wybranych")
    return x, m


def difference_stat(  # noqa: PLR0913
    key: str,
    values: Sequence[float],
    chosen: Sequence[bool],
    *,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
    min_blocks: int = MIN_BLOCKS,
    periods: int | None = None,
    min_periods: int = MIN_BLOCKS,
) -> SubsetStat:
    """Różnica średnich „wybrane − wszystkie” (G20c: „z ML − bez ML”) z bootstrapu par:
    te same próby bootstrapu stacjonarnego dla obu średnich."""
    x, m = _checked(values, chosen)
    sel, full = _paired_resamples(x, m, block, reps, seed)
    diffs = sel - full
    diffs = diffs[~np.isnan(diffs)]
    sd = float(diffs.std(ddof=1)) if diffs.size > 1 else 0.0
    chosen_n = int(m.sum())
    # recenzja M63 P1-d: ten sam warunek rozłożenia wybranych w czasie co „z ML”
    spread = periods is None or periods >= min_periods
    enough = chosen_n >= MIN_N and x.size / block >= min_blocks and spread and sd > 0
    return SubsetStat(key, chosen_n, float(x[m].mean() - x.mean()), sd, _skew(diffs), enough)


def selected_stat(  # noqa: PLR0913
    key: str,
    values: Sequence[float],
    chosen: Sequence[bool],
    *,
    periods: int,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
    min_blocks: int = MIN_BLOCKS,
    min_periods: int = MIN_BLOCKS,
) -> SubsetStat:
    """Średnia wybranych (G20c: „z ML”) z prób bootstrapu pełnej serii, czyli z blokami
    w czasie kalendarza (M62, recenzja M62 P1): wybrane skupione w jednym reżimie zostają
    razem w swoim bloku, więc odchylenie nie jest zaniżone. `periods` to liczba różnych
    okresów BLOCK_DAYS dni z co najmniej jednym wybranym; mniej niż MIN_BLOCKS = za mało
    danych (sama długość okna nie świadczy o rozłożeniu wybranych w czasie)."""
    x, m = _checked(values, chosen)
    sel, _ = _paired_resamples(x, m, block, reps, seed)
    sel = sel[~np.isnan(sel)]
    chosen_n = int(m.sum())
    picked = x[m]
    classic = float(picked.std(ddof=1)) / math.sqrt(chosen_n) if chosen_n > 1 else 0.0
    sd = max(float(sel.std(ddof=1)) if sel.size > 1 else 0.0, classic)
    spread = periods >= min_periods and x.size / block >= min_blocks
    enough = chosen_n >= MIN_N and spread and sd > 0
    return SubsetStat(key, chosen_n, float(picked.mean()), sd, _skew(sel), enough)


def difference_lower_bound(  # noqa: PLR0913
    values: Sequence[float],
    chosen: Sequence[bool],
    *,
    alpha: float = FAMILY_ALPHA,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """(różnica, odchylenie, dolna granica na poziomie `alpha`, Cornish-Fisher) dla jednego
    porównania; przy wielu podzbiorach dolną granicę daje `holm_decisions`."""
    st = difference_stat("diff", values, chosen, block=block, reps=reps, seed=seed)
    return st.mean, st.sd, st.quantile(alpha)
