"""Skan tokenu na atrapie sieci: posiadacze bez infrastruktury, paczki, wspólne źródło SOL,
transfery, wpływ sprzedaży, flagi i odporność (429, brak sieci, limit budżetu)."""

from __future__ import annotations

import asyncio
import struct
from typing import Any

import pytest
from onchain_fake import FakeChain, program_account, wallet

from goatcash.onchain._impl import accounts as acc
from goatcash.onchain._impl.base58 import pubkey_bytes
from goatcash.onchain._impl.creator import Launch, LaunchLog
from goatcash.onchain._impl.impact import price_drop
from goatcash.onchain._impl.rpc import Budget, BudgetExceededError, SolanaRpc
from goatcash.onchain._impl.scan import Infra, ScanConfig, scan_token

SUPPLY = 1_000_000_000_000_000
M = 1_000_000  # 1 token przy 6 miejscach


async def _no_sleep(_: float) -> None:
    return None


def rpc_for(chain: FakeChain, **kw: Any) -> SolanaRpc:
    return SolanaRpc(chain, sleep=_no_sleep, **kw)


def build(*, mint_authority: str | None = None, unknown_program: bool = False) -> dict[str, Any]:
    """Token na krzywej: deweloper + paczka 3 portfeli w jednej transakcji, dwa portfele
    zasilone z jednego źródła, odbiorca transferu od dewelopera, zwykły kupujący, stary portfel."""
    c = FakeChain()
    mint = wallet("MINT")
    dev, b1, b2, b3 = wallet("dev"), wallet("b1"), wallet("b2"), wallet("b3")
    f1, f2, src = wallet("f1"), wallet("f2"), wallet("zrodlo")
    recv, solo, old = wallet("odbiorca"), wallet("solo"), wallet("stary")
    curve = acc.bonding_curve_address(mint)
    c.put(mint, acc.encode_mint(SUPPLY, 6, mint_authority, None))
    vtok = 600_000_000 * M
    c.put(
        curve,
        acc.encode_bonding_curve(
            acc.BondingCurve(
                vtok, 50_000_000_000, vtok - 279_900_000 * M, 20_000_000_000, SUPPLY, False, dev
            )
        ),
        owner=acc.PUMP_PROGRAM,
    )
    holdings = {
        dev: 30_000_000 * M,
        b1: 20_000_000 * M,
        b2: 20_000_000 * M,
        b3: 20_000_000 * M,
        f1: 15_000_000 * M,
        f2: 15_000_000 * M,
        recv: 25_000_000 * M,
        solo: 10_000_000 * M,
        old: 5_000_000 * M,
    }
    curve_bal = 800_000_000 * M - sum(holdings.values()) + 25_000_000 * M
    burn = "1nc1nerator11111111111111111111111111111111"
    rows: list[tuple[str, int]] = []
    owners = [(curve, curve_bal), (burn, 50_000_000 * M), *holdings.items()]
    if unknown_program:
        owners.append((program_account("skarbiec"), 60_000_000 * M))
    for owner, amount in owners:
        ata = acc.associated_token_address(owner, mint)
        c.put(ata, acc.encode_token_account(mint, owner, amount))
        rows.append((ata, amount))
    rows.sort(key=lambda r: -r[1])
    c.largest[mint] = rows[:20]

    cb = 800_000_000 * M  # saldo krzywej w transakcjach

    def buy(payer: str, buyers: dict[str, int]) -> str:
        nonlocal cb
        total = sum(buyers.values())
        token = {curve: (cb, cb - total)} | {b: (0, n) for b, n in buyers.items()}
        cb -= total
        return c.tx(payer, token, mint)

    # zasilenia SOL (najstarsze transakcje portfeli) – przed zakupami
    c.tx(src, {}, mint, sol={src: (10**12, 10**12 - 2 * 10**9), f1: (0, 10**9)}, touch=[f1])
    c.tx(src, {}, mint, sol={src: (10**12, 10**12 - 10**9), f2: (0, 10**9)}, touch=[f2])
    for w in (dev, b1, b2, b3, recv, solo):
        c.tx(
            wallet("gielda"),
            {},
            mint,
            sol={wallet("gielda"): (10**15, 10**15 - 10**9), w: (0, 10**9)},
        )
    buy(dev, {dev: 55_000_000 * M})  # premiera z zakupem dewelopera
    bundle = buy(b1, {b1: 20_000_000 * M, b2: 20_000_000 * M, b3: 20_000_000 * M})
    buy(f1, {f1: 15_000_000 * M})
    buy(f2, {f2: 15_000_000 * M})
    buy(solo, {solo: 10_000_000 * M})
    # transfer dewelopera do odbiorcy (25 mln) – konto ATA odbiorcy zaczyna od transferu
    c.tx(
        dev,
        {dev: (55_000_000 * M, 30_000_000 * M), recv: (0, 25_000_000 * M)},
        mint,
        touch=[acc.associated_token_address(recv, mint)],
    )
    # stary portfel: 60 transakcji historii, kupił później (nie wśród pierwszych 20? – jest,
    # ale ma długą historię, więc nie jest świeży)
    for i in range(60):
        c.tx(old, {}, mint, sol={old: (10**10 - i, 10**10 - i - 1)})
    buy(old, {old: 5_000_000 * M})
    # ATA kupujących z krzywej: historia zaczyna się od zakupu
    for w in (dev, b1, b2, b3, f1, f2, solo, old):
        ata = acc.associated_token_address(w, mint)
        c.sigs.setdefault(ata, []).extend(
            s for s in c.sigs.get(curve, []) if w in str(c.txs[s]["meta"]["postTokenBalances"])
        )
    return {
        "chain": c,
        "mint": mint,
        "curve": curve,
        "dev": dev,
        "bundle": bundle,
        "b": (b1, b2, b3),
        "f": (f1, f2),
        "src": src,
        "recv": recv,
        "solo": solo,
        "old": old,
        "vtok": vtok,
        "burn": burn,
    }


