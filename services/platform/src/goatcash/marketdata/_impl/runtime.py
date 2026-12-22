"""Proces `ingest` i raport danych (roadmapa E4, punkty 4, 8 i 9 ścieżki pracy).

`ingest` (usługa w Compose staging): co godzinę, 2 min po pełnej godzinie, dla każdej pary
uniwersum uzupełnianie od punktu kontrolnego do ostatniej zamkniętej świecy (pierwsze
uruchomienie: cała historia od 2023-01-01), wykrywanie i klasyfikacja luk obu giełd,
`dq_status`, potem publikacja `candle.closed` z outbox do Valkey. Błąd jednej pary (np.
giełda chwilowo niedostępna) nie zatrzymuje pozostałych; para wraca w następnym cyklu.
Plik heartbeat (healthcheck Compose) jest odświeżany co minutę i po każdej parze.

Proces łączy się kontem `goatcash_ingest` z jawnymi uprawnieniami do tabel rynkowych, DQ,
punktów kontrolnych i outbox (`ensure-writer-role.sh`, zgłoszenie #155), bez `SET ROLE`
i bez ról grupowych (te widzą dane użytkowników i tabele bota). Raport używa tego samego
konta w sesji tylko do odczytu.

`report`: kryteria G4p dla każdej pary i giełdy (kod wyjścia 1, gdy któreś nie spełnione):
pierwsza świeca = początek uniwersum (2023-01-01), 0 brakujących świec bez opisu,
kompletność ≥ 99,9% względem świec udostępnianych przez giełdę, dane aktualne (nie
`stale`), cena referencyjna dla 100% chwil z poprawną świecą (F-06).
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast

import psycopg

from goatcash.marketdata._impl.events import EVENT_TYPE, OutboxStore, relay_outbox
from goatcash.marketdata._impl.gaps import ClassifiedGap
from goatcash.marketdata._impl.ingest import Ingest, InstrumentReport, instrument_report
from goatcash.marketdata._impl.store import InstrumentStatus, MarketStore
from goatcash.marketdata._impl.types import HOUR_MS, ms_to_datetime
from goatcash.marketdata._impl.universe import Universe

MIN_COMPLETENESS = 0.999
WINDOW_30D_MS = 30 * 24 * HOUR_MS
# G4 „72 h ciągłej pracy bez interwencji”: w tym oknie żadnej brakującej świecy bez opisu
# i żadnej luki naszej (świeca uzupełniona dopiero po interwencji też jest w porządku tylko,
# jeśli detektor sam ją uzupełnił; brak w bazie = problem)
WINDOW_72H_MS = 72 * HOUR_MS
CYCLE_OFFSET_MS = 2 * 60_000  # 2 min po pełnej godzinie: giełdy zamykają świecę z opóźnieniem
HEARTBEAT = Path(os.environ.get("GOATCASH_HEARTBEAT", "/tmp/goatcash-ingest.heartbeat"))  # noqa: S108


def connect(url: str, *, read_only: bool = False) -> psycopg.Connection[Any]:
    """Połączenie z adresu SQLAlchemy (`postgresql+psycopg://`) kontem z adresu; `read_only`:
    sesja tylko do odczytu (raport; obrona w głąb, uprawnienia daje konto)."""
    options = "-c default_transaction_read_only=on" if read_only else ""
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://"), autocommit=True, options=options
    )


def beat(path: Path = HEARTBEAT) -> None:
    path.write_text(str(int(time.time())), encoding="ascii")


def status_of(report: InstrumentReport) -> InstrumentStatus:
    if report.first_ts_ms is None:
        status = "down"
    elif report.stale:
        status = "stale"
    elif report.unexplained or report.completeness < MIN_COMPLETENESS:
        status = "degraded"
    else:
        status = "ok"
    return InstrumentStatus(
        exchange=report.exchange,
        symbol=report.symbol,
        status=status,
        completeness=report.completeness if report.first_ts_ms is not None else None,
        last_ts_ms=report.last_ts_ms,
    )


@dataclass(slots=True)
class CycleResult:
    written: int = 0
    repaired_parts: int = 0
    published: int = 0
    failed_pairs: dict[str, str] = field(default_factory=dict[str, str])


def run_cycle(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
    ing: Ingest,
    store: MarketStore,
    publish: Callable[[], int],
    *,
    log: Callable[[str], None] = print,
    on_progress: Callable[[], None] = lambda: None,
    history: bool = False,
) -> CycleResult:
    """Jeden cykl dla wszystkich par; błąd pary jest zapisywany w wyniku i w logu.

    `history` (`GOATCASH_HISTORY_BACKFILL=1`): po świecach bieżących kilka okien historii wstecz
    do `universe.history_from_ms` (E4-6).
    """
    result = CycleResult()
    try:
        ing.setup_instruments()
    except Exception as exc:  # giełda niedostępna: cały cykl wraca za godzinę
        result.failed_pairs["*"] = f"{type(exc).__name__}: {exc}"
        log(f"ingest: instrumenty BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
        return result
    for symbol in ing.universe.symbols:
        try:
            written = ing.backfill_pair(symbol)
        except Exception as exc:  # para wraca w następnym cyklu, pozostałe działają dalej
            result.failed_pairs[symbol] = f"{type(exc).__name__}: {exc}"
            log(f"ingest: {symbol} BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
            on_progress()
            continue
        for key, error in ing.source_failures.items():
            if key.startswith(f"{symbol}@"):
                result.failed_pairs[key] = error
                log(f"ingest: {key} niedostępna, para dalej z pozostałymi giełdami: {error[:300]}")
        parts: list[ClassifiedGap] = []
        for ex in ing.exchanges:
            # luki jednej giełdy niezależnie od drugiej (audyt E4, ustalenie 4): awaria jednej
            # nie blokuje uzupełnień ani statusu pozostałych
            try:
                parts += ing.repair_gaps(symbol, ex)
            except Exception as exc:
                result.failed_pairs[f"{symbol}@{ex}"] = f"{type(exc).__name__}: {exc}"
                log(f"ingest: {symbol} {ex} luki BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
        if history:
            try:
                back = ing.backfill_history(symbol)
                if back:
                    log(f"ingest: {symbol} historia wstecz zapisane {back}")
            except Exception as exc:  # historia nie zatrzymuje bieżących świec
                result.failed_pairs[f"{symbol}@historia"] = f"{type(exc).__name__}: {exc}"
                log(f"ingest: {symbol} historia BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
        result.written += written
        result.repaired_parts += len(parts)
        now = ing.now_ms()
        for ex in ing.exchanges:
            store.upsert_status(status_of(instrument_report(store, ex, symbol, now)))
        log(f"ingest: {symbol} zapisane {written}, fragmenty luk {len(parts)}")
        on_progress()
    result.published = publish()
    log(f"ingest: cykl zakończony: {json.dumps(asdict(result), ensure_ascii=False)}")
    return result


def next_cycle_ms(now_ms: int) -> int:
    return (now_ms // HOUR_MS + 1) * HOUR_MS + CYCLE_OFFSET_MS


def serve(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
    ing: Ingest,
    store: MarketStore,
    publish: Callable[[], int],
    *,
    sleep: Callable[[float], None] = time.sleep,
    cycles: int | None = None,
    log: Callable[[str], None] = print,
    paused: bool = False,
    history: bool = False,
    derivatives: object | None = None,
    quarterly: object | None = None,
    external: object | None = None,
) -> None:
    """Pętla procesu ingest (`cycles` tylko w testach).

    `paused` (zmienna `GOATCASH_INGEST_PAUSED=1`): proces żyje i odświeża heartbeat, ale nie
    pyta giełd (test Compose w CI; awaryjne wstrzymanie pobierania bez zatrzymania usługi).
    """
    done = 0
    beat()
    if paused:
        log("ingest: wstrzymany (GOATCASH_INGEST_PAUSED=1), bez zapytań do giełd")
    while cycles is None or done < cycles:
        if not paused:
            run_cycle(ing, store, publish, log=log, on_progress=beat, history=history)
            if derivatives is not None:  # E19c: funding i open interest po świecach
                try:
                    cast(Any, derivatives).run(ing.now_ms(), log=log, on_progress=beat)
                except Exception as exc:  # derywaty nie zatrzymują świec
                    log(f"ingest: derywaty BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
                beat()
            if quarterly is not None:  # S12a: premia kontraktów kwartalnych po derywatach
                try:
                    cast(Any, quarterly).run(ing.now_ms(), log=log)
                except Exception as exc:  # kontrakty kwartalne nie zatrzymują świec
                    log(f"ingest: kontrakty kwartalne BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
                beat()
            if external is not None:  # S17: nowe źródła (Binance, Coinbase, dane dzienne)
                try:
                    cast(Any, external).run(ing.now_ms(), log=log, on_progress=beat)
                except Exception as exc:  # nowe źródła nie zatrzymują świec
                    log(f"ingest: nowe źródła BŁĄD {type(exc).__name__}: {str(exc)[:300]}")
                beat()
        done += 1
        if cycles is not None and done >= cycles:
            return
        wake = next_cycle_ms(ing.now_ms())
        while (left := wake - ing.now_ms()) > 0:
            beat()
            sleep(min(60.0, left / 1000))


def outbox_publisher(store: OutboxStore, valkey_url: str, producer: str) -> Callable[[], int]:
    import redis  # noqa: PLC0415 (klient potrzebny tylko w procesie ingest)

    client = redis.Redis.from_url(valkey_url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    # ingest publikuje tylko własne zdarzenia (features.ready publikuje worker, E5)
    return lambda: relay_outbox(
        store,
        client,  # pyright: ignore[reportArgumentType]
        producer=producer,
        types=(EVENT_TYPE,),
    )


# --- raport danych (G4p, staging) ---


@dataclass(frozen=True, slots=True)
class ReportRow:
    exchange: str
    symbol: str
    first: str
    end: str
    expected: int
    stored: int
    exchange_missing: int
    rejected: int
    unexplained: int
    completeness: float
    completeness_30d: float
    missing_72h: int
    stale: bool
    missing_refs: int
    problems: tuple[str, ...]


def report_rows(store: MarketStore, universe: Universe, now_ms: int) -> list[ReportRow]:
    rows: list[ReportRow] = []
    for symbol in universe.symbols:
        missing_refs = store.missing_refs(symbol)
        for ex in universe.exchanges:
            r = instrument_report(store, ex, symbol, now_ms)
            # kryterium G4: kompletność świec 1 h za ostatnie 30 dni (audyt E4, ustalenie 7);
            # za całą historię wynik byłby zawyżony przez długą, kompletną przeszłość
            recent = instrument_report(store, ex, symbol, now_ms, since_ms=now_ms - WINDOW_30D_MS)
            last72 = instrument_report(store, ex, symbol, now_ms, since_ms=now_ms - WINDOW_72H_MS)
            # brakujące w 72 h poza lukami po stronie giełdy (odrzucone przez DQ też liczone:
            # świeca bez wartości w bazie to przerwa w danych)
            missing_72h = last72.expected - last72.stored - last72.exchange_missing
            problems: list[str] = []
            # historia od 2019 (E4-6) zaczyna się wcześniej niż `start`; błąd: brak początku
            if r.first_ts_ms is None or r.first_ts_ms > universe.start_ms:
                problems.append("pierwsza świeca po początku uniwersum")
            if r.unexplained:
                problems.append(f"{len(r.unexplained)} brakujących bez opisu")
            if r.completeness < MIN_COMPLETENESS:
                problems.append(f"kompletność {r.completeness:.4%} < 99,9%")
            if missing_72h:
                problems.append(f"72 h: {missing_72h} brakujących świec (poza lukami giełdy)")
            if recent.completeness < MIN_COMPLETENESS:
                problems.append(f"kompletność 30 dni {recent.completeness:.4%} < 99,9%")
            if r.stale:
                problems.append("dane nieaktualne (> 2 h)")
            if missing_refs:
                problems.append(f"{missing_refs} chwil bez ceny referencyjnej")
            rows.append(
                ReportRow(
                    exchange=ex,
                    symbol=symbol,
                    first=""
                    if r.first_ts_ms is None
                    else ms_to_datetime(r.first_ts_ms).isoformat(),
                    end=ms_to_datetime(r.end_ms).isoformat() if r.end_ms else "",
                    expected=r.expected,
                    stored=r.stored,
                    exchange_missing=r.exchange_missing,
                    rejected=r.rejected,
                    unexplained=len(r.unexplained),
                    completeness=r.completeness,
                    completeness_30d=recent.completeness,
                    missing_72h=missing_72h,
                    stale=r.stale,
                    missing_refs=missing_refs,
                    problems=tuple(problems),
                )
            )
    return rows


def print_report(
    rows: list[ReportRow], universe: Universe, out: Callable[[str], None] = print
) -> int:
    """Tabela Markdown + podsumowanie; kod 0 tylko gdy wszystkie kryteria spełnione."""
    expected_rows = len(universe.symbols) * len(universe.exchanges)
    out(
        "| giełda | para | od | do | oczekiwane | zapisane | luki giełdy | odrzucone "
        "| bez opisu | kompletność | kompletność 30 dni | bez ceny ref. | uwagi |"
    )
    out("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for r in rows:
        out(
            f"| {r.exchange} | {r.symbol} | {r.first[:16]} | {r.end[:16]} | {r.expected} | "
            f"{r.stored} | {r.exchange_missing} | {r.rejected} | {r.unexplained} | "
            f"{r.completeness:.4%} | {r.completeness_30d:.4%} | {r.missing_refs} | "
            f"{'; '.join(r.problems) or 'OK'} |"
        )
    total = {
        "wiersze": f"{len(rows)}/{expected_rows}",
        "oczekiwane": sum(r.expected for r in rows),
        "zapisane": sum(r.stored for r in rows),
        "luki_po_stronie_giełdy": sum(r.exchange_missing for r in rows),
        "odrzucone_przez_dq": sum(r.rejected for r in rows),
        "brakujące_bez_opisu": sum(r.unexplained for r in rows),
        "min_kompletność": min((r.completeness for r in rows), default=0.0),
        "min_kompletność_30_dni": min((r.completeness_30d for r in rows), default=0.0),
        "brakujące_72h": sum(r.missing_72h for r in rows),
    }
    ok = len(rows) == expected_rows and all(not r.problems for r in rows)
    out("RAPORT " + json.dumps(total, ensure_ascii=False))
    out(f"RAPORT WYNIK: {'OK' if ok else 'NIE SPEŁNIA KRYTERIÓW G4p'}")
    return 0 if ok else 1


def env(name: str, environ: Mapping[str, str] = os.environ) -> str:
    value = environ.get(name, "")
    if not value:
        raise SystemExit(f"brak zmiennej środowiska {name}")
    return value
