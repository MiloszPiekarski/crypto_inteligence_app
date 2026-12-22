"""Narrator i Adwokat diabła (ADR-0009 pkt 6; roadmapa E10 pkt 3).

Wejście to wyłącznie dane platformy: ocena E9 (ładunek `assessment.updated` v2 z bazy),
dowody agentów E7 z tej oceny i top 5 cech SHAP modelu ML (fakty dowodu `ml_forecaster`,
E8). Bez internetu i bez danych użytkownika. `build_data` zamienia je na dane dla modelu
z polskimi kluczami i wartościami w jednostkach, w których tekst je pokaże (procenty
z jednym miejscem po przecinku, kwantyle zwrotu logarytmicznego jako zwrot prosty w %).
Dowody dostają krótkie odnośniki `D1…Dn` (model nie przepisuje identyfikatorów UUID; po
walidacji odnośniki są zamieniane na identyfikatory dowodów).

Wynik modelu przechodzi schemat (`Narrative`, `Counterpoint`, `extra="forbid"`) i walidator
(liczby i aktywa tylko z danych, zakazane sformułowania), a odnośniki muszą wskazywać dowody
z danych. Gdy model nie jest dostępny albo dwa razy poda tekst, którego walidator nie
przepuści, publikowany jest **szablon** (`template_narrative`, `template_counterpoint`):
deterministyczny tekst z tych samych danych, który przechodzi ten sam walidator (test na
wszystkich ocenach wzorcowych G10p).
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Annotated, Any, Literal

import pydantic
from pydantic import Field

from goatcash.agents.api import Evidence
from goatcash.fusion.api import BASELINES as FUSION_BASELINES
from goatcash.fusion.api import (
    DIRECTION_PROVEN,
    Direction,
    Templates,
    direction_verdict,
    edge_shown,
    load_rules,
    load_templates,
)
from goatcash.llm._impl.gateway import Gateway, Outcome
from goatcash.llm._impl.validator import (
    Facts,
    Validator,
    facts_of,
    safe_log,
    stored_problems,
)
from goatcash.ml.api import FACT_PREFIX, TOP_K

log = logging.getLogger("goatcash.llm")

AGENT_LABELS: Mapping[str, str] = {
    "trend": "Trend",
    "risk": "Ryzyko i zmienność",
    "regime": "Reżim",
    "historical": "Historyczny (analogie)",
    "ml_forecaster": "Model ML",
    "baseline_50": "Punkt odniesienia 50%",
    "baseline_freq": "Punkt odniesienia (częstość)",
}
REGIME_LABELS: Mapping[str, str] = {
    "trend_up": "trend wzrostowy",
    "trend_down": "trend spadkowy",
    "range": "ruch boczny",
    "high_volatility": "wysoka zmienność",
    "crisis": "skrajne wahania",
    "unknown": "nieznany",
}
HORIZON_LABELS: Mapping[str, str] = {
    "1h": "1 godzina",
    "4h": "4 godziny",
    "1d": "1 dzień",
    "7d": "7 dni",
}
# Punkty odniesienia z fuzji (jedno źródło prawdy, prośba rozmowy 04 przy #452: nowe punkty
# odniesienia, np. `baseline_persistence`, nie mogą stać się „dowodami” w narracji).
BASELINES = frozenset(FUSION_BASELINES)
SHAP_PREFIX = FACT_PREFIX["direction"]
MAX_DRIVERS = 4

Side = Literal["wzrost", "spadek", "brak przewagi", "brak oceny kierunku"]


def agent_label(name: str) -> str:
    return AGENT_LABELS.get(name, name)


def pct(x: float, places: int = 1) -> float:
    """Ułamek → procent do pokazania (np. 0.5834 → 58.3)."""
    return round(x * 100, places)


def ret_pct(log_return: float) -> float:
    """Zwrot logarytmiczny → zwrot prosty w procentach, 1 miejsce po przecinku."""
    return round((math.exp(log_return) - 1) * 100, 1)


SIDES: frozenset[Side] = frozenset({"wzrost", "spadek"})

VERDICT_LABELS: Mapping[Direction | None, Side] = {
    "up": "wzrost",
    "down": "spadek",
    "no_edge": "brak przewagi",
    None: "brak oceny kierunku",
}


def verdict_of(body: Mapping[str, Any]) -> Side:
    """Werdykt kierunku oceny dla tekstu (decyzja właściciela 09.12.2026): ta sama reguła co
    pole `direction` w API (`fusion.api.direction_verdict`), więc tekst nie pisze o przewadze
    spadku przy ocenie równej częstości wzrostów (DOT 47,6%, staging 09.12.2026)."""
    p = body.get("p_up")
    source = body.get("source_agent")
    return VERDICT_LABELS[
        direction_verdict(
            None if p is None else float(p),
            str(body.get("method")),
            None if source is None else str(source),
            (str(m.get("id", "")) for m in body.get("messages", ())),
        )
    ]


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True)


Text = Annotated[str, Field(min_length=1, max_length=400)]
Ref = Annotated[str, Field(pattern=r"^D[0-9]{1,2}$")]


class Driver(_Model):
    text: Annotated[str, Field(min_length=1, max_length=240)]
    evidence: Annotated[list[Ref], Field(min_length=1, max_length=3)]


class Narrative(_Model):
    """Wyjście Narratora (roadmapa E10 pkt 3)."""

    headline: Annotated[str, Field(min_length=1, max_length=120)]
    summary: Annotated[str, Field(min_length=1, max_length=700)]
    drivers: Annotated[list[Driver], Field(min_length=1, max_length=MAX_DRIVERS)]
    risks: Annotated[list[Text], Field(max_length=3)]
    invalidation: Annotated[str, Field(min_length=1, max_length=300)]
    confidence_text: Annotated[str, Field(min_length=1, max_length=240)]

    def texts(self) -> list[tuple[str, str]]:
        out = [("headline", self.headline), ("summary", self.summary)]
        out += [(f"drivers[{i}]", d.text) for i, d in enumerate(self.drivers)]
        out += [(f"risks[{i}]", r) for i, r in enumerate(self.risks)]
        out += [("invalidation", self.invalidation), ("confidence_text", self.confidence_text)]
        return out

    def refs(self) -> list[str]:
        return [r for d in self.drivers for r in d.evidence]


class Counterpoint(_Model):
    """Wyjście Adwokata diabła: najmocniejszy kontrargument z odwołaniem do dowodów."""

    argument: Annotated[str, Field(min_length=1, max_length=500)]
    evidence: Annotated[list[Ref], Field(min_length=1, max_length=3)]

    def texts(self) -> list[tuple[str, str]]:
        return [("argument", self.argument)]

    def refs(self) -> list[str]:
        return list(self.evidence)


@dataclass(frozen=True, slots=True)
class NarrationInput:
    """Ocena (ładunek v2 z bazy), powody ryzyka z wartościami i dowody tej oceny."""

    body: Mapping[str, Any]
    risk_reasons: Sequence[Mapping[str, Any]]
    evidence: Sequence[Evidence]
    asset_name: str


@dataclass(frozen=True, slots=True)
class Prepared:
    data: dict[str, Any]
    refs: dict[str, str]  # D1 → identyfikator dowodu (UUID)
    facts: Facts


def _interval(q: Mapping[str, float] | None) -> dict[str, float] | None:
    if q is None:
        return None
    return {"od": ret_pct(q["q05"]), "do": ret_pct(q["q95"])}


def _shap(facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for rank in range(1, TOP_K + 1):
        name = facts.get(f"{SHAP_PREFIX}_{rank}_feature")
        contrib = facts.get(f"{SHAP_PREFIX}_{rank}_contrib")
        if not isinstance(name, str) or not isinstance(contrib, int | float):
            continue
        item: dict[str, Any] = {"cecha": name, "wkład": round(float(contrib), 3)}
        value = facts.get(f"{SHAP_PREFIX}_{rank}_value")
        if isinstance(value, int | float) and not isinstance(value, bool):
            item["wartość_cechy"] = round(float(value), 4)
        out.append(item)
    return out


CHANCE_FACT_PREFIXES = ("p_up_state_", "prob_")
# Audyt 19.12.2026 (C3, decyzja S46): szansa wzrostu agenta trafia do modelu językowego
# i szablonu tylko dla agentów z `fusion.api.DIRECTION_PROVEN` (dziś żaden): „Historyczny:
# szansa wzrostu 36,5%” od agenta gorszego od częstości wprowadzał w błąd.
_IDENT = re.compile(r"^[a-z][a-z0-9_.-]{0,39}$")


def up_share(facts: Mapping[str, Any]) -> float | None:
    """Częstość wzrostów z faktów agenta (Historyczny: `n_up` z `k` analogii, częstość:
    `n_up` z `n_windows` okien), z poprawką Laplace'a jak `p_up` agenta; None bez liczników."""
    n_up = facts.get("n_up")
    total = facts.get("k", facts.get("n_windows"))
    if not isinstance(n_up, int) or not isinstance(total, int) or total <= 0:
        return None
    return (n_up + 1) / (total + 2)


