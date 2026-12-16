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
    rec.add_argument("--seconds", type=float, default=90.0)
    rec.add_argument("--pairs", type=int, default=3, help="ile pierwszych par z uniwersum")
    rec.add_argument("--exchanges", default="okx,bybit")
    rec.add_argument("--out", required=True, help="plik albo '-' (gzip+base64 na stdout)")
    args = parser.parse_args(argv)
    if args.seconds <= 0 or args.seconds > 600:  # noqa: PLR2004
        parser.error("--seconds w przedziale (0, 600]")
    feed = Feed.from_universe(limit=args.pairs)
    connector = aiohttp_connector(proxy=os.environ.get("GOATCASH_WS_PROXY") or None)
    cassette = asyncio.run(
        record(
            feed,
            args.seconds,
            connector,
            exchanges=tuple(args.exchanges.split(",")),
            note=f"python -m goatcash.stream record --seconds {args.seconds} --pairs {args.pairs}",
        )
    )
    text = cassette.dumps()
    if args.out == "-":
        packed = gzip.compress(text.encode("utf-8"), mtime=0)
        print(
            f"kaseta: {len(cassette.messages)} wiadomości, sha256 "
            f"{hashlib.sha256(packed).hexdigest()}"
        )
        print("---BEGIN-CASSETTE---")
        print(base64.b64encode(packed).decode("ascii"))
        print("---END-CASSETTE---")
    else:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"kaseta: {len(cassette.messages)} wiadomości → {args.out}", file=sys.stderr)
    return 0 if cassette.messages else 1


if __name__ == "__main__":
    raise SystemExit(main())
