"""Atrapa sieci Solana dla testów skanera: konta i transakcje w pamięci, odpowiedzi JSON-RPC
w tym samym kształcie co węzeł (base64 dla kont, jsonParsed dla transakcji)."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from goatcash.onchain._impl import accounts as acc
from goatcash.onchain._impl.base58 import b58encode, find_program_address
from goatcash.onchain._impl.rpc import RateLimitedError, TransportError


def wallet(name: str) -> str:
    """Adres na krzywej ed25519 (jak prawdziwy portfel) wyznaczony z nazwy."""
    key = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(name.encode()).digest())
    return b58encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def program_account(name: str) -> str:
    """Adres poza krzywą (konto programu)."""
    return find_program_address([name.encode()[:32]], acc.PUMP_PROGRAM)[0]


def b64(raw: bytes) -> list[str]:
    return [base64.b64encode(raw).decode(), "base64"]


@dataclass
class FakeChain:
    accounts: dict[str, tuple[str, bytes]] = field(
        default_factory=dict[str, tuple[str, bytes]]
    )  # adres → (program, dane)
    txs: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    sigs: dict[str, list[str]] = field(
        default_factory=dict[str, list[str]]
    )  # adres → podpisy od najstarszego
    largest: dict[str, list[tuple[str, int]]] = field(
        default_factory=dict[str, list[tuple[str, int]]]
    )
    program_accounts: dict[str, list[tuple[str, bytes]]] = field(
        default_factory=dict[str, list[tuple[str, bytes]]]
    )
    calls: list[str] = field(default_factory=list[str])
    fail_methods: dict[str, int] = field(
        default_factory=dict[str, int]
    )  # metoda → liczba 429 z rzędu
    down: bool = False
    _n: int = 0

    def put(self, address: str, data: bytes, owner: str = acc.TOKEN_PROGRAM) -> None:
        self.accounts[address] = (owner, data)

    def tx(  # noqa: PLR0913, PLR0917 (opis transakcji testowej)
        self,
        payer: str,
        token: dict[str, tuple[int, int]],
        mint: str,
        sol: dict[str, tuple[int, int]] | None = None,
        touch: list[str] = (),  # type: ignore[assignment]
        err: Any = None,
    ) -> str:
        """Transakcja ze zmianami sald tokena (właściciel → (przed, po)) i SOL."""
        self._n += 1
        sig = b58encode(hashlib.sha256(f"tx{self._n}".encode()).digest() * 2)
        keys = [payer] + [k for k in (sol or {}) if k != payer]
        pre_b = [(sol or {}).get(k, (0, 0))[0] for k in keys]
        post_b = [(sol or {}).get(k, (0, 0))[1] for k in keys]
        pre_t: list[dict[str, Any]] = []
        post_t: list[dict[str, Any]] = []
        for i, (owner, (before, after)) in enumerate(token.items()):
            if before:
                pre_t.append(
                    {
                        "accountIndex": 100 + i,
                        "mint": mint,
                        "owner": owner,
                        "uiTokenAmount": {"amount": str(before), "decimals": 6},
                    }
                )
            post_t.append(
                {
                    "accountIndex": 100 + i,
                    "mint": mint,
                    "owner": owner,
                    "uiTokenAmount": {"amount": str(after), "decimals": 6},
                }
            )
        self.txs[sig] = {
            "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys]}},
            "meta": {
                "err": err,
                "preBalances": pre_b,
                "postBalances": post_b,
                "preTokenBalances": pre_t,
                "postTokenBalances": post_t,
            },
        }
        for address in {payer, *token, *(sol or {}), *touch}:
            self.sigs.setdefault(address, []).append(sig)
        return sig

    async def post(self, payload: dict[str, Any]) -> dict[str, Any]:
        method, params = payload["method"], payload["params"]
        self.calls.append(method)
        if self.down:
            raise TransportError("brak sieci")
        if self.fail_methods.get(method, 0) > 0:
            self.fail_methods[method] -= 1
            raise RateLimitedError(None)
        return {"jsonrpc": "2.0", "id": payload["id"], "result": self._result(method, params)}

    def _acct(self, address: str) -> dict[str, Any] | None:
        if address not in self.accounts:
            return None
        owner, data = self.accounts[address]
        return {"owner": owner, "data": b64(data), "lamports": 1, "executable": False}

    def _result(self, method: str, params: list[Any]) -> Any:
        if method == "getAccountInfo":
            return {"context": {"slot": 1}, "value": self._acct(params[0])}
        if method == "getMultipleAccounts":
            return {"context": {"slot": 1}, "value": [self._acct(a) for a in params[0]]}
        if method == "getTokenLargestAccounts":
            rows = self.largest.get(params[0], [])
            return {
                "context": {"slot": 1},
                "value": [{"address": a, "amount": str(n), "decimals": 6} for a, n in rows],
            }
        if method == "getSignaturesForAddress":
            opts = params[1]
            newest_first = list(reversed(self.sigs.get(params[0], [])))
            if "before" in opts:
                newest_first = newest_first[newest_first.index(opts["before"]) + 1 :]
            return [
                {"signature": s, "err": self.txs[s]["meta"]["err"]}
                for s in newest_first[: opts["limit"]]
            ]
        if method == "getTransaction":
            return self.txs.get(params[0])
        if method == "getProgramAccounts":
            return [
                {"pubkey": a, "account": {"data": b64(d), "owner": params[0]}}
                for a, d in self.program_accounts.get(params[0], [])
            ]
        raise AssertionError(f"nieobsługiwana metoda {method}")
