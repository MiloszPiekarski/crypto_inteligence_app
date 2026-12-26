"""Krytyk (BA5, ADR-0014 BA-2, BA-3, BA-15): wskazuje prawdziwą przyczynę strat, przyjmuje
prawdziwą poprawkę, na szumie nie „poprawia”, a prób, limitów i zamrożonego okresu nie omija."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest
from test_cli import write_history

from goatcash.backtest.api import TrialRegistry
from goatcash.brain import __main__ as command
from goatcash.brain._impl import critic, critic_cli
from goatcash.brain._impl.cli import FROZEN_FROM_MS, KNOWN_AFTER_MS
from goatcash.brain._impl.critic import (
    MAX_TRIES,
    CriticError,
    NotEnoughDataError,
    Outcome,
    Rule,
    Split,
    Version,
    attempt,
    current_version,
    find_causes,
    gain_p_value,
    past_tries,
    propose,
)
from goatcash.brain._impl.study import ARCHIVAL, DAY_MS, FamilyEpisodes
from goatcash.learning.api import RISK_KEYS

FloatArray = npt.NDArray[np.float64]
T0 = 18_262 * DAY_MS  # 1.01.2020
SEEN_DAYS, DAYS = 1_500, 2_200
SPLIT = Split(T0 + SEEN_DAYS * DAY_MS, DAY_MS)


def smooth(rng: np.random.Generator, n: int, width: int, memory: float) -> FloatArray:
    """Szeregi o wariancji 1 z pamięcią, jak cechy liczone z zachodzących na siebie okien."""
    out = rng.normal(size=(n, width))
    for t in range(1, n):
        out[t] = memory * out[t - 1] + np.sqrt(1 - memory**2) * out[t]
    return out


def trades(
    rng: np.random.Generator,
    n: int,
    *,
    cause: tuple[str, critic.Side] | None = None,
    hurt: float = 0.0,
) -> FamilyEpisodes:
    """Transakcje bez przewagi (cel 2 R z szansą 1/3, stop 1 R) ze wspólnym reżimem rynku.
    Cechy są skorelowane w grupach. `cause`: po tej stronie cechy (20% transakcji) wynik jest
    gorszy o `hurt` R."""
    k = len(ARCHIVAL)
    x = np.sqrt(0.5) * (smooth(rng, n, 8, 0.9)[:, np.arange(k) % 8] + smooth(rng, n, k, 0.9))
    decided = T0 + np.sort(rng.integers(0, DAYS * 1440, n)) * 60_000
    regime = np.repeat(rng.normal(size=DAYS // 90 + 1), 90)[(decided - T0) // DAY_MS]
    y = np.where(rng.random(n) < 1 / 3, 2.0, -1.0) + rng.normal(0, 0.2, n) + 0.2 * regime
    if cause is not None:
        v = x[:, ARCHIVAL.index(cause[0])]
        bad = v > np.quantile(v, 0.8) if cause[1] == "above" else v < np.quantile(v, 0.2)
        y = np.where(bad, y - hurt, y)
    return FamilyEpisodes(x, y, np.zeros(n), decided, decided + 3_600_000, n, n)


def random_cause(rng: np.random.Generator) -> tuple[str, critic.Side]:
    sides: tuple[critic.Side, critic.Side] = ("above", "below")
    return ARCHIVAL[int(rng.integers(len(ARCHIVAL)))], sides[int(rng.integers(2))]


def try_rule(
    registry: TrialRegistry, new: Version, ep: FamilyEpisodes, split: Split = SPLIT
) -> Outcome:
    return attempt(registry, new, ep, split, code_hash="kod", data_hash="dane")


@pytest.fixture
def registry(tmp_path: Path) -> TrialRegistry:
    return TrialRegistry(tmp_path / "trials.jsonl")


@pytest.fixture(scope="module")
def noise() -> FamilyEpisodes:
    return trades(np.random.default_rng(11), 3_000)


# --- moc i szum (testy.md, sekcja 3c) -----------------------------------------------------


def test_power_the_injected_cause_is_named() -> None:
    """Moc: ≥ 80% z 300 przebiegów wskazuje właściwą cechę i stronę jako najmocniejszą."""
    named = 0
    for run in range(300):
        rng = np.random.default_rng([1, run])
        cause = random_cause(rng)
        found = find_causes(trades(rng, 1_000, cause=cause, hurt=0.7))
        named += bool(found) and (found[0].rule.feature, found[0].rule.side) == cause
    assert named / 300 >= 0.8


def test_without_a_cause_the_critic_rarely_names_one() -> None:
    """Przyczyna z przypadku najwyżej tak często, jak mówi próg 5% (300 przebiegów, zapas na
    losowość: 5% + 3 odchylenia)."""
    named = sum(bool(find_causes(trades(np.random.default_rng([2, r]), 600))) for r in range(300))
    assert named / 300 <= 0.05 + 3 * np.sqrt(0.05 * 0.95 / 300)


def test_big_losses_that_pay_off_are_not_a_cause() -> None:
    """Najgorsze straty mogą leżeć tam, gdzie wahania są duże, a średni wynik dodatni: takich
    transakcji nie wolno odrzucać."""
    rng = np.random.default_rng(12)
    ep = trades(rng, 3_000)
    v = ep.x[:, ARCHIVAL.index("rsi_14")]
    wild = v > np.quantile(v, 0.8)
    big = np.where(rng.random(3_000) < 0.5, 5.0, -3.0)
    found = find_causes(dataclasses.replace(ep, y=np.where(wild, big, ep.y)))
    assert ("rsi_14", "above") not in {(c.rule.feature, c.rule.side) for c in found}
    losing = dataclasses.replace(ep, y=np.where(wild, np.minimum(big, 2.0), ep.y))
    assert ("rsi_14", "above") in {(c.rule.feature, c.rule.side) for c in find_causes(losing)}


def test_noise_five_tries_never_improve_unseen_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Szum: krytyk zmuszony do pięciu prób w każdym przebiegu. 0 z 300 daje górną granicę 95%
    równą 1%."""
    monkeypatch.setattr(critic, "SHIFTS", 1)  # tu liczy się tylko kolejność przyczyn, nie ich p
    monkeypatch.setattr(critic, "CAUSE_LEVEL", 1.0)
    monkeypatch.setattr(critic.find_causes, "__kwdefaults__", {"skip": (), "level": 1.0})
    improved = tries = 0
    for run in range(300):
        reg = TrialRegistry(tmp_path / f"{run}.jsonl")
        ep = trades(np.random.default_rng([3, run]), 3_500)
        ep = dataclasses.replace(ep, y=ep.y - 0.3)  # strategia traci, więc zawsze jest co obwinić
        for _ in range(MAX_TRIES):
            found = propose(reg, "szum", ep, SPLIT)
            assert found is not None
            improved += try_rule(reg, found[0], ep).accepted
            tries += 1
    assert tries == 300 * MAX_TRIES
    assert improved == 0


