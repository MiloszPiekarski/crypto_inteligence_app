"""Base58 (alfabet Bitcoina, jak adresy Solany) i sprawdzenie, czy punkt leży na krzywej ed25519.

Własna implementacja bez zależności (karta E18, pkt 2: czytnik własny). Adres Solany to 32 bajty
zapisane w base58. Adres „poza krzywą” (PDA) należy do programu (krzywa pump.fun, pula, locker,
skarbiec multisig), a nie do zwykłego portfela z kluczem prywatnym.
"""

from __future__ import annotations

import hashlib

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_INDEX = {c: i for i, c in enumerate(ALPHABET)}
KEY_LEN = 32
MAX_SEEDS = 16


class Base58Error(ValueError):
    """Napis nie jest poprawnym base58 albo ma złą długość."""


def b58encode(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out: list[str] = []
    while n:
        n, r = divmod(n, 58)
        out.append(ALPHABET[r])
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + "".join(reversed(out))


def b58decode(text: str) -> bytes:
    n = 0
    for c in text:
        if c not in _INDEX:
            raise Base58Error(f"znak spoza alfabetu base58: {c!r}")
        n = n * 58 + _INDEX[c]
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + body


def pubkey_bytes(address: str) -> bytes:
    raw = b58decode(address)
    if len(raw) != KEY_LEN:
        raise Base58Error(f"adres Solany ma 32 bajty, a ten {len(raw)}")
    return raw


def is_pubkey(address: str) -> bool:
    try:
        pubkey_bytes(address)
    except Base58Error:
        return False
    return True


# Krzywa ed25519: -x² + y² = 1 + d·x²·y² nad ciałem p = 2^255 − 19 (RFC 8032, pkt 5.1.3).
_P = 2**255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def is_on_curve(raw: bytes) -> bool:
    """Czy 32 bajty dają się zdekodować jako punkt ed25519 (RFC 8032, pkt 5.1.3)."""
    if len(raw) != KEY_LEN:
        return False
    y = int.from_bytes(raw, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    if y >= _P:
        return False
    u = (y * y - 1) % _P
    v = (_D * y * y + 1) % _P
    x = (u * pow(v, 3, _P) * pow(u * pow(v, 7, _P), (_P - 5) // 8, _P)) % _P
    vx2 = (v * x * x) % _P
    if vx2 == u:
        pass
    elif vx2 == (-u) % _P:
        x = (x * _SQRT_M1) % _P
    else:
        return False
    return not (x == 0 and sign == 1)


def is_wallet_address(address: str) -> bool:
    """Adres na krzywej = może mieć klucz prywatny (portfel); poza krzywą = konto programu."""
    return is_on_curve(pubkey_bytes(address))


_PDA_MARKER = b"ProgramDerivedAddress"


def create_program_address(seeds: list[bytes], program_id: str) -> str | None:
    """Adres PDA dla nasion z bumpem w środku; `None`, gdy wynik wypada na krzywej."""
    if len(seeds) > MAX_SEEDS or any(len(s) > KEY_LEN for s in seeds):
        raise ValueError("Solana: najwyżej 16 nasion po 32 bajty")
    digest = hashlib.sha256(b"".join(seeds) + pubkey_bytes(program_id) + _PDA_MARKER).digest()
    if is_on_curve(digest):
        return None
    return b58encode(digest)


def find_program_address(seeds: list[bytes], program_id: str) -> tuple[str, int]:
    """Pierwszy bump od 255 w dół, dla którego adres leży poza krzywą (jak w SDK Solany)."""
    for bump in range(255, -1, -1):
        address = create_program_address([*seeds, bytes([bump])], program_id)
        if address is not None:
            return address, bump
    raise ValueError("nie znaleziono bumpa PDA")
