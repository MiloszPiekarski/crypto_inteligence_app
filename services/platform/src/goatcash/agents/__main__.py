"""`python -m goatcash.agents <polecenie>`: proces worker i raport walk-forward (roadmapa E7).

- `worker`: jeden proces na staging (decyzja właściciela 27.11.2026: worker cech ruszy
  w E7): cechy po `candle.closed` (grupa `features`, kod E5), dowody agentów po
  `features.ready` (grupa `agents`) i po nich ocena aktywa (E9: fuzja, ocena ryzyka,
  komunikaty; bez przypiętych parametrów fuzji ocena nie powstaje), Evaluator co godzinę,
  przekaźnik outbox dla `features.ready`, `evidence.published` i `assessment.updated`.
  Przy pierwszym starcie, gdy w `feature_values` nie ma żadnej wartości bieżącego zbioru
  `fs-1p` dla pary, liczy jej pełną historię cech (E5), para po parze z heartbeatem.
  Konto bazy: `goatcash_worker` (`GOATCASH_DATABASE_URL`, bez `SET ROLE`), Valkey:
  `GOATCASH_VALKEY_URL`.
- `ml-check [--dir KATALOG] [--id ID]`: czy artefakt modelu ML (E8) wczytuje się z wolumenu
  (SHA-256 plików i identyfikator; domyślnie przypięty w `config/ml_forecaster.json` i katalog
  `GOATCASH_ML_ARTIFACT_DIR`); kod 1 z powodem, gdy nie (`install-model.sh`, `ml-model.yml`).
- `report [--until YYYY-MM-DD]`: kalibracja i ocena walk-forward na historii z bazy (sesja
  tylko do odczytu); na wyjściu raport (markdown), parametry (JSON) i raport (JSON) między
  znacznikami. Kod ≠ 0, gdy dowód łamie Evidence v1, raport jest niekompletny albo
  dopasowanie nie powiodło się (dowód G7p, workflow `agents-report.yml`). Po raporcie sekcja
  „Rozmiar danych” (tabele analityczne i cała baza; pomiar po przeliczeniu cech z decyzji 9,
  E7), tylko w markdownie, poza `walkforward.json` i jego skrótami.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import socket
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import psycopg

if TYPE_CHECKING:
    from goatcash.agents._impl.registry import AgentSet

HOUR_MS = 3_600_000
HEARTBEAT = Path("/tmp/goatcash-worker.heartbeat")  # noqa: S108 (plik zdrowia w kontenerze)
SETTLE_EVERY_S = 3600
REQUIRED_AGENTS = {"trend", "risk", "regime", "historical", "baseline_50", "baseline_freq"}
# Zdarzenia z outbox publikowane po kroku agentów: dowody (E7) i oceny (E9, ADR-0003: każdy
# proces publikuje tylko własne typy).
AGENT_EVENTS = ("evidence.published", "assessment.updated")


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"brak zmiennej środowiska {name}")
    return value


def _connect(url: str, *, read_only: bool = False) -> psycopg.Connection[Any]:
    options = "-c default_transaction_read_only=on" if read_only else ""
    # connect_timeout (#464): nawiązanie połączenia nie wisi bez końca, gdy baza nie odpowiada
    # (worker i raporty mają jedno połączenie na wątek; healthcheck heartbeat restartuje proces,
    # gdy wywołanie na otwartym połączeniu się zawiesi)
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://"),
        autocommit=True,
        options=options,
        connect_timeout=10,
    )


def _universe() -> list[Any]:
    from goatcash.features.api import Pair  # noqa: PLC0415
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    u = load_universe()
    return [Pair(b.symbol, u.quote.symbol) for b in u.bases]


@dataclass
class WorkerWiring:
    """Zależności procesu worker zbudowane przez `wire_worker` (bez pętli i bez Valkey)."""

    feature_job: Any
    agent_worker: Any
    narration: Any  # NarrationJob: zadanie narracji (test wywołuje je bez wątku)
    narrations: Any  # BackgroundNarrations: kolejka w tle, którą worker zleca narracje
    outbox: Any
    signals: Any = None  # SignalJob (E19a): rozliczenie i nowe sygnały co godzinę
    notifications: Any = None  # PostgresNotificationStore (E19c): kolejka powiadomień
    carry: Any = None  # CarryJob (S9, decyzja S25): carry co godzinę, decyzja co 8 h
    forecasts: Any = None  # ForecastJob (S14, decyzja S32): dziennik prognoz i strażnik
    shadow: Any = None  # ShadowJob (S16, decyzja S34): tryb cienia hipotez kierunkowych
    shadow_h2: Any = None  # H2Job (S18): H2 w trybie cienia, model miesiąca i decyzja 06:00
    shadow_h3: Any = None  # H3Job (S20): H3 w trybie cienia, decyzja 00:00 ze stablecoinów
    volatility: Any = None  # VolatilityJob (S27b, decyzja S47): prognoza wahań do 00:15
    quarterly: Any = None  # QuarterlyLedgerJob (S26b): dziennik kontraktów z datą wygaśnięcia


# Połączenia procesu worker z bazą (konto `goatcash_worker`), gdy wszystkie są już otwarte:
# cechy (zapis i źródło cen), dowody, źródło agentów, Ledger, outbox, status DQ i zapis ocen
# (8) oraz narracje: odczyt ocen, zapis narracji i odczyt dowodów (3). Limit konta
# w `ensure-writer-role.sh` ma zapas na raporty tym samym kontem obok działającego workera
# (`agents-report.yml`, `ml-report.yml`) i na ponowne połączenie po zerwaniu; pilnuje tego
# test bazy (`test_worker_narrates_within_role_connection_limit`). Lekcje 08.12.2026: przy
# limicie 10 połączenie odczytu dowodów narracji było 11. Od E19a (ADR-0011) Ledger sygnałów
# (12.; źródło cen modelu sygnałów dopiero przy włączonym typie: 14.) i od E19c kolejka
# powiadomień (13.), od S9 dziennik carry i odczyt danych carry (14. i 15.).
WORKER_DB_CONNECTIONS = 15
SIGNALS_DELAY_MS = 5 * 60_000  # sygnały 5 min po pełnej godzinie (świece godziny zapisane)
SIGNALS_RETRY_MS = 5 * 60_000
SIGNALS_TRIES = 3
NOTIFY_LOOKBACK_MS = 48 * HOUR_MS


def wire_worker(url: str, valkey_url: str, now_ms: Callable[[], int] | None = None) -> WorkerWiring:
    """Zależności workera po kolei (start procesu); `now_ms` tylko dla testu bazy."""
    from goatcash.agents._impl.derivatives import (  # noqa: PLC0415
        DerivativesCache,
        PostgresDerivativesReader,
    )
    from goatcash.agents._impl.pgstore import PostgresEvidenceStore  # noqa: PLC0415
    from goatcash.agents._impl.registry import (  # noqa: PLC0415
        build_agents,
        load_ml_artifact,
        load_params,
        load_registry,
    )
    from goatcash.agents._impl.worker import AgentWorker, utc_now_ms  # noqa: PLC0415
    from goatcash.common.api import package_version  # noqa: PLC0415
    from goatcash.features.api import (  # noqa: PLC0415
        FeatureJob,
        PostgresExoSource,
        PostgresFeatureStore,
        PostgresRefSource,
    )
    from goatcash.ledger.api import PostgresLedgerStore  # noqa: PLC0415
    from goatcash.marketdata.api import PostgresStore  # noqa: PLC0415

    clock = now_ms or utc_now_ms
    feature_store = PostgresFeatureStore(_connect(url))
    # E5 (rozmowa 03): zadanie liczy też fs-1 na żywo (bez zdarzeń); dane spoza świec czyta tym
    # samym połączeniem co świece (oba tylko odczyt w autocommit, w wątku pętli), więc budżet
    # `WORKER_DB_CONNECTIONS` bez zmian
    ref_conn = _connect(url)
    job = FeatureJob(
        feature_store,
        PostgresRefSource(ref_conn),
        code_version=package_version(),
        exo=PostgresExoSource(ref_conn),
    )
    HEARTBEAT.touch()
    recompute_missing(job, _connect(url), clock())
    specs = load_registry()
    params = load_params()
    universe = _universe()
    ml_artifact, ml_missing = load_ml_artifact()
    agent_set = build_agents(
        specs, params, universe, ml_artifact=ml_artifact, ml_missing=ml_missing
    )
    for name, reason in sorted(agent_set.disabled.items()):
        print(f"worker: agent {name} wyłączony: {reason}")
    evidence_conn = _connect(url)
    evidence = PostgresEvidenceStore(evidence_conn)
    evidence.ensure_agents([s for s in specs if s.name not in agent_set.disabled])
    # Agent Derivatives (E7 pełne): odczyt fundingu i OI tym samym połączeniem co dowody
    # (ten sam wątek, kolejno), więc bez 16. połączenia konta workera.
    derivatives = DerivativesCache(
        PostgresDerivativesReader(
            lambda sql, params: evidence_conn.execute(sql, params).fetchall()
        ),
        universe[0].quote if universe else "USDT",
    )
    narration = narration_job(url, valkey_url, now_ms)
    narrations = narration_runner(narration)
    agent_worker = AgentWorker(
        source=PostgresRefSource(_connect(url)),
        evidence=evidence,
        ledger=PostgresLedgerStore(_connect(url)),
        agents=agent_set,
        universe=universe,
        now_ms=clock,
        assessments=assessment_job(url, evidence, agent_set),
        narrations=narrations.submit,
        derivatives=derivatives,
    )
    outbox = PostgresStore(_connect(url))
    from goatcash.alerts.api import PostgresNotificationStore  # noqa: PLC0415

    signals = signal_job(url, universe)
    return WorkerWiring(
        job,
        agent_worker,
        narration,
        narrations,
        outbox,
        signals,
        PostgresNotificationStore(lambda: _connect(url)),
        carry_job(url, universe),
        forecast_job(signals, universe),
        shadow_job(signals, universe),
        shadow_h2_job(signals, universe),
        shadow_h3_job(signals, universe),
        volatility_job(signals, universe),
        quarterly_ledger_job(signals),
    )


def forecast_job(signals: Any, universe: list[Any]) -> Any:
    """Dziennik prognoz na żywo (S14, decyzja S32) na połączeniu dziennika sygnałów (bez
    nowego połączenia konta worker): zapis co 6 h, rozliczenie i strażnik co godzinę."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import ForecastJob, PostgresForecastStore  # noqa: PLC0415

    store = signals.store
    return ForecastJob(
        PostgresForecastStore(store.connection),
        store,
        [p.base for p in universe],
        quote=load_universe().quote.symbol,
    )