def test_a_real_improvement_is_accepted(tmp_path: Path) -> None:
    """Krytyk, który nic nie przyjmuje, przechodzi test szumu i jest bezużyteczny."""
    accepted = 0
    for run in range(20):
        rng = np.random.default_rng([4, run])
        reg = TrialRegistry(tmp_path / f"{run}.jsonl")
        cause = random_cause(rng)
        ep = trades(rng, 6_000, cause=cause, hurt=0.7)
        found = propose(reg, "s", ep, SPLIT)
        assert found is not None
        got = try_rule(reg, found[0], ep)
        assert got.gain_r == pytest.approx(got.mean_after - got.mean_before)
        accepted += got.accepted and (got.rule.feature, got.rule.side) == cause
    assert accepted >= 16


def test_long_regimes_do_not_look_like_an_improvement() -> None:
    """Ten sam reżim 60 dni w wynikach i w cesze (bez związku): przy progu 5% klasyczny test
    myliłby się w kilkudziesięciu procentach, tu najwyżej w 12%."""
    rng = np.random.default_rng(5)
    wrong = naive = 0
    for _ in range(400):
        day = np.sort(rng.integers(0, 700, 4_000)).astype(np.int64)
        slow = np.repeat(rng.normal(size=(12, 2)), 60, axis=0)[day]
        y = rng.normal(size=4_000) + 0.4 * slow[:, 0]
        keep = 0.9 * slow[:, 1] + 0.4 * rng.normal(size=4_000) <= 0.5
        wrong += gain_p_value(day * DAY_MS, y, keep) <= 0.05
        a, b = y[keep], y[~keep]
        naive += (a.mean() - b.mean()) / np.sqrt(a.var() / a.size + b.var() / b.size) > 1.645
    assert naive / 400 > 0.2
    assert wrong / 400 <= 0.12