# Gorący portfel giełdy zasila wiele niepowiązanych portfeli: lista `funding_hubs`
# (config/infra.json) nie pozwala mu skleić ich w jednego operatora.
INFRA = Infra(
    burn=frozenset({"1nc1nerator11111111111111111111111111111111"}),
    lockers=frozenset(),
    funding_hubs=frozenset({wallet("gielda")}),
)


def run(chain: FakeChain, mint: str, **kw: Any) -> Any:
    rpc = kw.pop("rpc", None) or rpc_for(chain)
    kw.setdefault("infra", INFRA)
    return asyncio.run(scan_token(rpc, mint, now_ms=1, **kw))


def test_full_scan_finds_operators_and_excludes_infrastructure() -> None:
    t = build()
    res = run(t["chain"], t["mint"], config=ScanConfig(depth=20))
    excluded = {reason for _, reason, _ in res.excluded}
    assert excluded == {"krzywa pump.fun", "spalenie"}
    owners = [h.owner for h in res.holders]
    assert t["curve"] not in owners
    assert t["burn"] not in owners
    assert len(res.holders) == 9
    assert all(h.kind == "wallet" for h in res.holders)
    # operatorzy: paczka 3 portfeli; deweloper z odbiorcą transferu; dwa portfele z jednego źródła
    groups = {op.wallets for op in res.operators}
    assert tuple(sorted(t["b"])) in groups
    assert tuple(sorted((t["dev"], t["recv"]))) in groups
    assert (
        tuple(sorted((*t["f"], t["src"]))) in {tuple(sorted(g)) for g in groups}
        or tuple(sorted(t["f"])) in groups
    )
    biggest = res.operators[0]
    assert biggest.amount == 60_000_000 * M
    assert biggest.share == pytest.approx(0.06)
    assert biggest.sell_drop == pytest.approx(price_drop(t["vtok"], 60_000_000 * M))
    kinds = {e.kind for op in res.operators for e in op.edges}
    assert kinds == {"same_tx", "transfer", "common_funder"}
    by_owner = {h.owner: h for h in res.holders}
    assert by_owner[t["recv"]].acquired == "transfer"
    assert by_owner[t["solo"]].acquired == "buy"
    assert by_owner[t["old"]].fresh is False
    assert by_owner[t["solo"]].fresh is True
    assert by_owner[t["f"][0]].funder == t["src"]
    # pierwsi kupujący i ich obecne salda (ATA)
    assert [b.owner for b in res.buyers][:2] == [t["dev"], t["b"][0]]
    assert {b.owner: b.holds_now for b in res.buyers}[t["dev"]] == 30_000_000 * M
    s = res.score
    assert s.complete
    assert s.band in ("niskie", "średnie", "wysokie")
    assert s.components["top20_concentration"] == pytest.approx(0.16)
    assert s.components["transferred_supply"] == pytest.approx(0.025)
    assert res.creator == t["dev"]
    assert res.credits_used > 0
    assert "porada inwestycyjna" in res.disclaimer


