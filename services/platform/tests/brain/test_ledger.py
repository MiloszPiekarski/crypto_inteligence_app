"""Łańcuch wpisów portfela: stan tylko z dziennika, każda ingerencja wychodzi na jaw (BA2)."""

from __future__ import annotations

import ast
import json
import random
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from test_decision_engine import CALM, MIN, NOW, OPP

from goatcash.bot_core.api import GuardState, LimitBook, MarketState
from goatcash.brain._impl import decision, journal, ledger
from goatcash.brain._impl.desk import Minute
from goatcash.brain._impl.ledger import (
    CashFlow,
    ChangeLimit,
    Command,
    OutOfOrderError,
    OwnerRestart,
    Prices,
    ReduceRisk,
    Row,
    Start,
    State,
    Stop,
    decide,
    execute,
    restore,
    verify,
)
from goatcash.brain._impl.replay_cli import Within
from goatcash.brain.api import CycleInput, JournalError, Regime

D = Decimal
BEGIN = Start(D(10_000), NOW)


def cycle(state: State, now: int = NOW, market: MarketState = CALM) -> CycleInput:
    opp = replace(OPP, decided_ms=now - 5_000)
    regime = Regime("calm_up", D("0.9"), now, "rg")
    return CycleInput(now, regime, market, state.guard, state.book, state.desk.positions(), (opp,))


def bar(price: int, now: int = NOW + MIN, low: int | None = None) -> Prices:
    """Jedna zamknięta minuta ETH i nic więcej."""
    lo = D(price if low is None else low)
    return Prices((Minute("ETH-USDT", now, D(price), D(price), lo, D(price)),), (), now + MIN)


def worth(state: State, equity: int) -> State:
    """Ten sam portfel z inną gotówką na biurku: strata bez odgrywania transakcji."""
    return replace(state, desk=replace(state.desk, cash=D(equity)))


def value(state: State, equity: int, now: int = NOW) -> State:
    return execute("shadow", worth(state, equity), Prices((), (), now))[1]


def story() -> list[Row]:
    """Wszystkie rodzaje wpisów po kolei."""
    rows: list[Row] = []
    state: State | None = None
    steps: list[Callable[[int], Command] | None] = [
        lambda _: BEGIN,
        None,
        lambda t: bar(99, t - MIN),  # limit 100 wypełniony, pozycja pod kreską
        lambda t: CashFlow(D(1_000), t),
        lambda t: ReduceRisk("owner", t),
        lambda t: ChangeLimit("risk_per_trade", D("0.004"), "owner", t),
        None,
        lambda t: Stop("przerwa", "owner", flatten=False, at_ms=t),
        None,
        lambda t: OwnerRestart("owner", accept_drawdown=False, at_ms=t),
        None,
    ]
    for i, step in enumerate(steps):
        now = NOW + 2 * i * MIN
        if step is None:
            assert state is not None
            row, state, _ = decide(state, cycle(state, now))
        else:
            row, state = execute("shadow", state, step(now))
        rows.append(row)
    return rows


def start() -> State:
    return execute("shadow", None, BEGIN)[1]


def test_whole_story_can_be_replayed() -> None:
    rows = story()
    assert {r.kind for r in rows} == {*ledger.KINDS, "cycle"}
    done = verify(rows, head=rows[-1].digest)
    assert (done.replayed, done.checked) == (len(rows), 0)
    assert done.state == restore(rows[-1])
    # stan po każdym wpisie da się wczytać bez reszty dziennika
    for n in range(1, len(rows) + 1):
        assert verify(rows[:n]).state == restore(rows[n - 1])
    assert verify([]).state is None


def test_commands_change_what_they_say() -> None:
    state = start()
    assert (state.seq, state.guard.equity, state.book) == (1, 10_000, LimitBook())
    after = value(state, 9_800, NOW + 1)
    assert (after.seq, after.guard.equity, after.guard.daily_tripped) == (2, 9_800, True)
    paid = execute("shadow", after, CashFlow(D(9_800), NOW + 2))[1]
    assert (paid.guard.equity, paid.guard.day_start) == (19_600, 20_000)
    halved = execute("shadow", state, ReduceRisk("owner", NOW))[1]
    assert halved.book.active.risk_per_trade == D("0.0025")
    tight = execute("shadow", state, ChangeLimit("risk_per_trade", D("0.001"), "owner", NOW))[1]
    assert tight.book.active.risk_per_trade == D("0.001")
    stopped = execute("shadow", state, Stop("stop", "owner", flatten=True, at_ms=NOW))[1]
    assert stopped.guard.halt is not None
    assert (stopped.guard.halt.by, stopped.guard.halt.flatten) == ("owner", True)
    again = execute("shadow", stopped, OwnerRestart("owner", accept_drawdown=False, at_ms=NOW))[1]
    assert again.guard.halt is None


