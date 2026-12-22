"""Klasy A, B i Obserwacja oraz meta-labeling (Mózg AI, krok M3, karta M3 pkt 4–5).

Klasy z tabeli specyfikacji („Klasy sygnałów”, progi startowe w konfiguracji):

| Klasa | dolna granica EV | zgodne modele | znana sytuacja | podobne sygnały | strategia zdrowa |
| A     | ≥ +0,15 R        | ≥ 17 z 20     | tak            | ≥ 200           | tak              |
| B     | > 0              | ≥ 14 z 20     | tak            | ≥ 100           | (nie wymagane)   |

Inaczej Obserwacja z listą niespełnionych warunków (panel pokazuje powód). Zasada W1
(ADR-0012): dolna granica to 5. percentyl bootstrapu (po korekcie Holma przy wielu
rodzinach), więc A i B tylko przy pewności przewagi ≥ 95%. Alarm „trafność > 80%
w backteście” (przeuczenie albo małe cele przy dalekich stopach) nie zmienia klasy sam,
ale jest w powodach.

Meta-labeling (López de Prado): drugi model (LightGBM, klasyfikacja) uczy się, kiedy
kandydatowi skanera ufać (wynik po kosztach > 0), na cechach rynku i prognozie zespołu;
jego prawdopodobieństwo po kalibracji Venn-Abers trafia do karty, nie do klasy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
ClassName = Literal["A", "B", "Obserwacja"]


@dataclass(frozen=True, slots=True)
class ClassThresholds:
    a_lower_r: float = 0.15
    a_agree: int = 17
    a_similar: int = 200
    b_agree: int = 14
    b_similar: int = 100
    n_models: int = 20
    hit_rate_alarm: float = 0.80


@dataclass(frozen=True, slots=True)
class Assessment:
    lower_r: float  # dolna granica EV (5. percentyl, po korekcie Holma)
    agree: int  # modele z prognozą wyniku po kosztach > 0
    known: bool  # detektor nowości: sytuacja znana
    similar: int  # n efektywne podobnych sygnałów (epizody, M18)
    healthy: bool  # zdrowie strategii na żywo (PSR, CUSUM; M6)
    hit_rate: float | None = None  # trafność w backteście (fakt historyczny, W1)


@dataclass(frozen=True, slots=True)
class Verdict:
    klass: ClassName
    reasons: tuple[str, ...] = field(default_factory=tuple)


def classify(a: Assessment, t: ClassThresholds = ClassThresholds()) -> Verdict:
    alarm = (
        (f"trafność w backteście {a.hit_rate:.0%} > {t.hit_rate_alarm:.0%}: sprawdzić przeuczenie",)
        if a.hit_rate is not None and a.hit_rate > t.hit_rate_alarm
        else ()
    )
    b_fail: list[str] = []
    if not a.lower_r > 0:
        b_fail.append(f"dolna granica EV {a.lower_r:+.2f} R nie jest > 0")
    if a.agree < t.b_agree:
        b_fail.append(f"zgodnych modeli {a.agree}/{t.n_models} < {t.b_agree}")
    if not a.known:
        b_fail.append("sytuacja nieznana (detektor nowości)")
    if a.similar < t.b_similar:
        b_fail.append(f"podobnych sygnałów {a.similar} < {t.b_similar}")
    if b_fail:
        return Verdict("Obserwacja", (*b_fail, *alarm))
    a_fail: list[str] = []
    if a.lower_r < t.a_lower_r:
        a_fail.append(f"dolna granica EV {a.lower_r:+.2f} R < {t.a_lower_r:+.2f} R")
    if a.agree < t.a_agree:
        a_fail.append(f"zgodnych modeli {a.agree}/{t.n_models} < {t.a_agree}")
    if a.similar < t.a_similar:
        a_fail.append(f"podobnych sygnałów {a.similar} < {t.a_similar}")
    if not a.healthy:
        a_fail.append("strategia na żywo odstaje od backtestu")
    if a_fail:
        return Verdict("B", (*a_fail, *alarm))
    return Verdict("A", alarm)


def auc(scores: FloatArray, labels: npt.NDArray[np.int64]) -> float:
    """Pole pod krzywą ROC z rang (Mann-Whitney, remisy jako połowa)."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels, dtype=np.int64)
    pos, neg = int(y.sum()), int((1 - y).sum())
    if pos == 0 or neg == 0:
        raise ValueError("potrzebne obie klasy")
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), dtype=float)
    sorted_s = s[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


@dataclass(slots=True)
class MetaLabeler:
    rounds: int = 150
    seed: int = 0
    booster: lgb.Booster | None = None

    def fit(self, features: FloatArray, profitable: npt.NDArray[np.int64]) -> MetaLabeler:
        params: dict[str, object] = {
            "objective": "binary",
            "verbose": -1,
            "deterministic": True,
            "force_col_wise": True,
            "num_threads": 1,
            "num_leaves": 15,
            "learning_rate": 0.05,
            "min_data_in_leaf": 50,
            "seed": self.seed,
        }
        data = lgb.Dataset(np.asarray(features, dtype=float), label=profitable)
        self.booster = lgb.train(params, data, num_boost_round=self.rounds)  # pyright: ignore[reportUnknownMemberType, reportArgumentType]
        return self

    def score(self, features: FloatArray) -> FloatArray:
        if self.booster is None:
            raise RuntimeError("meta-model niewytrenowany")
        raw = self.booster.predict(np.asarray(features, dtype=float))  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        return np.asarray(raw, dtype=np.float64)  # pyright: ignore[reportUnknownArgumentType]
