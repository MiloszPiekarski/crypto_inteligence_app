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
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from importlib.resources import as_file, files
from typing import Any, cast

import numpy as np
import polars as pl

from goatcash.marketdata.api import uuid7
from goatcash.signals._impl.carry import (
    BTC,
    CARRY_HOURS,
    DAY_MS,
    DECISION_EVERY_H,
    FEATURES,
    FEATURES_VERSION,
    HOUR_MS,
    carry_panel,
    recent_ok,
    settle_carry,
)
from goatcash.signals._impl.carry_store import (
    CarryData,
    CarryStore,
    StoredCarry,
    StoredCarryModel,
)
from goatcash.signals._impl.carry_train import carry_status, model_from_files, train_carry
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


MAX_MODEL_AGE_MS = 14 * DAY_MS  # S11: bez udanego treningu przez 2 tygodnie typ się wyłącza
FUTURE_SLACK_MS = 5 * 60_000  # trained_at z przyszłości (zegar, błąd) = model nieaktualny
TRAIN_EVERY_MS = 7 * DAY_MS  # S11: trening raz w tygodniu
TRAIN_RETRY_MS = 6 * HOUR_MS  # po błędzie albo bez pełnej historii: ponowienie
HISTORY_FROM_MS = 1_672_531_200_000  # 2023-01-01: początek świec (universe.toml) i historii
HISTORY_SLACK_MS = 3 * DAY_MS  # pierwszy zapis najpóźniej 3 dni po początku historii
DATA_LAG_MS = DAY_MS  # ostatni zapis najwyżej dobę przed treningiem
MIN_COMPLETE_SHARE = 0.9  # trening przy pełnej historii co najmniej 90% par


class IncompleteHistoryError(RuntimeError):
    """Historia w bazie jeszcze niepełna (ingest uzupełnia ją wstecz): trening później."""


def _span(frame: pl.DataFrame, base: str) -> tuple[int, int] | None:
    ts = frame.filter(pl.col("base") == base)["ts"].to_numpy()
    return None if ts.shape[0] == 0 else (int(ts.min()), int(ts.max()))


def complete_bases(
    bases: Sequence[str], funding: pl.DataFrame, premium: pl.DataFrame, closes: pl.DataFrame,
    *, now_ms: int,
) -> list[str]:  # fmt: skip
    """Pary z historią od `HISTORY_FROM_MS` (z zapasem) do doby przed treningiem w każdej
    z trzech serii: inaczej walk-forward liczyłby się z dziurawych danych."""
    out: list[str] = []
    for base in bases:
        spans = [_span(frame, base) for frame in (funding, premium, closes)]
        if all(
            sp is not None
            and sp[0] <= HISTORY_FROM_MS + HISTORY_SLACK_MS
            and sp[1] >= now_ms - DATA_LAG_MS
            for sp in spans
        ):
            out.append(base)
    return out


def _backtest(w: dict[str, Any]) -> Backtest:
    return Backtest(
        n=int(w["n"]),
        hit_rate=float(w["hit_rate"]),
        mean_net=float(w["mean_net"]),
        months=int(w["months"]),
        months_positive=int(w["months_positive"]),
        mean_p=float(w["mean_p"]),
    )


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
    trained_at: datetime  # S11: model starszy niż MAX_MODEL_AGE_MS = typ wyłączony
    entry_1h: Backtest  # S11 (recenzja S9, W3): ten sam test z wejściem godzinę po decyzji
    entry_1h_recent: dict[str, float | int]

    @property
    def trained_ms(self) -> int:
        return round(self.trained_at.timestamp() * 1000)

    @property
    def fresh(self) -> bool:
        """Przewaga w ostatnim roku testu (S26) przy wejściu w chwili decyzji."""
        return recent_ok(self.recent)

    @property
    def fresh_1h(self) -> bool:
        """Przewaga także przy wejściu godzinę po decyzji (recenzja S9, W3; S11)."""
        return recent_ok(self.entry_1h_recent) and status(self.entry_1h, []) is not Status.DISABLED

    def stale(self, now_ms: int) -> bool:
        """Bez udanego treningu przez 14 dni albo z datą treningu z przyszłości (recenzja S11,
        D5: taki model nigdy by się nie zestarzał)."""
        age = now_ms - self.trained_ms
        return age > MAX_MODEL_AGE_MS or age < -FUTURE_SLACK_MS

    def extra_reasons(self, now_ms: int) -> list[str]:
        """Powody wyłączenia poza strażnikiem walk-forward (S26, W3, wiek modelu)."""
        out: list[str] = []
        if not self.fresh:
            out.append("brak_przewagi_w_ostatnim_roku")
        elif not self.fresh_1h:
            out.append("brak_przewagi_przy_wejsciu_po_1h")
        if self.stale(now_ms):
            out.append("model_nieaktualny")
        return out

    def live_status(self, live: Sequence[Settled], *, now_ms: int) -> Status:
        """Strażnik S8/S20, świeżość przy obu wejściach i wiek modelu: bez przewagi w ostatnim
        roku testu albo bez treningu przez 2 tygodnie typ jest wyłączony (recenzja S9, B1)."""
        if self.extra_reasons(now_ms):
            return Status.DISABLED
        return status(self.walk_forward, live)


