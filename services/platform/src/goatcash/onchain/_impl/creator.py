"""Historia twórcy (karta E18, pkt 6) z własnego zapisu strumienia premier, bez kredytów RPC.

Liczy premiery twórcy i odsetek, który ukończył krzywą. Uczciwe ograniczenie: historia sięga
tylko od chwili, od której zapisujemy strumień (`since_ms`); starsze premiery są nieznane, więc
wynik mówi, od kiedy liczymy.

Seryjny twórca (ostrzeżenie): co najmniej `serial_min_launches` premier i odsetek ukończonych
krzywych poniżej `serial_max_graduated`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Launch:
    mint: str
    creator: str
    created_ms: int
    graduated: bool | None = None  # None = jeszcze nie wiadomo


@dataclass(frozen=True, slots=True)
class CreatorHistory:
    creator: str
    launches: int
    graduated: int
    unknown: int
    since_ms: int | None
    serial: bool

    @property
    def graduated_share(self) -> float | None:
        known = self.launches - self.unknown
        return self.graduated / known if known else None


@dataclass(slots=True)
class LaunchLog:
    serial_min_launches: int = 5
    serial_max_graduated: float = 0.05
    since_ms: int | None = None
    by_creator: dict[str, dict[str, Launch]] = field(default_factory=dict[str, dict[str, Launch]])

    def record(self, launch: Launch) -> None:
        if self.since_ms is None or launch.created_ms < self.since_ms:
            self.since_ms = launch.created_ms
        self.by_creator.setdefault(launch.creator, {})[launch.mint] = launch

    def mark_graduated(self, creator: str, mint: str, graduated: bool) -> None:
        launches = self.by_creator.get(creator, {})
        if mint in launches:
            old = launches[mint]
            launches[mint] = Launch(old.mint, old.creator, old.created_ms, graduated)

    def history(self, creator: str, exclude_mint: str | None = None) -> CreatorHistory:
        launches = [
            launch
            for mint, launch in self.by_creator.get(creator, {}).items()
            if mint != exclude_mint
        ]
        graduated = sum(1 for launch in launches if launch.graduated)
        unknown = sum(1 for launch in launches if launch.graduated is None)
        known = len(launches) - unknown
        share = graduated / known if known else None
        serial = len(launches) >= self.serial_min_launches and (
            share is not None and share < self.serial_max_graduated
        )
        return CreatorHistory(creator, len(launches), graduated, unknown, self.since_ms, serial)
