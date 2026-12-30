"""Wyniki biurka papierowego, zawsze w dwóch wersjach: zwykłe koszty i koszty ×2 (BA3, BA4).

Koszty ×2 to te same transakcje z podwojoną prowizją i poślizgiem, funding bez zmian. Dodatni
wynik, który znika przy kosztach ×2, jest oznaczony wprost. Każdy wynik ma podpis, że jest
wirtualny. Otwarte pozycje wchodzą do wyniku tak, jakby zamknąć je teraz: inaczej duża otwarta
strata chowałaby się za małym zamkniętym zyskiem. Transakcje, których koniec wyznaczył strażnik albo
brak danych, są w wyniku całości, ale osobno od wyniku strategii: badania takich zakończeń nie
znają.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal
from typing import Any

from goatcash.brain._impl.desk import ZERO, Closed, Desk, Late, Trade
from goatcash.brain._impl.journal import decode
from goatcash.brain._impl.ledger import KINDS, Prices, Row, read_body

SIGNATURE = "wirtualne, bez dowodu przewagi"
FRAGILE = "nie wytrzymuje kosztów ×2"
ENOUGH_TRADES = 100  # mniej transakcji to przypadek, nie wynik strategii
FEW = f"za mało transakcji (poniżej {ENOUGH_TRADES}), średnia nic nie znaczy"
_CENT = Decimal("0.01")
_R = Decimal("0.001")


def double_cost(done: Closed) -> Decimal:
    """Wynik tej samej transakcji przy podwojonej prowizji i poślizgu."""
    return done.net - done.costs


def by_strategy(done: Closed) -> bool:
    """Koniec według planu karty: cel, stop (z karty albo idący za ceną) lub czas."""
    return done.end in {"target", "stop", "time"} and not done.trade.tightened


def closed_trades(rows: Iterable[Row], *, partial: bool = False) -> list[Closed]:
    """Zakończone zlecenia z dziennika (wcześniej sprawdzonego przez `ledger.verify`), z fundingiem
    poznanym po zamknięciu. `partial` = wpisy nie od początku: korekty wcześniejszych transakcji
    są wtedy pomijane, a w całym dzienniku korekta bez transakcji to błąd."""
    out: dict[int, Closed] = {}
    for row in rows:
        if KINDS.get(row.kind) is not Prices:
            continue
        body = read_body(row)
        for done in (decode(Closed, c) for c in body["closed"]):
            out[done.trade.number] = done
        for late in (decode(Late, x) for x in body["late"]):
            if partial and late.number not in out:
                continue
            done = out[late.number]
            out[late.number] = replace(
                done,
                trade=replace(done.trade, funding=done.trade.funding + late.amount),
                net=done.net + late.amount,
                net_r=done.net_r + late.amount / done.trade.one_r(),
            )
    return list(out.values())


def report(closed: Iterable[Closed], desk: Desk) -> dict[str, Any]:
    """Podsumowanie całości i każdej strategii osobno, razem z pozycjami jeszcze otwartymi."""
    trades = list(closed)
    still = [t for t in desk.trades if t.opened_ms is not None]
    setups = sorted({(t.family, t.horizon) for t in (*(c.trade for c in trades), *still)})
    return {
        "label": SIGNATURE,
        # w ostatnich 12 h minęła im pełna godzina i nie wiadomo jeszcze, czy było rozliczenie
        "funding_unsettled": len(desk.owed),
        "all": _part(trades, still),
        "strategies": {
            f"{family}/{horizon}": _part(
                [t for t in trades if (t.trade.family, t.trade.horizon) == (family, horizon)],
                [t for t in still if (t.family, t.horizon) == (family, horizon)],
            )
            for family, horizon in setups
        },
    }


def _part(trades: list[Closed], still: list[Trade]) -> dict[str, Any]:
    filled = [t for t in trades if t.price is not None]
    plan = [t for t in filled if by_strategy(t)]
    outside = [t for t in filled if not by_strategy(t)]
    marks = [t.result(t.entry if t.mark is None else t.mark, t.taker) for t in still]
    closed_net = sum((t.net for t in filled), ZERO)
    open_net = sum((net for net, _ in marks), ZERO)
    net = closed_net + open_net
    doubled = net - sum((t.costs for t in filled), ZERO) - sum((cost for _, cost in marks), ZERO)
    plan_r = [t.net_r for t in plan]
    plan_r_doubled = [double_cost(t) / t.trade.one_r() for t in plan]
    return {
        "ends": dict(sorted(Counter(t.end for t in trades).items())),
        # wszystko razem: zamknięte i otwarte, jakby otwarte zamknąć teraz
        "net": _money(net),
        "net_double_cost": _money(doubled),
        "note": _note(net, doubled),
        "trades": len(filled),
        "closed_net": _money(closed_net),
        "open_positions": len(still),
        "open_net": _money(open_net),
        # zakończone przez strażnika albo z braku danych: nie mówią nic o strategii
        "outside_plan": len(outside),
        "outside_plan_net": _money(sum((t.net for t in outside), ZERO)),
        "outside_plan_mean_r": _mean([t.net_r for t in outside]),
        "plan_trades": len(plan),
        "plan_mean_r": _mean(plan_r),
        "plan_mean_r_double_cost": _mean(plan_r_doubled),
        "plan_note": _note(sum(plan_r, ZERO), sum(plan_r_doubled, ZERO)),
        "warning": FEW if len(plan) < ENOUGH_TRADES else None,
    }


def _note(normal: Decimal, doubled: Decimal) -> str | None:
    return FRAGILE if normal > 0 >= doubled else None


def _money(value: Decimal) -> str:
    return str(value.quantize(_CENT))


def _mean(values: list[Decimal]) -> str | None:
    return str((sum(values, ZERO) / len(values)).quantize(_R)) if values else None