def test_restart_forgives_the_drawdown_only_on_request() -> None:
    fallen = value(start(), 8_000)
    assert fallen.guard.observation
    for accept in (False, True):
        after = execute("shadow", fallen, OwnerRestart("owner", accept, NOW))[1]
        assert after.guard.observation is not accept


def test_stop_decided_in_the_meantime_voids_the_cycle() -> None:
    state = start()
    late = cycle(state)
    stopped = execute("shadow", state, Stop("stop", "owner", flatten=False, at_ms=NOW))[1]
    with pytest.raises(JournalError, match="innym stanie"):
        decide(stopped, late)
    with pytest.raises(JournalError, match="innym stanie"):
        decide(state, replace(late, book=LimitBook().reduce_risk(NOW)))
    output = decide(stopped, cycle(stopped))[2]
    assert not output.cards[0].accepted


def test_crash_seen_in_a_cycle_stays_in_the_state() -> None:
    state = start()
    crash = replace(CALM, btc_move_15m=D("-0.08"))
    row, after, _ = decide(state, cycle(state, market=crash))
    assert after.guard.anomaly_until_ms > NOW
    assert restore(row) == after
    assert not decide(after, cycle(after, NOW + MIN))[2].cards[0].accepted


def test_anomaly_cancels_waiting_orders_from_that_moment() -> None:
    """Recenzje U8 i W2: w wyciszeniu nie powstaje pozycja, ale minuty sprzed wykrycia się liczą."""
    waiting = decide(start(), cycle(start()))[1]
    crash = replace(CALM, btc_move_15m=D("-0.08"))
    seen = replace(cycle(waiting, NOW + 3 * MIN + 2_000, crash), opportunities=())
    alarmed = decide(waiting, seen)[1]
    # minuta sprzed anomalii przyszła z opóźnieniem: wypełnienie było prawdziwe
    late = replace(bar(99, NOW + 2 * MIN), at_ms=NOW + 4 * MIN)
    minutes = (*bar(101).minutes, *late.minutes)
    early = execute("shadow", alarmed, replace(late, minutes=minutes))[1]
    assert early.desk.trades[0].opened_ms == NOW + 2 * MIN
    minutes = tuple(m for i in (1, 2) for m in bar(101, NOW + i * MIN).minutes)
    minutes += bar(99, NOW + 3 * MIN).minutes
    row, after = execute("shadow", alarmed, replace(late, minutes=minutes))
    assert after.desk.trades == ()
    assert [c["end"] for c in json.loads(row.body)["closed"]] == ["cancelled"]


def test_portfolio_starts_exactly_once() -> None:
    state = start()
    with pytest.raises(JournalError, match="drugi start"):
        execute("shadow", state, BEGIN)
    with pytest.raises(JournalError, match="bez wpisu początkowego"):
        execute("shadow", None, Prices((), (), NOW))
    name: Any = "paper"
    with pytest.raises(JournalError, match="nieznany portfel"):
        execute(name, None, BEGIN)


@pytest.mark.parametrize(
    "command",
    [
        replace(bar(99), at_ms=NOW),  # minuta jeszcze trwa
        Prices([], (), NOW),  # type: ignore[arg-type]
        CashFlow(D(-10_000), NOW),
        ChangeLimit("cud", D(1), "owner", NOW),
        ChangeLimit("leverage", D(100), "owner", NOW),
        Stop("x", "owner", flatten=1, at_ms=NOW),  # type: ignore[arg-type]
    ],
)
def test_broken_command_leaves_no_entry(command: Command) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        execute("shadow", start(), command)


# --- ingerencje ---------------------------------------------------------------------------


def _sealed(row: Row, body: str) -> Row:
    return replace(row, body=body, digest=ledger.chain_digest(row.prev_digest, body))


def _rechain(rows: list[Row]) -> list[Row]:
    """Fałszerz zna format: przelicza numery i sumy całego łańcucha."""
    out: list[Row] = []
    prev = ledger.GENESIS
    for i, row in enumerate(rows):
        fixed = replace(row, seq=i + 1, prev_digest=prev)
        out.append(_sealed(fixed, fixed.body))
        prev = out[-1].digest
    return out


