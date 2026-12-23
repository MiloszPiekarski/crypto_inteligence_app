"""Schematy API alertów użytkowników (E13, rozmowa 08 ścieżki produktu).

Osobny plik zamiast dopisywania do wspólnego `schemas.py` (`docs/produkt/koordynacja.md`,
„Pliki wspólne”). Warunek reguły jest obiektem JSON walidowanym w `goatcash.alerts`
(`parse_condition`, jedno źródło prawdy dla API i workera), więc schemat opisuje tylko jego
kształt (obiekt z polem `type`).
"""

from __future__ import annotations

import zoneinfo
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from goatcash.alerts.api import (
    MAX_COOLDOWN_S,
    MAX_INBOX_PAGE,
    MIN_COOLDOWN_S,
    RULE_TYPES,
)
from goatcash.http_api.schemas import Model, Timestamp

Language = Literal["pl", "en"]
ChannelKindOut = Literal["email", "telegram", "web_push"]
EventKindOut = Literal["rule", "group", "digest", "system"]
_TIMEZONES = frozenset(zoneinfo.available_timezones())
CONDITION_DOC = (
    "warunek reguły: obiekt z polem `type` (" + ", ".join(RULE_TYPES) + ") i polami typu, "
    'np. {"type": "price", "op": "above", "value": 100000}'
)
Asset = Field(
    default=None,
    pattern=r"^[A-Z0-9]{1,15}$",
    description="symbol aktywa (np. BTC); null tylko dla reguły `news` (cała watchlista)",
)
Cooldown = Field(
    default=3600,
    ge=MIN_COOLDOWN_S,
    le=MAX_COOLDOWN_S,
    description="okres wyciszenia po odpaleniu w sekundach (60 s – 7 dni)",
)


# Identyfikatory zdarzeń: bigint w Postgresie, ale limit w API to największa liczba całkowita,
# którą JSON i JavaScript zapisują dokładnie. 2**63 - 1 w specyfikacji OpenAPI (liczba
# zmiennoprzecinkowa) zaokrągla się do 2**63, więc opis dopuszczał liczbę odrzucaną przez API.
ID_MAX = 2**53 - 1


class RuleInput(Model):
    asset: str | None = Asset
    condition: dict[str, Any] = Field(description=CONDITION_DOC)
    cooldown_s: int = Cooldown
    active: bool = Field(default=True, strict=True)


class RulePatch(Model):
    """Zmiana reguły: tylko podane pola (`null` niedozwolone). Zmiana warunku zeruje stan
    reguły (histereza zaczyna od nowa)."""

    active: bool | None = Field(default=None, strict=True)
    condition: dict[str, Any] | None = Field(default=None, description=CONDITION_DOC)
    cooldown_s: int | None = Field(
        default=None, ge=MIN_COOLDOWN_S, le=MAX_COOLDOWN_S, description="sekundy"
    )

    @model_validator(mode="after")
    def _fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("podaj co najmniej jedno pole reguły")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name}: pole nie może być puste")
        return self


class AlertRule(Model):
    id: UUID
    asset: str | None
    condition: dict[str, Any]
    cooldown_s: int
    active: bool
    description: str = Field(description="opis reguły po polsku")
    created_at: Timestamp
    updated_at: Timestamp


class AlertRuleList(Model):
    items: list[AlertRule]


class NotificationChannel(Model):
    id: UUID
    kind: ChannelKindOut
    address: str = Field(description="adres zamaskowany (e-mail, Telegram) albo host usługi push")
    verified: bool
    disabled: bool
    disabled_reason: str | None
    language: Language
    created_at: Timestamp


class NotificationChannelList(Model):
    items: list[NotificationChannel]


class ChannelInput(Model):
    """Nowy kanał: `email` (adres konta, nie z zapytania) albo `web_push` (adres subskrypcji
    przeglądarki w `endpoint`). Telegram: kod powiązania (`/v1/alerts/telegram/link-code`)."""

    kind: Literal["email", "web_push"]
    endpoint: str | None = Field(
        default=None,
        min_length=1,
        max_length=1024,
        description="tylko `web_push`: `PushSubscription.endpoint` (znane usługi push, HTTPS)",
    )
    language: Language = "pl"

    @model_validator(mode="after")
    def _endpoint(self) -> Self:
        if (self.kind == "web_push") != (self.endpoint is not None):
            raise ValueError("endpoint: wymagany dla web_push i tylko dla niego")
        return self


class TelegramLinkCode(Model):
    code: str = Field(description="jednorazowy kod do komendy `/start <kod>` w bocie")
    expires_at: Timestamp
    link: str | None = Field(description="link do bota z kodem; null: bot nieskonfigurowany")


class PushKey(Model):
    key: str = Field(
        description="klucz publiczny VAPID (punkt P-256 bez kompresji, base64url) do "
        "`applicationServerKey`"
    )


class AlertSettingsBody(Model):
    """Ustawienia powiadomień: ciche godziny (pełne godziny w strefie użytkownika, obie albo
    żadna), limit alertów na godzinę i podsumowanie dzienne."""

    timezone: str = Field(default="Europe/Warsaw", max_length=64, description="strefa IANA")
    quiet_from: int | None = Field(default=None, ge=0, le=23)
    quiet_to: int | None = Field(default=None, ge=0, le=23)
    hourly_limit: int = Field(default=10, ge=1, le=60)
    digest: bool = Field(default=False, strict=True)
    digest_hour: int = Field(default=7, ge=0, le=23)

    @field_validator("timezone")
    @classmethod
    def _zone(cls, value: str) -> str:
        if value not in _TIMEZONES:
            raise ValueError("nieznana strefa czasowa (nazwa IANA, np. Europe/Warsaw)")
        try:
            zoneinfo.ZoneInfo(value)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError("nieznana strefa czasowa (nazwa IANA, np. Europe/Warsaw)") from exc
        return value

    @model_validator(mode="after")
    def _quiet(self) -> Self:
        if (self.quiet_from is None) != (self.quiet_to is None):
            raise ValueError("ciche godziny: podaj quiet_from i quiet_to razem albo żadnej")
        return self


class InboxEntry(Model):
    id: int
    kind: EventKindOut
    triggered_at: Timestamp
    read_at: Timestamp | None
    title: str
    body: str
    link: str | None


class Inbox(Model):
    items: list[InboxEntry]
    next_before: int | None = Field(
        description=f"`before` następnej strony (najwyżej {MAX_INBOX_PAGE} na stronę)"
    )


class InboxReadInput(Model):
    """Oznaczenie jako przeczytane: lista identyfikatorów albo `all: true`."""

    # identyfikatory bigint: większa liczba to 422, nie błąd bazy 500 (recenzja PR 2, U1)
    ids: list[Annotated[int, Field(ge=1, le=ID_MAX)]] | None = Field(
        default=None, max_length=MAX_INBOX_PAGE
    )
    all: bool = Field(default=False, strict=True)  # 0 i "no" to nie wartość logiczna

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.ids is None) == (not self.all):
            raise ValueError("podaj ids albo all: true (jedno z nich)")
        return self


class InboxReadResult(Model):
    updated: int


class UnsubscribeResult(Model):
    unsubscribed: bool = Field(description="kanał e-mail wyłączony (wypisany)")