def test_only_losses_count_as_worst(noise: FamilyEpisodes) -> None:
    """Strategia z 90% wygranych: „najgorsze 20%” to tylko prawdziwe straty."""
    bad = noise.x[:, ARCHIVAL.index("rsi_14")] > np.quantile(noise.x[:, 0], 0.9)
    found = find_causes(dataclasses.replace(noise, y=np.where(bad, -1.0, 0.5)))
    assert found[0].worst == int(bad.sum())


# --- granice ------------------------------------------------------------------------------


def sure(*_: object) -> float:
    return 0.0


def always(*_: object) -> bool:
    return True


def some_rules(ep: FamilyEpisodes) -> list[Rule]:
    return [Rule(f, "above", float(np.quantile(ep.x[:, j], 0.8))) for j, f in enumerate(ARCHIVAL)]


def test_sixth_try_is_refused_and_every_try_is_recorded(
    registry: TrialRegistry, noise: FamilyEpisodes
) -> None:
    rules = some_rules(noise)
    for i in range(MAX_TRIES):
        got = try_rule(registry, Version("s", (rules[i],)), noise)
        assert got.tries == i + 1
        assert got.level == pytest.approx(0.005 / 5)
    with pytest.raises(CriticError, match="zużyła 5 prób"):
        try_rule(registry, Version("s", (rules[5],)), noise)
    assert registry.verify() == MAX_TRIES
    assert [e["params"]["feature"] for e in past_tries(registry, "s")] == list(ARCHIVAL[:5])
    assert try_rule(registry, Version("inna", (rules[5],)), noise).tries == 1


