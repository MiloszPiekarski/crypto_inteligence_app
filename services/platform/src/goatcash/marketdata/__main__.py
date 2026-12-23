"""`python -m goatcash.marketdata <polecenie>`: narzędzia modułu marketdata.

- `record --exchange okx --out <katalog>`: nagranie kaset testowych z prawdziwej giełdy
  (bez kluczy API; tylko publiczne dane rynkowe);
- `probe [--record bybit]`: sonda dostępu do giełd uniwersum z miejsca uruchomienia
  (serwer staging: `marketdata-probe.yml`), opcjonalnie z nagraniem kaset jednej giełdy;
- `ingest`: proces pobierania świec (usługa Compose staging), zmienne środowiska
  `GOATCASH_DATABASE_URL` i `GOATCASH_VALKEY_URL`;
- `report`: raport danych G4p z bazy (sesja tylko do odczytu), kod 1 przy niespełnionym
  kryterium (`data-report.yml`).
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from goatcash.marketdata._impl.probe import run_probe
from goatcash.marketdata._impl.ratelimit import SourceLimiter, limited_call, limiters_from_url
from goatcash.marketdata._impl.record import record
from goatcash.marketdata._impl.sources import SOURCES
from goatcash.marketdata._impl.universe import load_universe

G4_MIN_PAIRS = 150  # testy.md, G4 (próg zmienia tylko właściciel)
G4_MIN_EXCHANGES = 4

_LIMITERS: list[Callable[[str], SourceLimiter]] = []


def shared_limits_enabled(environ: Mapping[str, str] = os.environ) -> bool:
    """Wspólny limit zapytań (E4-8) włącza `GOATCASH_SHARED_RATELIMIT=1`; domyślnie wyłączony.

    Warunek rozmowy 01 (19.12.2026): w tygodniu pomiaru G20a (do 24.12.2026 16:00 UTC)
    zachowanie kolektorów na stagingu się nie zmienia; włączenie po G20a w uzgodnieniu
    z Mózgiem AI (limity WebSocketów w `stream*`).
    """
    return environ.get("GOATCASH_SHARED_RATELIMIT", "0") == "1"


def _limiters() -> Callable[[str], SourceLimiter | None]:
    """Wspólne limity zapytań procesu (E4-8): jeden kubełek na giełdę w Valkey."""
    if not shared_limits_enabled():
        return lambda _source: None
    if not _LIMITERS:
        _LIMITERS.append(limiters_from_url(os.environ.get("GOATCASH_VALKEY_URL")))
    return _LIMITERS[0]


Call = Callable[[str, dict[str, str]], dict[str, Any]]


def _limited(call: Call, source: str) -> Call:
    limiter = _limiters()(source)
    return call if limiter is None else limited_call(call, limiter)


def ingest_main() -> int:
    from goatcash.common.api import package_version  # noqa: PLC0415
    from goatcash.marketdata._impl.ingest import Ingest  # noqa: PLC0415
    from goatcash.marketdata._impl.pgstore import PostgresStore  # noqa: PLC0415
    from goatcash.marketdata._impl.runtime import connect, env, outbox_publisher, serve  # noqa: PLC0415

    producer = f"ingest@{package_version()}"
    store = PostgresStore(connect(env("GOATCASH_DATABASE_URL")))
    universe = load_universe()
    limit = _limiters()
    sources = {
        name: cls(limiter=limit(name))
        for name, cls in SOURCES.items()
        if name in universe.exchanges
    }
    ing = Ingest(store=store, sources=sources, universe=universe, producer=producer)
    print(f"ingest: start {producer}, {len(universe.symbols)} par, giełdy {universe.exchanges}")
    paused = os.environ.get("GOATCASH_INGEST_PAUSED", "0") == "1"
    serve(
        ing,
        store,
        outbox_publisher(store, env("GOATCASH_VALKEY_URL"), producer),
        paused=paused,
        # E4-6: historia wstecz od 2019 tylko po jawnym włączeniu (obciąża zapytania do giełd)
        history=os.environ.get("GOATCASH_HISTORY_BACKFILL", "0") == "1",
        derivatives=derivatives_job(universe),
        quarterly=quarterly_job(universe),
        external=external_job(universe),
        macro=macro_job() if os.environ.get("GOATCASH_MACRO", "0") == "1" else None,
    )
    return 0


def derivatives_job(universe: object) -> object:
    """Funding i open interest (E19c, S4) z OKX i Bybit tym samym kontem ingest."""
    import ccxt  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    from goatcash.marketdata._impl.derivatives import (  # noqa: PLC0415
        BybitDerivatives,
        DerivativesJob,
        OkxDerivatives,
        PostgresDerivativesStore,
        ccxt_call,
    )
    from goatcash.marketdata._impl.runtime import connect, env  # noqa: PLC0415
    from goatcash.marketdata._impl.universe import Universe  # noqa: PLC0415

    assert isinstance(universe, Universe)  # noqa: S101
    sources = [
        OkxDerivatives(_limited(ccxt_call(ccxt.okx({"enableRateLimit": True})), "okx")),
        BybitDerivatives(_limited(ccxt_call(ccxt.bybit({"enableRateLimit": True})), "bybit")),
    ]
    store = PostgresDerivativesStore(connect(env("GOATCASH_DATABASE_URL")), universe.quote.symbol)
    # S11 (decyzja S30): historia fundingu i premii Bybit od początku świec (trening carry)
    return DerivativesJob(
        sources, store, [b.symbol for b in universe.bases], history_from_ms=universe.start_ms
    )


def quarterly_job(universe: object) -> object:
    """Premia kontraktów kwartalnych Binance (S12a, decyzja S28) i Deribit (S25, decyzja S45)
    tym samym kontem ingest."""
    import ccxt  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    from goatcash.marketdata._impl.derivatives import ccxt_call  # noqa: PLC0415
    from goatcash.marketdata._impl.quarterly import (  # noqa: PLC0415
        BinanceQuarterly,
        DeribitQuarterly,
        PostgresQuarterlyStore,
        QuarterlyJob,
    )
    from goatcash.marketdata._impl.runtime import connect, env  # noqa: PLC0415
    from goatcash.marketdata._impl.universe import Universe  # noqa: PLC0415

    assert isinstance(universe, Universe)  # noqa: S101
    client = _limited(ccxt_call(ccxt.binance({"enableRateLimit": True})), "binance")
    # S27: Deribit bez logowania odrzuca serię zapytań (HTTP 429; zmierzone 19.12.2026: co 0,5 s
    # przechodzi komplet kontraktów); 500 ms w kliencie pod wspólnym limitem E4 (5 / s) i
    # ponowienie po limicie w `DeribitQuarterly`
    deribit = _limited(
        ccxt_call(ccxt.deribit({"enableRateLimit": True, "rateLimit": 500})), "deribit"
    )
    store = PostgresQuarterlyStore(connect(env("GOATCASH_DATABASE_URL")), universe.quote.symbol)
    # S25 (decyzja S45): Deribit ze spotem Binance tej samej świecy, jak w teście S24
    return QuarterlyJob(
        [BinanceQuarterly(client, client), DeribitQuarterly(deribit, client)], store
    )


def macro_job() -> object:
    """TVL DefiLlama i makro FRED (E4-7) do `ext_daily` tym samym kontem ingest."""
    from goatcash.marketdata._impl.external import PostgresExternalStore  # noqa: PLC0415
    from goatcash.marketdata._impl.macro import MacroJob  # noqa: PLC0415
    from goatcash.marketdata._impl.runtime import connect, env  # noqa: PLC0415

    return MacroJob(PostgresExternalStore(connect(env("GOATCASH_DATABASE_URL"))))


def external_job(universe: object) -> object:
    """Nowe darmowe źródła (S17, decyzja S35) tym samym kontem ingest: świece Binance
    z wolumenem agresorów, Coinbase, Coin Metrics, DefiLlama, strach i chciwość."""
    import ccxt  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    from goatcash.marketdata._impl.derivatives import ccxt_call  # noqa: PLC0415
    from goatcash.marketdata._impl.external import (  # noqa: PLC0415
        ExternalJob,
        PostgresExternalStore,
    )
    from goatcash.marketdata._impl.runtime import connect, env  # noqa: PLC0415
    from goatcash.marketdata._impl.universe import Universe  # noqa: PLC0415

    assert isinstance(universe, Universe)  # noqa: S101
    store = PostgresExternalStore(connect(env("GOATCASH_DATABASE_URL")))
    return ExternalJob(
        store,
        [b.symbol for b in universe.bases],
        binance=_limited(ccxt_call(ccxt.binance({"enableRateLimit": True})), "binance"),
    )


def report_main(*, verify: bool = False, g4: bool = False) -> int:
    import time  # noqa: PLC0415

    from goatcash.marketdata._impl.pgstore import PostgresStore  # noqa: PLC0415
    from goatcash.marketdata._impl.runtime import connect, env, print_report, report_rows  # noqa: PLC0415

    universe = load_universe()
    store = PostgresStore(connect(env("GOATCASH_DATABASE_URL"), read_only=True))
    now = int(time.time() * 1000)
    rows = report_rows(store, universe, now)
    code = print_report(rows, universe)
    if g4:  # dowód G4: uniwersum z kryterium i wersja obrazu (niezależna recenzja G4, pkt 6)
        from goatcash.common.api import package_version  # noqa: PLC0415

        pairs, exchanges = len(set(universe.symbols)), sorted(set(universe.exchanges))
        enough = pairs >= G4_MIN_PAIRS and len(exchanges) >= G4_MIN_EXCHANGES
        print(f"G4 UNIWERSUM: {pairs} par, giełdy {exchanges}, obraz {package_version()}")
        if not enough:
            print(f"G4 UNIWERSUM: NIE SPEŁNIA (wymagane ≥ {G4_MIN_PAIRS} par i 4 giełdy)")
            code = 1
    if verify:  # E4-10 i E4-11: 500 świec i agregaty 4 h wobec giełdy (publiczne API)
        from goatcash.marketdata._impl.verify import print_verify, run_verify  # noqa: PLC0415

        sources = {name: cls() for name, cls in SOURCES.items() if name in universe.exchanges}
        code = max(code, print_verify(run_verify(store, sources, universe.symbols, now_ms=now)))
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.marketdata")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="nagranie kaset testowych z giełdy")
    rec.add_argument("--exchange", choices=sorted(SOURCES), required=True)
    rec.add_argument("--out", type=Path, required=True)
    prb = sub.add_parser("probe", help="sonda dostępu do giełd (opcjonalnie z nagraniem kaset)")
    prb.add_argument("--record", choices=sorted(SOURCES), default=None)
    sub.add_parser("ingest", help="proces pobierania świec (pętla co godzinę)")
    rep = sub.add_parser("report", help="raport danych G4p (kod 1 przy niespełnionym kryterium)")
    rep.add_argument(
        "--verify", action="store_true", help="też 500 świec i agregaty 4 h wobec giełdy (E4-10/11)"
    )
    rep.add_argument("--g4", action="store_true", help="też uniwersum z kryterium G4 (dowód G4)")
    con = sub.add_parser("contract", help="test kontraktowy API giełd (E4-14; kod 1 przy zmianie)")
    con.add_argument(
        "--require-all", action="store_true", help="każda giełda musi odpowiedzieć ok (dowód G4)"
    )
    args = parser.parse_args(argv)
    if args.command == "contract":
        from goatcash.marketdata._impl.contract import contract_main  # noqa: PLC0415

        return contract_main(require_all=bool(args.require_all))
    if args.command == "probe":
        return run_probe(load_universe(), record_exchange=args.record)
    if args.command == "ingest":
        return ingest_main()
    if args.command == "report":
        return report_main(verify=bool(args.verify), g4=bool(args.g4))
    files = record(str(args.exchange), load_universe(), Path(args.out))
    print(f"zapisano {len(files)} kaset w {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