def _up_share_shown(facts: Mapping[str, Any]) -> bool:
    """`n_up` tylko przy częstości z przewagą; bez dającej się policzyć częstości (inny typ,
    brak `k` i `n_windows`) ukryty, w razie wątpliwości nie pokazujemy (recenzja S24, D2)."""
    share = up_share(facts)
    return share is not None and edge_shown(share)


def _plain_facts(facts: Mapping[str, Any], proven: bool = False) -> dict[str, Any]:
    """Fakty dowodu bez kluczy SHAP (osobna sekcja), liczby zaokrąglone do 4 miejsc.

    Tekst faktu trafia do danych tylko jako identyfikator (`[a-z][a-z0-9_.-]*`, np. nazwa
    metody): dowolny tekst mógłby nieść polecenie dla modelu albo liczby, które walidator
    uznałby za „liczby z danych” (test wstrzykiwania G10p)."""
    out: dict[str, Any] = {}
    # recenzja S26, W3: `n_up` z `k` to ta sama informacja co szansa wzrostu agenta, więc
    # tylko dla agenta z potwierdzoną przewagą (`proven`, `DIRECTION_PROVEN`) i od 60%
    hidden_up = not (proven and _up_share_shown(facts))
    for key, value in facts.items():
        if key.startswith(("shap_", "probe")):
            continue
        # audyt 14.12.2026, W3: liczba wzrostów wśród analogii albo okien 24 h to ukryta
        # częstość (n_up / k); bliżej 50% model jej nie dostaje (tylko liczebność próby)
        if key == "n_up" and hidden_up:
            continue
        # audyt 19.12.2026 (C2, C3): szansa stanu rynku (filtr HMM) i szansa wzrostu w stanie
        # nie mają sprawdzonej trafności, więc model nie dostaje ich wcale (wcześniej: od 60%,
        # decyzja S21); panel pokazuje stan rynku bez liczby
        if key.startswith(CHANCE_FACT_PREFIXES):
            continue
        if isinstance(value, float):
            out[key] = round(value, 4)
        elif (isinstance(value, int) and not isinstance(value, bool)) or (
            isinstance(value, str) and _IDENT.match(value)
        ):
            out[key] = value
    return out


