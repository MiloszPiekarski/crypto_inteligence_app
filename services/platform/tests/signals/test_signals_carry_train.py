"""Cotygodniowy trening carry (krok S11, decyzja S30): reguła statusu (świeżość przy wejściu
w chwili decyzji i godzinę po niej, wiek modelu), rangi bez par z brakiem danych (recenzja S9,
D6), trening w workerze z zapisem do bazy i wczytaniem, ta sama procedura co polecenie
`python -m goatcash.signals carry`, odrzucenie zmienionego albo obcego artefaktu, odłożenie
treningu przy niepełnej historii."""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals._impl.carry_train import carry_status, model_from_files
from goatcash.signals._impl.governor import Backtest, Status
from goatcash.signals.api import (
    HISTORY_FROM_MS,
    MAX_MODEL_AGE_MS,
    TRAIN_EVERY_MS,
    TRAIN_RETRY_MS,
    CarryJob,
    IncompleteHistoryError,
    InMemoryCarryStore,
    StoredCarryModel,
    carry_panel,
    config_from_doc,
    load_carry,
    train_carry,
)

HOUR = 3_600_000
DAY = 24 * HOUR
# 2024-05-15 00:05 UTC: pierwszy fold (2024-01) ma < 20 000 wierszy treningu (jak na 20 parach
# na żywo), drugi (od 2024-04-01) daje wynik testu
NOW = HISTORY_FROM_MS + 500 * DAY + 5 * 60_000
BASES = tuple(f"P{k:02d}" for k in range(20))  # walk-forward: ≥ 20 000 wierszy przed foldem


class FakeData:
    def __init__(self, f: pl.DataFrame, p: pl.DataFrame, c: pl.DataFrame) -> None:
        self.frames = {"funding": f, "premium": p, "closes": c}
        self.calls: list[tuple[str, int, int]] = []

    def series(self, kind: str, bases: Sequence[str], since_ms: int, until_ms: int) -> pl.DataFrame:
        self.calls.append((kind, since_ms, until_ms))
        d = self.frames[kind]
        return d.filter(
            pl.col("base").is_in(list(bases)) & pl.col("ts").is_between(since_ms, until_ms)
        )


def _history(start: int = HISTORY_FROM_MS) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    rng = np.random.default_rng(7)
    hours = (NOW - start) // HOUR
    f: list[pl.DataFrame] = []
    p: list[pl.DataFrame] = []
    c: list[pl.DataFrame] = []
    for k, base in enumerate(BASES):
        ft = start + np.arange(0, hours, 8) * HOUR
        rate = rng.normal(5e-5 * (k % 4 + 1), 1e-4, ft.shape[0])
        f.append(pl.DataFrame({"base": base, "ts": ft, "funding": rate}))
        ts = start + np.arange(hours) * HOUR
        p.append(pl.DataFrame({"base": base, "ts": ts, "close": rng.normal(2e-4, 3e-4, hours)}))
        price = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, hours)))
        c.append(pl.DataFrame({"base": base, "ts": ts, "close": price}))
    return pl.concat(f), pl.concat(p), pl.concat(c)


@pytest.fixture(scope="module")
def history() -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    return _history()


def _old_package() -> Any:
    """Konfiguracja z pakietu wytrenowana 8 dni przed `NOW` (trening należny)."""
    cfg, model = load_carry()
    return replace(cfg, trained_at=datetime.fromtimestamp((NOW - 8 * DAY) / 1000, UTC)), model


def _job(data: FakeData, store: InMemoryCarryStore) -> CarryJob:
    cfg, model = _old_package()
    return CarryJob(store, data, cfg, model, BASES, quote="USDT", threads=2)  # type: ignore[arg-type]


GOOD = {"n": 20, "hit_rate": 0.8, "mean_net": 0.001}
WF = Backtest(n=40, hit_rate=0.8, mean_net=0.002, months=8, months_positive=7, mean_p=0.78)


def test_status_needs_edge_in_last_year_at_both_entries() -> None:
    """S26 i recenzja S9, W3: typ włącza się tylko przy przewadze w ostatnim roku testu także
    przy wejściu godzinę po decyzji; słabszy test przy takim wejściu też go wyłącza."""
    assert carry_status(WF, GOOD, WF, GOOD) is Status.TEST
    assert carry_status(WF, {**GOOD, "n": 9}, WF, GOOD) is Status.DISABLED
    assert carry_status(WF, GOOD, WF, {**GOOD, "hit_rate": 0.55}) is Status.DISABLED
    assert carry_status(WF, GOOD, WF, {**GOOD, "mean_net": 0.0}) is Status.DISABLED
    assert carry_status(WF, GOOD, replace(WF, n=20), GOOD) is Status.DISABLED
    assert carry_status(replace(WF, hit_rate=0.5), GOOD, WF, GOOD) is Status.DISABLED


