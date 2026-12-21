"""Serwis skanów: cache, jedno zapytanie na mint, limit dzienny na konto, 503 bez klucza;
dowód OnChainRisk zgodny ze schematem; porównanie z eksploratorem; komendy Telegrama; CLI."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from onchain_fake import FakeChain, wallet
from test_onchain_scan import INFRA, build

from goatcash.onchain._impl import cli
from goatcash.onchain._impl.compare import CompareReport, compare_token
from goatcash.onchain._impl.creator import CreatorHistory
from goatcash.onchain._impl.risk import EvidenceError, incomplete_reasons, onchain_risk_evidence
from goatcash.onchain._impl.rpc import (
    MAX_RETRY_AFTER_S,
    Budget,
    BudgetExceededError,
    RateLimitedError,
    SolanaRpc,
)
from goatcash.onchain._impl.scan import ScanConfig, ScanResult, scan_token
from goatcash.onchain._impl.service import (
    BusyError,
    DailyLimitError,
    NotConfiguredError,
    ScanService,
    service_from_env,
)
from goatcash.onchain._impl.telegram import (
    CommandError,
    creator_message,
    parse_command,
    token_message,
)


async def _nosleep(_: float) -> None:
    return None


def scanned(**kw: Any) -> ScanResult:
    t = build(**kw)
    rpc = SolanaRpc(t["chain"], sleep=_nosleep)
    return asyncio.run(
        scan_token(rpc, t["mint"], infra=INFRA, config=ScanConfig(depth=20), now_ms=1)
    )


class Clock:
    def __init__(self) -> None:
        self.t = 1_766_000_000.0

    def __call__(self) -> float:
        return self.t


def test_cache_singleflight_and_daily_limit() -> None:
    clock = Clock()
    res = scanned()
    calls: list[str] = []

    async def scanner(mint: str) -> ScanResult:
        calls.append(mint)
        await asyncio.sleep(0)
        return res

    svc = ScanService(scanner=scanner, daily_per_account=2, clock=clock)

    async def go() -> None:
        a, b = await asyncio.gather(svc.scan("m1", "u"), svc.scan("m1", "v"))
        assert {a.from_cache, b.from_cache} == {False, True}
        assert (await svc.scan("m1", "u")).from_cache
        await svc.scan("m2", "u")
        with pytest.raises(DailyLimitError):
            await svc.scan("m3", "u")
        clock.t += 86_400  # nowy dzień UTC
        await svc.scan("m3", "u")

    asyncio.run(go())
    assert calls == ["m1", "m2", "m3"]


def test_cache_expires_and_incomplete_is_short() -> None:
    clock = Clock()
    t = build()
    t["chain"].fail_methods = {"getTokenLargestAccounts": 99}
    bad = asyncio.run(scan_token(SolanaRpc(t["chain"], sleep=_nosleep), t["mint"], infra=INFRA))
    svc = ScanService(scanner=None, clock=clock)
    svc._cache["x"] = (clock.t, bad)  # pyright: ignore[reportPrivateUsage]
    assert svc.cached("x") is not None
    clock.t += 61
    assert svc.cached("x") is None


def test_not_configured_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOATCASH_SOLANA_RPC_URL", raising=False)
    svc = service_from_env()
    assert not svc.configured
    with pytest.raises(NotConfiguredError):
        asyncio.run(svc.scan("m", "u"))
    monkeypatch.setenv("GOATCASH_SOLANA_RPC_URL", "https://rpc.example/?api-key=x")
    assert service_from_env().configured


def test_errors_do_not_poison_inflight() -> None:
    async def boom(mint: str) -> ScanResult:
        raise RuntimeError("x")

    svc = ScanService(scanner=boom)
    with pytest.raises(RuntimeError):
        asyncio.run(svc.scan("m", "u"))
    assert svc._inflight == {}  # pyright: ignore[reportPrivateUsage]


def test_evidence_matches_schema_and_has_no_trade_words() -> None:
    ev = onchain_risk_evidence(scanned(mint_authority=wallet("auth")))
    assert ev["agent"] == {"name": "onchain_risk", "version": "1.0.0"}
    assert "mint_authority" in ev["flags"]
    assert ev["risk_score"] >= 70
    text = " ".join(ev["facts"]).lower()
    assert "kup" not in text.split()
    assert "sprzedaj" not in text
    assert any("nieskalibrowane" in f for f in ev["facts"])
    assert ev["largest_operator"]["wallets"] == 3


def test_evidence_rejects_bad_mint() -> None:
    res = scanned()
    res.mint = "zly"
    with pytest.raises(EvidenceError):
        onchain_risk_evidence(res)


def test_compare_token() -> None:
    ours = [("a", 10), ("b", 5), ("c", 1)]
    same = compare_token("m", ours, [("b", 5), ("a", 10), ("KRZYWA", 99), ("c", 1)], {"KRZYWA"})
    assert same.matched
    diff = compare_token("m", ours, [("a", 9), ("b", 5), ("d", 1)], set())
    assert not diff.matched
    assert diff.only_ours == ("c",)
    assert diff.only_explorer == ("d",)
    assert diff.amount_diffs == (("a", 10, 9),)
    rep = CompareReport(tokens=[same] * 50)
    assert rep.passes
    assert not CompareReport(tokens=[same] * 49).passes


def test_telegram_commands() -> None:
    mint = wallet("m")
    assert parse_command(f"/token {mint}").name == "token"
    assert parse_command(f"/watch@GoatCashBot {mint}").name == "watch"
    for bad in ("token x", "/kup " + mint, "/token", f"/dev {mint} x", "/dev 0OIl"):
        with pytest.raises(CommandError):
            parse_command(bad)
    msg = token_message(scanned())
    assert msg.startswith("Token ")
    assert "porada inwestycyjna" in msg
    assert len(msg) <= 3500
    h = CreatorHistory("C", 6, 0, 0, 1, True)
    assert "seryjny" in creator_message(h)


def test_cli_quality_and_compare_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = [
        {
            "mint": f"m{i}",
            "creator": f"c{i // 2}",
            "created_ms": i,
            "score": 90.0 if i % 3 == 0 else 10.0,
            "creator_rule": 0,
            "label": 1 if i % 3 == 0 else 0,
        }
        for i in range(60)
    ]
    p = tmp_path / "cases.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows))
    out = tmp_path / "q.md"
    code = cli.main(["quality", str(p), "--report", str(out)])
    text = out.read_text()
    assert code == 1  # 60 < 500 przypadków: uczciwie niezaliczone
    assert "reguły twórcy" in text
    assert "niezależne (różni twórcy): 30" in text
    md = cli.compare_markdown(CompareReport())
    assert "NIEZALICZONE" in md
    ex = tmp_path / "e.json"
    ex.write_text(json.dumps({"m": [{"owner": "a", "amount": "5"}]}))
    assert cli.load_explorer(ex) == {"m": [("a", 5)]}


def test_cli_stream_off_without_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GOATCASH_ONCHAIN_STREAM", raising=False)
    assert cli.main(["stream"]) == 0
    assert "wyłączony" in capsys.readouterr().out


def test_cli_scan_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOATCASH_SOLANA_RPC_URL", raising=False)
    with pytest.raises(SystemExit, match="klucza RPC"):
        cli.main(["scan", wallet("m")])


def test_fake_chain_unused_import_guard() -> None:
    assert FakeChain().calls == []


# Poprawki recenzji bezpieczeństwa PR 2 (docs/recenzje/E18-pr2-skaner-api.md)


def test_failed_scan_refunds_limits() -> None:

    async def broke(mint: str) -> ScanResult:
        raise BudgetExceededError("limit kredytów")

    svc = ScanService(scanner=broke, daily_per_account=1, daily_global=1)
    for _ in range(3):
        with pytest.raises(BudgetExceededError):
            asyncio.run(svc.scan("m", "u"))
    assert svc.remaining("u") == 1


def test_global_daily_limit_and_busy_queue() -> None:

    clock = Clock()
    res = scanned()
    gate = asyncio.Event()

    async def slow(mint: str) -> ScanResult:
        await gate.wait()
        return res

    async def go() -> None:
        svc = ScanService(
            scanner=slow, daily_global=3, max_concurrent=1, max_waiting=1, clock=clock
        )
        t1 = asyncio.ensure_future(svc.scan("a", "u1"))
        t2 = asyncio.ensure_future(svc.scan("b", "u2"))
        await asyncio.sleep(0)
        with pytest.raises(BusyError):
            await svc.scan("c", "u3")
        gate.set()
        await asyncio.gather(t1, t2)
        await svc.scan("c", "u3")
        with pytest.raises(DailyLimitError) as e:
            await svc.scan("d", "u4")
        assert e.value.scope == "cały skaner"

    asyncio.run(go())


def test_cancelled_leader_does_not_cancel_follower() -> None:
    res = scanned()
    gate = asyncio.Event()

    async def slow(mint: str) -> ScanResult:
        await gate.wait()
        return res

    async def go() -> None:
        svc = ScanService(scanner=slow)
        leader = asyncio.ensure_future(svc.scan("m", "u"))
        await asyncio.sleep(0)
        follower = asyncio.ensure_future(svc.scan("m", "v"))
        await asyncio.sleep(0)
        leader.cancel()
        await asyncio.sleep(0)
        gate.set()
        got = await follower
        assert got.result is res

    asyncio.run(go())


def test_scan_timeout() -> None:
    async def hang(mint: str) -> ScanResult:
        await asyncio.sleep(10)
        raise AssertionError

    svc = ScanService(scanner=hang, scan_timeout_s=0.01)
    with pytest.raises(TimeoutError):
        asyncio.run(svc.scan("m", "u"))
    assert svc.remaining("u") == svc.daily_per_account


def test_cache_is_bounded_and_pruned() -> None:
    clock = Clock()
    res = scanned()

    async def fast(mint: str) -> ScanResult:
        return res

    async def go() -> None:
        svc = ScanService(
            scanner=fast, max_cache=5, daily_per_account=10**6, daily_global=10**6, clock=clock
        )
        for i in range(20):
            await svc.scan(f"m{i}", "u")
        assert len(svc._cache) == 5  # pyright: ignore[reportPrivateUsage]
        clock.t += 10_000
        await svc.scan("nowy", "u")
        assert list(svc._cache) == ["nowy"]  # pyright: ignore[reportPrivateUsage]

    asyncio.run(go())


def test_daily_counters_reset_on_new_day() -> None:
    clock = Clock()
    svc = ScanService(scanner=None, clock=clock)
    svc._day()  # pyright: ignore[reportPrivateUsage]
    svc._used["u"] = 20  # pyright: ignore[reportPrivateUsage]
    assert svc.remaining("u") == 0
    clock.t += 86_400
    assert svc.remaining("u") == 20
    assert svc._used == {}  # pyright: ignore[reportPrivateUsage]


def test_monthly_budget_rolls_over() -> None:

    t = [1_766_000_000.0]  # grudzień 2026
    b = Budget(monthly_limit=1000, clock=lambda: t[0])
    b.charge("getTransaction")
    b.used_this_month = 800
    t[0] += 31 * 86_400  # styczeń
    b.charge("getTransaction")
    assert b.used_this_month == 10


def test_retry_after_is_capped() -> None:

    waits: list[float] = []

    async def sleep(d: float) -> None:
        waits.append(d)

    class T:
        n = 0

        async def post(self, payload: dict[str, Any]) -> dict[str, Any]:
            self.n += 1
            if self.n == 1:
                raise RateLimitedError(86_400.0)
            return {"result": 1}

    asyncio.run(SolanaRpc(T(), sleep=sleep).call("getSlot", []))
    assert max(waits) <= MAX_RETRY_AFTER_S


def test_incomplete_reasons_hide_provider_details() -> None:

    out = incomplete_reasons(
        (
            "posiadacze: limit kredytów: 790 + 10 > 800 (80% z 1000000)",
            "brak składowej: fresh_wallets",
        )
    )
    assert out == ["posiadacze: odczyt niepełny", "nie zmierzono składowej fresh_wallets"]
    assert not any(ch.isdigit() for ch in out[0])


def test_bad_rpc_url_is_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOATCASH_SOLANA_RPC_URL", "http://zly")
    assert not service_from_env().configured