def test_a_failed_run_also_uses_up_a_try(
    registry: TrialRegistry, noise: FamilyEpisodes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> float:
        raise ZeroDivisionError

    monkeypatch.setattr(critic, "gain_p_value", broken)
    with pytest.raises(ZeroDivisionError):
        try_rule(registry, Version("s", (some_rules(noise)[0],)), noise)
    assert len(past_tries(registry, "s")) == 1
    assert current_version(registry, "s") == Version("s")


def test_two_runs_at_once_do_not_get_a_sixth_result(
    registry: TrialRegistry, noise: FamilyEpisodes, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules = some_rules(noise)
    for i in range(MAX_TRIES - 1):
        try_rule(registry, Version("s", (rules[i],)), noise)
    real = gain_p_value

    def meanwhile(*args: object) -> float:  # drugi przebieg kończy piątą próbę w trakcie tej
        monkeypatch.setattr(critic, "gain_p_value", real)
        try_rule(registry, Version("s", (rules[8],)), noise)
        return real(*args)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(critic, "gain_p_value", meanwhile)
    with pytest.raises(CriticError, match="zużyła 5 prób"):
        try_rule(registry, Version("s", (rules[9],)), noise)


def test_only_one_rule_at_a_time(registry: TrialRegistry, noise: FamilyEpisodes) -> None:
    a, b, *_ = some_rules(noise)
    for bad in (Version("s"), Version("s", (a, b))):
        with pytest.raises(CriticError, match="jedną regułę"):
            try_rule(registry, bad, noise)
    with pytest.raises(CriticError, match="dwa progi"):
        Version("s", (a, Rule(a.feature, "above", a.threshold + 1)))
    assert not registry.entries()


def accept(registry: TrialRegistry, rule: Rule, ep: FamilyEpisodes, mp: pytest.MonkeyPatch) -> None:
    with mp.context() as m:
        m.setattr(critic, "gain_p_value", sure)
        m.setattr(critic, "_better_every_year", always)
        assert try_rule(registry, Version("s", (rule,)), ep).accepted


def test_the_current_version_comes_from_the_registry(
    registry: TrialRegistry, noise: FamilyEpisodes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Przyjęta reguła obowiązuje w następnej próbie: nie da się jej po cichu zdjąć, a sprawdzian
    liczy się już na transakcjach, które przez nią przechodzą."""
    a, b, *_ = some_rules(noise)
    try_rule(registry, Version("s", (b,)), noise)
    assert current_version(registry, "s") == Version("s")
    accept(registry, a, noise, monkeypatch)
    assert current_version(registry, "s") == Version("s", (a,))
    with pytest.raises(CriticError, match="jedną regułę"):
        try_rule(registry, Version("s", (b,)), noise)
    got = try_rule(registry, Version("s", (a, b)), noise)
    unseen = noise.decided >= SPLIT.at_ms + SPLIT.embargo_ms
    assert got.trades_before == int((unseen & a.keeps(noise.x)).sum())
    assert got.trades_after == int((unseen & a.keeps(noise.x) & b.keeps(noise.x)).sum())
    tighter = Rule(a.feature, a.side, a.threshold - 0.1)
    assert try_rule(registry, Version("s", (tighter,)), noise).rule == tighter


def test_an_accepted_side_is_not_proposed_again(
    registry: TrialRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    ep = trades(np.random.default_rng(6), 3_000, cause=("rsi_14", "above"), hurt=1.0)
    found = propose(registry, "s", ep, SPLIT)
    assert found is not None
    assert (found[1].rule.feature, found[1].rule.side) == ("rsi_14", "above")
    assert "najgorszych strat" in found[1].describe()
    accept(registry, found[1].rule, ep, monkeypatch)
    again = propose(registry, "s", ep, SPLIT)
    assert again is None or (again[1].rule.feature, again[1].rule.side) != ("rsi_14", "above")


def test_the_same_idea_under_another_name_does_not_use_up_a_try(registry: TrialRegistry) -> None:
    """Kopia odrzuconej reguły (i cecha niemal taka sama) nie dostaje osobnej próby. Strata jest
    tylko w części, którą krytyk widzi, więc pierwsza próba nie przechodzi i przyczyna zostaje."""
    rng = np.random.default_rng(6)
    ep = trades(rng, 3_000)
    first, copy, near = ARCHIVAL.index("rsi_14"), 0, 1
    assert first > near
    bad = ep.x[:, first] > np.quantile(ep.x[:, first], 0.8)
    ep.y[bad & (ep.decided < SPLIT.at_ms)] -= 1.0
    ep.x[:, copy] = -ep.x[:, first]  # ta sama strona pod przeciwnym znakiem
    ep.x[:, near] = ep.x[:, first] + rng.normal(0, 0.1, len(ep.y))
    names = {ARCHIVAL[i] for i in (first, copy, near)}
    found = propose(registry, "s", ep, SPLIT)
    assert found is not None
    assert found[1].rule.feature in names
    assert not try_rule(registry, found[0], ep).accepted
    seen, _ = critic.split_trades(ep, SPLIT)
    tried = found[1].rule
    assert (
        find_causes(seen, skip=[(tried.feature, tried.side)])[0].rule.feature in names
    )  # bez pamięci poszłaby kopia
    again = propose(registry, "s", ep, SPLIT)
    assert again is None or again[1].rule.feature not in names


def test_report_tells_repeats_from_chance(
    registry: TrialRegistry, monkeypatch: pytest.MonkeyPatch, noise: FamilyEpisodes
) -> None:
    rules = some_rules(noise)
    cause = critic.Cause(rules[0], 9, 10, 30, 100, -0.5, 0.1, 0.01)
    try_rule(registry, Version("s", (rules[0],)), noise)

    def report() -> str:
        lines = critic_cli.review(registry, "s", noise, SPLIT, code="k", data="d")
        return "\n".join(lines)

    monkeypatch.setattr(critic, "find_causes", lambda *_, **__: [cause])  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert "te same transakcje co w sprawdzonych" in report()
    assert "jak przypadek" not in report()
    monkeypatch.setattr(critic, "find_causes", lambda *_, **__: [])  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert "jak przypadek" in report()


def test_overlap_is_counted_from_the_rejected_trades() -> None:
    x = np.full((10, len(ARCHIVAL)), np.nan)
    x[:, 0] = x[:, 1] = np.arange(10)
    x[:, 2] = np.arange(10)[::-1]

    def rule(feature: int, side: critic.Side, threshold: float) -> Rule:
        return Rule(ARCHIVAL[feature], side, threshold)

    low = rule(0, "below", 3)  # odrzuca 0–2
    assert critic.same_trades(low, rule(1, "below", 3), x)
    assert critic.same_trades(low, rule(1, "below", 8), x)  # szersza wersja tego samego
    assert critic.same_trades(rule(1, "below", 8), low, x)
    assert critic.same_trades(low, rule(2, "above", 6), x)  # te same transakcje od drugiej strony
    assert not critic.same_trades(low, rule(1, "above", 0), x)  # 2 z 3 to jeszcze nie więcej niż ⅔
    assert not critic.same_trades(low, rule(1, "above", 5), x)
    nothing = rule(0, "below", -1)
    assert not critic.same_trades(nothing, nothing, x)


@pytest.mark.parametrize("limit", sorted(RISK_KEYS))
def test_guard_limits_are_not_rules(limit: str) -> None:
    with pytest.raises(CriticError, match="limitów nie zmienia nikt"):
        Rule(limit, "above", 1.0)


def test_bad_filters_are_refused() -> None:
    with pytest.raises(CriticError, match="zły filtr"):
        Rule("rsi_14", "above", float("nan"))
    with pytest.raises(CriticError, match="zły filtr"):
        Rule("rsi_14", "between", 1.0)  # pyright: ignore[reportArgumentType]
    with pytest.raises(CriticError, match="embargo"):
        Split(0, -1)
    with pytest.raises(CriticError, match="bez nazwy"):
        Version("")


def test_frozen_period_is_an_error_not_a_filter(
    registry: TrialRegistry, noise: FamilyEpisodes
) -> None:
    rule = Version("s", (some_rules(noise)[0],))
    decided = noise.decided.copy()
    decided[-1] = FROZEN_FROM_MS
    late = dataclasses.replace(noise, decided=decided, known=decided + 60_000)
    known = noise.known.copy()
    known[-1] = FROZEN_FROM_MS + KNOWN_AFTER_MS
    unsettled = dataclasses.replace(noise, known=known)
    for ep in (late, unsettled):
        with pytest.raises(CriticError, match="zamrożonego okresu"):
            propose(registry, "s", ep, SPLIT)
        with pytest.raises(CriticError, match="zamrożonego okresu"):
            try_rule(registry, rule, ep)
    known[-1] -= 1
    try_rule(registry, rule, dataclasses.replace(noise, known=known))


def test_the_critic_does_not_see_the_test_period(
    registry: TrialRegistry, noise: FamilyEpisodes
) -> None:
    """Zmiana wyników po podziale nie zmienia przyczyn, a przed podziałem nie zmienia
    sprawdzianu."""
    cause = trades(np.random.default_rng(6), 3_000, cause=("rsi_14", "above"), hurt=1.0)
    seen = cause.known <= SPLIT.at_ms
    other = dataclasses.replace(cause, y=np.where(seen, cause.y, -cause.y))
    assert propose(registry, "s", other, SPLIT) == propose(registry, "s", cause, SPLIT)
    rule = Version("s", (some_rules(noise)[0],))
    first = try_rule(registry, rule, noise)
    before = noise.decided < SPLIT.at_ms + SPLIT.embargo_ms
    changed = dataclasses.replace(noise, y=np.where(before, 9.0, noise.y))
    assert dataclasses.replace(try_rule(registry, rule, changed), tries=1) == first


def test_the_split_never_moves_back(registry: TrialRegistry, noise: FamilyEpisodes) -> None:
    a, b, *_ = some_rules(noise)
    try_rule(registry, Version("s", (a,)), noise)
    with pytest.raises(CriticError, match="widział przy poprzedniej próbie"):
        try_rule(registry, Version("s", (b,)), noise, Split(SPLIT.at_ms - 1, DAY_MS))


def test_too_little_data_does_not_use_up_a_try(
    registry: TrialRegistry, noise: FamilyEpisodes
) -> None:
    j = 0
    tight = Rule(ARCHIVAL[j], "above", float(np.quantile(noise.x[:, j], 0.05)))
    useless = Rule(ARCHIVAL[j], "above", float(noise.x[:, j].max()))
    fine = Version("s", (some_rules(noise)[0],))
    short = Split(T0 + (DAYS - 7 * 63) * DAY_MS, 0)
    for version, split in (
        (Version("s", (tight,)), SPLIT),
        (Version("s", (useless,)), SPLIT),
        (fine, short),
        (fine, Split(T0 + DAYS * DAY_MS, 0)),
    ):
        with pytest.raises(NotEnoughDataError):
            try_rule(registry, version, noise, split)
    with pytest.raises(NotEnoughDataError, match="do sekcji"):
        propose(registry, "s", noise, Split(T0, 0))
    assert not registry.entries()


def test_better_on_average_but_not_every_year_is_refused(
    registry: TrialRegistry, noise: FamilyEpisodes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(critic, "gain_p_value", sure)
    rule = some_rules(noise)[0]
    last = noise.decided >= 20_089 * DAY_MS  # od 1.01.2025
    out = ~rule.keeps(noise.x)
    good = dataclasses.replace(noise, y=np.where(out, -1.0, 0.5))
    assert try_rule(registry, Version("dobra", (rule,)), good).accepted
    mixed = dataclasses.replace(noise, y=np.where(last & out, 1.0, good.y))
    got = try_rule(registry, Version("zmienna", (rule,)), mixed)
    assert got.gain_r > 0
    assert not got.accepted


def test_trade_without_a_reading_is_skipped() -> None:
    x = np.full((3, len(ARCHIVAL)), 1.0)
    x[1, 0], x[2, 0] = np.nan, 3.0
    assert Rule(ARCHIVAL[0], "above", 2.0).keeps(x).tolist() == [True, False, False]
    assert Rule(ARCHIVAL[0], "below", 2.0).keeps(x).tolist() == [False, False, True]


def test_order_and_time_of_trades_are_checked(noise: FamilyEpisodes) -> None:
    for bad in (
        dataclasses.replace(noise, decided=noise.decided[::-1], known=noise.known[::-1]),
        dataclasses.replace(noise, known=noise.decided - 1),
    ):
        with pytest.raises(CriticError, match="nie po kolei"):
            critic.split_trades(bad, SPLIT)


# --- polecenie ----------------------------------------------------------------------------


def test_review_stops_and_the_next_run_gets_no_new_tries(
    registry: TrialRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    ep = trades(np.random.default_rng([4, 0]), 6_000, cause=("rsi_14", "above"), hurt=0.8)
    text = "\n".join(critic_cli.review(registry, "s", ep, SPLIT, code="k", data="d"))
    assert "próba 1 z 5" in text
    assert "przyjęte reguły: nie wchodź, gdy rsi_14 jest powyżej" in text
    monkeypatch.setattr(critic, "MAX_TRIES", 1)
    monkeypatch.setattr(critic_cli, "MAX_TRIES", 1)
    used = len(registry.entries())
    again = "\n".join(critic_cli.review(registry, "s", ep, SPLIT, code="k", data="d"))
    assert "wykorzystane 1 z 1 prób" in again
    assert "nie wchodź, gdy rsi_14 jest powyżej" in again
    assert len(registry.entries()) == used


def test_command_runs_on_history(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Prawdziwa ścieżka od plików świec do werdyktu; krótka historia = za mało danych, bez
    zużycia próby. Brak historii = kod 1."""
    write_history(tmp_path, "BTC-USDT-SWAP", 40, seed=1)
    (tmp_path / "okx/perp/PUSTA").mkdir()
    log = tmp_path / "r.jsonl"
    argv = ["critic", "--history-root", str(tmp_path), "--registry", str(log), "--bar-minutes", "1"]
    assert command.main(argv) == 0
    out = capsys.readouterr().out
    assert "brak historii okx/perp/PUSTA" in out
    assert "## m3-breakout-limit: " in out
    assert "przyjęte reguły: brak" in out
    assert not log.exists() or not [json.loads(x) for x in log.read_text().splitlines()]
    assert command.main([*argv, "--symbols", "PUSTA"]) == 1