def shadow_job(signals: Any, universe: list[Any]) -> Any:
    """Tryb cienia (S16, decyzja S34) na połączeniu dziennika sygnałów: decyzja H1
    w poniedziałek 00:00 UTC, rozliczenie co godzinę. Zła konfiguracja preregistracji
    wyłącza tylko tryb cienia (bez zatrzymania workera)."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import PostgresShadowStore, ShadowJob, load_shadow  # noqa: PLC0415

    try:
        cfg = load_shadow()
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia wyłączony")
        return None
    store = signals.store
    return ShadowJob(
        cfg,
        PostgresShadowStore(store.connection),
        store,
        [p.base for p in universe],
        quote=load_universe().quote.symbol,
    )


def shadow_h2_job(signals: Any, universe: list[Any]) -> Any:
    """H2 w trybie cienia (S18) na połączeniu dziennika sygnałów: model miesiąca (trening na
    danych z bazy, zapis raz) i decyzja codziennie o 06:00 UTC. Zła konfiguracja wyłącza tylko
    H2."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        H2Job,
        PostgresH2Data,
        PostgresModelStore,
        PostgresShadowStore,
        load_shadow,
    )

    try:
        cfg = load_shadow()
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia H2 wyłączony")
        return None
    if cfg.model is None:
        return None
    conn = signals.store.connection
    return H2Job(
        cfg.model,
        cfg.sprt,
        PostgresShadowStore(conn),
        PostgresModelStore(conn),
        PostgresH2Data(conn),
        [p.base for p in universe],
        quote=load_universe().quote.symbol,
    )


