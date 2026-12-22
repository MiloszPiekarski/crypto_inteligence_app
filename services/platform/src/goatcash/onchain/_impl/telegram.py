"""Komendy Telegrama skanera (karta E18, pkt 7): `/token <mint>`, `/watch <mint>`,
`/dev <adres twórcy>`. Tu tylko rozbiór komendy i treść odpowiedzi (czysty tekst, bez HTML);
wysyłka idzie istniejącą kolejką powiadomień E19c (bez zmian w niej), podłączenie w procesie
bota po decyzji o odbiorze komend (stan 11.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from goatcash.onchain._impl.base58 import is_pubkey
from goatcash.onchain._impl.creator import CreatorHistory
from goatcash.onchain._impl.risk import facts
from goatcash.onchain._impl.scan import DISCLAIMER, ScanResult

CommandName = Literal["token", "watch", "dev"]
MAX_MESSAGE = 3500  # limit Telegrama 4096 znaków, z zapasem


@dataclass(frozen=True, slots=True)
class Command:
    name: CommandName
    address: str


class CommandError(ValueError):
    """Zła komenda albo adres: odpowiedź z podpowiedzią, bez skanu."""


USAGE = "Użycie: /token <adres mintu>, /watch <adres mintu>, /dev <adres twórcy>"


def parse_command(text: str) -> Command:
    parts = text.strip().split()
    if not parts or not parts[0].startswith("/"):
        raise CommandError(USAGE)
    name = parts[0][1:].split("@", 1)[0].lower()
    if name not in ("token", "watch", "dev"):
        raise CommandError(USAGE)
    if len(parts) != 2 or not is_pubkey(parts[1]):  # noqa: PLR2004 (komenda + adres)
        raise CommandError(USAGE)
    return Command(name, parts[1])  # type: ignore[arg-type]


def token_message(result: ScanResult) -> str:
    s = result.score
    head = f"Token {result.mint}"
    if s is None:
        body = "Brak oceny."
    elif s.band == "niepełny":
        body = (
            f"Skan niepełny: ocena co najmniej {s.score}/100. Brak danych to nie dowód "
            "bezpieczeństwa."
        )
    else:
        body = f"Ocena ryzyka: {s.score}/100 ({s.band})."
    lines = [head, body, *(f"• {f}" for f in facts(result)), DISCLAIMER]
    return "\n".join(lines)[:MAX_MESSAGE]


def creator_message(history: CreatorHistory) -> str:
    share = history.graduated_share
    lines = [
        f"Twórca {history.creator}",
        f"Premiery w naszym zapisie: {history.launches}; ukończone krzywe: {history.graduated}"
        + (f" ({100 * share:.0f}%)" if share is not None else "")
        + f"; jeszcze nieznane: {history.unknown}.",
    ]
    if history.serial:
        lines.append("Ostrzeżenie: seryjny twórca (wiele premier, mało ukończonych krzywych).")
    lines.append("Historia liczona od początku naszego zapisu strumienia premier.")
    lines.append(DISCLAIMER)
    return "\n".join(lines)[:MAX_MESSAGE]