def _without_the_stop(rows: list[Row]) -> list[Row]:
    return [r for r in rows if r.kind not in {"stop", "restart"}]


def _softer_loss(rows: list[Row]) -> list[Row]:
    i = next(i for i, r in enumerate(rows) if r.kind == "prices")
    body = rows[i].body.replace('"low":"99"', '"low":"99.9"')
    assert body != rows[i].body
    return [*rows[:i], replace(rows[i], body=body), *rows[i + 1 :]]


def _state_only(rows: list[Row]) -> list[Row]:
    i = next(i for i, r in enumerate(rows) if r.kind == "stop")
    doc = json.loads(rows[i].body)
    doc["guard"]["halt"] = None
    return [*rows[:i], replace(rows[i], body=journal.canonical(doc)), *rows[i + 1 :]]


FORGERIES: list[Callable[[list[Row]], list[Row]]] = [
    _without_the_stop,
    _softer_loss,
    _state_only,
    lambda rows: [rows[0], *rows[2:]],
    lambda rows: [rows[0], rows[2], rows[1], *rows[3:]],
    lambda rows: [*rows[:3], rows[2], *rows[3:]],
    lambda rows: rows[1:],
    lambda rows: [*rows[:-1], replace(rows[-1], kind="prices")],
    lambda rows: [*rows[:-1], replace(rows[-1], kind="cud")],
    lambda rows: [*rows[:-1], replace(rows[-1], body="[]")],
    lambda rows: [*rows[:-1], replace(rows[-1], body='{"schema":"brain-decision-1"}')],
    lambda rows: [*rows[:-1], replace(rows[-1], portfolio="paper")],
]


@pytest.mark.parametrize("forge", FORGERIES)
def test_forged_chain_is_refused(forge: Callable[[list[Row]], list[Row]]) -> None:
    rows = story()
    with pytest.raises(JournalError):
        verify(forge(rows))
    forged = _rechain(forge(rows))
    # nawet z przeliczonymi sumami: albo wpis nie wynika z poprzedniego, albo inna suma końcowa
    with pytest.raises(JournalError):
        verify(forged, head=rows[-1].digest)


def test_cut_tail_needs_the_known_head() -> None:
    rows = story()
    assert verify(rows[:-1]).state is not None
    with pytest.raises(JournalError, match="inną sumą"):
        verify(rows[:-1], head=rows[-1].digest)
    with pytest.raises(JournalError, match="inną sumą"):
        verify([], head=rows[-1].digest)


def test_damaged_last_entry_does_not_restore() -> None:
    last = story()[-1]
    with pytest.raises(JournalError, match="suma"):
        restore(replace(last, body=last.body + " "))
    with pytest.raises(JournalError, match="suma"):
        restore(replace(last, digest="0" * 64))
    with pytest.raises(JournalError, match="inny niż w treści"):
        restore(_sealed(last, "{}"))
    with pytest.raises(JournalError, match="brak stanu"):
        restore(_sealed(last, f'{{"kind":"{last.kind}","portfolio":"shadow"}}'))
    with pytest.raises(JournalError, match="JSON"):
        restore(_sealed(last, "["))


def _two_engines(monkeypatch: pytest.MonkeyPatch) -> tuple[list[Row], list[Row]]:
    """Wpisy starej wersji i dalszy ciąg zapisany obecną."""
    with monkeypatch.context() as m:
        m.setattr(journal, "ENGINE", "be-0")
        old = story()
        assert verify(old, head=old[-1].digest).replayed == len(old)  # `replay` starej wersji
    state, new = restore(old[-1]), list[Row]()
    for i in range(1, 4):
        now = state.times.at_ms + 2 * MIN
        command = Prices((), (), now) if i % 2 else ReduceRisk("owner", now)
        row, state = execute("shadow", state, command)
        new.append(row)
    return old, new


def test_new_engine_trusts_only_what_the_old_one_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    old, new = _two_engines(monkeypatch)
    seal = old[-1].digest
    done = verify([*old, *new], checked_to=seal, head=new[-1].digest)
    assert (done.checked, done.replayed) == (len(old), len(new))
    assert done.state == restore(new[-1])
    with pytest.raises(JournalError, match="innej wersji silnika"):
        verify([*old, *new])
    with pytest.raises(JournalError, match="z podaną sumą"):
        verify([*old, *new], checked_to="0" * 64)
    with pytest.raises(JournalError, match="z podaną sumą"):
        verify([], checked_to=seal)