def shadow_h3_job(signals: Any, universe: list[Any]) -> Any:
    """H3 w trybie cienia (S20) na połączeniu dziennika sygnałów: decyzja codziennie o 00:00
    UTC z podaży stablecoinów, rozliczenie na świecach Binance. Zła konfiguracja wyłącza tylko
    H3; bez BTC i ETH w uniwersum H3 nie działa (nogi z preregistracji)."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        H3Job,
        PostgresH2Data,
        PostgresShadowStore,
        load_shadow,
    )

    try:
        cfg = load_shadow()
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia H3 wyłączony")
        return None
    if cfg.stable is None:
        return None
    missing = sorted(set(cfg.stable.assets) - {p.base for p in universe})
    if missing:  # ślad w logu zamiast cichego wyłączenia (recenzja S20, D3)
        logging.getLogger("goatcash.signals").warning(
            "worker: tryb cienia H3 wyłączony: brak w uniwersum %s", ", ".join(missing)
        )
        return None
    conn = signals.store.connection
    return H3Job(
        cfg.stable,
        cfg.sprt,
        PostgresShadowStore(conn),
        PostgresH2Data(conn),
        quote=load_universe().quote.symbol,
    )


def volatility_job(signals: Any, universe: list[Any]) -> Any:
    """Prognoza wahań (S27b, decyzja S47) na połączeniu dziennika sygnałów: decyzja 00:00–00:15
    UTC na świecach Binance (`ext_klines`, jak w teście) i rozliczenie. Zła konfiguracja
    wyłącza tylko prognozę wahań."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        PostgresH2Data,
        PostgresVolatilityStore,
        VolatilityJob,
        load_volatility,
    )

    try:
        cfg = load_volatility()
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: prognoza wahań wyłączona")
        return None
    conn = signals.store.connection
    return VolatilityJob(
        cfg,
        PostgresVolatilityStore(conn),
        PostgresH2Data(conn),
        [p.base for p in universe],
        quote=load_universe().quote.symbol,
    )


def quarterly_ledger_job(signals: Any) -> Any:
    """Dziennik sygnałów „kontrakt z datą wygaśnięcia” (S26b) na połączeniu dziennika sygnałów:
    zapis pierwszego sygnału każdego kontraktu (przed faktem) i rozliczenie po wygaśnięciu."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        PostgresQuarterlyLedger,
        PostgresQuarterlyReader,
        QuarterlyLedgerJob,
        load_quarterlies,
    )

    try:
        cfgs = load_quarterlies()
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: dziennik kwartalny wyłączony")
        return None
    conn = signals.store.connection
    return QuarterlyLedgerJob(
        cfgs,
        PostgresQuarterlyReader.on(conn),
        PostgresQuarterlyLedger(conn),
        quote=load_universe().quote.symbol,
    )


def quarterly_step(w: WorkerWiring, now: int) -> None:
    """Dziennik kwartalny (S26b): błąd nie blokuje sygnałów; zapis jest idempotentny, a
    rozliczenie wraca w następnej godzinie."""
    if w.quarterly is None:
        return
    try:
        r = w.quarterly.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: dziennik kwartalny")
        return
    print(
        f"worker: dziennik kwartalny: zapisane {r.recorded}, rozliczone {r.settled}, "
        f"bez cen (void) {r.voided}, błędy: {'; '.join(r.failed) or 'nie'}"
    )


def volatility_step(w: WorkerWiring, now: int) -> None:
    """Prognoza wahań (S27b): błąd nie blokuje sygnałów ani trybu cienia; zapis decyzji jest
    idempotentny, rozliczenie wraca w następnej godzinie."""
    if w.volatility is None:
        return
    try:
        r = w.volatility.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: prognoza wahań")
        return
    print(
        f"worker: prognoza wahań: twierdzenia {r.recorded}, abstencje {r.abstained}, "
        f"rozliczone {r.settled}, brak danych: {', '.join(r.missing) or 'nie'}"
        f"{' (' + r.reason + ')' if r.reason else ''}"
    )


def shadow_h3_step(w: WorkerWiring, now: int) -> None:
    """H3 (S20): błąd nie blokuje sygnałów, H1 ani H2; zapis decyzji jest idempotentny,
    a rozliczenie wraca w następnej godzinie."""
    if w.shadow_h3 is None:
        return
    try:
        r = w.shadow_h3.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia H3")
        return
    st = r.state
    test = "brak" if st is None else f"{st.status} ({st.hits} z {st.weeks}, LLR {st.llr:.3f})"
    rule = (
        "brak"
        if r.growth is None or r.threshold is None
        else f"wzrost {r.growth:.4f}, próg {r.threshold:.4f}"
    )
    print(
        f"worker: tryb cienia H3: rozliczone {r.settled} (bez danych {r.void}), decyzja "
        f"{'zapisana' if r.recorded else 'nie'}{' (' + r.reason + ')' if r.reason else ''}, "
        f"reguła: {rule}, test {test}, brak danych: {', '.join(r.missing) or 'nie'}"
    )


def shadow_h2_step(w: WorkerWiring, now: int) -> None:
    """H2 (S18): błąd nie blokuje sygnałów ani H1; zapis decyzji i modelu jest idempotentny,
    a rozliczenie i trening wracają w następnej godzinie."""
    if w.shadow_h2 is None:
        return
    try:
        r = w.shadow_h2.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia H2")
        return
    st = r.state
    test = "brak" if st is None else f"{st.status} ({st.hits} z {st.weeks}, LLR {st.llr:.3f})"
    print(
        f"worker: tryb cienia H2: rozliczone {r.settled} (bez danych {r.void}), {r.model}, "
        f"decyzja {'zapisana (' + str(r.picks) + ' par)' if r.recorded else 'nie'}, test {test}, "
        f"brak danych: {', '.join(r.missing) or 'nie'}, pary bez świec: "
        f"{', '.join(r.skipped) or 'brak'}"
    )


def shadow_step(w: WorkerWiring, now: int) -> None:
    """Tryb cienia (S16): błąd nie blokuje sygnałów ani powiadomień; zapis decyzji jest
    idempotentny, a rozliczenie wraca w następnej godzinie."""
    if w.shadow is None:
        return
    try:
        r = w.shadow.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: tryb cienia")
        return
    st = r.state
    test = "brak" if st is None else f"{st.status} ({st.hits} z {st.weeks}, LLR {st.llr:.3f})"
    skipped = ", ".join(r.skipped or []) or "brak"
    print(
        f"worker: tryb cienia: rozliczone {r.settled} (bez danych {r.void}), decyzja "
        f"{'zapisana' if r.recorded else 'nie'}, test {test}, pary bez świec: {skipped}"
    )


def carry_job(url: str, universe: list[Any]) -> Any:
    """Carry (S9, decyzja S25): model i wynik walk-forward z pakietu (`config/carry`), dane
    z bazy (funding i premia giełdy z konfiguracji, ceny `candles_ref`); typ `wyłączony` nie
    daje sygnałów, ale rozliczenia trwają."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        CarryJob,
        PostgresCarryData,
        PostgresCarryStore,
        load_carry,
    )

    try:
        cfg, model = load_carry()
    except Exception:  # recenzja S9, W7: zły artefakt carry nie zatrzymuje workera
        logging.getLogger("goatcash.signals").exception("worker: carry wyłączone (konfiguracja)")
        return None
    quote = load_universe().quote.symbol
    store = PostgresCarryStore(lambda: _connect(url))
    data = PostgresCarryData(lambda: _connect(url), exchange=cfg.exchange, quote=quote)
    print(f"worker: carry {cfg.version} na {cfg.exchange}, model {cfg.artifact_id}")
    return CarryJob(store, data, cfg, model, [p.base for p in universe], quote=quote)


