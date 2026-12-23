"""Skan tokenu: odczyt on-chain, operatorzy, wpływ sprzedaży i ocena (karta E18, pkt 2–6).

Kolejność odczytów (koszt w kredytach według `rpc.CREDITS`, domyślne głębokości):
1. mint (uprawnienia, podaż, program tokenów) i krzywa pump.fun (PDA albo adres ze strumienia);
2. 20 największych kont tokena i ich właściciele (`getTokenLargestAccounts`,
   `getMultipleAccounts`); wyłączamy krzywą, pulę, adresy spalania i lockery; konto poza
   krzywą ed25519, którego nie znamy, zostaje wśród posiadaczy z flagą (zachowawczo);
3. po ukończeniu krzywej: pula PumpSwap po mincie (`getProgramAccounts` z filtrem) i jej rezerwy;
4. pierwsi kupujący: najstarsze transakcje krzywej, zmiany sald tokena; kilku kupujących
   w jednej transakcji = krawędź „ta sama transakcja”; ich obecne salda z kont ATA wyliczonych
   lokalnie (jedno `getMultipleAccounts`);
5. dla `depth` największych portfeli: świeżość (historia mieszcząca się w jednej stronie
   `fresh_limit` podpisów), pierwsze zasilenie SOL (dla świeżych) i sposób otrzymania tokena
   (najstarsza transakcja konta tokena: zakup z krzywej albo puli czy transfer od kogoś).

Każdy błąd RPC albo limit budżetu przerywa tylko swój krok: składowa zostaje bez pomiaru,
a skan dostaje etykietę „niepełny” (nigdy „czysty”).
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from goatcash.onchain._impl import accounts as acc
from goatcash.onchain._impl import txparse
from goatcash.onchain._impl.base58 import b58encode, is_wallet_address, pubkey_bytes
from goatcash.onchain._impl.creator import CreatorHistory, LaunchLog
from goatcash.onchain._impl.impact import sell_impact
from goatcash.onchain._impl.operators import (
    Edge,
    build_operators,
    funder_edges,
    same_tx_edges,
)
from goatcash.onchain._impl.rpc import (
    BudgetExceededError,
    RpcError,
    RpcUnavailableError,
    ScanBudget,
    SolanaRpc,
)
from goatcash.onchain._impl.score import Inputs, Score, Weights, score
from goatcash.onchain._impl.txparse import as_dict, as_list

INFRA_CONFIG = Path(__file__).resolve().parent.parent / "config" / "infra.json"
DISCLAIMER = "To nie jest porada inwestycyjna. Skaner jest wyłącznie informacyjny."

ScanFailure = (
    RpcUnavailableError,
    BudgetExceededError,
    RpcError,
    acc.DecodeError,
    KeyError,
    TypeError,
)


class InvalidMintError(ValueError):
    """Adres nie jest mintem tokena SPL (zły base58, brak konta, inny program): 422 w API."""


@dataclass(frozen=True, slots=True)
class Infra:
    burn: frozenset[str]
    lockers: frozenset[str]
    funding_hubs: frozenset[str]


def load_infra(path: Path = INFRA_CONFIG) -> Infra:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Infra(
        burn=frozenset(raw["burn"]),
        lockers=frozenset(raw["lockers"]),
        funding_hubs=frozenset(raw["funding_hubs"]),
    )


@dataclass(frozen=True, slots=True)
class Holder:
    owner: str
    amount: int
    share: float
    kind: str  # "wallet" | "program" (konto programu spoza listy infrastruktury)
    fresh: bool | None = None
    funder: str | None = None
    acquired: str | None = None  # "buy" | "transfer" | None (nie sprawdzono)
    operator: int | None = None


@dataclass(frozen=True, slots=True)
class Buyer:
    owner: str
    amount_bought: int
    signature: str
    holds_now: int | None


@dataclass(frozen=True, slots=True)
class OperatorView:
    index: int
    wallets: tuple[str, ...]
    amount: int
    share: float
    edges: tuple[Edge, ...]
    sell_drop: float | None


@dataclass(slots=True)
class ScanResult:
    mint: str
    scanned_at_ms: int
    supply: int
    decimals: int
    token_program: str
    mint_authority: str | None
    freeze_authority: str | None
    curve_address: str
    curve: acc.BondingCurve | None
    pool: acc.Pool | None
    reserve_tokens: int | None
    reserve_sol: int | None
    excluded: list[tuple[str, str, int]] = field(
        default_factory=list[tuple[str, str, int]]
    )  # (adres, powód, ilość)
    holders: list[Holder] = field(default_factory=list[Holder])
    buyers: list[Buyer] = field(default_factory=list[Buyer])
    operators: list[OperatorView] = field(default_factory=list[OperatorView])
    creator: str | None = None
    creator_history: CreatorHistory | None = None
    score: Score | None = None
    credits_used: int = 0
    notes: list[str] = field(default_factory=list[str])
    incomplete: list[str] = field(default_factory=list[str])
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ScanConfig:
    top_n: int = 20
    first_buyers: int = 20
    max_curve_txs: int = 30
    max_signature_pages: int = 3
    depth: int = 10
    fresh_limit: int = 50
    unknown_program_flag_share: float = 0.05
    max_credits: int = 800


async def _account(rpc: SolanaRpc, address: str, budget: ScanBudget) -> dict[str, Any] | None:
    res = as_dict(await rpc.call("getAccountInfo", [address, {"encoding": "base64"}], budget))
    value = res.get("value")
    return as_dict(value) if value is not None else None


async def _multiple(
    rpc: SolanaRpc, addresses: list[str], budget: ScanBudget
) -> list[dict[str, Any] | None]:
    out: list[dict[str, Any] | None] = []
    for i in range(0, len(addresses), 100):
        res = as_dict(
            await rpc.call(
                "getMultipleAccounts", [addresses[i : i + 100], {"encoding": "base64"}], budget
            )
        )
        out.extend(as_dict(v) if v is not None else None for v in as_list(res.get("value")))
    return out


async def _signatures(
    rpc: SolanaRpc, address: str, budget: ScanBudget, limit: int, pages: int
) -> tuple[list[dict[str, Any]], bool]:
    """Podpisy od najnowszego; drugi element = czy doszliśmy do najstarszego."""
    sigs: list[dict[str, Any]] = []
    before: str | None = None
    for _ in range(pages):
        opts: dict[str, Any] = {"limit": limit}
        if before:
            opts["before"] = before
        page = [
            as_dict(p)
            for p in as_list(await rpc.call("getSignaturesForAddress", [address, opts], budget))
        ]
        sigs.extend(page)
        if len(page) < limit:
            return sigs, True
        before = str(page[-1]["signature"])
    return sigs, False


async def _tx(rpc: SolanaRpc, sig: str, budget: ScanBudget) -> dict[str, Any] | None:
    opts = {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}
    tx: dict[str, Any] | None = await rpc.call("getTransaction", [sig, opts], budget)
    return tx


async def scan_token(  # noqa: PLR0912, PLR0913, PLR0915 (jeden przebieg skanu, kroki opisane wyżej)
    rpc: SolanaRpc,
    mint: str,
    *,
    curve_address: str | None = None,
    launch_log: LaunchLog | None = None,
    infra: Infra | None = None,
    weights: Weights | None = None,
    config: ScanConfig | None = None,
    now_ms: int | None = None,
) -> ScanResult:
    cfg = config or ScanConfig()
    inf = infra or load_infra()
    budget = ScanBudget(max_credits=cfg.max_credits)
    try:
        pubkey_bytes(mint)  # zły adres = błąd od razu, bez zapytań
    except ValueError as exc:
        raise InvalidMintError(str(exc)) from None

    mint_info = await _account(rpc, mint, budget)
    if mint_info is None:
        raise InvalidMintError(f"konto mintu {mint} nie istnieje")
    token_program = str(mint_info.get("owner", acc.TOKEN_PROGRAM))
    if token_program not in (acc.TOKEN_PROGRAM, acc.TOKEN_2022_PROGRAM):
        raise InvalidMintError(f"{mint} nie jest mintem SPL (właściciel {token_program})")
    m = acc.decode_mint(acc.account_data(mint_info))
    curve_addr = curve_address or acc.bonding_curve_address(mint)
    result = ScanResult(
        mint=mint,
        scanned_at_ms=now_ms if now_ms is not None else int(time.time() * 1000),
        supply=m.supply,
        decimals=m.decimals,
        token_program=token_program,
        mint_authority=m.mint_authority,
        freeze_authority=m.freeze_authority,
        curve_address=curve_addr,
        curve=None,
        pool=None,
        reserve_tokens=None,
        reserve_sol=None,
    )
    flags: list[str] = []
    if m.mint_authority:
        flags.append("mint_authority")
    if m.freeze_authority:
        flags.append("freeze_authority")
    supply = m.supply or 1

    # 1. Krzywa
    try:
        curve_info = await _account(rpc, curve_addr, budget)
        if curve_info is not None:
            result.curve = acc.decode_bonding_curve(acc.account_data(curve_info))
            result.creator = result.curve.creator
            if not result.curve.complete:
                result.reserve_tokens = result.curve.virtual_token_reserves
                result.reserve_sol = result.curve.virtual_sol_reserves
        else:
            result.notes.append("brak krzywej pump.fun dla tego mintu")
    except ScanFailure as exc:
        result.incomplete.append(f"krzywa: {exc}")

    # 2. Pula po ukończeniu krzywej
    infra_accounts: dict[str, str] = {curve_addr: "krzywa pump.fun"}
    infra_accounts.update(dict.fromkeys(inf.burn, "spalenie"))
    infra_accounts.update(dict.fromkeys(inf.lockers, "locker"))
    pool_token_accounts: set[str] = set()
    if result.curve is not None and result.curve.complete:
        try:
            pools = await rpc.call(
                "getProgramAccounts",
                [
                    acc.PUMP_AMM_PROGRAM,
                    {
                        "encoding": "base64",
                        "filters": [
                            {"memcmp": {"offset": 0, "bytes": b58encode(acc.POOL_DISCRIMINATOR)}},
                            {"memcmp": {"offset": 43, "bytes": mint}},
                        ],
                    },
                ],
                budget,
            )
            if pools:
                best: tuple[int, str, acc.Pool] | None = None
                for item in pools:
                    pool = acc.decode_pool(acc.account_data(item["account"]))
                    infra_accounts[item["pubkey"]] = "pula PumpSwap"
                    pool_token_accounts |= {
                        pool.pool_base_token_account,
                        pool.pool_quote_token_account,
                    }
                    if best is None or pool.lp_supply > best[0]:
                        best = (pool.lp_supply, item["pubkey"], pool)
                if best is not None:
                    result.pool = best[2]
                    reserves = await _multiple(
                        rpc,
                        [best[2].pool_base_token_account, best[2].pool_quote_token_account],
                        budget,
                    )
                    if reserves[0] and reserves[1]:
                        result.reserve_tokens = acc.decode_token_account(
                            acc.account_data(reserves[0])
                        ).amount
                        result.reserve_sol = acc.decode_token_account(
                            acc.account_data(reserves[1])
                        ).amount
            else:
                result.notes.append("krzywa ukończona, ale nie znaleziono puli PumpSwap")
        except ScanFailure as exc:
            result.incomplete.append(f"pula: {exc}")

    # 3. Posiadacze
    balances: dict[str, int] = {}
    holders_ok = False
    try:
        largest = as_dict(await rpc.call("getTokenLargestAccounts", [mint], budget))
        entries = [as_dict(e) for e in as_list(largest.get("value"))][: cfg.top_n]
        infos = await _multiple(rpc, [str(e["address"]) for e in entries], budget)
        by_owner: dict[str, int] = {}
        for entry, info in zip(entries, infos, strict=True):
            amount = int(entry["amount"])
            if info is None:
                continue
            ta = acc.decode_token_account(acc.account_data(info))
            if entry["address"] in pool_token_accounts:
                result.excluded.append((entry["address"], "pula PumpSwap", amount))
            elif ta.owner in infra_accounts:
                result.excluded.append((ta.owner, infra_accounts[ta.owner], amount))
            else:
                by_owner[ta.owner] = by_owner.get(ta.owner, 0) + amount
        for owner, amount in sorted(by_owner.items(), key=lambda kv: (-kv[1], kv[0])):
            kind = "wallet" if is_wallet_address(owner) else "program"
            result.holders.append(Holder(owner, amount, amount / supply, kind))
            balances[owner] = amount
            if kind == "program" and amount / supply >= cfg.unknown_program_flag_share:
                flags.append("unknown_program_holder")
        holders_ok = True
        result.notes.append(
            "koncentracja z 20 największych kont tokena po wyłączeniu infrastruktury "
            f"({len(result.excluded)} wyłączonych)"
        )
    except ScanFailure as exc:
        result.incomplete.append(f"posiadacze: {exc}")

    # 4. Pierwsi kupujący
    buys_by_tx: dict[str, list[str]] = {}
    buyers_ok = False
    try:
        sigs, reached_oldest = await _signatures(
            rpc, curve_addr, budget, 1000, cfg.max_signature_pages
        )
        if not reached_oldest:
            raise BudgetExceededError("historia krzywej dłuższa niż limit stron podpisów")
        oldest_first = [s for s in reversed(sigs) if s.get("err") is None]
        bought: dict[str, tuple[int, str]] = {}
        for s in oldest_first[: cfg.max_curve_txs]:
            tx = await _tx(rpc, s["signature"], budget)
            if tx is None or txparse.failed(tx):
                continue
            deltas = txparse.token_deltas(tx, mint)
            if deltas.get(curve_addr, 0) >= 0:
                continue  # nie jest zakupem z krzywej
            tx_buyers = [o for o, d in deltas.items() if d > 0 and o != curve_addr]
            if len(tx_buyers) > 1:
                buys_by_tx[s["signature"]] = tx_buyers
            for o in tx_buyers:
                if o not in bought:
                    bought[o] = (deltas[o], s["signature"])
            if len(bought) >= cfg.first_buyers:
                break
        owners = list(bought)[: cfg.first_buyers]
        atas = [acc.associated_token_address(o, mint, token_program) for o in owners]
        infos = await _multiple(rpc, atas, budget) if atas else []
        for owner, info in zip(owners, infos, strict=True):
            now = acc.decode_token_account(acc.account_data(info)).amount if info else 0
            result.buyers.append(Buyer(owner, bought[owner][0], bought[owner][1], now))
            balances[owner] = max(balances.get(owner, 0), now)
        buyers_ok = True
    except ScanFailure as exc:
        result.incomplete.append(f"pierwsi kupujący: {exc}")

    # 5. Świeżość, zasilenie i sposób otrzymania tokena (głębokość `depth`)
    funders: dict[str, str | None] = {}
    transfer_edges: list[Edge] = []
    fresh_count = examined = 0
    transferred = 0
    depth_ok = holders_ok
    buyer_set = {b.owner for b in result.buyers}
    deep = [h for h in result.holders if h.kind == "wallet"][: cfg.depth]
    enriched: dict[str, dict[str, Any]] = {}
    for h in deep:
        found: dict[str, Any] = {}
        try:
            wsigs, full = await _signatures(rpc, h.owner, budget, cfg.fresh_limit, 1)
            found["fresh"] = full
            examined += 1
            if full:
                fresh_count += 1
                oldest = next((s for s in reversed(wsigs) if s.get("err") is None), None)
                if oldest is not None:
                    tx = await _tx(rpc, oldest["signature"], budget)
                    if tx is not None:
                        funder = txparse.funder_of(tx, h.owner)
                        funders[h.owner] = funder
                        found["funder"] = funder
            if h.owner in buyer_set:
                found["acquired"] = "buy"
            else:
                ata = acc.associated_token_address(h.owner, mint, token_program)
                tsigs, _ = await _signatures(rpc, ata, budget, 1000, 1)
                first = next((s for s in reversed(tsigs) if s.get("err") is None), None)
                if first is not None:
                    tx = await _tx(rpc, first["signature"], budget)
                    if tx is not None:
                        deltas = txparse.token_deltas(tx, mint)
                        senders = [o for o, d in deltas.items() if d < 0]
                        venues = {curve_addr} | set(infra_accounts)
                        pool_owner_sold = any(
                            o in venues or not is_wallet_address(o) for o in senders
                        )
                        if pool_owner_sold:
                            found["acquired"] = "buy"
                        elif senders:
                            found["acquired"] = "transfer"
                            transferred += h.amount
                            transfer_edges.extend(
                                Edge(s, h.owner, "transfer", first["signature"]) for s in senders
                            )
        except ScanFailure as exc:
            depth_ok = False
            result.incomplete.append(f"portfel {h.owner[:8]}…: {exc}")
            break
        enriched[h.owner] = found

    # 6. Operatorzy
    edges = same_tx_edges(buys_by_tx) + transfer_edges
    f_edges, skipped = funder_edges(funders, hubs=inf.funding_hubs)
    edges += f_edges
    if skipped:
        result.notes.append(f"pominięte źródła SOL obsługujące wiele portfeli: {len(skipped)}")
    wallets = set(balances) | buyer_set
    ops = build_operators(wallets, edges)
    op_index: dict[str, int] = {}
    views: list[OperatorView] = []
    for op in ops:
        amount = sum(balances.get(w, 0) for w in op.wallets)
        if amount == 0:
            continue
        idx = len(views)
        for w in op.wallets:
            op_index[w] = idx
        drop = (
            sell_impact(result.reserve_tokens, result.reserve_sol or 0, amount).drop
            if result.reserve_tokens
            else None
        )
        views.append(OperatorView(idx, op.wallets, amount, amount / supply, op.edges, drop))
    views.sort(key=lambda v: -v.amount)
    result.operators = [
        OperatorView(i, v.wallets, v.amount, v.share, v.edges, v.sell_drop)
        for i, v in enumerate(views)
    ]
    op_index = {w: v.index for v in result.operators for w in v.wallets}
    result.holders = [
        Holder(
            h.owner,
            h.amount,
            h.share,
            h.kind,
            enriched.get(h.owner, {}).get("fresh"),
            enriched.get(h.owner, {}).get("funder"),
            enriched.get(h.owner, {}).get("acquired"),
            op_index.get(h.owner),
        )
        for h in result.holders
    ]

    # 7. Twórca
    if result.creator and launch_log is not None:
        result.creator_history = launch_log.history(result.creator, exclude_mint=mint)
        if result.creator_history.serial:
            flags.append("serial_creator")
    elif launch_log is not None:
        result.notes.append("twórca nieznany (brak pola creator w krzywej)")

    # 8. Ocena
    top_share = sum(h.amount for h in result.holders) / supply if holders_ok else None
    largest = result.operators[0].share if (holders_ok and result.operators) else None
    if holders_ok and not result.operators:
        largest = 0.0
    snipers = sum(b.holds_now or 0 for b in result.buyers) / supply if buyers_ok else None
    result.score = score(
        Inputs(
            largest_operator=min(1.0, largest) if largest is not None else None,
            fresh_wallets=(fresh_count / examined)
            if (depth_ok and examined)
            else (0.0 if depth_ok and holders_ok and not deep else None),
            transferred_supply=min(1.0, transferred / supply) if depth_ok else None,
            unsold_snipers=min(1.0, snipers) if snipers is not None else None,
            top20_concentration=min(1.0, top_share) if top_share is not None else None,
            flags=tuple(flags),
            incomplete_reasons=tuple(result.incomplete),
        ),
        weights,
    )
    result.credits_used = budget.used
    return result
