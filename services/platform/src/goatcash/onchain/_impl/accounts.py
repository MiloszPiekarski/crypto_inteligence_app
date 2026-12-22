"""Dekodery kont Solany potrzebne skanerowi (karta E18, pkt 2; własna implementacja).

Układy bajtów:
- konto tokena SPL (165 B, ten sam początek w Token-2022): mint, właściciel, ilość;
- mint SPL (82 B): uprawnienie emisji, podaż, miejsca po przecinku, uprawnienie zamrażania;
- krzywa pump.fun `BondingCurve` (Anchor: 8 B dyskryminatora = sha256("account:BondingCurve")[:8],
  pięć u64, bool `complete`, od 2025 r. 32 B `creator`);
- pula PumpSwap `Pool` (Anchor, sha256("account:Pool")[:8]): adresy mintów i kont rezerw;
  same rezerwy leżą w kontach tokenów puli (odczyt kont tokenów).
Liczby całkowite little-endian, jak w Borsh.
"""

from __future__ import annotations

import base64
import hashlib
import struct
from dataclasses import dataclass
from typing import Any, cast

from goatcash.onchain._impl.base58 import b58encode, find_program_address, pubkey_bytes

TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105 (adres programu)
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105 (adres)
ASSOCIATED_TOKEN_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"  # noqa: S105
SYSTEM_PROGRAM = "11111111111111111111111111111111"
PUMP_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMP_AMM_PROGRAM = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
WSOL_MINT = "So11111111111111111111111111111111111111112"

TOKEN_ACCOUNT_LEN = 165
MINT_LEN = 82


_PAIR = 2


class DecodeError(ValueError):
    """Dane konta nie pasują do oczekiwanego układu."""


def anchor_discriminator(name: str) -> bytes:
    return hashlib.sha256(f"account:{name}".encode()).digest()[:8]


BONDING_CURVE_DISCRIMINATOR = anchor_discriminator("BondingCurve")
POOL_DISCRIMINATOR = anchor_discriminator("Pool")


def account_data(value: dict[str, Any]) -> bytes:
    """Bajty z odpowiedzi `getAccountInfo` z `encoding: base64` (data = [b64, "base64"])."""
    raw = value.get("data")
    data = cast(list[object], raw) if isinstance(raw, list) else []
    if not (len(data) == _PAIR and data[1] == "base64"):
        raise DecodeError("oczekiwano data = [<base64>, 'base64']")
    return base64.b64decode(str(data[0]), validate=True)


def _pk(raw: bytes, off: int) -> str:
    return b58encode(raw[off : off + 32])


def _coption_pubkey(raw: bytes, off: int) -> str | None:
    (tag,) = struct.unpack_from("<I", raw, off)
    if tag not in (0, 1):
        raise DecodeError(f"COption: zły znacznik {tag}")
    return _pk(raw, off + 4) if tag == 1 else None


@dataclass(frozen=True, slots=True)
class TokenAccount:
    mint: str
    owner: str
    amount: int


def decode_token_account(raw: bytes) -> TokenAccount:
    if len(raw) < TOKEN_ACCOUNT_LEN:
        raise DecodeError(f"konto tokena ma ≥ {TOKEN_ACCOUNT_LEN} B, a to {len(raw)}")
    (amount,) = struct.unpack_from("<Q", raw, 64)
    return TokenAccount(mint=_pk(raw, 0), owner=_pk(raw, 32), amount=amount)


@dataclass(frozen=True, slots=True)
class Mint:
    mint_authority: str | None
    supply: int
    decimals: int
    is_initialized: bool
    freeze_authority: str | None


def decode_mint(raw: bytes) -> Mint:
    if len(raw) < MINT_LEN:
        raise DecodeError(f"mint ma ≥ {MINT_LEN} B, a ten {len(raw)}")
    mint_authority = _coption_pubkey(raw, 0)
    supply, decimals, initialized = struct.unpack_from("<QBB", raw, 36)
    freeze_authority = _coption_pubkey(raw, 46)
    return Mint(
        mint_authority=mint_authority,
        supply=supply,
        decimals=decimals,
        is_initialized=bool(initialized),
        freeze_authority=freeze_authority,
    )