def signal_job(url: str, universe: list[Any]) -> Any:
    """Zadanie sygnałów E19a (ADR-0011): typy i statusy z `goatcash/signals/config/types.json`;
    model typu włączonego z `GOATCASH_SIGNALS_MODEL_DIR/<artifact_id>` (SHA-256 manifestu
    przypięty w `types.json`). Bez włączonych typów (stan po S0) tylko rozliczenia."""
    from goatcash.features.api import PostgresRefSource  # noqa: PLC0415
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415
    from goatcash.signals.api import (  # noqa: PLC0415
        ModelPredictor,
        PostgresSignalStore,
        SignalJob,
        load_model,
        load_types,
    )

    types = load_types()
    store = PostgresSignalStore(lambda: _connect(url))
    predictor = None
    if types.enabled:
        base = Path(os.environ.get("GOATCASH_SIGNALS_MODEL_DIR", "/models/signals"))
        models: dict[tuple[str, str], Any] = {}
        for t in types.enabled:
            assert t.model is not None  # noqa: S101 (load_types: włączony typ ma model)
            try:
                models[(t.key, t.side)] = load_model(
                    base / t.model.artifact_id, expected_sha256=t.model.manifest_sha256
                )
            except (ValueError, OSError) as exc:  # brak albo zmieniony artefakt: tylko ten typ
                print(f"worker: sygnały: typ {t.key} {t.side} bez modelu ({exc}), bez kandydatów")
        if models:
            predictor = ModelPredictor(
                ReconnectingRefSource(lambda: PostgresRefSource(_connect(url))), universe, models
            )
    enabled = ", ".join(f"{t.key} {t.side}" for t in types.enabled) or "brak (Brak sygnału)"
    print(f"worker: sygnały {types.version}, włączone typy: {enabled}")
    return SignalJob(store, types, predictor, quote=load_universe().quote.symbol)


class ReconnectingRefSource:
    """Źródło świec odtwarzane raz po zerwaniu połączenia z bazą (restart Postgresa): bez tego
    predyktor sygnałów po restarcie bazy rzucał wyjątek w każdym kroku aż do restartu workera,
    a rozliczenia działały dalej (audyt 14.12.2026, D5)."""

    def __init__(self, make: Callable[[], Any]) -> None:
        self._make = make
        self._source: Any = None

    def _run[R](self, op: Callable[[Any], R]) -> R:
        for attempt in (1, 2):
            try:
                if self._source is None:
                    self._source = self._make()
                return op(self._source)
            except (psycopg.OperationalError, psycopg.InterfaceError):
                self._source = None
                if attempt == 2:  # noqa: PLR2004
                    raise
        raise RuntimeError("nieosiągalne")  # pragma: no cover

    def pairs(self) -> Sequence[Any]:
        return self._run(lambda s: s.pairs())

    def ref_bars(self, pair: Any, *, close_until_ms: int, known_at_ms: int | None) -> Sequence[Any]:
        return self._run(
            lambda s: s.ref_bars(pair, close_until_ms=close_until_ms, known_at_ms=known_at_ms)
        )