def config_from_doc(doc: dict[str, Any]) -> CarryConfig:
    """`carry.json` (z pakietu albo z bazy) z kontrolą: status w pliku równy wynikowi
    strażnika i świeżości liczonemu tutaj, horyzont i wersja cech jak w kodzie. Każda
    niezgodność, także brak pola, to `ValueError`."""
    try:
        return _config_from_doc(doc)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"carry.json: brak albo zły typ pola ({exc!r})") from exc


def _config_from_doc(doc: dict[str, Any]) -> CarryConfig:
    wf = _backtest(cast(dict[str, Any], doc["walk_forward"]))
    recent = cast(dict[str, float | int], doc["recent_365d"])
    e1 = cast(dict[str, Any], doc["entry_1h"])
    wf1 = _backtest(cast(dict[str, Any], e1["walk_forward"]))
    recent1 = cast(dict[str, float | int], e1["recent_365d"])
    if carry_status(wf, recent, wf1, recent1).value != doc["status"]:
        raise ValueError("carry.json: status ≠ wynik strażnika i świeżości")
    model_pin = cast(dict[str, str], doc["model"])
    per = cast(dict[str, str], doc["period"])
    trained = datetime.fromisoformat(str(doc["trained_at"]))
    if trained.tzinfo is None:
        raise ValueError("carry.json: trained_at bez strefy czasowej")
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
        trained_at=trained.astimezone(UTC),
        entry_1h=wf1,
        entry_1h_recent=recent1,
    )
    if cfg.hours != CARRY_HOURS:
        raise ValueError("carry.json: horyzont inny niż w kodzie cech i etykiet")
    if doc.get("features_version") != FEATURES_VERSION:
        raise ValueError("carry.json: model z innego kodu cech")
    if cfg.artifact_id != f"carry_168h_{cfg.manifest_sha256[:12]}":
        raise ValueError("carry.json: identyfikator modelu niezgodny z SHA-256 manifestu")
    return cfg


def _check_model(model: SignalModel) -> SignalModel:
    if tuple(model.feature_names) != FEATURES:
        raise ValueError("model carry: inne cechy niż w kodzie")
    return model


def load_carry() -> tuple[CarryConfig, SignalModel]:
    """Konfiguracja i model z pakietu (`config/carry`, wynik `python -m goatcash.signals
    carry`): punkt startu, zanim worker wytrenuje nowszy model (S11)."""
    base = files("goatcash.signals").joinpath("config/carry")
    doc = cast(dict[str, Any], json.loads(base.joinpath("carry.json").read_text("utf-8")))
    cfg = config_from_doc(doc)
    with as_file(base.joinpath("model")) as path:
        model = load_model(path, expected_sha256=cfg.manifest_sha256)
    return cfg, _check_model(model)


