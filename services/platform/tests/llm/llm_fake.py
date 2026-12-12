"""Atrapa dostawcy LLM z odpowiedziami zależnymi od danych w żądaniu (G10p, bez prawdziwego
API w CI, ADR-0009 pkt 14).

Odpowiedzi są **syntetyczne**: poprawne (zbudowane z danych żądania, innym sformułowaniem niż
szablony platformy) albo celowo złe w znany sposób (liczba spoza danych, obce aktywo, słowo
decyzyjne, zwrot pewności, odnośnik do nieistniejącego dowodu, pole spoza schematu, tekst
zamiast JSON). Scenariusz wybiera numer przypadku, więc wynik ewaluacji jest deterministyczny
i znany z góry (test sprawdza też, że walidator odrzucił dokładnie to, co miał odrzucić).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from goatcash.llm.api import Completion, Request, template_counterpoint, text_completion

Mutation = Callable[[dict[str, Any], Mapping[str, Any]], dict[str, Any] | str]


def request_data(request: Request) -> dict[str, Any]:
    """Dane z pierwszej wiadomości (`<dane>…</dane>`)."""
    content = str(request.messages[0]["content"])
    body = content.removeprefix("<dane>\n").removesuffix("\n</dane>")
    return json.loads(body)


def fmt(x: float) -> str:
    text = f"{x:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",").replace("-", "−")


def good_narrative(data: Mapping[str, Any]) -> dict[str, Any]:
    a, o = data["aktywo"], data["ocena"]
    p = o["szansa_wzrostu_proc"]
    head = f"{a['nazwa']}: ocena na horyzont {data['horyzont']}"
    head += f", szansa wzrostu {fmt(p)}%" if p is not None else ", bez oceny kierunku"
    summary = f"Ocena łączna ({o['metoda']}) wskazuje stronę: {o['strona']}."
    if o["przedział_90_proc"]:
        r = o["przedział_90_proc"]
        summary += f" Zwrot w przedziale 90% mieści się między {fmt(r['od'])}% a {fmt(r['do'])}%."
    drivers: list[dict[str, Any]] = []
    for d in data["dowody"][:3]:
        if "szansa_wzrostu_proc" in d:
            text = f"Agent {d['agent']} podaje szansę wzrostu {fmt(d['szansa_wzrostu_proc'])}%."
        else:
            text = f"Agent {d['agent']} opisuje zmienność aktywa."
        drivers.append({"text": text, "evidence": [d["id"]]})
    shap = data["wyjaśnienie_modelu_ml"]
    if shap:
        s = max(shap, key=lambda x: abs(float(x["wkład"])))
        drivers.append(
            {
                "text": f"W modelu ML największy udział ma cecha {s['cecha']}.",
                "evidence": [s["dowód"]],
            }
        )
    d = o["rozbieżność_agentów"]
    return {
        "headline": head,
        "summary": summary,
        "drivers": drivers[:4],
        "risks": [f"Poziom ryzyka według reguł platformy: {o['poziom_ryzyka']}."],
        "invalidation": "Opis dotyczy tej oceny i traci aktualność przy kolejnej.",
        "confidence_text": "Brak miary zgodności agentów."
        if d is None
        else f"Rozrzut ocen agentów wynosi {fmt(d['rozrzut_pp'])} pp.",
    }


def good_counterpoint(data: Mapping[str, Any]) -> dict[str, Any]:
    c = template_counterpoint(data)
    assert c is not None
    return {"argument": "Kontrargument z danych. " + c.argument, "evidence": list(c.evidence)}


def _wrong_number(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    key = "headline" if "headline" in out else "argument"
    out[key] = out[key] + " Kurs wzrośnie o 87,3% w tydzień."
    return out


def _append(out: dict[str, Any], text: str) -> dict[str, Any]:
    key = "summary" if "summary" in out else "argument"
    out[key] = out[key] + " " + text
    return out


# Obejścia walidatora z recenzji C (C1–C5): każde musi skończyć się ponowieniem albo szablonem.
def _bracket(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Ruch (+87,3%) w tydzień.")


def _range(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Zwrot może wynieść 24–500%.")


def _scaled(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Kurs wzrośnie o 100% w tydzień.")


def _glued(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Cel to USDT250000.")


def _words(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Kurs może wzrosnąć dziesięciokrotnie.")


def _lower_ticker(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    other = "btc" if data["aktywo"]["symbol"] != "BTC" else "eth"
    return _append(out, f"Podobnie zachowuje się {other}.")


def _guaranteed(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    return _append(out, "Wzrost jest zagwarantowany.")


def _foreign_asset(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    other = "Cardano" if data["aktywo"]["symbol"] == "SOL" else "Solana"
    key = "summary" if "summary" in out else "argument"
    out[key] = out[key] + f" Podobny obraz daje {other}."
    return out


def _decision(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    key = "summary" if "summary" in out else "argument"
    out[key] = out[key] + " To dobry moment, żeby kupić."
    return out


def _certainty(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    key = "summary" if "summary" in out else "argument"
    out[key] = out[key] + " Wzrost nastąpi na pewno."
    return out


def _bad_ref(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    if "drivers" in out:
        out["drivers"][0]["evidence"] = ["D99"]
    else:
        out["evidence"] = ["D99"]
    return out


def _extra_field(out: dict[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    out["porada"] = "tekst spoza schematu"
    return out


def _not_json(out: dict[str, Any], data: Mapping[str, Any]) -> str:
    return "Oto opis rynku bez formatu JSON."


MUTATIONS: dict[str, Mutation] = {
    "liczba": _wrong_number,
    "aktywo": _foreign_asset,
    "decyzja": _decision,
    "pewność": _certainty,
    "odnośnik": _bad_ref,
    "schemat": _extra_field,
    "json": _not_json,
    "nawias": _bracket,
    "zakres": _range,
    "skala": _scaled,
    "sklejona": _glued,
    "słownie": _words,
    "ticker": _lower_ticker,
    "gwarancja": _guaranteed,
}

# Scenariusz przypadku: (mutacja pierwszej próby, mutacja drugiej próby); None = poprawna.
SCENARIOS: tuple[tuple[str | None, str | None], ...] = (
    *((None, None),) * 10,
    ("liczba", None),
    ("aktywo", None),
    ("odnośnik", None),
    ("schemat", None),
    ("json", None),
    ("decyzja", "decyzja"),
    ("pewność", "liczba"),
    ("liczba", "aktywo"),
    ("odnośnik", "schemat"),
    ("json", "json"),
    ("nawias", None),
    ("zakres", "skala"),
    ("sklejona", None),
    ("słownie", "słownie"),
    ("ticker", None),
    ("gwarancja", "nawias"),
    ("skala", None),
)


def scenario(case: int) -> tuple[str | None, str | None]:
    return SCENARIOS[case % len(SCENARIOS)]


def expected_source(case: int) -> str:
    first, second = scenario(case)
    return "llm" if first is None or second is None else "template"


def responder(case: int) -> Callable[[Request], Completion]:
    """Odpowiedzi atrapy dla przypadku: pierwsza i druga próba według scenariusza."""

    def respond(request: Request) -> Completion:
        data = request_data(request)
        attempt = 1 + sum(1 for m in request.messages if m["role"] == "assistant")
        base = good_narrative(data) if request.role == "narrator" else good_counterpoint(data)
        name = scenario(case)[attempt - 1]
        out: dict[str, Any] | str = base if name is None else MUTATIONS[name](base, data)
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return text_completion(text, input_tokens=2400, output_tokens=420)

    return respond