def test_package_model_is_disabled_after_two_weeks_without_training() -> None:
    cfg, _ = load_carry()
    fresh = replace(cfg, recent=GOOD, entry_1h_recent=GOOD, entry_1h=WF)
    t = fresh.trained_ms
    assert fresh.live_status([], now_ms=t + MAX_MODEL_AGE_MS).value == "testowy"
    assert fresh.live_status([], now_ms=t + MAX_MODEL_AGE_MS + 1).value == "wyłączony"
    assert fresh.extra_reasons(t + MAX_MODEL_AGE_MS + 1) == ["model_nieaktualny"]
    # wyłączony pakiet: brak przewagi w ostatnim roku (S26), powód podany wprost
    assert cfg.extra_reasons(t) == ["brak_przewagi_w_ostatnim_roku"]
    only_now = replace(cfg, recent=GOOD)
    assert only_now.extra_reasons(t) == ["brak_przewagi_przy_wejsciu_po_1h"]
    assert only_now.live_status([], now_ms=t).value == "wyłączony"


def test_ranks_ignore_pairs_without_data() -> None:
    """Recenzja S9, D6: para bez premii w chwili decyzji nie przesuwa rang pozostałych."""
    f, p, c = _history(HISTORY_FROM_MS + 400 * DAY)
    t = HISTORY_FROM_MS + 459 * DAY
    gap = p.filter(~((pl.col("base") == "P00") & (pl.col("ts") == t - HOUR)))
    full = carry_panel(BASES[1:], [t], f, p, c).sort("base")
    holed = carry_panel(BASES, [t], f, gap, c).sort("base")
    assert holed.filter(pl.col("base") == "P00")["xs_prem"].to_list() == [None]
    rest = holed.filter(pl.col("base") != "P00")
    assert rest["xs_prem"].to_list() == pytest.approx(full["xs_prem"].to_list())
    assert max(rest["xs_prem"].to_list()) == pytest.approx(1.0)  # 19 par, najwyższa = 19/19


def test_worker_trains_weekly_saves_and_reloads(
    history: tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame],
) -> None:
    store = InMemoryCarryStore()
    data = FakeData(*history)
    job = _job(data, store)
    assert job.train_due(NOW)
    artifact = job.train(NOW, log=lambda _: None)
    assert artifact is not None
    # dane od początku historii do chwili treningu, wszystkie trzy serie
    assert {(k, s) for k, s, _ in data.calls} == {
        ("funding", HISTORY_FROM_MS), ("premium", HISTORY_FROM_MS), ("closes", HISTORY_FROM_MS)
    }  # fmt: skip
    row = store.latest_model()
    assert row is not None
    assert row.artifact_id == artifact == job.config.artifact_id
    assert row.trained_ms == NOW // 1000 * 1000 == job.config.trained_ms
    assert row.config["features_version"] == "2026-12-15"
    assert (
        row.config["status"]
        == carry_status(
            job.config.walk_forward,
            job.config.recent,
            job.config.entry_1h,
            job.config.entry_1h_recent,
        ).value
    )
    assert not job.train_due(NOW + TRAIN_EVERY_MS - 1)
    assert job.train_due(NOW + TRAIN_EVERY_MS)
    # recenzja S11, B1: wejście po godzinie ocenia te same sygnały modelu produkcyjnego
    assert row.config["entry_1h"]["walk_forward"]["n"] == row.config["walk_forward"]["n"]
    assert row.config["entry_1h"]["walk_forward"]["mean_p"] == row.config["walk_forward"]["mean_p"]
    # ten sam wynik co polecenie `python -m goatcash.signals carry` na tych samych danych
    f, p, c = history
    cli = train_carry(f, p, c, version="x", source="y", exchange="bybit",
                      trained_at=datetime.fromtimestamp(NOW // 1000, UTC), threads=2)  # fmt: skip
    assert cli.manifest_sha256 == row.manifest_sha256
    assert cli.doc["walk_forward"] == row.config["walk_forward"]
    assert cli.doc["entry_1h"] == row.config["entry_1h"]
    # drugi proces (restart workera) z modelem z pakietu wczytuje nowszy model z bazy
    other = _job(FakeData(*history), store)
    assert other.reload(NOW) == artifact
    assert other.config == job.config
    x = np.zeros((3, len(other.model.feature_names)))
    assert other.model.predict(x) == pytest.approx(job.model.predict(x))
    assert other.reload(NOW) is None  # już wczytany
    # te same dane = ten sam model: nic nowego w bazie
    again = _job(FakeData(*history), store)
    assert again.train(NOW + 60_000, log=lambda _: None) is None
    assert len(store.models) == 1


def test_first_deploy_trains_at_once_and_transient_errors_are_retried(
    history: tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame],
) -> None:
    """Recenzja S11, W1: pusta tabela `carry_models` = trening od razu (model z pakietu ma
    mniej niż 7 dni). W2: błąd odczytu bazy w `reload` nie odrzuca modelu na stałe."""
    cfg, model = load_carry()
    fresh_pkg = replace(cfg, trained_at=datetime.fromtimestamp((NOW - DAY) / 1000, UTC))
    store = InMemoryCarryStore()
    job = CarryJob(store, FakeData(*history), fresh_pkg, model, BASES, quote="USDT")  # type: ignore[arg-type]
    assert job.train_due(NOW)
    src = _job(FakeData(*history), InMemoryCarryStore())
    assert src.train(NOW, log=lambda _: None) is not None
    store.models.extend(src.store.models)  # type: ignore[attr-defined]
    job2 = CarryJob(store, FakeData(*history), fresh_pkg, model, BASES, quote="USDT")  # type: ignore[arg-type]
    assert not job2.train_due(NOW)  # w bazie już jest model: tydzień od treningu pakietu

    class Flaky(InMemoryCarryStore):
        fail = True

        def model_files(self, artifact_id: str) -> dict[str, str] | None:
            if self.fail:
                self.fail = False
                raise RuntimeError("połączenie zerwane")
            return super().model_files(artifact_id)

    flaky = Flaky()
    flaky.models.extend(store.models)
    j = _job(FakeData(*history), flaky)
    with pytest.raises(RuntimeError):
        j.reload(NOW)
    assert j.reload(NOW) == store.models[0][0].artifact_id  # w kolejnym kroku się udaje


def test_future_training_date_is_stale() -> None:
    """Recenzja S11, D5: data treningu z przyszłości nie może trzymać typu włączonego."""
    cfg, _ = load_carry()
    fresh = replace(cfg, recent=GOOD, entry_1h_recent=GOOD, entry_1h=WF)
    assert fresh.stale(fresh.trained_ms - 6 * 60_000)
    assert not fresh.stale(fresh.trained_ms - 4 * 60_000)


def test_incomplete_history_postpones_training(
    history: tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame],
) -> None:
    """Ingest uzupełnia historię premii wstecz: dopóki nie sięga 2023-01-01 u ≥ 90% par,
    trening czeka (ponowienie za `TRAIN_RETRY_MS`)."""
    f, p, c = history
    late = HISTORY_FROM_MS + 30 * DAY
    short = p.filter((pl.col("ts") >= late) | (pl.col("base").is_in(BASES[:17])))
    store = InMemoryCarryStore()
    job = _job(FakeData(f, short, c), store)
    with pytest.raises(IncompleteHistoryError, match="17 z 20"):
        job.train(NOW)
    assert store.models == []
    assert not job.train_due(NOW + TRAIN_RETRY_MS - 1)
    assert job.train_due(NOW + TRAIN_RETRY_MS)
    stale = f.filter(pl.col("ts") < NOW - 2 * DAY)  # funding nie dociera
    with pytest.raises(IncompleteHistoryError, match="0 z 20"):
        _job(FakeData(stale, p, c), InMemoryCarryStore()).train(NOW)


