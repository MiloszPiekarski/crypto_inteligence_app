"""Polecenia modułu stream: `python -m goatcash.stream record` (kasety do testów, krok M1).

`record --seconds N --out PLIK` nagrywa wiadomości ze wszystkich połączeń; `--out -` wypisuje
kasetę jako gzip w base64 z sumą SHA-256 (do logu workflow, jak `marketdata probe`), bez
zapisu czegokolwiek na serwerze. Proces na żywo (`run`) dochodzi w PR a2 razem z zapisem
do bazy.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import gzip
import hashlib
import os
import sys
from pathlib import Path

from goatcash.stream.api import Feed, aiohttp_connector, record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.stream")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="nagraj kasetę wiadomości WebSocket")
    rec.add_argument("--seconds", type=float, default=60.0)
    rec.add_argument("--pairs", type=int, default=2, help="ile pierwszych par z uniwersum (1–20)")
    rec.add_argument("--exchanges", default="okx,bybit")
    rec.add_argument("--out", required=True, help="plik albo '-' (gzip+base64 na stdout)")
    args = parser.parse_args(argv)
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
