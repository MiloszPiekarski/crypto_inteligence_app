"""Model sygnałów: LightGBM + kalibracja izotoniczna, walk-forward i artefakt bez pickle
(ADR-0011, E19a, pkt 3).

- `walk_forward`: prognozy poza próbą co 91 dni od 2024-01-01; trening tylko na etykietach
  znanych co najmniej 24 h przed początkiem walidacji (embargo), kalibracja izotoniczna na
  ostatnich 20% czasu treningu (wiersze z etykietą znaną przed cięciem trafiają do
  dopasowania, reszta do kalibracji), jak eksperyment S0.
- `fit`: model produkcyjny na wszystkich znanych etykietach (ten sam podział dopasowanie /
  kalibracja).
- Artefakt: `model.txt` (tekst modelu LightGBM), `calibration.json` (progi izotoniczne:
  węzły x i y; predykcja = interpolacja liniowa z obcięciem do skrajnych węzłów, czyli
  dokładnie `IsotonicRegression(out_of_bounds="clip").predict`) i `manifest.json` z SHA-256
  plików i nazwami cech. Wczytanie sprawdza skróty i (opcjonalnie) przypięty SHA-256
  manifestu; brak pickle (wzorzec `ml_forecaster`, E8).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

from goatcash.ml.api import Isotonic

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]

DAY_MS = 86_400_000
FIRST_FOLD_MS = 1_704_067_200_000  # 2024-01-01 00:00 UTC
FOLD_DAYS = 91
EMBARGO_MS = DAY_MS
CALIBRATION_SHARE = 0.2
MIN_TRAIN = 20_000
SEED = 20261213
PARAMS: dict[str, Any] = {
    "objective": "binary",
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_child_samples": 1000,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "n_estimators": 400,
    "verbose": -1,
    "random_state": SEED,
}
FILES = ("model.txt", "calibration.json")


class ArtifactError(ValueError):
    """Artefakt niekompletny albo zmieniony (skrót SHA-256 się nie zgadza)."""


@dataclass(frozen=True, slots=True)
class SignalModel:
    booster: lgb.Booster
    cal_x: FloatArray
    cal_y: FloatArray
    feature_names: tuple[str, ...]

    def raw(self, x: FloatArray) -> FloatArray:
        return np.asarray(self.booster.predict(x), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType]

    def predict(self, x: FloatArray) -> FloatArray:
        """Skalibrowana szansa „cel przed stopem”."""
        return calibrate(self.raw(x), self.cal_x, self.cal_y)


def calibrate(raw: FloatArray, cal_x: FloatArray, cal_y: FloatArray) -> FloatArray:
    return np.interp(raw, cal_x, cal_y)


def _split(as_of: IntArray, known: IntArray, rows: IntArray) -> tuple[IntArray, IntArray]:
    """Dopasowanie: wiersze sprzed cięcia z etykietą znaną przed cięciem; kalibracja: ostatnie
    20% czasu treningu."""
    cut = float(np.quantile(as_of[rows], 1 - CALIBRATION_SHARE))
    fit_i = rows[(as_of[rows] < cut) & (known[rows] <= cut)]
    cal_i = rows[as_of[rows] >= cut]
    return fit_i, cal_i


WILSON_Z = 1.2816  # dolna granica 90% (jednostronnie) bloku kalibracji


def wilson_curve(
    raw: FloatArray, y: npt.NDArray[np.int8], iso: Isotonic
) -> tuple[FloatArray, FloatArray]:
    """Ostrożna kalibracja (S7, S9): każdy blok kalibracji izotonicznej zastąpiony dolną
    granicą Wilsona częstości w tym bloku (monotonicznie), więc pewność nie obiecuje więcej,
    niż pozwala liczba przypadków w bloku. Narastające maksimum utrzymuje monotoniczność:
    mały, wyższy blok dostaje granicę niższego, dużego bloku, jeśli jego własna jest niższa
    (to nie jest czysta dolna granica tego bloku; recenzja S9, D9)."""
    fitted = np.round(iso(raw), 12)
    levels, inv = np.unique(fitted, return_inverse=True)
    n = np.bincount(inv).astype(np.float64)
    k = np.bincount(inv, weights=y.astype(np.float64))
    ph = k / n
    z2 = WILSON_Z**2
    lo = (ph + z2 / (2 * n) - WILSON_Z * np.sqrt(ph * (1 - ph) / n + z2 / (4 * n * n))) / (
        1 + z2 / n
    )
    lo = np.maximum.accumulate(np.clip(lo, 0.0, 1.0))  # szum zmiennoprzecinkowy przy p̂ = 0 (D8)
    return iso.x, np.maximum.accumulate(np.interp(iso.y, levels, lo))


def _train(  # noqa: PLR0913 (dane i tryb kalibracji)
    x: FloatArray,
    y: npt.NDArray[np.int8],
    fit_i: IntArray,
    cal_i: IntArray,
    threads: int,
    *,
    conservative: bool = False,
    params: dict[str, Any] | None = None,
) -> tuple[lgb.Booster, FloatArray, FloatArray]:
    clf = lgb.LGBMClassifier(**(params or PARAMS), n_jobs=threads)
    clf.fit(x[fit_i], y[fit_i])  # pyright: ignore[reportUnknownMemberType]
    booster: lgb.Booster = clf.booster_
    raw = np.asarray(booster.predict(x[cal_i]), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType]
    iso = Isotonic.fit(raw, y[cal_i])
    if conservative:
        cx, cy = wilson_curve(raw, y[cal_i], iso)
        return booster, cx, cy
    return booster, iso.x, iso.y


def walk_forward(  # noqa: PLR0913 (dane walk-forward)
    x: FloatArray,
    y: npt.NDArray[np.int8],
    as_of: IntArray,
    known: IntArray,
    valid: BoolArray,
    *,
    first_fold_ms: int = FIRST_FOLD_MS,
    min_train: int = MIN_TRAIN,
    threads: int = 4,
    conservative: bool = False,
    params: dict[str, Any] | None = None,
) -> FloatArray:
    """Skalibrowane prognozy poza próbą (NaN poza foldami walidacji i przy za małym treningu).
    `known` = chwila, od której etykieta jest znana (−1: nieznana)."""
    out = np.full(as_of.shape[0], np.nan)
    if as_of.shape[0] == 0:
        return out
    start = first_fold_ms
    last = int(as_of.max())
    while start <= last:
        end = start + FOLD_DAYS * DAY_MS
        tr = np.nonzero(valid & (known >= 0) & (known + EMBARGO_MS <= start))[0]
        te = np.nonzero(valid & (as_of >= start) & (as_of < end))[0]
        if tr.shape[0] >= min_train and te.shape[0] > 0:
            fit_i, cal_i = _split(as_of, known, tr)
            if fit_i.shape[0] > 0 and cal_i.shape[0] > 0 and len(set(y[fit_i].tolist())) == 2:  # noqa: PLR2004
                booster, cal_x, cal_y = _train(
                    x, y, fit_i, cal_i, threads, conservative=conservative, params=params
                )
                raw = np.asarray(booster.predict(x[te]), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType]
                out[te] = calibrate(raw, cal_x, cal_y)
        start = end
    return out


def fit(  # noqa: PLR0913 (dane treningu)
    x: FloatArray,
    y: npt.NDArray[np.int8],
    as_of: IntArray,
    known: IntArray,
    valid: BoolArray,
    *,
    feature_names: tuple[str, ...],
    threads: int = 4,
    conservative: bool = False,
    params: dict[str, Any] | None = None,
) -> SignalModel:
    rows = np.nonzero(valid & (known >= 0))[0]
    if rows.shape[0] == 0:
        raise ValueError("brak wierszy z etykietą")
    fit_i, cal_i = _split(as_of, known, rows)
    booster, cal_x, cal_y = _train(
        x, y, fit_i, cal_i, threads, conservative=conservative, params=params
    )
    return SignalModel(booster, cal_x, cal_y, feature_names)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _payload(model: SignalModel) -> dict[str, bytes]:
    cal = {"x": [float(v) for v in model.cal_x], "y": [float(v) for v in model.cal_y]}
    return {
        "model.txt": model.booster.model_to_string().encode(),
        "calibration.json": _canonical(cal),
    }


def save(model: SignalModel, directory: Path, *, meta: dict[str, Any]) -> str:
    """Zapisuje artefakt; zwraca SHA-256 manifestu (do przypięcia w `types.json`)."""
    directory.mkdir(parents=True, exist_ok=True)
    payload = _payload(model)
    for name, data in payload.items():
        (directory / name).write_bytes(data)
    manifest = {
        "files": {name: _sha(data) for name, data in payload.items()},
        "feature_names": list(model.feature_names),
        "meta": meta,
    }
    raw = _canonical(manifest)
    (directory / "manifest.json").write_bytes(raw)
    return _sha(raw)


def load(directory: Path, *, expected_sha256: str | None = None) -> SignalModel:
    try:
        raw = (directory / "manifest.json").read_bytes()
    except OSError as exc:
        raise ArtifactError(f"brak manifestu: {exc}") from exc
    if expected_sha256 is not None and _sha(raw) != expected_sha256:
        raise ArtifactError("SHA-256 manifestu inny niż przypięty")
    manifest = cast(dict[str, Any], json.loads(raw))
    files = cast(dict[str, str], manifest.get("files", {}))
    if set(files) != set(FILES):
        raise ArtifactError("manifest: niepełna lista plików")
    data: dict[str, bytes] = {}
    for name in FILES:
        try:
            content = (directory / name).read_bytes()
        except OSError as exc:
            raise ArtifactError(f"brak pliku {name}") from exc
        if _sha(content) != files[name]:
            raise ArtifactError(f"SHA-256 pliku {name} się nie zgadza")
        data[name] = content
    cal = cast(dict[str, list[float]], json.loads(data["calibration.json"]))
    booster = lgb.Booster(model_str=data["model.txt"].decode())
    names = tuple(cast(list[str], manifest.get("feature_names", [])))
    return SignalModel(
        booster,
        np.asarray(cal["x"], dtype=np.float64),
        np.asarray(cal["y"], dtype=np.float64),
        names,
    )