def _stored(store: InMemoryCarryStore) -> tuple[StoredCarryModel, dict[str, str]]:
    m, files = store.models[0]
    return m, files


def test_reload_rejects_tampered_foreign_or_older_models(
    history: tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame],
) -> None:
    src = InMemoryCarryStore()
    job = _job(FakeData(*history), src)
    assert job.train(NOW, log=lambda _: None) is not None
    good, files = _stored(src)

    def fresh_job(m: StoredCarryModel, fl: dict[str, str]) -> CarryJob:
        st = InMemoryCarryStore()
        st.models.append((m, fl))
        return _job(FakeData(*history), st)

    # plik modelu zmieniony po zapisie: SHA-256 się nie zgadza, bieżący model zostaje
    tampered = {**files, "model.txt": files["model.txt"].replace("tree", "tree ", 1)}
    j = fresh_job(good, tampered)
    before = j.config
    with pytest.raises(ValueError, match="SHA-256"):
        j.reload(NOW)
    assert j.config == before
    assert j.reload(NOW) is None  # odrzucony zapamiętany: bez ponownej próby co godzinę
    # model z innego kodu cech
    doc = copy.deepcopy(good.config)
    doc["features_version"] = "2026-01-01"
    with pytest.raises(ValueError, match="innego kodu cech"):
        fresh_job(replace(good, config=doc), files).reload(NOW)
    # status w zapisie inny niż wynik testu
    doc = copy.deepcopy(good.config)
    doc["status"] = "testowy" if doc["status"] == "wyłączony" else "wyłączony"
    with pytest.raises(ValueError, match="status"):
        config_from_doc(doc)
    # starszy niż bieżący: zostaje bieżący
    j = fresh_job(good, files)
    j.config = replace(j.config, trained_at=datetime.fromtimestamp(NOW / 1000 + 60, UTC))
    assert j.reload(NOW) is None
    # pliki niepełne
    with pytest.raises(ValueError, match="niepełna"):
        model_from_files({k: v for k, v in files.items() if k != "calibration.json"}, "0" * 64)


def test_history_start_matches_universe() -> None:
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    assert load_universe().start_ms == HISTORY_FROM_MS
