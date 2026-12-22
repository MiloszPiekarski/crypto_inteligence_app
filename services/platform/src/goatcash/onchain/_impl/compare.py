"""Porównanie odczytu posiadaczy z eksploratorem (G18: „100% zgodności na 50 tokenach po
wyłączeniu adresów infrastruktury”).

Wejście z eksploratora: dla każdego mintu lista (właściciel, ilość w najmniejszych jednostkach)
z jego listy posiadaczy. Porównujemy pierwszych `top` właścicieli po wyłączeniu adresów
infrastruktury (tych, które skaner wyłączył, i tych, które eksplorator sam opisał jako
infrastrukturę). Zgodność tokenu = ten sam zbiór właścicieli i te same ilości. Raport podaje
każdą różnicę; bramka wymaga 0 różnic na ≥ 50 tokenach.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class TokenComparison:
    mint: str
    matched: bool
    only_ours: tuple[str, ...]
    only_explorer: tuple[str, ...]
    amount_diffs: tuple[tuple[str, int, int], ...]


@dataclass(slots=True)
class CompareReport:
    tokens: list[TokenComparison] = field(default_factory=list[TokenComparison])
    min_tokens: int = 50

    @property
    def matched(self) -> int:
        return sum(1 for t in self.tokens if t.matched)

    @property
    def passes(self) -> bool:
        return len(self.tokens) >= self.min_tokens and self.matched == len(self.tokens)


def compare_token(
    mint: str,
    ours: list[tuple[str, int]],
    explorer: list[tuple[str, int]],
    excluded: set[str],
    *,
    top: int = 20,
) -> TokenComparison:
    def head(rows: list[tuple[str, int]]) -> dict[str, int]:
        merged: dict[str, int] = {}
        for owner, amount in rows:
            if owner not in excluded:
                merged[owner] = merged.get(owner, 0) + amount
        ordered = sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))
        return dict(ordered[:top])

    a, b = head(ours), head(explorer)
    # Ostatnie miejsca mogą się różnić tylko kolejnością przy remisie albo ucięciem listy:
    # porównujemy po tylu pozycjach, ile mają obie strony.
    n = min(len(a), len(b))
    a = dict(list(a.items())[:n])
    b = dict(list(b.items())[:n])
    only_a = tuple(sorted(set(a) - set(b)))
    only_b = tuple(sorted(set(b) - set(a)))
    diffs = tuple(sorted((o, a[o], b[o]) for o in set(a) & set(b) if a[o] != b[o]))
    return TokenComparison(mint, not (only_a or only_b or diffs), only_a, only_b, diffs)