def test_flags_mint_authority_and_unknown_program_holder() -> None:
    t = build(mint_authority=wallet("auth"), unknown_program=True)
    res = run(t["chain"], t["mint"])
    assert set(res.score.flags) == {"mint_authority", "unknown_program_holder"}
    assert res.score.score >= 70
    assert any(h.kind == "program" for h in res.holders)


def test_serial_creator_flag() -> None:
    t = build()
    log = LaunchLog(serial_min_launches=3)
    for i in range(4):
        log.record(Launch(wallet(f"stary-mint{i}"), t["dev"], i, graduated=False))
    res = run(t["chain"], t["mint"], launch_log=log)
    assert res.creator_history.launches == 4
    assert res.creator_history.serial
    assert "serial_creator" in res.score.flags


def test_rate_limit_429_is_retried() -> None:
    t = build()
    t["chain"].fail_methods = {"getTokenLargestAccounts": 2, "getTransaction": 1}
    rpc = rpc_for(t["chain"])
    res = run(t["chain"], t["mint"], rpc=rpc)
    assert res.score.complete
    assert rpc.retries == 3


def test_outage_marks_scan_incomplete_never_clean() -> None:
    t = build()
    t["chain"].fail_methods = {"getTokenLargestAccounts": 99}
    res = run(t["chain"], t["mint"])
    assert res.score.band == "niepełny"
    assert not res.score.complete
    assert any("posiadacze" in r for r in res.incomplete)


def test_scan_budget_limit_marks_incomplete() -> None:
    t = build()
    res = run(t["chain"], t["mint"], config=ScanConfig(max_credits=60))
    assert res.score.band == "niepełny"
    assert res.credits_used <= 60


def test_monthly_cap_80_percent_stops_reads() -> None:
    t = build()
    budget = Budget(monthly_limit=1000, used_this_month=790)
    res = run(t["chain"], t["mint"], rpc=rpc_for(t["chain"], budget=budget))
    assert res.score.band == "niepełny"
    assert budget.used_this_month <= 800
    with pytest.raises(BudgetExceededError, match="limit kredytów"):
        run(t["chain"], t["mint"], rpc=rpc_for(t["chain"], budget=Budget(1000, 0.8, 800)))


def test_hub_without_list_glues_wallets_so_list_matters() -> None:
    t = build()
    no_hubs = Infra(INFRA.burn, frozenset(), frozenset())
    res = run(t["chain"], t["mint"], infra=no_hubs, config=ScanConfig(depth=20))
    assert len(res.operators[0].wallets) > 3  # bez listy giełda skleja niepowiązane portfele


def test_graduated_token_uses_pool_reserves() -> None:
    t = build()
    c, mint = t["chain"], t["mint"]
    curve_raw = acc.encode_bonding_curve(acc.BondingCurve(1, 1, 0, 0, SUPPLY, True, t["dev"]))
    c.put(t["curve"], curve_raw, owner=acc.PUMP_PROGRAM)
    pool_addr = program_account("pula")
    base_acc, quote_acc = program_account("rezerwa-b"), program_account("rezerwa-q")
    raw = (
        acc.POOL_DISCRIMINATOR
        + bytes([1])
        + struct.pack("<H", 0)
        + b"".join(
            pubkey_bytes(k)
            for k in (wallet("pc"), mint, acc.WSOL_MINT, wallet("lp"), base_acc, quote_acc)
        )
    )
    raw += struct.pack("<Q", 10)
    c.program_accounts[acc.PUMP_AMM_PROGRAM] = [(pool_addr, raw)]
    c.put(base_acc, acc.encode_token_account(mint, pool_addr, 200_000_000 * M))
    c.put(quote_acc, acc.encode_token_account(acc.WSOL_MINT, pool_addr, 80 * 10**9))
    c.largest[mint] = [(base_acc, 200_000_000 * M), *c.largest[mint]]
    res = run(c, mint)
    assert res.reserve_tokens == 200_000_000 * M
    assert res.reserve_sol == 80 * 10**9
    assert "pula PumpSwap" in {r for _, r, _ in res.excluded}
    assert res.operators[0].sell_drop == pytest.approx(price_drop(200_000_000 * M, 60_000_000 * M))


def test_bad_mint_address_makes_no_calls() -> None:
    c = FakeChain()
    with pytest.raises(ValueError, match="base58"):
        asyncio.run(scan_token(rpc_for(c), "nie-adres"))
    assert c.calls == []