@dataclass(frozen=True, slots=True)
class BondingCurve:
    virtual_token_reserves: int
    virtual_sol_reserves: int
    real_token_reserves: int
    real_sol_reserves: int
    token_total_supply: int
    complete: bool
    creator: str | None

    @property
    def price_sol_per_token_unit(self) -> float:
        """Cena krańcowa w lamportach za najmniejszą jednostkę tokena (stały iloczyn na rezerwach
        wirtualnych)."""
        return self.virtual_sol_reserves / self.virtual_token_reserves


_CURVE_FIXED = 8 + 5 * 8 + 1


def decode_bonding_curve(raw: bytes) -> BondingCurve:
    if raw[:8] != BONDING_CURVE_DISCRIMINATOR:
        raise DecodeError("to nie jest konto BondingCurve pump.fun (dyskryminator)")
    if len(raw) < _CURVE_FIXED:
        raise DecodeError(f"BondingCurve ma ≥ {_CURVE_FIXED} B, a to {len(raw)}")
    vtok, vsol, rtok, rsol, supply, complete = struct.unpack_from("<QQQQQB", raw, 8)
    if complete not in (0, 1):
        raise DecodeError(f"BondingCurve.complete: zła wartość {complete}")
    if vtok == 0:
        raise DecodeError("BondingCurve: zerowa wirtualna rezerwa tokena")
    creator = _pk(raw, _CURVE_FIXED) if len(raw) >= _CURVE_FIXED + 32 else None
    return BondingCurve(vtok, vsol, rtok, rsol, supply, bool(complete), creator)


@dataclass(frozen=True, slots=True)
class Pool:
    creator: str
    base_mint: str
    quote_mint: str
    lp_mint: str
    pool_base_token_account: str
    pool_quote_token_account: str
    lp_supply: int


_POOL_FIXED = 8 + 1 + 2 + 6 * 32 + 8


def decode_pool(raw: bytes) -> Pool:
    if raw[:8] != POOL_DISCRIMINATOR:
        raise DecodeError("to nie jest konto Pool PumpSwap (dyskryminator)")
    if len(raw) < _POOL_FIXED:
        raise DecodeError(f"Pool ma ≥ {_POOL_FIXED} B, a to {len(raw)}")
    off = 8 + 1 + 2
    keys = [_pk(raw, off + 32 * i) for i in range(6)]
    (lp_supply,) = struct.unpack_from("<Q", raw, off + 6 * 32)
    return Pool(keys[0], keys[1], keys[2], keys[3], keys[4], keys[5], lp_supply)


def bonding_curve_address(mint: str) -> str:
    """PDA krzywej: nasiona ["bonding-curve", mint], program pump.fun."""
    address, _ = find_program_address([b"bonding-curve", pubkey_bytes(mint)], PUMP_PROGRAM)
    return address


def associated_token_address(owner: str, mint: str, token_program: str = TOKEN_PROGRAM) -> str:
    """ATA: nasiona [owner, program tokenów, mint], program Associated Token Account."""
    seeds = [pubkey_bytes(owner), pubkey_bytes(token_program), pubkey_bytes(mint)]
    address, _ = find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM)
    return address


# Encoders for test vectors (te same układy w drugą stronę; testy sprawdzają obieg).
def encode_token_account(mint: str, owner: str, amount: int) -> bytes:
    raw = bytearray(TOKEN_ACCOUNT_LEN)
    raw[0:32] = pubkey_bytes(mint)
    raw[32:64] = pubkey_bytes(owner)
    struct.pack_into("<Q", raw, 64, amount)
    raw[108] = 1  # stan: zainicjowane
    return bytes(raw)


def encode_mint(
    supply: int, decimals: int, mint_authority: str | None, freeze_authority: str | None
) -> bytes:
    raw = bytearray(MINT_LEN)

    def put(off: int, key: str | None) -> None:
        struct.pack_into("<I", raw, off, 1 if key else 0)
        if key:
            raw[off + 4 : off + 36] = pubkey_bytes(key)

    put(0, mint_authority)
    struct.pack_into("<QBB", raw, 36, supply, decimals, 1)
    put(46, freeze_authority)
    return bytes(raw)


def encode_bonding_curve(curve: BondingCurve) -> bytes:
    raw = BONDING_CURVE_DISCRIMINATOR + struct.pack(
        "<QQQQQB",
        curve.virtual_token_reserves,
        curve.virtual_sol_reserves,
        curve.real_token_reserves,
        curve.real_sol_reserves,
        curve.token_total_supply,
        int(curve.complete),
    )
    return raw + (pubkey_bytes(curve.creator) if curve.creator else b"")