@cache
def _templates() -> Templates:
    return load_templates(r.code for r in load_rules().rules)


def build_data(inp: NarrationInput, start: int = 1) -> tuple[dict[str, Any], dict[str, str]]:
    """Dane dla modelu (bez identyfikatorów UUID) i mapa odnośników `D<n>` → dowód
    (numeracja od `start`: czat łączy wyniki kilku wywołań narzędzi)."""
    b = inp.body
    p_up = b.get("p_up")
    p = None if p_up is None else float(p_up)
    q = b.get("quantiles")
    disagreement = b.get("disagreement")
    allowed = {str(x) for x in b.get("evidence_ids", ())}
    evidence = sorted(
        (
            e
            for e in inp.evidence
            if str(e.evidence_id) in allowed and e.agent.name not in BASELINES
        ),
        key=lambda e: e.agent.name,
    )
    refs: dict[str, str] = {}
    dowody: list[dict[str, Any]] = []
    shap: list[dict[str, Any]] = []
    for i, e in enumerate(evidence, start=start):
        ref = f"D{i}"
        refs[ref] = str(e.evidence_id)
        item: dict[str, Any] = {"id": ref, "agent": agent_label(e.agent.name)}
        # decyzja S21 (ADR-0011 pkt 2): liczba szansy tylko od 60% w którąś stronę; bliżej
        # 50% agent nie ma przewagi i model językowy nie dostaje liczby do zacytowania
        if e.p_up is not None and e.agent.name in DIRECTION_PROVEN and edge_shown(e.p_up):
            item["szansa_wzrostu_proc"] = pct(e.p_up)
        elif e.p_up is not None:
            # agent ma ocenę kierunku, ale poniżej progu albo bez potwierdzonej przewagi:
            # „bez przewagi”, nie „bez oceny” (recenzja S21, D4; audyt 19.12.2026, C3); klucz
            # spoza `VERDICT_KEYS`, bo to nie werdykt platformy
            item["ocena_kierunku"] = "bez przewagi"
        if e.quantiles is not None:
            item["przedział_90_proc"] = _interval(e.quantiles.model_dump())
        if e.regime_view is not None:
            item["reżim"] = REGIME_LABELS.get(e.regime_view, e.regime_view)
        facts = _plain_facts(e.facts, proven=e.agent.name in DIRECTION_PROVEN)
        if facts:
            item["fakty"] = facts
        dowody.append(item)
        if e.agent.name == "ml_forecaster":
            shap = [{**s, "dowód": ref} for s in _shap(e.facts)]
    side = verdict_of(b)
    ocena: dict[str, Any] = {
        "metoda": "fuzja agentów"
        if b.get("method") == "fusion"
        else f"reguła awaryjna: {agent_label(str(b.get('source_agent')))}",
        "strona": side,
        # decyzja S21: liczba tylko przy stronie (wzrost/spadek), czyli od 60% i z przewagą
        "szansa_wzrostu_proc": pct(p) if p is not None and side in SIDES else None,
        "mediana_zwrotu_proc": None if q is None else ret_pct(float(q["q50"])),
        "przedział_90_proc": _interval(q),
        "poziom_ufności_przedziałów_proc": 90,
        "reżim": REGIME_LABELS.get(str(b.get("regime")), None) if b.get("regime") else None,
        "poziom_ryzyka": b.get("risk_level"),
        "powody_ryzyka": [
            {
                k2: r[k]
                for k, k2 in (("code", "kod"), ("value", "wartość"), ("threshold", "próg"))
                if r.get(k) is not None
            }
            for r in inp.risk_reasons
        ],
        "rozbieżność_agentów": None
        if not disagreement
        else {
            "liczba_agentów": disagreement["n"],
            "rozrzut_pp": round(float(disagreement["spread"]) * 100, 1),
        },
        "brakujący_agenci": [agent_label(str(a)) for a in b.get("missing_agents", ())],
    }
    data: dict[str, Any] = {
        "aktywo": {"symbol": b["asset"], "nazwa": inp.asset_name, "kwotowanie": b["quote"]},
        "horyzont": HORIZON_LABELS.get(str(b["horizon"]), str(b["horizon"])),
        "ocena": ocena,
        # tylko komunikaty zgodne z bieżącymi szablonami (jak API, `http_api.assessment`):
        # ocena zapisana przed decyzją S21 ma komunikat z liczbą ~50% (recenzja S21, D1)
        "komunikaty": [
            str(m["text"])
            for m in b.get("messages", ())
            if _templates().conforms(str(m.get("id")), str(m.get("kind")), str(m.get("text")))
        ],
        "dowody": dowody,
        "wyjaśnienie_modelu_ml": shap,
    }
    return data, refs