def test_checking_in_parts_reaches_the_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """`replay --seconds`: każda część zaczyna od sumy poprzedniej i posuwa się choć o jeden wpis,
    a czas nie ucina części sprawdzonej wcześniej."""
    monkeypatch.setattr(journal, "ENGINE", "be-0")
    rows, seal, parts = story(), None, list[tuple[int, int]]()
    ticks = iter(range(10_000))
    while True:
        some = Within(rows, 0.5, seal, clock=lambda: next(ticks))
        done = verify(some, checked_to=seal)
        assert done.state is not None
        parts.append((done.checked, done.replayed))
        seal = done.state.digest
        if not some.cut:
            break
    assert parts == [(i, 1) for i in range(len(rows))]
    assert seal == rows[-1].digest
    whole = Within(rows, None, None, clock=lambda: next(ticks))
    assert verify(whole).replayed == len(rows)
    assert not whole.cut


def test_every_field_of_an_old_row_is_protected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Recenzja X1: podmiana samego rodzaju wpisu ukrywała stratę w raporcie."""
    old, _ = _two_engines(monkeypatch)
    seal = old[-1].digest
    changes: dict[str, Any] = {
        "portfolio": "paper",
        "seq": 99,
        "kind": "cash",
        "prev_digest": "1" * 64,
        "body": "{}",
        "digest": "2" * 64,
    }
    assert set(changes) == set(Row.__dataclass_fields__)
    for i in range(1, len(old)):
        for name, value in changes.items():
            if getattr(old[i], name) == value:
                continue
            forged = [*old[:i], replace(old[i], **{name: value}), *old[i + 1 :]]
            with pytest.raises(JournalError):
                verify(forged, checked_to=seal)


def test_nothing_changed_passes_as_an_old_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Recenzje R2, U2 i W3: dawna wersja nie może zdjąć zatrzymania, zgubić straty ani dopisać
    zysku. Każda zmiana starej części daje inną sumę niż ta, którą podała stara wersja."""
    old, new = _two_engines(monkeypatch)
    seal = old[-1].digest
    for forge in FORGERIES:
        for rows in (forge(old), _rechain(forge(old))):
            with pytest.raises(JournalError):
                verify([*rows, *new], checked_to=seal)
    # wpis starej wersji dopisany później, z poprawnym łańcuchem
    with monkeypatch.context() as m:
        m.setattr(journal, "ENGINE", "be-0")
        state = restore(new[-1])
        now = state.times.at_ms + 2 * MIN
        late = [
            execute("shadow", state, Prices((), (), now))[0],
            decide(state, cycle(state, now))[0],
        ]
    for row in late:
        with pytest.raises(JournalError, match="innej wersji silnika"):
            verify([*old, *new, row], checked_to=seal)


# --- czas ---------------------------------------------------------------------------------


def test_time_never_goes_back() -> None:
    """Recenzja R3 i R4: data wsteczna omijała 24 h, a minuta mogła być policzona dwa razy."""
    state = decide(start(), cycle(start(), NOW + 5 * MIN))[1]
    loose = ChangeLimit("risk_per_trade", D("0.01"), "owner", NOW + 5 * MIN - 86_400_000)
    with pytest.raises(OutOfOrderError, match="wcześniejszy"):
        execute("shadow", state, loose)
    empty = replace(cycle(state, NOW + 5 * MIN), opportunities=())
    for now in (NOW + 5 * MIN, NOW + 5 * MIN + 59_999):
        with pytest.raises(OutOfOrderError, match="decyzja już zapadła"):
            decide(state, replace(empty, now_ms=now))
    with pytest.raises(OutOfOrderError, match="wcześniejszy"):
        decide(state, replace(empty, now_ms=NOW + MIN))
    # polecenie między cyklami nie zwalnia tej samej minuty
    state = execute("shadow", state, ReduceRisk("owner", NOW + 5 * MIN + 1))[1]
    with pytest.raises(OutOfOrderError, match="decyzja już zapadła"):
        decide(state, replace(cycle(state, NOW + 5 * MIN + 2), opportunities=()))
    assert decide(state, cycle(state, NOW + 6 * MIN))[1].times.cycle_ms == NOW + 6 * MIN


