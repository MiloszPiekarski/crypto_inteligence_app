"""Lista dozwolonych faktów agentów dla modelu językowego (zgłoszenie W1 z 02.01.2027).

Niezależna recenzja E12-2 (PR #621) znalazła, że narrator miał listę zakazanych i przepuszczał
do modelu fakty, które same są szansą albo licznikiem i próbą częstości blisko 50% (ADR-0011
pkt 2). Te testy pilnują: (1) każdego zgłoszonego przypadku, (2) właściwości „liczba w danych
modelu = klucz z listy dozwolonych albo szansa z przewagą u agenta z potwierdzoną przewagą”,
(3) zgodności z listami panelu w `apps/web/lib/quant.ts`."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from llm_data import cases

from goatcash.fusion.api import edge_shown
from goatcash.llm._impl import facts_policy as fp
from goatcash.llm.api import prepare

REPO = Path(__file__).resolve().parents[4]
QUANT_TS = REPO / "apps" / "web" / "lib" / "quant.ts"

# Fakty ze zgłoszenia W1 (wartości blisko 50% jak w danych agentów na stagingu).
REPORTED: dict[str, dict[str, object]] = {
    "trend": {"logit": 0.12, "adx_14": 21.5},  # p_up ≈ 53%
    "baseline_persistence": {
        "p_same_direction": 0.51,
        "n_same_direction": 13260,
        "n_windows": 26000,
        "last_24h_log_return": 0.004,
    },
    "derivatives": {"bucket_up": 52, "bucket_n": 100, "funding_rate": 0.0001},
    "levels": {
        "support_bounces": 5,
        "support_touches": 9,
        "resistance_rejections": 4,
        "resistance_touches": 8,
        "support": 61000.0,
    },
    "ml_forecaster": {"shap_dir_base": 0.03, "q10_ret_24h": -0.02},
}
LEAKS = {
    "logit",
    "p_same_direction",
    "n_same_direction",
    "n_windows",
    "bucket_up",
    "bucket_n",
    "support_bounces",
    "support_touches",
    "resistance_rejections",
    "resistance_touches",
    "shap_dir_base",
}


@pytest.mark.parametrize("agent", sorted(REPORTED))
@pytest.mark.parametrize("proven", [False, True])
def test_reported_leaks_hidden_near_half(agent: str, proven: bool) -> None:
    """Blisko 50% żaden zgłoszony fakt nie trafia do modelu, nawet u agenta z przewagą;
    zwykłe fakty z listy dozwolonych zostają."""
    out = fp.shown_facts(REPORTED[agent], agent, proven=proven)
    assert not LEAKS & out.keys(), out
    assert out, "fakty z listy dozwolonych powinny zostać"


def test_pairs_and_chances_only_with_edge_for_proven_agent() -> None:
    """Para częstości i szansa w faktach: tylko agent z potwierdzoną przewagą i ≥ 60% w którąś
    stronę; próba znika razem z licznikiem."""
    strong = {"bucket_up": 80, "bucket_n": 100}  # 81/102 ≈ 79%
    assert fp.shown_facts(strong, "derivatives", proven=False) == {}
    assert fp.shown_facts(strong, "derivatives", proven=True) == strong
    weak = {"bucket_up": 55, "bucket_n": 100}  # 56/102 ≈ 55%
    assert fp.shown_facts(weak, "derivatives", proven=True) == {}
    low = {"support_bounces": 1, "support_touches": 9}  # 2/11 ≈ 18%: przewaga w dół
    assert fp.shown_facts(low, "levels", proven=True) == low
    assert fp.shown_facts({"logit": 1.5}, "trend", proven=True) == {"logit": 1.5}  # ≈ 82%
    assert fp.shown_facts({"logit": -1.5}, "trend", proven=True) == {"logit": -1.5}
    assert fp.shown_facts({"logit": 0.2}, "trend", proven=True) == {}
    assert fp.shown_facts({"p_same_direction": 0.7}, "baseline_persistence", proven=True) == {
        "p_same_direction": 0.7
    }
    # próba bez licznika albo licznik większy od próby: w razie wątpliwości nie
    assert fp.shown_facts({"bucket_n": 100}, "derivatives", proven=True) == {}
    assert fp.shown_facts({"bucket_up": 120, "bucket_n": 100}, "derivatives", proven=True) == {}
    # wartość bazowa SHAP kierunku zawsze poza faktami (sekcja SHAP ma własne reguły)
    assert fp.shown_facts({"shap_dir_base": 3.0}, "ml_forecaster", proven=True) == {}


def test_unknown_numbers_and_numeric_texts_hidden() -> None:
    """Klucz spoza listy: ukryty (nowy klucz agenta wymaga decyzji); tekst z liczbą
    dziesiętną albo procentem też, identyfikator zostaje."""
    facts = {
        "new_key": 0.5,
        "n_up": 11,
        "k": 20,
        "method": "laplace",
        "mode": "support",
        "note": "p0.53",
        "nl": "laplace\n",  # recenzja W1: `$` z `.match` przepuszczał końcowy znak nowej linii
        "pct": "a53%",
        "flag": True,
        "nan": math.nan,
        "adx_14": math.inf,
        "rsi_14": 48.2,
    }
    assert fp.shown_facts(facts, "trend", proven=True) == {
        "method": "laplace",
        "mode": "support",
        "rsi_14": 48.2,
    }


_keys = st.sampled_from(
    sorted(
        fp.FACTS_ALLOWED
        | LEAKS
        | {"n_up", "k", "prob_trend_up", "p_up_state_range", "p_up", "x_p_up", "unknown"}
    )
)
_values = st.one_of(
    st.integers(min_value=-5, max_value=30000),
    st.floats(allow_nan=True, allow_infinity=True),
    st.booleans(),
    st.text(max_size=12),
)


@settings(max_examples=400, deadline=None, derandomize=True, database=None)
@given(
    facts=st.dictionaries(_keys, _values, max_size=12),
    agent=st.sampled_from([*sorted(fp.FREQ_PAIRS), "trend", "ml_forecaster", "risk", "regime"]),
    proven=st.booleans(),
)
def test_property_every_number_is_allowed_or_edge(
    facts: dict[str, object], agent: str, proven: bool
) -> None:
    out = fp.shown_facts(facts, agent, proven=proven)
    pairs = fp.FREQ_PAIRS.get(agent, ())
    for key, value in out.items():
        assert key in facts
        assert not key.startswith(("shap_", "probe", "prob_", "p_up_state_"))
        assert "p_up" not in key
        if isinstance(value, str):
            assert re.fullmatch(r"[a-z][a-z0-9_.-]{0,39}", value)
            assert not re.search(r"\d[.,]\d|\d\s*%", value)
            continue
        assert not isinstance(value, bool)
        assert isinstance(value, int | float)
        assert math.isfinite(value)
        pair = next((p for p in pairs if key in p), None)
        if pair is not None:
            share = fp.pair_share(facts, pair)
            assert proven
            assert share is not None
            assert edge_shown(share)
        elif key in fp.CHANCE_FACTS:
            kind = fp.CHANCE_FACTS[key]
            x = float(value)
            sig = 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))
            p = sig if kind == "logit" else x
            assert proven, (key, value)
            assert edge_shown(p), (key, value)
        else:
            assert fp.fact_allowed(key)


def test_narration_cases_send_only_allowed_facts() -> None:
    """Na przypadkach narracji (dowody wszystkich agentów) każdy fakt w danych modelu jest na
    liście dozwolonych albo identyfikatorem; żadnego zgłoszonego klucza (dziś żaden agent nie
    ma potwierdzonej przewagi)."""
    seen = 0
    for c in cases():
        for item in prepare(c.input()).data["dowody"]:
            for key, value in item.get("fakty", {}).items():
                seen += 1
                assert key not in LEAKS | {"n_up", "k"}, (c.name, item)
                assert isinstance(value, str) or fp.fact_allowed(key), (c.name, key)
    assert seen > 0


def _ts_object_keys(source: str, name: str) -> set[str]:
    """Klucze obiektu `name` z `quant.ts` (klucz: identyfikator przed dwukropkiem)."""
    start = source.index(f"{name}")
    body = source[source.index("= {", start) + 3 :]
    depth, end = 1, 0
    for i, ch in enumerate(body):
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if depth == 0:
            end = i
            break
    lines = [ln.split("//")[0] for ln in body[:end].splitlines()]
    return {m.group(1) for ln in lines if (m := re.match(r"\s*([a-z_0-9]+):", ln))}


def test_allowlist_matches_panel() -> None:
    """Jedna lista dla modelu i panelu: `FAKTY_DOZWOLONE`, `PARY_CZESTOSCI`, `SZANSE_W_FAKTACH`
    i wzory SHAP w `apps/web/lib/quant.ts` (rozmowa 07) są takie same jak w `facts_policy`."""
    source = QUANT_TS.read_text(encoding="utf-8")
    assert _ts_object_keys(source, "FAKTY_DOZWOLONE: Readonly") == set(fp.FACTS_ALLOWED)
    assert _ts_object_keys(source, "SZANSE_W_FAKTACH") == set(fp.CHANCE_FACTS)
    kinds = dict(re.findall(r"^\s*([a-z_]+): \"(szansa|logit)\",", source, re.MULTILINE))
    assert {k: {"szansa": "chance", "logit": "logit"}[v] for k, v in kinds.items()} == dict(
        fp.CHANCE_FACTS
    )
    pairs_block = source[source.index("PARY_CZESTOSCI") :]
    pairs_block = pairs_block[: pairs_block.index("};")]
    ts_pairs: dict[str, list[tuple[str, str]]] = {}
    agent = ""
    for raw in pairs_block.splitlines():
        ln = raw.split("//")[0]
        if m := re.match(r"\s*([a-z_0-9]+): \[", ln):
            agent = m.group(1)
            ts_pairs.setdefault(agent, [])
        for num, den in re.findall(r'licznik: "([a-z_]+)", proba: "([a-z_]+)"', ln):
            ts_pairs[agent].append((num, den))
    assert {a: tuple(p) for a, p in ts_pairs.items()} == dict(fp.FREQ_PAIRS)
    ts_patterns = set(re.findall(r"wzor: /(\^shap_[^/]+\$)/", source))
    assert ts_patterns == {p.pattern for p in fp.FACTS_ALLOWED_PATTERNS}
    # reguła tekstów (N2 w panelu): liczba dziesiętna albo procent w tekście faktu
    text_rule = re.search(r"const LICZBA_W_TEKSCIE = /(.+)/;", source)
    assert text_rule is not None
    assert text_rule.group(1) == fp.NUMBER_IN_TEXT.pattern
