"""Dekodery kont i adresy (G18: „Dekodowanie kont”). Wektory: obieg kodowanie → dekodowanie
z niezależnie zapisanymi stałymi z IDL pump.fun; wektory z prawdziwych adresów dochodzą
z kluczem RPC (stan 11.md)."""

from __future__ import annotations

import hashlib
import struct

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from onchain_fake import program_account, wallet

from goatcash.onchain._impl import accounts as acc
from goatcash.onchain._impl.base58 import (
    Base58Error,
    b58decode,
    b58encode,
    find_program_address,
    is_on_curve,
    is_wallet_address,
    pubkey_bytes,
)

# Dyskryminatory spisane z IDL pump.fun i PumpSwap (nie liczone tym samym kodem co moduł).
IDL_BONDING_CURVE = bytes([23, 183, 248, 55, 96, 216, 172, 96])
IDL_POOL = bytes([241, 154, 109, 4, 17, 177, 109, 188])


def test_discriminators_match_idl() -> None:
    assert acc.BONDING_CURVE_DISCRIMINATOR == IDL_BONDING_CURVE
    assert acc.POOL_DISCRIMINATOR == IDL_POOL


def test_known_addresses_are_32_bytes() -> None:
    for a in (
        acc.TOKEN_PROGRAM,
        acc.TOKEN_2022_PROGRAM,
        acc.ASSOCIATED_TOKEN_PROGRAM,
        acc.PUMP_PROGRAM,
        acc.PUMP_AMM_PROGRAM,
        acc.WSOL_MINT,
        acc.SYSTEM_PROGRAM,
    ):
        assert len(pubkey_bytes(a)) == 32
    assert pubkey_bytes(acc.SYSTEM_PROGRAM) == b"\x00" * 32


@given(st.binary(min_size=0, max_size=64))
def test_base58_roundtrip(data: bytes) -> None:
    assert b58decode(b58encode(data)) == data


def test_base58_rejects_bad_input() -> None:
    with pytest.raises(Base58Error):
        b58decode("0OIl")
    with pytest.raises(Base58Error):
        pubkey_bytes("abc")


@settings(max_examples=60)
@given(st.text(min_size=1, max_size=20))
def test_real_ed25519_keys_are_on_curve(name: str) -> None:
    assert is_wallet_address(wallet(name))


def test_off_curve_share_of_random_points_is_about_half() -> None:
    hits = sum(
        is_on_curve(hashlib.sha256(bytes([i, j])).digest()) for i in range(20) for j in range(20)
    )
    assert 140 < hits < 260  # ok. 50% punktów to poprawne punkty krzywej


@given(st.binary(min_size=1, max_size=32))
def test_pda_is_off_curve_and_deterministic(seed: bytes) -> None:
    a, bump = find_program_address([seed], acc.PUMP_PROGRAM)
    b, bump2 = find_program_address([seed], acc.PUMP_PROGRAM)
    assert (a, bump) == (b, bump2)
    assert not is_wallet_address(a)


def test_curve_and_ata_addresses() -> None:
    mint = wallet("mint")
    curve = acc.bonding_curve_address(mint)
    assert not is_wallet_address(curve)
    ata = acc.associated_token_address(wallet("w"), mint)
    assert ata != acc.associated_token_address(wallet("w"), mint, acc.TOKEN_2022_PROGRAM)
    assert not is_wallet_address(ata)
    assert not is_wallet_address(program_account("x"))


def test_token_account_layout() -> None:
    mint, owner = wallet("m"), wallet("o")
    raw = acc.encode_token_account(mint, owner, 123_456_789)
    assert len(raw) == 165
    assert raw[64:72] == struct.pack("<Q", 123_456_789)
    ta = acc.decode_token_account(raw)
    assert (ta.mint, ta.owner, ta.amount) == (mint, owner, 123_456_789)
    assert acc.decode_token_account(raw + b"\x00" * 30).amount == 123_456_789  # Token-2022
    with pytest.raises(acc.DecodeError):
        acc.decode_token_account(raw[:100])


def test_mint_layout() -> None:
    auth = wallet("auth")
    m = acc.decode_mint(acc.encode_mint(10**15, 6, None, None))
    assert (m.supply, m.decimals, m.mint_authority, m.freeze_authority) == (10**15, 6, None, None)
    m2 = acc.decode_mint(acc.encode_mint(5, 9, auth, auth))
    assert m2.mint_authority == auth
    assert m2.freeze_authority == auth
    bad = bytearray(acc.encode_mint(5, 9, None, None))
    bad[0] = 7
    with pytest.raises(acc.DecodeError):
        acc.decode_mint(bytes(bad))


def test_bonding_curve_layout_pump_initial_state() -> None:
    # Stan początkowy krzywej pump.fun: 1 073 000 000 tokenów i 30 SOL wirtualnie,
    # 793 100 000 tokenów realnie, podaż 1 mld (6 miejsc po przecinku).
    creator = wallet("dev")
    curve = acc.BondingCurve(
        1_073_000_000_000_000,
        30_000_000_000,
        793_100_000_000_000,
        0,
        1_000_000_000_000_000,
        False,
        creator,
    )
    raw = acc.encode_bonding_curve(curve)
    assert raw[:8] == IDL_BONDING_CURVE
    assert len(raw) == 8 + 40 + 1 + 32
    assert acc.decode_bonding_curve(raw) == curve
    assert curve.price_sol_per_token_unit == pytest.approx(30e9 / 1.073e15)
    old = acc.decode_bonding_curve(raw[:49])  # układ sprzed pola creator
    assert old.creator is None
    assert old.virtual_sol_reserves == 30_000_000_000
    with pytest.raises(acc.DecodeError):
        acc.decode_bonding_curve(b"\x00" * 81)
    bad = bytearray(raw)
    bad[48] = 2
    with pytest.raises(acc.DecodeError):
        acc.decode_bonding_curve(bytes(bad))


def test_pool_layout() -> None:
    keys = [wallet(f"k{i}") for i in range(6)]
    raw = IDL_POOL + bytes([254]) + struct.pack("<H", 0) + b"".join(pubkey_bytes(k) for k in keys)
    raw += struct.pack("<Q", 4_242) + pubkey_bytes(wallet("coin_creator"))
    pool = acc.decode_pool(raw)
    assert pool.base_mint == keys[1]
    assert pool.pool_quote_token_account == keys[5]
    assert pool.lp_supply == 4_242
    # Pole base_mint na przesunięciu 43 (filtr memcmp w skanie).
    assert raw[43:75] == pubkey_bytes(keys[1])
    with pytest.raises(acc.DecodeError):
        acc.decode_pool(b"\x01" * 300)


def test_account_data_requires_base64() -> None:
    with pytest.raises(acc.DecodeError):
        acc.account_data({"data": ["abc", "base58"]})