def test_owner_restart_does_not_undo_an_order_to_close() -> None:
    """Recenzja U5: wznowienie przed następną świecą kasowało „zamknij wszystko”."""
    state = decide(start(), cycle(start()))[1]
    waiting = state
    state = execute("shadow", state, bar(99))[1]
    for before, end in ((state, "flatten"), (waiting, "cancelled")):
        at = before.times.at_ms
        after = execute("shadow", before, Stop("s", "owner", flatten=True, at_ms=at))[1]
        after = execute("shadow", after, OwnerRestart("owner", False, at + 15_000))[1]
        assert after.guard.halt is None
        row, after = execute("shadow", after, bar(99, NOW + (2 if end == "flatten" else 1) * MIN))
        assert [c["end"] for c in json.loads(row.body)["closed"]] == [end]
        assert after.desk.trades == ()


def test_the_same_opportunity_never_enters_twice() -> None:
    """Szybki stop zwalnia coin, ale okazja sprzed niego przepada (M18)."""
    state = decide(start(), cycle(start()))[1]
    state = execute("shadow", state, bar(94))[1]
    assert state.desk.trades == ()
    now = NOW + 2 * MIN
    old = replace(cycle(state, now), opportunities=(replace(OPP, decided_ms=NOW - 5_000),))
    with pytest.raises(JournalError, match="sprzed końca poprzedniej"):
        decide(state, old)
    fresh = replace(old, opportunities=(replace(OPP, decided_ms=now),))
    assert decide(state, fresh)[2].cards[0].accepted
    # po godzinie pamięć nie jest już potrzebna
    later = execute("shadow", state, Prices((), (), NOW + 62 * MIN))[1]
    assert later.desk.free == ()


def test_accepted_card_becomes_a_trade_and_its_result() -> None:
    """Karta → zlecenie → pozycja → wynik: wszystko w dzienniku, kapitał strażnika z biurka."""
    state = start()
    state = decide(state, cycle(state))[1]
    (trade,) = state.desk.trades
    assert (trade.qty, trade.entry, trade.stop, trade.target) == (5, 100, 95, 110)
    assert [p.symbol for p in state.desk.positions()] == ["ETH-USDT"]
    # druga okazja na tym samym coinie: strażnik widzi czekające zlecenie
    assert not decide(state, cycle(state, NOW + MIN))[2].cards[0].accepted
    state = execute("shadow", state, bar(99))[1]
    # 5 × (99 − 100) − 5 × (100 × 0,0002 + 99 × 0,0008)
    assert state.guard.equity == D(10_000) - 5 - D("0.496")
    row, state = execute("shadow", state, bar(94, NOW + 2 * MIN))
    # luka: wyjście po 94; −30 − 5 × (0,02 + 94 × 0,0008)
    assert state.desk.trades == ()
    assert state.guard.equity == D(10_000) - 30 - D("0.476")
    (done,) = json.loads(row.body)["closed"]
    assert (done["end"], done["net"][:7]) == ("stop", "-30.476")


def test_price_of_an_open_position_is_as_fresh_as_its_last_minute() -> None:
    state = start()
    state = decide(state, cycle(state))[1]
    state = execute("shadow", state, bar(99))[1]
    late = execute("shadow", state, Prices((), (), NOW + 30 * MIN))[1]
    assert late.guard.equity_at_ms == NOW + 2 * MIN


def test_scaled_trade_is_in_the_ledger_and_replays(monkeypatch: pytest.MonkeyPatch) -> None:
    """BA-18: częściowe zamknięcie i stop idący za ceną wynikają z dziennika co do bajtu."""
    monkeypatch.setattr(decision, "SCALED_FAMILIES", frozenset({OPP.family}))
    row, state = execute("shadow", None, BEGIN)
    rows = [row]
    row, state, _ = decide(state, cycle(state))
    rows.append(row)
    sizes: list[Decimal] = []
    stops: list[Decimal] = []
    for i, price in enumerate((99, 106, 108, 102), start=1):
        row, state = execute("shadow", state, bar(price, NOW + i * MIN))
        rows.append(row)
        sizes += [t.qty for t in state.desk.trades]
        stops += [t.stop for t in state.desk.trades]
    assert sizes == [5, D("2.5"), D("2.5")]
    assert stops == [95, 101, 103]
    assert not state.desk.trades  # 102 jest pod stopem 103
    assert verify(rows, head=state.digest).state == state


