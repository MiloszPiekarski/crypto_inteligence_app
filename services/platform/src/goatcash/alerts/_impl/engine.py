"""Przebieg reguł alertów (roadmapa E13, zakres 2–3): migawki aktywów → ewaluator → treść
w językach → zapis zdarzeń, wierszy dostarczeń i stanu w jednej transakcji."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from goatcash.alerts._impl.delivery import AlertStore
from goatcash.alerts._impl.evaluator import Evaluator, RuleState, Snapshot, Triggered
from goatcash.alerts._impl.messages import render_all
from goatcash.alerts._impl.rules import Rule


@dataclass(frozen=True, slots=True)
class RunStats:
    snapshots: int
    rules_checked: int
    fired: int
    recorded: int


def run_rules(
    store: AlertStore,
    rules: Sequence[Rule],
    states: Mapping[int, RuleState],
    snapshots: Iterable[Snapshot],
    watchlists: Mapping[str, frozenset[str]] | None = None,
) -> tuple[RunStats, list[Triggered]]:
    """Jeden przebieg: każda migawka sprawdza tylko reguły swojego aktywa (indeks). Stan
    reguł przechodzi z migawki na migawkę (kilka migawek tego samego aktywa w kolejności)."""
    ev = Evaluator(rules, watchlists)
    current = dict(states)
    fired: list[Triggered] = []
    changed: dict[int, RuleState] = {}
    n = checked = 0
    for snap in snapshots:
        n += 1
        checked += len(ev.rules_for(snap.asset))
        out, upd = ev.evaluate(snap, current)
        fired += out
        current.update(upd)
        changed.update(upd)
    messages = {t.dedup_key: render_all(t) for t in fired}
    recorded = store.record(fired, changed, messages)
    return RunStats(n, checked, len(fired), recorded), fired
