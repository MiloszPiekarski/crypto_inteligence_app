"""Odczyt zmian sald z transakcji `getTransaction` (encoding jsonParsed, wersja 0).

Bez dekodowania instrukcji: zmiany sald tokena (`preTokenBalances`/`postTokenBalances`)
i SOL (`preBalances`/`postBalances`) wystarczają, żeby ustalić kupujących, sprzedających,
transfery i pierwsze zasilenie portfela, niezależnie od wersji programu pump.fun.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, cast


def as_dict(value: object) -> dict[str, Any]:
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def as_list(value: object) -> list[Any]:
    return cast(list[Any], value) if isinstance(value, list) else []


def account_keys(tx: dict[str, Any]) -> list[str]:
    message = as_dict(as_dict(tx.get("transaction")).get("message"))
    out: list[str] = []
    for raw in as_list(message.get("accountKeys")):
        entry = as_dict(raw)
        out.append(str(entry.get("pubkey")) if entry else str(cast(str, raw)))
    loaded = as_dict(as_dict(tx.get("meta")).get("loadedAddresses"))
    out += [str(a) for a in as_list(loaded.get("writable"))]
    out += [str(a) for a in as_list(loaded.get("readonly"))]
    return out


def fee_payer(tx: dict[str, Any]) -> str:
    return account_keys(tx)[0]


def token_deltas(tx: dict[str, Any], mint: str) -> dict[str, int]:
    """Zmiana salda tokena `mint` na właściciela (w najmniejszych jednostkach)."""
    meta = as_dict(tx.get("meta"))
    delta: dict[str, int] = defaultdict(int)
    for sign, name in ((-1, "preTokenBalances"), (1, "postTokenBalances")):
        for raw in as_list(meta.get(name)):
            entry = as_dict(raw)
            owner = entry.get("owner")
            if entry.get("mint") != mint or not owner:
                continue
            amount = as_dict(entry.get("uiTokenAmount")).get("amount")
            delta[str(owner)] += sign * int(str(amount))
    return {k: v for k, v in delta.items() if v != 0}


def sol_deltas(tx: dict[str, Any]) -> dict[str, int]:
    meta = as_dict(tx.get("meta"))
    keys = account_keys(tx)
    pre, post = as_list(meta.get("preBalances")), as_list(meta.get("postBalances"))
    return {
        k: int(post[i]) - int(pre[i]) for i, k in enumerate(keys) if i < len(pre) and i < len(post)
    }


def failed(tx: dict[str, Any]) -> bool:
    return as_dict(tx.get("meta")).get("err") is not None


def funder_of(tx: dict[str, Any], wallet: str) -> str | None:
    """Kto zasilił `wallet` SOL-em w tej transakcji (płacący opłatę albo największy ubytek)."""
    deltas = sol_deltas(tx)
    if deltas.get(wallet, 0) <= 0:
        return None
    payer = fee_payer(tx)
    if payer != wallet and deltas.get(payer, 0) < 0:
        return payer
    losers = sorted((d, k) for k, d in deltas.items() if k != wallet and d < 0)
    return losers[0][1] if losers else None