def test_random_histories_replay_to_the_same_state() -> None:
    for seed in range(30):
        rng = random.Random(seed)
        row, state = execute("shadow", None, BEGIN)
        rows, now = [row], NOW
        for _ in range(25):
            now += rng.randint(0, 6 * 3_600_000)
            step = rng.randrange(7)
            if step == 0:
                at = min((t.next_ms for t in state.desk.trades), default=now // MIN * MIN)
                now = max(now, at + MIN)
                row, state = execute(
                    "shadow", state, replace(bar(rng.randint(93, 112), at), at_ms=now)
                )
            elif step == 1:
                row, state = execute("shadow", state, CashFlow(D(rng.randint(-50, 500)), now))
            elif step == 2:
                row, state = execute("shadow", state, Stop("s", "owner", False, now))
            elif step == 3:
                accept = rng.random() < 0.5
                row, state = execute("shadow", state, OwnerRestart("owner", accept, now))
            elif step == 4:
                value = D(rng.randint(1, 9)) / 1000
                command = ChangeLimit("risk_per_trade", value, "owner", now)
                row, state = execute("shadow", state, command)
            else:
                now = max(now, state.times.cycle_ms + MIN)
                got = cycle(state, now)
                if not state.desk.allows("ETH-USDT", now - 5_000):
                    got = replace(got, opportunities=())
                row, state, _ = decide(state, got)
            rows.append(row)
        assert verify(rows, head=state.digest).state == state


# --- kto może czego użyć ------------------------------------------------------------------


def _names(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            names |= {a.name for a in node.names}
        names |= {str(getattr(node, k)) for k in ("id", "attr") if hasattr(node, k)}
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.add(node.value)
    return names


def test_only_the_owner_command_can_restart() -> None:
    """Wznowienie po zatrzymaniu wydaje jedna funkcja, a dochodzi do niej jedno polecenie w
    terminalu serwera: nie panel, nie pętla mózgu i nie zadanie z prośbami."""
    src = Path(ledger.__file__).parents[2]
    names = {str(p.relative_to(src)): _names(p) for p in src.rglob("*.py")}
    owner = "brain/_impl/owner.py"
    users = {path for path, found in names.items() if "OwnerRestart" in found}
    assert users == {"brain/_impl/ledger.py", "brain/api.py", owner}
    command = {path for path, found in names.items() if "owner_from_args" in found}
    assert command == {"brain/api.py", "brain/__main__.py"}

    tree = ast.parse((src / owner).read_text(encoding="utf-8"))
    functions = {
        n.name: n for n in tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
    }

    def callers(name: str) -> set[str]:
        return {
            f.name
            for f in functions.values()
            if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(f))
        }

    assert callers("OwnerRestart") == {"restart"}
    assert callers("restart") == {"owner_from_args"}
    assert callers("owner_from_args") == set()
    loop = ast.parse((src / "brain/_impl/service.py").read_text(encoding="utf-8"))
    taken = {
        a.name
        for n in ast.walk(loop)
        if isinstance(n, ast.ImportFrom) and n.module == "goatcash.brain._impl.owner"
        for a in n.names
    }
    assert taken == {"run_requests", "watch_requests"}


def test_every_approval_goes_through_the_engine() -> None:
    """G21a: zgodę strażnika bierze tylko silnik, a cykl liczą tylko dziennik i łańcuch."""
    src = Path(ledger.__file__).parents[2]
    users: dict[str, set[str]] = {"approve": set(), "decide_cycle": set()}
    for path in src.rglob("*.py"):
        rel = str(path.relative_to(src))
        if rel.startswith("bot_core/"):
            continue
        for name in users.keys() & _names(path):
            users[name].add(rel)
    # symulacja krachów pyta strażnika bez silnika, ale nie ma drogi do dziennika ani bazy
    assert users["approve"] == {"brain/_impl/decision.py", "brain/_impl/crash.py"}
    crash = _names(src / "brain/_impl/crash.py")
    assert not crash & {"Brain", "BrainLedger", "decide", "execute", "record", "psycopg", "connect"}
    assert users["decide_cycle"] == {"brain/_impl/journal.py", "brain/api.py"}


def test_guard_state_type_has_no_hidden_fields() -> None:
    """Nowe pole stanu strażnika musi trafić do zapisu: kodowanie bierze wszystkie pola."""
    state = start()
    assert set(journal.encode(state.guard)) == set(GuardState.__dataclass_fields__)
