"""Polecenia modułu stream (krok M1): `run` (proces zbierania na żywo do archiwum, usługa
`stream` w Compose), `history` (świece 1 min z REST od 2020 r. do Parquet, usługa
`stream-history`), `compact` (dzienne tabele Parquet z archiwum, usługa `stream-compact`,
decyzja M38), `report` (raport 7 dni dla bramki G20a, tylko odczyt wolumenu), `load` (CPU serwera
doba po dobie) i `record`
(kasety do testów).

`record --seconds N --out PLIK` nagrywa wiadomości ze wszystkich połączeń; `--out -` wypisuje
kasetę jako gzip w base64 z sumą SHA-256 (do logu workflow, jak `marketdata probe`), bez
zapisu czegokolwiek na serwerze.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import gzip
import hashlib
import os
import re
import sys
from pathlib import Path

from goatcash.stream.api import (
    Feed,
    aiohttp_connector,
    load_from_args,
    record,
    report_from_args,
    run_compact_from_args,
    run_from_args,
    run_history_from_args,
)


def main(argv: list[str] | None = None) -> int:  # noqa: PLR0912, PLR0915
    parser = argparse.ArgumentParser(prog="python -m goatcash.stream")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="nagraj kasetę wiadomości WebSocket")
    rec.add_argument("--seconds", type=float, default=60.0)
    rec.add_argument("--pairs", type=int, default=2, help="ile pierwszych par z uniwersum (1–20)")
    rec.add_argument("--exchanges", default="okx,bybit")
    rec.add_argument("--out", required=True, help="plik albo '-' (gzip+base64 na stdout)")
    run = sub.add_parser("run", help="zbieraj dane na żywo do archiwum (proces stream)")
    run.add_argument("--out", required=True, help="katalog archiwum (wolumen danych)")
    run.add_argument("--pairs", type=int, default=None, help="limit par (domyślnie wszystkie)")
    run.add_argument("--status-dir", default=None, help="pliki stanu dla panelu (M39)")
    hist = sub.add_parser("history", help="świece 1 min z REST do Parquet (usługa stream-history)")
    hist.add_argument("--out", required=True, help="katalog historii (wolumen danych)")
    hist.add_argument("--pairs", type=int, default=None, help="limit par (domyślnie wszystkie)")
    hist.add_argument("--since", default="2020-01", help="najstarszy miesiąc RRRR-MM")
    hist.add_argument(
        "--news-root", default=None, help="archiwum surowe dla newsów (RSS, ogłoszenia giełd)"
    )
    hist.add_argument("--status-dir", default=None, help="pliki stanu dla panelu (M39)")
    com = sub.add_parser(
        "compact", help="dzienne tabele Parquet z archiwum (usługa stream-compact)"
    )
    com.add_argument("--root", required=True, help="katalog archiwum surowego (wolumen)")
    com.add_argument("--out", required=True, help="katalog tabel Parquet")
    com.add_argument(
        "--raw-keep-days",
        type=int,
        default=None,
        help="retencja archiwum surowego w dniach (M42); bez opcji nic nie jest usuwane",
    )
    com.add_argument(
        "--raw-prune-dry-run",
        action="store_true",
        help="retencja tylko w logu, bez usuwania",
    )
    rep = sub.add_parser("report", help="raport zbierania danych (bramka G20a), tylko odczyt")
    rep.add_argument("--root", required=True, help="katalog wolumenu streamdata")
    rep.add_argument("--days", type=int, default=7)
    rep.add_argument("--parquet-root", default=None, help="tabele dzienne (stream-compact)")
    rep.add_argument(
        "--require-pass",
        action="store_true",
        help="kod 1, gdy którekolwiek kryterium G20a nie jest spełnione (dowód bramki)",
    )
    load = sub.add_parser("load", help="CPU serwera doba po dobie (tylko statystyki archiwum)")
    load.add_argument("--root", required=True, help="katalog wolumenu streamdata")
    load.add_argument("--days", type=int, default=7)
    args = parser.parse_args(argv)
    paused = "1" in (
        os.environ.get("GOATCASH_STREAM_PAUSED", "0"),
        os.environ.get("GOATCASH_INGEST_PAUSED", "0"),
    )
    if args.command == "run":
        status_dir = Path(args.status_dir) if args.status_dir else None
        return run_from_args(Path(args.out), args.pairs, paused, status_dir)
    if args.command == "compact":
        if args.raw_keep_days is not None and args.raw_keep_days < 2:  # noqa: PLR2004 (M42)
            parser.error("--raw-keep-days: co najmniej 2 dni")
        return run_compact_from_args(
            Path(args.root), Path(args.out), paused, args.raw_keep_days, args.raw_prune_dry_run
        )
    if args.command == "load":
        if not 1 <= args.days <= 31:  # noqa: PLR2004
            parser.error("--days w przedziale 1–31")
        return load_from_args(Path(args.root), args.days)
    if args.command == "report":
        if not 1 <= args.days <= 31:  # noqa: PLR2004
            parser.error("--days w przedziale 1–31")
        if args.require_pass and args.days != 7:  # noqa: PLR2004 (G20a: tydzień danych)
            parser.error("--require-pass tylko z --days 7 (bramka G20a: tydzień danych)")
        parquet_root = Path(args.parquet_root) if args.parquet_root else None
        return report_from_args(
            Path(args.root), args.days, parquet_root, require_pass=args.require_pass
        )
    if args.command == "history":
        if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", args.since):
            parser.error("--since w formacie RRRR-MM (od 2000 r.)")
        news_root = Path(args.news_root) if args.news_root else None
        status_dir = Path(args.status_dir) if args.status_dir else None
        return run_history_from_args(
            Path(args.out), args.pairs, args.since, paused, news_root, status_dir
        )
    if not 0 < args.seconds <= 300:  # noqa: PLR2004
        parser.error("--seconds w przedziale (0, 300]")
    try:
        feed = Feed.from_universe(limit=args.pairs)
    except ValueError as exc:
        parser.error(str(exc))
    connector = aiohttp_connector(proxy=os.environ.get("GOATCASH_WS_PROXY") or None)
    result = asyncio.run(
        record(
            feed,
            args.seconds,
            connector,
            exchanges=tuple(args.exchanges.split(",")),
            note=f"python -m goatcash.stream record --seconds {args.seconds} --pairs {args.pairs}",
        )
    )
    for url, count in sorted(result.data_messages.items()):
        print(f"{url}: {count} wiadomości z danymi", file=sys.stderr)
    for url, error in sorted(result.errors.items()):
        print(f"{url}: {error}", file=sys.stderr)
    text = result.cassette.dumps()
    if args.out == "-":
        raw = text.encode("utf-8")
        packed = gzip.compress(raw, mtime=0)
        digest = hashlib.sha256(packed).hexdigest()
        print(
            f"kaseta: {len(result.cassette.messages)} wiadomości, {len(raw)} B,"
            f" gzip {len(packed)} B, sha256 {digest}"
        )
        print("---BEGIN-CASSETTE---")
        encoded = base64.b64encode(packed).decode("ascii")
        # Linie po 76 znaków (jak MIME): log przebiegu nie tnie bardzo długich wierszy.
        for i in range(0, len(encoded), 76):
            print(encoded[i : i + 76])
        print("---END-CASSETTE---")
    else:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"kaseta: {len(result.cassette.messages)} wiadomości → {args.out}", file=sys.stderr)
    return 0 if result.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
