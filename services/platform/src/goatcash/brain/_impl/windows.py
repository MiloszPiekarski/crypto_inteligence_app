"""Trzy rozłączne okna z embargiem (Mózg AI, krok M3; decyzja M17, testy.md 3c zasada 4).

Trening zespołu → kalibracja (izotoniczna, conformal, wybór progu) → dowód (bootstrap
dolnej granicy, dowód historyczny). Granice `t_calib` i `t_proof` (ms):

- trening: epizody, których etykieta jest **znana** przed `t_calib` (`known_ms ≤ t_calib`);
  epizod rozpoczęty przed granicą, a rozliczony po niej, nie trafia do treningu (pułapka
  „etykieta znana za późno”);
- kalibracja: decyzje w [t_calib + embargo, t_proof) z etykietą znaną przed `t_proof`;
- dowód: decyzje od `t_proof + embargo`.

Embargo ≥ najdłuższy limit czasu transakcji rodziny, więc żadne okno nie widzi etykiet
następnego, a cechy na granicy nie przeciekają przez nakładające się transakcje.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

IntArray = npt.NDArray[np.int64]


@dataclass(frozen=True, slots=True)
class Windows:
    train: IntArray
    calib: IntArray
    proof: IntArray


def three_windows(
    decided_ms: IntArray, known_ms: IntArray, t_calib: int, t_proof: int, embargo_ms: int
) -> Windows:
    decided = np.asarray(decided_ms, dtype=np.int64)
    known = np.asarray(known_ms, dtype=np.int64)
    if decided.shape != known.shape:
        raise ValueError("chwile decyzji i poznania etykiet tej samej długości")
    if embargo_ms < 0 or not t_calib + embargo_ms <= t_proof:
        raise ValueError("embargo ≥ 0 i okno kalibracji niepuste (t_calib + embargo ≤ t_proof)")
    if bool(np.any(known < decided)):
        raise ValueError("etykieta znana przed decyzją")
    train = np.flatnonzero(known <= t_calib)
    calib = np.flatnonzero(
        (decided >= t_calib + embargo_ms) & (decided < t_proof) & (known <= t_proof)
    )
    proof = np.flatnonzero(decided >= t_proof + embargo_ms)
    return Windows(train.astype(np.int64), calib.astype(np.int64), proof.astype(np.int64))
