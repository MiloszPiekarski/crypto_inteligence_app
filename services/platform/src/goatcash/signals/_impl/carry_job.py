"""Konfiguracja typu carry i zadanie workera (krok S9, decyzja S25).

`load_carry()` czyta `config/carry/carry.json` (wynik walk-forward potoku produkcyjnego
`python -m goatcash.signals carry`) i artefakt modelu z `config/carry/model` (SHA-256
manifestu przypięty w JSON-ie). Status typu liczy strażnik (S8, S20) z wyniku walk-forward
i rozliczeń na żywo; typ `wyłączony` nie daje sygnałów.

`CarryJob.run(now)` co godzinę: rozlicza sygnały, którym minął termin (funding i premia
z bazy; bez danych dobę po terminie: `invalidated`), a w godzinach decyzji (00, 08, 16 UTC)
liczy cechy tą samą funkcją co trening, przewiduje szansę wyniku po kosztach > 0 i zapisuje
sygnały z pewnością ≥ 0,60 polityką z produkcji: jedna transakcja na parę naraz, najwyżej 3
otwarte, pierwszeństwo wyższej pewności.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from importlib.resources import as_file, files
from typing import Any, cast

import numpy as np

from goatcash.marketdata.api import uuid7
from goatcash.signals._impl.carry import (
    CARRY_HOURS,
    DAY_MS,
    DECISION_EVERY_H,
    FEATURES,
    HOUR_MS,
    carry_panel,
    recent_ok,
    settle_carry,
)
from goatcash.signals._impl.carry_store import CarryData, CarryStore, StoredCarry
from goatcash.signals._impl.governor import Backtest, Settled, Status, status
from goatcash.signals._impl.model import SignalModel
from goatcash.signals._impl.model import load as load_model

MIN_CONFIDENCE = 0.60
MAX_OPEN = 3
HISTORY_DAYS = 40  # dane do cech: 30 dni z-score + zapas
STALE_MS = DAY_MS  # bez danych dobę po terminie: sygnał unieważniony
ENTER_WINDOW_MS = HOUR_MS  # wejście w ciągu godziny po decyzji (założenie badania S8; W1)
MIN_FRESH_SHARE = 0.5  # recenzja S9, W6: mniej świeżych par = dane nie dotarły, ponowienie


class StaleCarryDataError(RuntimeError):
    """W godzinie decyzji brakuje świeżych danych u większości par (ponowienie kroku)."""


def fresh_bases(
    bases: Sequence[str], as_of: int, funding: Any, premium: Any, closes: Any
) -> set[str]:
    """Pary z danymi jak w treningu (recenzja S9, W6): rozliczenie fundingu w chwili decyzji
    (00, 08 i 16 UTC to rozliczenia przy interwale 1, 4 i 8 h), świeca premii i ceny zamknięta
    w `as_of`. Bez tego cechy liczyłyby się z poprzedniego rozliczenia (rozjazd z treningiem)."""
    out: set[str] = set()
    for base in bases:
        f = funding.filter(funding["base"] == base)["ts"]
        p = premium.filter((premium["base"] == base) & (premium["ts"] == as_of - HOUR_MS))
        c = closes.filter((closes["base"] == base) & (closes["ts"] == as_of - HOUR_MS))
        if f.len() and int(f.max()) >= as_of and p.height and c.height:
            out.add(base)
    return out


@dataclass(frozen=True, slots=True)
class CarryConfig:
    version: str
    exchange: str
    hours: int
    cost: float
    period_from: date
    period_to: date
    walk_forward: Backtest
    artifact_id: str
    manifest_sha256: str
    recent: dict[str, float | int]  # ostatnie 365 dni testu (świeżość przewagi)
    by_year: dict[str, dict[str, float | int]]

    @property
    def fresh(self) -> bool:
        return recent_ok(self.recent)

    def live_status(self, live: Sequence[Settled]) -> Status:
        """Strażnik S8/S20 i świeżość: bez przewagi w ostatnim roku testu typ jest wyłączony
        (recenzja S9, B1: carry zależy od poziomu fundingu)."""
        return status(self.walk_forward, live) if self.fresh else Status.DISABLED


def load_carry() -> tuple[CarryConfig, SignalModel]:
    base = files("goatcash.signals").joinpath("config/carry")
    doc = cast(dict[str, Any], json.loads(base.joinpath("carry.json").read_text("utf-8")))
    w = cast(dict[str, Any], doc["walk_forward"])
    wf = Backtest(
        n=int(w["n"]),
        hit_rate=float(w["hit_rate"]),
        mean_net=float(w["mean_net"]),
        months=int(w["months"]),
        months_positive=int(w["months_positive"]),
        mean_p=float(w["mean_p"]),
    )
    recent = cast(dict[str, float | int], doc["recent_365d"])
    expected = status(wf, []).value if recent_ok(recent) else Status.DISABLED.value
    if expected != doc["status"]:
        raise ValueError("carry.json: status ≠ wynik strażnika i świeżości")
    model_pin = cast(dict[str, str], doc["model"])
    per = cast(dict[str, str], doc["period"])
    cfg = CarryConfig(
        version=str(doc["version"]),
        exchange=str(doc["exchange"]),
        hours=int(doc["hours"]),
        cost=float(doc["cost"]),
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
        walk_forward=wf,
        artifact_id=model_pin["artifact_id"],
        manifest_sha256=model_pin["manifest_sha256"],
        recent=recent,
        by_year=cast(dict[str, dict[str, float | int]], doc["by_year"]),
    )
    if cfg.hours != CARRY_HOURS:
        raise ValueError("carry.json: horyzont inny niż w kodzie cech i etykiet")
    with as_file(base.joinpath("model")) as path:
        model = load_model(path, expected_sha256=cfg.manifest_sha256)
    if tuple(model.feature_names) != FEATURES:
        raise ValueError("model carry: inne cechy niż w kodzie")
    return cfg, model


@dataclass
class CarryRun:
    written: int = 0
    settled: int = 0
    changed: list[StoredCarry] = field(default_factory=lambda: [])
    stale: str | None = None  # decyzja pominięta: brak świeżych danych (krok do ponowienia)


class CarryJob:
    def __init__(  # noqa: PLR0913 (zależności zadania)
        self,
        store: CarryStore,
        data: CarryData,
        config: CarryConfig,
        model: SignalModel,
        bases: Sequence[str],
        *,
        quote: str,
    ) -> None:
        self.store = store
        self.data = data
        self.config = config
        self.model = model
        self.bases = tuple(bases)
        self.quote = quote

    def status(self) -> Status:
        live = [
            Settled(hit=(s.net or 0) > 0, net=float(s.net or 0), confidence=s.confidence)
            for s in self.store.settled_all()
        ]
        return self.config.live_status(live)

    def _settle(self, now_ms: int, res: CarryRun) -> None:
        for s in self.store.open():
            if s.close_by_ms > now_ms:
                continue
            since = s.as_of_ms - HOUR_MS
            until = s.close_by_ms + STALE_MS
            funding = self.data.series("funding", [s.asset], since, until)
            premium = self.data.series("premium", [s.asset], since, until)
            done = settle_carry(s.as_of_ms, s.hours, s.premium_entry, funding, premium)
            if done is not None:
                fsum, p_out, net = done
                res.changed.append(self.store.settle(s.public_id, fsum, p_out, net, now_ms))
                res.settled += 1
            elif now_ms >= s.close_by_ms + STALE_MS:
                res.changed.append(self.store.invalidate(s.public_id, now_ms))
                res.settled += 1

    def _decide(self, as_of: int, now_ms: int, res: CarryRun) -> None:
        type_status = self.status()
        if type_status is Status.DISABLED:
            return
        since = as_of - HISTORY_DAYS * DAY_MS
        funding = self.data.series("funding", self.bases, since, as_of)
        premium = self.data.series("premium", self.bases, since, as_of)
        closes = self.data.series("closes", self.bases, since, as_of)
        if len(self.store.open()) >= MAX_OPEN:
            return  # brak wolnych miejsc: nic do decyzji, świeżość bez znaczenia
        fresh = fresh_bases(self.bases, as_of, funding, premium, closes)
        if len(fresh) < MIN_FRESH_SHARE * len(self.bases):
            raise StaleCarryDataError(f"carry: świeże dane {len(fresh)} z {len(self.bases)} par")
        if len(fresh) < len(self.bases):
            skipped = len(self.bases) - len(fresh)
            print(f"worker: carry: pominięte pary bez świeżych danych: {skipped}")
        panel = carry_panel(self.bases, [as_of], funding, premium, closes)
        x = panel.select(FEATURES).to_numpy().astype(np.float64)
        p = self.model.predict(x)
        open_now = self.store.open()
        busy = {s.asset for s in open_now}
        slots = MAX_OPEN - len(open_now)
        order = np.argsort(-p, kind="stable")
        prem = panel["prem"].to_numpy()
        fr = panel["fr_last"].to_numpy()
        for i in order.tolist():
            base = str(panel["base"][i])
            if slots <= 0 or not (p[i] >= MIN_CONFIDENCE):
                break
            if base in busy or base not in fresh:
                continue
            if not (math.isfinite(prem[i]) and math.isfinite(fr[i])):
                continue
            last = closes.filter((closes["base"] == base) & (closes["ts"] == as_of - HOUR_MS))
            if last.height == 0:
                continue
            c = StoredCarry(
                public_id=str(uuid7()),
                asset=base,
                quote=self.quote,
                exchange=self.config.exchange,
                model_version=self.config.artifact_id,
                type_status="potwierdzony" if type_status is Status.CONFIRMED else "testowy",
                as_of_ms=as_of,
                hours=self.config.hours,
                confidence=float(p[i]),
                expected_net=self.config.walk_forward.mean_net,
                price=float(last["close"][0]),
                premium_entry=float(prem[i]),
            )
            if self.store.insert(c, now_ms=now_ms):
                res.written += 1
                res.changed.append(c)
                busy.add(base)
                slots -= 1

    def run(self, now_ms: int) -> CarryRun:
        res = CarryRun()
        as_of = now_ms // HOUR_MS * HOUR_MS
        self._settle(now_ms, res)
        if (as_of // HOUR_MS) % DECISION_EVERY_H == 0 and now_ms - as_of < HOUR_MS:
            try:
                self._decide(as_of, now_ms, res)
            except StaleCarryDataError as e:  # rozliczenia z tego kroku zostają w wyniku
                res.stale = str(e)
        return res
