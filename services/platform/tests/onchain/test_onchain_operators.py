"""Wykrywanie operatorów na syntetycznych grafach (G18: „wszystkie grupy wykryte,
0 fałszywych połączeń”, Hypothesis)."""

from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.onchain._impl.operators import (
    Edge,
    build_operators,
    funder_edges,
    same_tx_edges,
)


@st.composite
def partitions(draw: st.DrawFn) -> tuple[list[list[str]], list[Edge]]:
    n_groups = draw(st.integers(1, 12))
    sizes = [draw(st.integers(1, 8)) for _ in range(n_groups)]
    rng = random.Random(draw(st.integers(0, 2**32)))
    groups = [[f"g{g}w{i}" for i in range(s)] for g, s in enumerate(sizes)]
    kinds = ("same_tx", "common_funder", "transfer")
    edges: list[Edge] = []
    for g in groups:
        # drzewo rozpinające (spójność) + losowe dodatkowe krawędzie w grupie
        for i in range(1, len(g)):
            edges.append(Edge(g[rng.randrange(i)], g[i], rng.choice(kinds), "dowód"))  # type: ignore[arg-type]
        for _ in range(rng.randrange(3)):
            a, b = rng.choice(g), rng.choice(g)
            edges.append(Edge(a, b, rng.choice(kinds), "dodatkowa"))  # type: ignore[arg-type]
    rng.shuffle(edges)
    return groups, edges


@settings(max_examples=300)
@given(partitions())
def test_components_equal_planted_groups(data: tuple[list[list[str]], list[Edge]]) -> None:
    groups, edges = data
    ops = build_operators([w for g in groups for w in g], edges)
    found = sorted(tuple(o.wallets) for o in ops)
    planted = sorted(tuple(sorted(g)) for g in groups)
    assert found == planted  # wszystkie grupy wykryte i żadnych połączeń między grupami
    for op in ops:
        for e in op.edges:
            assert e.a in op.wallets
            assert e.b in op.wallets


def test_same_tx_edges() -> None:
    edges = same_tx_edges({"sig1": ["c", "a", "b", "a"], "sig2": ["x"]})
    assert {(e.a, e.b) for e in edges} == {("a", "b"), ("a", "c")}
    assert all(e.kind == "same_tx" and e.evidence == "sig1" for e in edges)


def test_funding_hub_does_not_glue_wallets() -> None:
    funders = {f"w{i}": "GIELDA" for i in range(10)} | {"p": "F", "q": "F", "F": None}
    edges, skipped = funder_edges(funders, hubs={"GIELDA"})
    ops = build_operators(funders, edges)
    assert skipped == ["GIELDA"]
    assert ("F", "p", "q") in [o.wallets for o in ops]
    assert sum(1 for o in ops if len(o.wallets) == 1) == 10


def test_funder_fanout_limit() -> None:
    funders = {f"w{i:02d}": "X" for i in range(30)}
    edges, skipped = funder_edges(funders, max_funder_fanout=25)
    assert edges == []
    assert skipped == ["X"]
    edges, skipped = funder_edges(funders, max_funder_fanout=30)
    assert len(build_operators(funders, edges)) == 1
    assert skipped == []