def prepare(inp: NarrationInput) -> Prepared:
    data, refs = build_data(inp)
    assets = frozenset({str(inp.body["asset"]), str(inp.body["quote"])})
    return Prepared(data, refs, facts_of(data, assets, refs))


_REF_IN_TEXT = re.compile(r"\bD[0-9]{1,3}\b")


def check_refs(refs: Sequence[str], facts: Facts) -> list[str]:
    return [f"odnośnik spoza danych: {r}" for r in refs if r not in facts.refs]


def refs_in_text(texts: Sequence[tuple[str, str]]) -> list[str]:
    """Odnośnik `D<n>` w tekście (użytkownik widzi łącza do dowodów, nie skróty `D<n>`)."""
    return [
        f"{path}: odnośnik w tekście: {m}" for path, t in texts for m in _REF_IN_TEXT.findall(t)
    ]


def checker(
    validator: Validator, facts: Facts, refs: Mapping[str, str] | None = None
) -> Callable[[Narrative | Counterpoint], list[str]]:
    """Kontrola tekstu modelu przed zapisem. Z `refs` (odnośnik → id dowodu) ostatni krok to
    ta sama kontrola, którą API robi przy odczycie (`stored_problems` na treści po zamianie
    odnośników), więc zapisany tekst zawsze da się pokazać."""

    def check(value: Narrative | Counterpoint) -> list[str]:
        texts = value.texts()
        found = (
            validator.all_problems(texts, facts)
            + check_refs(value.refs(), facts)
            + refs_in_text(texts)
        )
        if found or refs is None:
            return found
        return stored_problems(validator, _publish(value, refs), facts.assets, refs.values())

    return check


