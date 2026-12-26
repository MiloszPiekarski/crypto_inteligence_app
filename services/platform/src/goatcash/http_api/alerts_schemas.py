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
# Typy jak w schemacie JSON (Schemathesis, ST201; zgłoszenie rozmowy 05): Pydantic w trybie
# luźnym przyjmuje `false` jako 0 i `0` jako `false`. Wartości logiczne ściśle; liczby
# całkowite bez wartości logicznych, ale z `60.0` (w JSON Schema to liczba całkowita).
Flag = Field(default=False, strict=True)


def _no_bool(value: object) -> object:
    """Walidator `before` pól liczbowych: wartość logiczna to 422, liczba idzie dalej."""
    if isinstance(value, bool):
        raise ValueError("wartość musi być liczbą całkowitą")
    if isinstance(value, list):
        return [_no_bool(v) for v in value]  # type: ignore[misc]
    return value


# Górna granica identyfikatorów zdarzeń (bigint w Postgresie). 2**53 - 1, a nie 2**63 - 1:
# granica musi mieć dokładną reprezentację w liczbie zmiennoprzecinkowej (generatory
# schematów, np. Schemathesis, porównują ją jako float i uznawały 2**63 za poprawne) i być
# dokładnie czytelna dla klienta w JavaScripcie (Number.MAX_SAFE_INTEGER).
BIGINT_MAX = 2**53 - 1


class RuleInput(Model):
    asset: str | None = Asset
    condition: dict[str, Any] = Field(description=CONDITION_DOC)
    cooldown_s: int = Cooldown
    active: bool = Field(default=True, strict=True)

    _ints = field_validator("cooldown_s", mode="before")(_no_bool)


class RulePatch(Model):
    """Zmiana reguły: tylko podane pola (`null` niedozwolone). Zmiana warunku zeruje stan
    reguły (histereza zaczyna od nowa)."""

    active: bool | None = Field(default=None, strict=True)
    condition: dict[str, Any] | None = Field(default=None, description=CONDITION_DOC)
    cooldown_s: int | None = Field(
        default=None, ge=MIN_COOLDOWN_S, le=MAX_COOLDOWN_S, description="sekundy"
    )

    _ints = field_validator("cooldown_s", mode="before")(_no_bool)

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
    digest: bool = Flag
    digest_hour: int = Field(default=7, ge=0, le=23)

    _ints = field_validator("quiet_from", "quiet_to", "hourly_limit", "digest_hour", mode="before")(
        _no_bool
    )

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
    ids: list[Annotated[int, Field(ge=1, le=BIGINT_MAX)]] | None = Field(
        default=None, max_length=MAX_INBOX_PAGE
    )
    all: bool = Flag

    _ints = field_validator("ids", mode="before")(_no_bool)

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.ids is None) == (not self.all):
            raise ValueError("podaj ids albo all: true (jedno z nich)")
        return self


class InboxReadResult(Model):
    updated: int


class UnsubscribeResult(Model):
    unsubscribed: bool = Field(description="kanał e-mail wyłączony (wypisany)")
