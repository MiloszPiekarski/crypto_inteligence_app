"""Typy sygnałów i ich status (ADR-0011; E19a, pkt 4 i 6; decyzja S8).

Plik `goatcash/signals/config/types.json` (wersjonowany, jak parametry fuzji E9) zawiera dla
każdego typu (horyzont H, k, strona) wynik walk-forward przy progu pewności 0,60 z raportu
(`python -m goatcash.signals report`) i status strażnika przewagi. Status w pliku musi być
równy statusowi policzonemu z wyniku (`governor.status` bez rozliczeń na żywo); inaczej
wczytanie się nie udaje (nie da się „włączyć” typu ręczną zmianą statusu). Na żywo status
liczy się od nowa z rozliczonych sygnałów (`live_status`).

Typ inny niż `wyłączony` wymaga przypiętego modelu (`model` typu: identyfikator i SHA-256
manifestu artefaktu, `_impl/model.py`); typ wyłączony nie daje kandydatów.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, cast

from goatcash.signals._impl.barriers import SIDES, BarrierSpec, Side
from goatcash.signals._impl.governor import Backtest, Settled, Status, status

_SHA = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class ModelPin:
    artifact_id: str
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class SignalType:
    spec: BarrierSpec
    side: Side
    walk_forward: Backtest
    status: Status
    model: ModelPin | None = None

    @property
    def key(self) -> str:
        return self.spec.key

    def live_status(self, live: Sequence[Settled]) -> Status:
        return status(self.walk_forward, live)


@dataclass(frozen=True, slots=True)
class TypesConfig:
    version: str
    source: str
    types: tuple[SignalType, ...]
    period_from: date | None = None  # pierwszy dzień wyniku poza próbą (pierwszy fold)
    period_to: date | None = None  # ostatni dzień danych walk-forward

    @property
    def enabled(self) -> tuple[SignalType, ...]:
        return tuple(t for t in self.types if t.status is not Status.DISABLED)

    def find(self, key: str, side: str) -> SignalType | None:
        return next((t for t in self.types if t.key == key and t.side == side), None)


def _int(v: Any, name: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or v < 0:
        raise ValueError(f"{name}: liczba całkowita ≥ 0")
    return v


def _float(v: Any, name: str) -> float:
    if not isinstance(v, int | float) or isinstance(v, bool) or v != v:  # noqa: PLR0124 (NaN)
        raise ValueError(f"{name}: liczba")
    return float(v)


def _model(raw: Any) -> ModelPin | None:
    if raw is None:
        return None
    m = cast(dict[str, Any], raw) if isinstance(raw, dict) else {}
    aid, sha = m.get("artifact_id"), m.get("manifest_sha256")
    if not isinstance(aid, str) or not aid or not isinstance(sha, str) or not _SHA.match(sha):
        raise ValueError("model: artifact_id i manifest_sha256 (64 znaki hex)")
    return ModelPin(aid, sha)


def parse(doc: Mapping[str, Any]) -> TypesConfig:
    raw_types = doc.get("types")
    if not isinstance(raw_types, list) or not raw_types:
        raise ValueError("types: niepusta lista")
    out: list[SignalType] = []
    seen: set[tuple[str, str]] = set()
    for item in cast(list[Any], raw_types):
        if not isinstance(item, dict):
            raise ValueError("typ: obiekt")
        t = cast(dict[str, Any], item)
        side = t.get("side")
        if side not in SIDES:
            raise ValueError("side: long albo short")
        spec = BarrierSpec(_int(t.get("hours"), "hours"), _float(t.get("k"), "k"))
        if spec.key != t.get("key"):
            raise ValueError(f"key {t.get('key')!r} ≠ {spec.key!r}")
        wf = t.get("walk_forward")
        if not isinstance(wf, dict):
            raise ValueError("walk_forward: obiekt")
        w = cast(dict[str, Any], wf)
        backtest = Backtest(
            n=_int(w.get("n"), "n"),
            hit_rate=_float(w.get("hit_rate"), "hit_rate"),
            mean_net=_float(w.get("mean_net"), "mean_net"),
            months=_int(w.get("months"), "months"),
            months_positive=_int(w.get("months_positive"), "months_positive"),
            mean_p=_float(w.get("mean_p", 1.0), "mean_p"),
        )
        computed = status(backtest, [])
        if t.get("status") != computed.value:
            raise ValueError(
                f"{spec.key} {side}: status {t.get('status')!r} ≠ wynik strażnika "
                f"{computed.value!r}"
            )
        if (spec.key, side) in seen:
            raise ValueError(f"{spec.key} {side}: powtórzony typ")
        seen.add((spec.key, side))
        model = _model(t.get("model"))
        if computed is not Status.DISABLED and model is None:
            raise ValueError(f"{spec.key} {side}: typ włączony bez przypiętego modelu")
        out.append(SignalType(spec, side, backtest, computed, model))
    period = doc.get("period")
    if not isinstance(period, dict):
        raise ValueError("period: obiekt {from, to} (okres wyniku poza próbą; audyt B1)")
    per = cast(dict[str, Any], period)
    start, end = date.fromisoformat(str(per.get("from"))), date.fromisoformat(str(per.get("to")))
    if start >= end:
        raise ValueError("period: from < to")
    return TypesConfig(
        str(doc.get("version", "")), str(doc.get("source", "")), tuple(out), start, end
    )


def load_types() -> TypesConfig:
    text = files("goatcash.signals").joinpath("config/types.json").read_text("utf-8")
    return parse(cast(dict[str, Any], json.loads(text)))