# Szablony (ADR-0009 pkt 5 i 12): ten sam walidator co tekst modelu.


def _driver_rank(item: Mapping[str, Any]) -> float:
    p = item.get("szansa_wzrostu_proc")
    return -abs(float(p) - 50) if isinstance(p, int | float) else 0.0


def _driver_text(item: Mapping[str, Any]) -> str:
    parts: list[str] = []
    if "szansa_wzrostu_proc" in item:
        parts.append(f"szansa wzrostu {_num(item['szansa_wzrostu_proc'])}%")
    if "reżim" in item:
        parts.append(f"reżim: {item['reżim']}")
    if item.get("przedział_90_proc"):
        r = item["przedział_90_proc"]
        parts.append(f"przedział 90% zwrotu od {_num(r['od'])}% do {_num(r['do'])}%")
    if item.get("ocena_kierunku") == "bez przewagi":
        parts.insert(0, "kierunek bez przewagi")
    body = ", ".join(parts) if parts else "dowód bez oceny kierunku"
    return f"{item['agent']}: {body}."


def _num(x: float) -> str:
    """Liczba po polsku (przecinek dziesiętny), bez zbędnego zera."""
    text = f"{x:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",").replace("-", "−")


def template_narrative(data: Mapping[str, Any]) -> Narrative | None:
    """Deterministyczna narracja z danych (bez modelu); None, gdy ocena nie ma dowodów."""
    items = sorted(data["dowody"], key=_driver_rank)
    if not items:
        return None
    a = data["aktywo"]
    o = data["ocena"]
    p = o["szansa_wzrostu_proc"]
    name = a["symbol"] if a["nazwa"] == a["symbol"] else f"{a['nazwa']} ({a['symbol']})"
    r90 = o["przedział_90_proc"]
    span = "" if not r90 else f", zakres 24 h od {_num(r90['od'])}% do {_num(r90['do'])}%"
    if o["strona"] == "brak przewagi":
        headline = f"{name}: kierunek bez przewagi{span}, ryzyko {o['poziom_ryzyka']}"
    elif p is None:
        headline = f"{name}: brak oceny kierunku, ryzyko {o['poziom_ryzyka']}"
    else:
        side = "wzrostu" if o["strona"] == "wzrost" else "spadku"
        headline = (
            f"{name}: przewaga {side} (szansa wzrostu {_num(p)}%), ryzyko {o['poziom_ryzyka']}"
        )
    summary = [f"Ocena na horyzont {data['horyzont']}, metoda: {o['metoda']}."]
    if o["przedział_90_proc"]:
        r = o["przedział_90_proc"]
        summary.append(f"Przedział 90% zwrotu: od {_num(r['od'])}% do {_num(r['do'])}%.")
    for m in data["komunikaty"]:
        if sum(len(x) + 1 for x in summary) + len(str(m)) > 700:  # noqa: PLR2004
            break
        summary.append(str(m))
    drivers = [Driver(text=_driver_text(i), evidence=[i["id"]]) for i in items[:MAX_DRIVERS]]
    risks = [f"Poziom ryzyka: {o['poziom_ryzyka']}."]
    if o["brakujący_agenci"]:
        risks.append("Ocena bez agentów: " + ", ".join(o["brakujący_agenci"]) + ".")
    d = o["rozbieżność_agentów"]
    confidence = (
        "Brak miary rozbieżności agentów."
        if d is None
        else f"Rozrzut ocen agentów: {_num(d['rozrzut_pp'])} pp."
    )
    return Narrative(
        headline=headline,
        summary=" ".join(summary),
        drivers=drivers,
        risks=risks,
        invalidation="Opis traci aktualność przy następnej ocenie albo zmianie poziomu ryzyka.",
        confidence_text=confidence,
    )


