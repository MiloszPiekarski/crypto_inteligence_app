"""Wykrywanie operatorów: graf portfeli i spójne składowe (karta E18, pkt 3).

Krawędzie: „zakup w tej samej transakcji” (paczka), „wspólne źródło SOL” (ten sam portfel
zasilił oba) i „transfer tokena między posiadaczami”. Operator = spójna składowa grafu.

Żeby giełda albo most, który zasila tysiące niepowiązanych portfeli, nie sklejał wszystkich
w jednego operatora, źródło SOL z listy `hubs` (znane adresy giełd i usług) albo zasilające
więcej niż `max_funder_fanout` portfeli z badanego zbioru nie tworzy krawędzi (wtedy wynik
mówi o tym w `skipped_hubs`).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

EdgeKind = Literal["same_tx", "common_funder", "transfer"]


@dataclass(frozen=True, slots=True)
class Edge:
    a: str
    b: str
    kind: EdgeKind
    evidence: str  # podpis transakcji albo adres źródła SOL


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if rb < ra:
                ra, rb = rb, ra
            self.parent[rb] = ra


@dataclass(frozen=True, slots=True)
class Operator:
    wallets: tuple[str, ...]
    edges: tuple[Edge, ...]


@dataclass(slots=True)
class OperatorGraph:
    operators: list[Operator]
    skipped_hubs: list[str] = field(default_factory=list[str])

    def operator_of(self, wallet: str) -> Operator | None:
        for op in self.operators:
            if wallet in op.wallets:
                return op
        return None


def funder_edges(
    funders: Mapping[str, str | None],
    hubs: Iterable[str] = (),
    max_funder_fanout: int = 25,
) -> tuple[list[Edge], list[str]]:
    """Krawędzie „wspólne źródło SOL” z mapy portfel → pierwszy zasilający portfel."""
    hub_set = set(hubs)
    by_funder: dict[str, list[str]] = defaultdict(list)
    for wallet, funder in funders.items():
        if funder:
            by_funder[funder].append(wallet)
    edges: list[Edge] = []
    skipped: list[str] = []
    for funder, wallets in sorted(by_funder.items()):
        if funder in hub_set or len(wallets) > max_funder_fanout:
            skipped.append(funder)
            continue
        ordered = sorted(wallets)
        edges.extend(Edge(ordered[0], w, "common_funder", funder) for w in ordered[1:])
        # Zasilający, który sam jest w zbiorze, też należy do operatora.
        if funder in funders:
            edges.append(Edge(funder, ordered[0], "common_funder", funder))
    return edges, skipped


def same_tx_edges(buys_by_tx: dict[str, list[str]]) -> list[Edge]:
    """Krawędzie „zakup w tej samej transakcji” z mapy podpis → kupujący w tej transakcji."""
    edges: list[Edge] = []
    for sig, buyers in sorted(buys_by_tx.items()):
        uniq = sorted(set(buyers))
        edges.extend(Edge(uniq[0], b, "same_tx", sig) for b in uniq[1:])
    return edges


def build_operators(wallets: Iterable[str], edges: Iterable[Edge]) -> list[Operator]:
    """Spójne składowe; każdy portfel z `wallets` trafia do dokładnie jednego operatora."""
    uf = _UnionFind()
    edge_list = list(edges)
    for w in wallets:
        uf.add(w)
    for e in edge_list:
        if e.a == e.b:
            continue
        uf.add(e.a)
        uf.add(e.b)
        uf.union(e.a, e.b)
    groups: dict[str, list[str]] = defaultdict(list)
    for w in uf.parent:
        groups[uf.find(w)].append(w)
    by_root_edges: dict[str, list[Edge]] = defaultdict(list)
    for e in edge_list:
        if e.a != e.b:
            by_root_edges[uf.find(e.a)].append(e)
    ops = [
        Operator(wallets=tuple(sorted(ws)), edges=tuple(by_root_edges.get(root, [])))
        for root, ws in groups.items()
    ]
    ops.sort(key=lambda o: (-len(o.wallets), o.wallets))
    return ops
