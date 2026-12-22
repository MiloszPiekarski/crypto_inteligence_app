"""Publiczny interfejs modułu: wszystko z `__all__` istnieje, a moduł nie ma niczego do handlu."""

from __future__ import annotations

from goatcash.onchain import api


def test_public_api_exports_exist() -> None:
    for name in api.__all__:
        assert hasattr(api, name), name


def test_module_is_informational_only() -> None:
    names = " ".join(api.__all__).lower()
    for word in ("buy", "swap", "order", "snipe", "execute", "sign"):
        assert word not in names
    assert "porada inwestycyjna" in api.DISCLAIMER