def template_counterpoint(data: Mapping[str, Any]) -> Counterpoint | None:
    """Najmocniejszy kontrargument z danych: agent po przeciwnej stronie oceny łącznej,
    a bez niego dolny (przy ocenie wzrostu) albo górny koniec przedziału 90%."""
    items = list(data["dowody"])
    if not items:
        return None
    o = data["ocena"]
    side = o["strona"]
    directional = [i for i in items if isinstance(i.get("szansa_wzrostu_proc"), int | float)]
    opposite = [
        i
        for i in directional
        if (side == "wzrost" and i["szansa_wzrostu_proc"] < 50)  # noqa: PLR2004
        or (side == "spadek" and i["szansa_wzrostu_proc"] > 50)  # noqa: PLR2004
    ]
    if opposite:
        best = max(opposite, key=lambda i: abs(float(i["szansa_wzrostu_proc"]) - 50))
        text = (
            f"{best['agent']} podaje szansę wzrostu {_num(best['szansa_wzrostu_proc'])}%, "
            f"czyli po przeciwnej stronie niż ocena łączna ({side})."
        )
        return Counterpoint(argument=text, evidence=[best["id"]])
    ranged = [i for i in items if i.get("przedział_90_proc")]
    if ranged:
        i = ranged[0]
        r = i["przedział_90_proc"]
        if side in {"wzrost", "spadek"}:
            edge = r["od"] if side == "wzrost" else r["do"]
            text = (
                f"{i['agent']}: przedział 90% zwrotu sięga {_num(edge)}%, więc ruch przeciwny "
                "do oceny łącznej tej skali mieści się w danych."
            )
        else:
            text = (
                f"{i['agent']}: przedział 90% zwrotu sięga od {_num(r['od'])}% do "
                f"{_num(r['do'])}%, więc ruch tej skali w każdą stronę mieści się w danych."
            )
        return Counterpoint(argument=text, evidence=[i["id"]])
    return Counterpoint(
        argument="Dowody nie zawierają kontrargumentu z liczbami; ocena opiera się na "
        "niewielu agentach.",
        evidence=[items[0]["id"]],
    )


Source = Literal["llm", "template"]


@dataclass(frozen=True, slots=True)
class RoleResult:
    """Opublikowany wynik roli: treść z odnośnikami zamienionymi na identyfikatory dowodów."""

    role: str
    source: Source
    body: dict[str, Any]
    prompt: str
    model: str
    cost_micro_usd: int
    reason: str | None


def _publish(value: Narrative | Counterpoint, refs: Mapping[str, str]) -> dict[str, Any]:
    body = value.model_dump()
    if isinstance(value, Narrative):
        for d in body["drivers"]:
            d["evidence"] = [refs[r] for r in d["evidence"]]
    else:
        body["evidence"] = [refs[r] for r in body["evidence"]]
    return body


def _result[M: Narrative | Counterpoint](
    role: str, outcome: Outcome[M], fallback: M | None, prep: Prepared, validator: Validator
) -> RoleResult | None:
    if outcome.value is not None:
        return RoleResult(
            role,
            "llm",
            _publish(outcome.value, prep.refs),
            outcome.prompt,
            outcome.model,
            outcome.cost_micro_usd,
            None,
        )
    if fallback is None:
        return None
    body = _publish(fallback, prep.refs)
    # Szablon też musi przejść kontrolę odczytu w API (recenzja narracji TRX, N2): inaczej
    # narracja zapisana, a niewidoczna. Błąd szablonu = błąd platformy, nie modelu.
    found = stored_problems(validator, body, prep.facts.assets, prep.refs.values())
    if found:
        log.error("szablon %s nie przeszedł kontroli odczytu: %s", role, safe_log("; ".join(found)))
        return None
    return RoleResult(
        role,
        "template",
        body,
        outcome.prompt,
        "szablon",
        outcome.cost_micro_usd,
        outcome.reason,
    )


@dataclass
class Narrator:
    gateway: Gateway
    validator: Validator

    def narrate(self, inp: NarrationInput) -> tuple[RoleResult | None, RoleResult | None]:
        """Narracja i kontrargument dla oceny (None: ocena bez dowodów, nic do opisania)."""
        prep = prepare(inp)
        if not prep.refs:
            return None, None
        n = self.gateway.structured(
            "narrator", prep.data, Narrative, checker(self.validator, prep.facts, prep.refs)
        )
        c = self.gateway.structured(
            "advocate", prep.data, Counterpoint, checker(self.validator, prep.facts, prep.refs)
        )
        return (
            _result("narrator", n, template_narrative(prep.data), prep, self.validator),
            _result("advocate", c, template_counterpoint(prep.data), prep, self.validator),
        )
