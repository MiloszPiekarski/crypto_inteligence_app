"""Polecenia `python -m goatcash.onchain` (opis w `__main__.py`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections.abc import Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

import aiohttp

from goatcash.onchain._impl.calibration import Case, quality_report
from goatcash.onchain._impl.compare import CompareReport, compare_token
from goatcash.onchain._impl.risk import onchain_risk_evidence
from goatcash.onchain._impl.rpc import SolanaRpc, transport_from_env
from goatcash.onchain._impl.scan import scan_token
from goatcash.onchain._impl.stream import STREAM_FLAG_ENV, LaunchBuffer, run_pumpportal
from goatcash.onchain._impl.txparse import as_dict, as_list


def _rpc() -> SolanaRpc:
    transport = transport_from_env()
    if transport is None:
        raise SystemExit("brak GOATCASH_SOLANA_RPC_URL: skaner potrzebuje klucza RPC")
    return SolanaRpc(transport)


def load_explorer(path: Path) -> dict[str, list[tuple[str, int]]]:
    """Plik eksploratora: {"<mint>": [{"owner": "...", "amount": "<liczba>"}, ...], ...}."""
    raw = as_dict(json.loads(path.read_text(encoding="utf-8")))
    out: dict[str, list[tuple[str, int]]] = {}
    for mint, rows in raw.items():
        out[mint] = [
            (str(as_dict(r)["owner"]), int(str(as_dict(r)["amount"]))) for r in as_list(rows)
        ]
    return out


def load_cases(path: Path) -> list[Case]:
    cases: list[Case] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = as_dict(json.loads(line))
            cases.append(
                Case(
                    str(d["mint"]),
                    str(d["creator"]),
                    int(d["created_ms"]),
                    float(d["score"]),
                    int(d["creator_rule"]),
                    int(d["label"]),
                )
            )
    return cases


def compare_markdown(report: CompareReport) -> str:
    lines = [
        "# G18: zgodność odczytu z eksploratorem",
        "",
        f"Tokeny: {len(report.tokens)} (wymagane ≥ {report.min_tokens}); zgodne: {report.matched}.",
        f"Wynik: {'ZALICZONE' if report.passes else 'NIEZALICZONE'}.",
        "",
        "| Mint | Zgodny | Tylko u nas | Tylko w eksploratorze | Różne ilości |",
        "| ---- | ------ | ----------- | --------------------- | ------------ |",
    ]
    for t in report.tokens:
        lines.append(
            f"| `{t.mint}` | {'tak' if t.matched else 'NIE'} | {len(t.only_ours)} "
            f"| {len(t.only_explorer)} | {len(t.amount_diffs)} |"
        )
    return "\n".join(lines) + "\n"


async def _compare(path: Path) -> CompareReport:
    explorer = load_explorer(path)
    rpc = _rpc()
    report = CompareReport()
    for mint, rows in explorer.items():
        result = await scan_token(rpc, mint)
        ours = [(h.owner, h.amount) for h in result.holders]
        excluded = {addr for addr, _, _ in result.excluded}
        report.tokens.append(compare_token(mint, ours, rows, excluded))
    return report


async def _stream() -> int:
    if os.environ.get(STREAM_FLAG_ENV) != "1":
        print(f"strumień wyłączony: ustaw {STREAM_FLAG_ENV}=1")
        return 0

    class Ws:
        def __init__(self, ws: Any) -> None:
            self.ws = ws

        async def send(self, text: str) -> None:
            await self.ws.send_str(text)

        async def recv(self, timeout_s: float) -> str | None:
            msg = await self.ws.receive(timeout=timeout_s)
            return cast(str, msg.data) if msg.type == aiohttp.WSMsgType.TEXT else None

    @asynccontextmanager
    async def connector(url: str):  # type: ignore[no-untyped-def]
        async with aiohttp.ClientSession() as session, session.ws_connect(url) as ws:
            yield Ws(ws)

    stop = asyncio.Event()
    await run_pumpportal(connector, LaunchBuffer(), stop, clock_ms=lambda: int(time.time() * 1000))
    return 0


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.onchain")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_scan = sub.add_parser("scan")
    p_scan.add_argument("mint")
    p_cmp = sub.add_parser("compare")
    p_cmp.add_argument("explorer", type=Path)
    p_cmp.add_argument("--report", type=Path)
    p_q = sub.add_parser("quality")
    p_q.add_argument("cases", type=Path)
    p_q.add_argument("--report", type=Path)
    sub.add_parser("stream")
    args = parser.parse_args(list(argv))

    if args.cmd == "scan":
        result = asyncio.run(scan_token(_rpc(), args.mint))
        print(json.dumps(onchain_risk_evidence(result), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "compare":
        report = asyncio.run(_compare(args.explorer))
        text = compare_markdown(report)
        if args.report:
            args.report.write_text(text, encoding="utf-8")
        print(text)
        return 0 if report.passes else 1
    if args.cmd == "quality":
        q = quality_report(load_cases(args.cases))
        text = quality_markdown(q)
        if args.report:
            args.report.write_text(text, encoding="utf-8")
        print(text)
        return 0 if q.passes else 1
    return asyncio.run(_stream())


def quality_markdown(q: Any) -> str:
    lo, hi = q.auc_diff_ci90
    lines = [
        "# G18: jakość oceny ryzyka na historii",
        "",
        f"Przypadki: {q.cases}; niezależne (różni twórcy): {q.independent_cases}; "
        f"częstość etykiety „spadek > 80% w 24 h”: {100 * q.base_rate:.1f}%.",
        f"AUC oceny: {q.auc_score:.3f}; "
        f"AUC reguły twórcy (reguła naiwna): {q.auc_creator_rule:.3f}; "
        f"różnica, przedział 90% (bootstrap po twórcach): {lo:.3f} … {hi:.3f}.",
        f"ECE po kalibracji (późniejsze {q.test_cases} premier): {q.ece_test:.3f} (próg 0,1).",
        f"Wynik: {'ZALICZONE' if q.passes else 'NIEZALICZONE'}.",
    ]
    lines += [f"- {r}" for r in q.reasons]
    lines.append("")
    lines.append("Ocena nie jest prawdopodobieństwem ani „pewnością” (W1, ADR-0012).")
    return "\n".join(lines) + "\n"