def worker_main() -> int:  # noqa: PLR0915 (pętla procesu)
    import redis  # noqa: PLC0415

    from goatcash.common.api import package_version  # noqa: PLC0415
    from goatcash.features.api import FEATURES_READY, StreamConsumer  # noqa: PLC0415
    from goatcash.marketdata.api import relay_outbox  # noqa: PLC0415

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    producer = f"worker@{package_version()}"
    valkey_url = _env("GOATCASH_VALKEY_URL")
    w = wire_worker(_env("GOATCASH_DATABASE_URL"), valkey_url)
    job, agent_worker, narrations, outbox = w.feature_job, w.agent_worker, w.narrations, w.outbox
    client = redis.Redis.from_url(valkey_url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    host = socket.gethostname()
    features = StreamConsumer(client, beating(job.on_candle_closed), consumer=host)  # pyright: ignore[reportArgumentType]
    agents = StreamConsumer(
        client,  # pyright: ignore[reportArgumentType]
        beating(agent_worker.on_features_ready),
        consumer=host,
        stream=f"ev:{FEATURES_READY}",
        group="agents",
    )
    features.ensure_group()
    agents.ensure_group()
    stop = {"now": False}

    def on_signal(*_: object) -> None:
        stop["now"] = True

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    print(
        f"worker: start {producer}, fs-1p {job.version}, fs-1 {job.fs1_version}, "
        f"agenci: {len(agent_worker.agents.agents)}"
    )
    last_settle = 0.0
    schedule = SignalSchedule()
    # E13 (rozmowa 08): alerty użytkowników co przebieg pętli, tylko z GOATCASH_ALERTS_ENABLED=1
    # i kontem goatcash_alerts (goatcash.alerts, job.py); domyślnie wyłączone
    from goatcash.alerts.api import alerts_job_from_env  # noqa: PLC0415

    alerts = alerts_job_from_env()
    while not stop["now"]:
        features.step(block_ms=1000)
        relay_outbox(outbox, client, producer=producer, types=(FEATURES_READY,))  # pyright: ignore[reportArgumentType]
        agents.step(block_ms=1000)
        relay_outbox(  # pyright: ignore[reportArgumentType]
            outbox,
            client,  # pyright: ignore[reportArgumentType]
            producer=producer,
            types=AGENT_EVENTS,
        )
        if time.monotonic() - last_settle >= SETTLE_EVERY_S:
            settled, unsettleable = agent_worker.settle_due()
            print(f"worker: Evaluator: rozliczone {settled}, nierozliczalne {unsettleable}")
            last_settle = time.monotonic()
        now = int(time.time() * 1000)
        alerts_step(alerts, now)
        if w.signals is not None and schedule.due(now):
            try:
                res = w.signals.run(now)
                print(
                    f"worker: sygnały: rozliczone {res.settled}, kandydaci {res.candidates}, "
                    f"zapisane {res.written}"
                )
                carry_ok = carry_step(w, now)
                # świeży czas: carry (z cotygodniowym treningiem) mógł trwać długo (S14, W6)
                forecast_step(w, int(time.time() * 1000))
                shadow_step(w, int(time.time() * 1000))
                shadow_h2_step(w, int(time.time() * 1000))
                shadow_h3_step(w, int(time.time() * 1000))
                volatility_step(w, int(time.time() * 1000))
                quarterly_step(w, int(time.time() * 1000))
                notify_step(w, now)
                if carry_ok:
                    schedule.done(now)
                else:
                    schedule.failed(now)
            except Exception:  # ponowienie za 5 min, najwyżej 3 próby w godzinie
                schedule.failed(now)
                logging.getLogger("goatcash.signals").exception("worker: krok sygnałów")
                # tryb cienia nie zależy od sygnałów (recenzja S18, D1): decyzja i zapis są
                # idempotentne, a błąd każdego kroku łapie jego własna funkcja
                shadow_step(w, int(time.time() * 1000))
                shadow_h2_step(w, int(time.time() * 1000))
                shadow_h3_step(w, int(time.time() * 1000))
                volatility_step(w, int(time.time() * 1000))
                quarterly_step(w, int(time.time() * 1000))
        else:
            if w.forecasts is not None and w.forecasts.retry_due(now):
                forecast_step(w, now)  # pary bez świecy decyzji: ponowienie (S14, W3)
            if w.shadow is not None and w.shadow.retry_due(now):
                shadow_step(w, now)  # za mało par ze świecami: ponowienie w godzinie decyzji
            if w.shadow_h2 is not None and w.shadow_h2.retry_due(now):
                shadow_h2_step(w, now)  # dane spóźnione: ponowienie do 06:50 (S18)
            if w.shadow_h3 is not None and w.shadow_h3.retry_due(now):
                shadow_h3_step(w, now)  # błąd w oknie decyzji: ponowienie do 00:50 (S20)
            if w.volatility is not None and w.volatility.retry_due(now):
                volatility_step(w, now)  # świece spóźnione: ponowienie do 00:15 (S27b)
        HEARTBEAT.touch()
    narrations.close()
    return 0


def forecast_step(w: WorkerWiring, now: int) -> None:
    """Dziennik prognoz (S14): błąd nie blokuje sygnałów ani powiadomień; zapis co 6 h jest
    idempotentny, a rozliczenie i strażnik wracają w następnej godzinie."""
    if w.forecasts is None:
        return
    try:
        r = w.forecasts.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: dziennik prognoz")
        return
    skipped = ", ".join(r.skipped or []) or "brak"
    print(
        f"worker: prognozy: rozliczone {r.settled} (bez danych {r.void}), zapisane "
        f"{r.recorded}, ukryte przez strażnika {r.hidden}, pominięte pary: {skipped}"
    )


def carry_step(w: WorkerWiring, now: int) -> bool:
    """Krok carry (S9). Recenzja S9, W7: błąd carry nie blokuje powiadomień sygnałów barier;
    przy błędzie krok jest ponawiany (sygnały i powiadomienia są idempotentne)."""
    if w.carry is None:
        return True
    carry_reload(w, now)
    try:
        rc = w.carry.run(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: krok carry")
        return False
    print(f"worker: carry: rozliczone {rc.settled}, zapisane {rc.written}")
    carry_train(w, now)
    if rc.stale is not None:  # recenzja S9, W6: dane nie dotarły, decyzja przy ponowieniu
        logging.getLogger("goatcash.signals").warning("worker: %s", rc.stale)
        return False
    return True


def carry_reload(w: WorkerWiring, now: int) -> None:
    """Najnowszy model carry z bazy (S11): błąd odczytu albo kontroli zostawia bieżący model."""
    try:
        loaded = w.carry.reload(now)
    except Exception:
        logging.getLogger("goatcash.signals").exception("worker: carry: model z bazy odrzucony")
        return
    if loaded is not None:
        print(
            f"worker: carry: wczytany model {loaded} (trening {w.carry.config.trained_at:%Y-%m-%d})"
        )


def carry_train(w: WorkerWiring, now: int) -> None:
    """Cotygodniowy trening carry po kroku (S11, decyzja S30): decyzje i rozliczenia z tej
    godziny już zapisane; błąd albo niepełna historia = ponowienie za 6 h, bez wpływu na krok."""
    if not w.carry.train_due(now):
        return
    from goatcash.signals.api import IncompleteHistoryError  # noqa: PLC0415

    log = logging.getLogger("goatcash.signals")
    t0 = time.monotonic()
    try:
        trained = w.carry.train(now)
    except IncompleteHistoryError as e:
        log.warning("worker: %s; trening carry później", e)
        return
    except Exception:
        log.exception("worker: trening carry")
        return
    HEARTBEAT.touch()
    try:  # status czyta rozliczenia z bazy; błąd nie psuje kroku (recenzja S11, D3)
        status = w.carry.status(now).value
    except Exception:
        log.exception("worker: carry: status po treningu")
        status = "nieznany"
    print(
        f"worker: carry: trening {time.monotonic() - t0:.0f} s, model "
        f"{trained or 'bez zmian (te same dane)'}, status {status}"
    )


@dataclass
class SignalSchedule:
    """Krok sygnałów raz na godzinę, 5 min po pełnej godzinie; po błędzie ponowienie za 5 min,
    najwyżej `SIGNALS_TRIES` prób w godzinie (audyt 13.12.2026, ustalenie 19: wcześniej błąd
    oznaczał pominięcie całej godziny)."""

    last_hour: int = -1
    tries_hour: int = -1
    tries: int = 0
    next_try_ms: int = 0

    def due(self, now_ms: int) -> bool:
        hour = now_ms // HOUR_MS
        if hour != self.tries_hour:
            self.tries_hour, self.tries = hour, 0
        return (
            hour != self.last_hour
            and now_ms % HOUR_MS >= SIGNALS_DELAY_MS
            and now_ms >= self.next_try_ms
            and self.tries < SIGNALS_TRIES
        )

    def done(self, now_ms: int) -> None:
        self.last_hour = now_ms // HOUR_MS

    def failed(self, now_ms: int) -> None:
        self.tries += 1
        self.next_try_ms = now_ms + SIGNALS_RETRY_MS


def alerts_step(job: Any, now_ms: int) -> None:
    """Alerty użytkowników E13 (rozmowa 08): przebieg reguł najwyżej co 30 s i wysyłka; błędy
    łapie samo zadanie. Bez flagi `GOATCASH_ALERTS_ENABLED=1` zadania nie ma (None)."""
    if job is not None:
        job.tick(now_ms, clock=lambda: int(time.time() * 1000))


def notify_step(w: WorkerWiring, now_ms: int) -> None:
    """Powiadomienia E19c: kolejka ze stanu bazy (sygnały nierozliczone i zamknięte w ostatnich
    48 h; klucz zdarzenia jest idempotentny, więc awaria między zapisem sygnału a kolejką nie
    gubi zdarzenia) i wysyłka na Telegram (tylko z tokenem i chat id w środowisku, nakładka
    compose.telegram.yaml); poranny brief raz dziennie."""
    from goatcash.alerts.api import (  # noqa: PLC0415
        deliver,
        enqueue_brief,
        enqueue_carry,
        enqueue_quarterly,
        enqueue_signals,
        sender_from_env,
    )

    if w.notifications is None:
        return
    store = w.signals.store
    queued = enqueue_signals(w.notifications, store.recent(now_ms - NOTIFY_LOOKBACK_MS))
    if w.carry is not None:
        recent = [
            c
            for c in w.carry.store.history(100)
            if max(c.as_of_ms, c.closed_ms or 0) >= now_ms - NOTIFY_LOOKBACK_MS
        ]
        queued += enqueue_carry(w.notifications, recent)
    if w.quarterly is not None:
        queued += enqueue_quarterly(w.notifications, w.quarterly.store.entries(50), now_ms)
    enabled = len(w.signals.types.enabled)
    queued += int(
        enqueue_brief(
            w.notifications, now_ms, store.unsettled(), store.settled_all(), enabled_types=enabled
        )
    )
    sent, errors = deliver(w.notifications, sender_from_env(), now_ms)
    print(f"worker: powiadomienia: w kolejce {queued}, wysłane {sent}, błędy {errors}")


def narration_job(url: str, valkey_url: str, now_ms: Callable[[], int] | None = None) -> Any:
    """Narrator i Adwokat diabła po ocenie E9 (rozszerzenie 07.12.2026, ADR-0009 pkt 6).

    Bez `ANTHROPIC_API_KEY` narracje powstają z szablonów platformy (ADR-0009 pkt 13).
    Budżet dzienny i wyłącznik są w Valkey (wspólne z procesem api). Zapis kontem
    `goatcash_worker` (`narratives`: SELECT i INSERT), odczyt ocen i dowodów tylko do odczytu:
    trzy połączenia (`WORKER_DB_CONNECTIONS`). Konstrukcja nie łączy się z bazą (połączenia
    przy pierwszym użyciu)."""

    from goatcash.agents._impl.reader import PostgresAnalysisReader  # noqa: PLC0415
    from goatcash.fusion.api import PostgresAssessmentReader  # noqa: PLC0415
    from goatcash.llm.api import (  # noqa: PLC0415
        Gateway,
        NarrationJob,
        Narrator,
        PostgresNarrativeStore,
        ValkeyGuard,
        backups_from_env,
        load_config,
        provider_from_env,
        universe_validator,
        valkey_client,
    )
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    provider = provider_from_env()
    print(
        "worker: narracje "
        + ("z modelem językowym" if provider is not None else "z szablonów (brak klucza LLM)")
    )
    # budżet LLM narracji: limit czasu i bez ponowień redis-py (#461; brak Valkey = szablon)
    client = valkey_client(valkey_url, timeout_s=2.0)
    u = load_universe()
    analysis = PostgresAnalysisReader.from_url(url)
    job = NarrationJob(
        narrator=Narrator(
            Gateway(provider, load_config(), ValkeyGuard(client), backups=backups_from_env()),
            universe_validator(),
        ),
        store=PostgresNarrativeStore.from_url(url, read_only=False),
        assessments=PostgresAssessmentReader.from_url(url),
        evidence=analysis.latest_evidence,
        names={a.symbol: a.name for a in u.bases},
    )
    if now_ms is not None:
        job.clock = lambda: datetime.fromtimestamp(now_ms() / 1000, tz=UTC)
    return job


def narration_runner(job: Any) -> Any:
    """Narracje w tle (jeden wątek): worker nie czeka na model w pętli zdarzeń."""
    from goatcash.llm.api import BackgroundNarrations  # noqa: PLC0415

    return BackgroundNarrations(job.run)


def assessment_job(url: str, evidence: Any, agent_set: AgentSet) -> Any:
    """Zadanie oceny E9 w workerze: przypięte parametry fuzji, reguły ryzyka, szablony, status
    DQ pary i zapis ocen kontem procesu (`goatcash_worker`).

    Oczekiwani agenci oceny = wszyscy agenci z rejestru (`AgentSet.expected()`), także
    wyłączeni przy starcie: ich brak jest w `missing_agents` i w adnotacji „Ocena bez agenta …”
    (trzeci audyt E9, P1). Konstrukcja nie łączy się z bazą (połączenia przy pierwszym użyciu)."""
    from goatcash.features.api import Pair  # noqa: PLC0415
    from goatcash.fusion.api import (  # noqa: PLC0415
        AssessmentJob,
        PostgresAssessmentStore,
        Reconnecting,
        load_params,
        load_rules,
        load_templates,
    )
    from goatcash.marketdata.api import pair_dq_status  # noqa: PLC0415

    rules = load_rules()
    params = load_params()
    if params is None:
        print("worker: brak przypiętych parametrów fuzji (fusion/config/params.json): bez ocen E9")
    else:
        print(
            f"worker: fuzja {params.version}, metoda {params.method}, najlepszy agent"
            f" {params.best_agent}, dane do {params.cutoff}"
        )
    # Połączenia zadania oceny odtwarzane po zerwaniu (audyt E9, D1).
    dq_db = Reconnecting(lambda: _connect(url))
    return AssessmentJob(
        store=PostgresAssessmentStore(connect=lambda: _connect(url)),
        params=params,
        rules=rules,
        templates=load_templates(r.code for r in rules.rules),
        dq_status=lambda base, quote: dq_db.run(lambda c: pair_dq_status(c, base, quote)),
        asset_ids=lambda base, quote: evidence.asset_ids(Pair(base, quote)),
        expected_agents=list(agent_set.expected()),
    )


def beating[R](handler: Callable[[dict[str, Any]], R]) -> Callable[[dict[str, Any]], R]:
    """Heartbeat po każdym zdarzeniu: przy zaległościach w strumieniu (pierwszy start, do
    MAXLEN zdarzeń) jeden obieg pętli może trwać dłużej niż próg healthchecku (recenzja #165,
    M6), a każde zdarzenie to postęp."""

    def handle(event: dict[str, Any]) -> R:
        result = handler(event)
        HEARTBEAT.touch()
        return result

    return handle


def missing_pairs(conn: psycopg.Connection[Any], set_id: int, pairs: Sequence[Any]) -> list[Any]:
    """Pary bez żadnej wartości bieżącego zbioru cech (każda para to jedna transakcja zapisu,
    więc przerwane przeliczenie zostawia pary albo pełne, albo puste)."""
    sql = (
        "SELECT 1 FROM feature_values v JOIN assets b ON b.asset_id = v.asset_id "
        "JOIN assets q ON q.asset_id = v.quote_asset_id "
        "WHERE v.feature_set_id = %s AND b.symbol = %s AND q.symbol = %s LIMIT 1"
    )
    return [p for p in pairs if conn.execute(sql, (set_id, p.base, p.quote)).fetchone() is None]


def recompute_missing(job: Any, conn: psycopg.Connection[Any], now_ms: int) -> int:
    """Pełna historia cech dla par bez wartości (pierwszy start albo przerwane przeliczenie),
    para po parze z odświeżaniem heartbeatu (healthcheck Compose nie uzna procesu za
    zawieszonego, a `deploy.sh` nie zrobi rollbacku w trakcie długiego przeliczenia)."""
    with conn:
        todo = missing_pairs(conn, job.feature_set_id, job.source.pairs())
    changed = 0
    if todo:
        print(f"worker: przeliczenie historii cech fs-1p {job.version}, par: {len(todo)}")
    for pair in todo:
        changed += job.recompute(now_ms, pairs=[pair])
        HEARTBEAT.touch()
        print(f"worker: cechy {pair.base}/{pair.quote}: przeliczone (zmian razem: {changed})")
    return changed


def report_main(until: str | None) -> int:
    from goatcash.agents._impl.contract import validate_evidence  # noqa: PLC0415
    from goatcash.agents._impl.derivatives import (  # noqa: PLC0415
        DerivativesCache,
        PostgresDerivativesReader,
    )
    from goatcash.agents._impl.registry import load_registry  # noqa: PLC0415
    from goatcash.agents._impl.walkforward import report, run_walk_forward  # noqa: PLC0415
    from goatcash.common.api import package_version  # noqa: PLC0415
    from goatcash.features.api import PostgresRefSource  # noqa: PLC0415

    day = datetime.now(tz=UTC).date() if until is None else datetime.fromisoformat(until).date()
    until_ms = round(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)
    ref_conn = _connect(_env("GOATCASH_DATABASE_URL"), read_only=True)
    source = PostgresRefSource(ref_conn)
    universe = _universe()
    deriv_conn = ref_conn  # to samo połączenie (kolejno): raport nadal 2 połączenia
    # pełna historia fundingu, bez OI (agent Derivatives liczy p_up z fundingu; OI co godzinę
    # z całej historii to miliony punktów w pamięci raportu)
    derivatives = DerivativesCache(
        PostgresDerivativesReader(lambda sql, params: deriv_conn.execute(sql, params).fetchall()),
        universe[0].quote if universe else "USDT",
        lookback_days={"funding_rates": 10_000, "open_interest": 0},
    )
    result = run_walk_forward(
        source,
        universe,
        until_ms=until_ms,
        specs=load_registry(),
        code_version=package_version(),
        validate=validate_evidence,
        derivatives=derivatives,
    )
    md, doc = report(result)
    print(md)
    with _connect(_env("GOATCASH_DATABASE_URL"), read_only=True) as conn:
        print(storage_markdown(conn))
    print("=== params.json ===")
    print(result.params.dumps(), end="")
    print("=== walkforward.json ===")
    print(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False))
    print("=== koniec ===")
    names = {row["agent"] for row in doc["agents"]}
    problems: list[str] = []
    if doc["validated"] != doc["evidence"] or doc["evidence"] == 0:
        problems.append("nie każdy dowód zwalidowany schematem Evidence v1")
    if not names >= REQUIRED_AGENTS:
        problems.append(f"brak agentów w raporcie: {sorted(REQUIRED_AGENTS - names)}")
    if doc["fit_failures"]:
        problems.append(f"nieudane dopasowania: {doc['fit_failures']}")
    for problem in problems:
        print(f"BŁĄD: {problem}")
    return 1 if problems else 0


STORAGE_TABLES = ("feature_values", "candles_ref", "evidence", "forecast_outcomes")


def _mb(n: int | None) -> str:
    return "–" if n is None else f"{n / 1_048_576:,.1f}".replace(",", " ")


def storage_markdown(conn: psycopg.Connection[Any]) -> str:
    """Rozmiar tabel analitycznych i bazy (markdown). Hypertable: rozmiar z Timescale razem
    z chunkami i danymi kompresji, przed i po kompresji; zwykła tabela: `pg_total_relation_size`.
    Liczba wierszy przybliżona (statystyki), bez pełnego skanu skompresowanych danych.
    Same funkcje rozmiaru katalogu, bez odczytu danych tabel."""
    rows = ["", "### Rozmiar danych", ""]
    rows.append(
        "| Tabela | Wiersze (ok.) | Razem MB | Przed kompresją MB | Po kompresji MB "
        "| Chunki skompresowane |"
    )
    rows.append("| --- | --- | --- | --- | --- | --- |")
    hyper: set[str] = set()
    if conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'").fetchone():
        hyper = {
            str(r[0])
            for r in conn.execute(
                "SELECT hypertable_name FROM timescaledb_information.hypertables "
                "WHERE hypertable_schema = 'public'"
            ).fetchall()
        }
    for table in STORAGE_TABLES:
        rel = f"public.{table}"
        before = after = None
        chunks = "–"
        if table in hyper:
            total = conn.execute("SELECT hypertable_size(%s::regclass)", (rel,)).fetchone()
            count = conn.execute("SELECT approximate_row_count(%s::regclass)", (rel,)).fetchone()
            stats = conn.execute(
                "SELECT before_compression_total_bytes, after_compression_total_bytes, "
                "number_compressed_chunks, total_chunks "
                "FROM hypertable_compression_stats(%s::regclass)",
                (rel,),
            ).fetchone()
            if stats is not None:
                before, after = stats[0], stats[1]
                chunks = f"{stats[2] or 0} z {stats[3] or 0}"
        else:
            total = conn.execute("SELECT pg_total_relation_size(%s::regclass)", (rel,)).fetchone()
            count = conn.execute(
                "SELECT greatest(reltuples, 0)::bigint FROM pg_class WHERE oid = %s::regclass",
                (rel,),
            ).fetchone()
        rows.append(
            f"| {table} | {(count or (0,))[0]:,} | {_mb((total or (None,))[0])} | {_mb(before)} "
            f"| {_mb(after)} | {chunks} |".replace(",", " ")
        )
    size = conn.execute("SELECT pg_database_size(current_database())").fetchone()
    rows += ["", f"Cała baza: {_mb((size or (None,))[0])} MB.", ""]
    return "\n".join(rows)


def ml_check_main(directory: str | None, artifact_id: str | None) -> int:
    from goatcash.agents._impl.registry import (  # noqa: PLC0415
        MlConfig,
        load_ml_artifact,
        load_ml_config,
    )

    # --id: 16 znaków (nazwa katalogu) albo pełny SHA-256 manifestu (64 znaki, jak przypięcie).
    if artifact_id is None:
        cfg = load_ml_config()
    elif len(artifact_id) == 64:  # noqa: PLR2004
        cfg = MlConfig(artifact_id[:16], None, artifact_id)
    else:
        cfg = MlConfig(artifact_id, None)
    art, reason = load_ml_artifact(cfg, None if directory is None else Path(directory))
    if art is None:
        print(f"ml-check: BŁĄD: {reason}")
        return 1
    print(
        f"ml-check: artefakt {art.artifact_id} poprawny (manifest {art.manifest_sha256}),"
        f" cech: {len(art.feature_names)}"
    )
    return 0


_CONTINUITY_ROWS = (
    "SELECT a.name, b.symbol, (extract(epoch FROM e.as_of) * 1000)::bigint "
    "FROM evidence e JOIN agents a ON a.agent_id = e.agent_id "
    "JOIN assets b ON b.asset_id = e.asset_id JOIN assets q ON q.asset_id = e.quote_asset_id "
    "WHERE e.horizon = '1d' AND q.symbol = %s AND e.as_of >= %s AND e.as_of < %s"
)
_PERP_BASES = (
    "SELECT DISTINCT b.symbol FROM instruments i JOIN assets b ON b.asset_id = i.base_asset_id "
    "JOIN assets q ON q.asset_id = i.quote_asset_id WHERE i.kind = 'perp' AND q.symbol = %s"
)


def continuity_main(until: str | None, days: int) -> int:
    """Raport ciągłości dowodów (G7, E7-9): aktywni agenci (jak przy starcie workera) × pary
    uniwersum × pełne godziny `days` dni przed `until`; kod 1, gdy jest choć jedna luka."""
    from goatcash.agents._impl.continuity import continuity, markdown  # noqa: PLC0415
    from goatcash.agents._impl.registry import (  # noqa: PLC0415
        build_agents,
        load_ml_artifact,
        load_params,
        load_registry,
    )

    day = datetime.now(tz=UTC).date() if until is None else datetime.fromisoformat(until).date()
    end = datetime(day.year, day.month, day.day, tzinfo=UTC)
    end_ms = round(end.timestamp() * 1000)
    start_ms = end_ms - days * 24 * HOUR_MS
    universe = _universe()
    ml_artifact, ml_missing = load_ml_artifact()
    agent_set = build_agents(
        load_registry(), load_params(), universe, ml_artifact=ml_artifact, ml_missing=ml_missing
    )
    for name, reason in sorted(agent_set.disabled.items()):
        print(f"agent {name} wyłączony przy starcie workera: {reason} (poza raportem)")
    quote = universe[0].quote if universe else "USDT"
    with _connect(_env("GOATCASH_DATABASE_URL"), read_only=True) as conn:
        start = datetime.fromtimestamp(start_ms / 1000, UTC)
        rows = [
            (str(a), str(b), int(t))
            for a, b, t in conn.execute(_CONTINUITY_ROWS, (quote, start, end))
        ]
        perp = {str(r[0]) for r in conn.execute(_PERP_BASES, (quote,))}
    bases = [p.base for p in universe]
    result = continuity(
        rows,
        [a.name for a in agent_set.agents],
        bases,
        start_ms=start_ms,
        end_ms=end_ms,
        excluded={"derivatives": set(bases) - perp},
    )
    print(markdown(result, days))
    if agent_set.disabled:
        print("BŁĄD: wyłączeni agenci nie mają dowodów (kryterium G7 dotyczy wszystkich)")
        return 1
    return 0 if result.passed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.agents")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("worker", help="cechy, agenci i Evaluator (Valkey + Postgres)")
    rep = sub.add_parser("report", help="kalibracja i raport walk-forward (dowód G7p)")
    rep.add_argument("--until", help="granica danych YYYY-MM-DD (00:00 UTC); domyślnie dziś")
    cont = sub.add_parser("continuity", help="ciągłość dowodów na stagingu (dowód G7)")
    cont.add_argument("--until", help="koniec okna YYYY-MM-DD (00:00 UTC); domyślnie dziś")
    cont.add_argument("--days", type=int, default=14, help="liczba pełnych dni okna")
    chk = sub.add_parser("ml-check", help="weryfikacja artefaktu modelu ML (E8)")
    chk.add_argument("--dir", help="katalog z podkatalogami <id> (domyślnie z env)")
    chk.add_argument(
        "--id", help="identyfikator (16 hex) albo SHA-256 manifestu (64 hex); domyślnie z repo"
    )
    args = parser.parse_args(argv)
    if args.command == "worker":
        return worker_main()
    if args.command == "ml-check":
        return ml_check_main(args.dir, args.id)
    if args.command == "continuity":
        return continuity_main(args.until, args.days)
    return report_main(args.until)


if __name__ == "__main__":
    raise SystemExit(main())