def stored_config(m: StoredCarryModel) -> CarryConfig:
    """Konfiguracja z zapisu w bazie, zgodna z kolumnami wiersza (S11)."""
    cfg = config_from_doc(m.config)
    if cfg.artifact_id != m.artifact_id or cfg.manifest_sha256 != m.manifest_sha256:
        raise ValueError("carry_models: config niezgodny z wierszem")
    if cfg.trained_ms != m.trained_ms:
        raise ValueError("carry_models: trained_at niezgodny z wierszem")
    return cfg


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
        threads: int = 2,
    ) -> None:
        self.store = store
        self.data = data
        self.config = config
        self.model = model
        self.bases = tuple(bases)
        self.quote = quote
        self.threads = threads
        self._last_train_try_ms: int | None = None
        self._rejected: set[str] = set()  # zapisy z bazy, których nie da się wczytać
        self._from_package = True  # model z pakietu, jeszcze nic z bazy

    def status(self, now_ms: int) -> Status:
        live = [
            Settled(hit=(s.net or 0) > 0, net=float(s.net or 0), confidence=s.confidence)
            for s in self.store.settled_all()
        ]
        return self.config.live_status(live, now_ms=now_ms)

    def reload(self, now_ms: int) -> str | None:
        """Najnowszy model z bazy, jeśli jest nowszy niż bieżący (i nie z przyszłości)
        i przechodzi kontrolę (status z wyniku testu, wersja cech, SHA-256 artefaktu, cechy jak
        w kodzie); inaczej bieżący zostaje. Zapis, który nie przechodzi kontroli, jest
        zapamiętany jako odrzucony; błąd odczytu bazy nie (recenzja S11, W2: ponowienie w
        następnym kroku). Zwraca identyfikator wczytanego modelu."""
        m = self.store.latest_model()
        if m is None or m.artifact_id in self._rejected:
            return None
        current_future = self.config.trained_ms > now_ms + FUTURE_SLACK_MS
        if m.artifact_id == self.config.artifact_id:
            return None
        if m.trained_ms <= self.config.trained_ms and not current_future:
            return None
        if m.trained_ms > now_ms + FUTURE_SLACK_MS:
            return None
        stored = self.store.model_files(m.artifact_id)
        try:
            cfg = stored_config(m)
            if stored is None:
                raise ValueError("carry_models: brak plików artefaktu")
            model = _check_model(model_from_files(stored, cfg.manifest_sha256))
        except ValueError:
            self._rejected.add(m.artifact_id)
            raise
        self.config, self.model, self._from_package = cfg, model, False
        return cfg.artifact_id

    def train_due(self, now_ms: int) -> bool:
        """Raz w tygodniu od ostatniego treningu; od razu, gdy w bazie nie ma jeszcze żadnego
        modelu (pierwsze wdrożenie, recenzja S11, W1). Po błędzie: za `TRAIN_RETRY_MS`."""
        last = self._last_train_try_ms
        if last is not None and now_ms - last < TRAIN_RETRY_MS:
            return False
        if now_ms - self.config.trained_ms >= TRAIN_EVERY_MS or self.config.stale(now_ms):
            return True
        return self._from_package and self.store.latest_model() is None

    def train(self, now_ms: int, log: Callable[[str], None] = print) -> str | None:
        """Cotygodniowy trening (S11, decyzja S30) na danych z bazy od `HISTORY_FROM_MS`: ta sama
        procedura co `python -m goatcash.signals carry`. Bez pełnej historii (ingest jeszcze
        jej nie uzupełnił) albo przy błędzie: ponowienie za `TRAIN_RETRY_MS`. Zapis do
        `carry_models` i wczytanie; zwraca identyfikator modelu (None: ten sam co już
        zapisany, bo dane się nie zmieniły)."""
        self._last_train_try_ms = now_ms
        start = now_ms // 1000 * 1000  # trained_at z dokładnością do sekundy (carry.json)
        funding = self.data.series("funding", self.bases, HISTORY_FROM_MS, now_ms)
        premium = self.data.series("premium", self.bases, HISTORY_FROM_MS, now_ms)
        closes = self.data.series("closes", self.bases, HISTORY_FROM_MS, now_ms)
        ok = complete_bases(self.bases, funding, premium, closes, now_ms=now_ms)
        if BTC in self.bases and BTC not in ok:  # recenzja S11, D2: cecha `btc_fr_7d`
            raise IncompleteHistoryError("carry: niepełna historia BTC")
        if len(ok) < MIN_COMPLETE_SHARE * len(self.bases):
            raise IncompleteHistoryError(
                f"carry: pełna historia od 2023-01-01 u {len(ok)} z {len(self.bases)} par"
            )
        keep = pl.col("base").is_in(ok)
        trained_at = datetime.fromtimestamp(start / 1000, UTC)
        t = train_carry(
            funding.filter(keep),
            premium.filter(keep),
            closes.filter(keep),
            version=f"carry-{self.config.exchange}-{trained_at.date().isoformat()}",
            source=f"worker: cotygodniowy trening na danych z bazy (funding i premia "
            f"{self.config.exchange}, candles_ref 1 h od 2023-01-01; {len(ok)} par)",
            exchange=self.config.exchange,
            trained_at=trained_at,
            threads=self.threads,
            log=log,
        )
        row = StoredCarryModel(
            artifact_id=str(t.doc["model"]["artifact_id"]),
            manifest_sha256=t.manifest_sha256,
            trained_ms=start,
            config=t.doc,
        )
        if not self.store.insert_model(row, t.files):
            self.reload(now_ms)  # ten sam model już w bazie (recenzja S11, D4)
            return None
        self.config = stored_config(row)
        self.model = _check_model(model_from_files(t.files, row.manifest_sha256))
        self._from_package = False
        return row.artifact_id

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
        type_status = self.status(now_ms)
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
