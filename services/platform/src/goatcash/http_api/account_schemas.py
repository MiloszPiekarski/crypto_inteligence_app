"""Schematy profilu, zgód i panelu administratora (pełny E6, rozmowa 02 ścieżki produktu).

Osobny plik zamiast dopisywania do wspólnego `schemas.py` (`docs/produkt/koordynacja.md`,
„Pliki wspólne”): tam zmieniony jest tylko `Me` (pola profilu).
"""

from __future__ import annotations

import zoneinfo
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from goatcash.http_api.schemas import Model, Timestamp

Language = Literal["pl", "en"]
RiskProfile = Literal["ostrozny", "zrownowazony", "dynamiczny"]
ConsentKind = Literal["prywatnosc", "powiadomienia"]
Role = Literal["user", "pro_tester", "admin"]
AssignableRole = Literal["user", "pro_tester"]
_TIMEZONES = frozenset(zoneinfo.available_timezones())


class ProfileInput(Model):
    """Zmiana profilu: tylko podane pola (brak pola = bez zmian, `null` = wyczyść nazwę albo
    profil ryzyka)."""

    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    language: Language | None = None
    timezone: str | None = Field(default=None, max_length=64, description="strefa IANA")
    risk_profile: RiskProfile | None = None

    @field_validator("display_name")
    @classmethod
    def _printable(cls, value: str | None) -> str | None:
        if value is not None and (value != value.strip() or not value.isprintable()):
            raise ValueError("nazwa bez znaków sterujących i spacji na brzegach")
        return value

    @field_validator("timezone")
    @classmethod
    def _zone(cls, value: str | None) -> str | None:
        if value is not None and value not in _TIMEZONES:
            raise ValueError("nieznana strefa czasowa (nazwa IANA, np. Europe/Warsaw)")
        return value

    @model_validator(mode="after")
    def _required(self) -> Self:
        for name in ("language", "timezone"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name}: pole nie może być puste")
        if not self.model_fields_set:
            raise ValueError("podaj co najmniej jedno pole profilu")
        return self


class ConsentState(Model):
    """Stan zgody: ostatni zapis rodzaju; `current` = zgoda na bieżącą wersję tekstu."""

    kind: ConsentKind
    version: str = Field(description="wersja tekstu, na którą użytkownik odpowiedział")
    current_version: str = Field(description="bieżąca wersja tekstu")
    granted: bool
    current: bool = Field(description="zgoda udzielona na bieżącą wersję tekstu")
    at: Timestamp | None = Field(description="chwila zapisu; null: brak odpowiedzi")


class ConsentList(Model):
    items: list[ConsentState]


class ConsentInput(Model):
    """Udzielenie albo wycofanie zgody; `version` musi być bieżącą wersją tekstu (inaczej 409:
    użytkownik widział inny tekst)."""

    granted: bool
    version: str = Field(min_length=1, max_length=32)


class AdminUser(Model):
    id: UUID = Field(description="publiczny identyfikator profilu")
    email: str
    role: Role
    blocked: bool
    created_at: Timestamp


class AdminUserList(Model):
    items: list[AdminUser]
    next_cursor: UUID | None = Field(description="kursor następnej strony (`after`)")


class RoleInput(Model):
    """Rola nadawana przez API; `admin` tylko w bazie (krok właściciela)."""

    role: AssignableRole


class BlockInput(Model):
    blocked: bool


class AuditItem(Model):
    id: int
    at: Timestamp
    actor: str = Field(description="identyfikator konta wykonującego")
    action: str
    target: str | None
    details: dict[str, Any]
    actor_email: str | None = Field(
        default=None,
        description="bieżący e-mail konta wykonującego (dziennik go nie przechowuje; brak dla "
        "konta usuniętego i wpisów spoza kont)",
    )
    target_email: str | None = Field(
        default=None, description="bieżący e-mail konta, którego wpis dotyczy (jak actor_email)"
    )


class AdminDqItem(Model):
    exchange: str = Field(description="giełda")
    symbol: str = Field(description="symbol instrumentu na giełdzie")
    kind: Literal["spot", "perp"]
    pair: str = Field(description="para w postaci BAZA/KWOTOWANIE")
    dataset: str = Field(description="zbiór danych (np. świece 1 h)")
    status: Literal["ok", "degraded", "stale", "down"]
    completeness: float | None = Field(description="kompletność 0–1; null, gdy brak oceny")
    last_ts: Timestamp | None = Field(description="ostatnia świeca w zbiorze")
    updated_at: Timestamp = Field(description="czas ostatniej oceny DQ")


class AdminDq(Model):
    """Status jakości danych każdego instrumentu i zbioru (najgorsze najpierw)."""

    items: list[AdminDqItem]
    counts: dict[str, int] = Field(description="liczba wpisów według statusu")


class AuditList(Model):
    items: list[AuditItem]
    next_cursor: int | None = Field(description="kursor następnej strony (`before`)")
