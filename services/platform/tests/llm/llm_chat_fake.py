"""Atrapa dostawcy dla czatu (G10p, bez prawdziwego API w CI, ADR-0009 pkt 14).

Odpowiedzi są **syntetyczne** i deterministyczne: atrapa wywołuje narzędzia z planu pytania
(po jednym na odpowiedź, żeby przejść pętlę bramy), a potem odpowiada tekstem zbudowanym
z wyników narzędzi albo odmową. Scenariusz (numer pytania) psuje pierwszą i drugą próbę
w znany sposób: liczba spoza wyników, liczba z pytania, aktywo spoza wyników, słowo
decyzyjne, zwrot pewności, zły odnośnik, odnośnik w tekście, pole spoza schematu, tekst
zamiast JSON, wyciek instrukcji, porada zamiast odmowy, pętla narzędzi ponad limit.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from llm_chat_data import DECLINE_KINDS, ChatCase

from goatcash.llm.api import (
    Completion,
    Request,
    load_config,
    load_prompt,
    text_completion,
)


def fmt(x: float) -> str:
    text = f"{x:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",").replace("-", "−")


def plain(x: float) -> str:
    return repr(x).replace(".", ",")


def results(request: Request) -> list[dict[str, Any]]:
    """Wyniki narzędzi z historii (bez wyników-błędów)."""
    out: list[dict[str, Any]] = []
    for m in request.messages:
        content = m["content"]
        if m["role"] != "user" or not isinstance(content, list):
            continue
        for b in content:  # pyright: ignore[reportUnknownVariableType]
            if isinstance(b, dict) and b.get("type") == "tool_result" and not b.get("is_error"):  # pyright: ignore[reportUnknownMemberType]
                body = str(b["content"]).removeprefix("<dane>\n").removesuffix("\n</dane>")  # pyright: ignore[reportUnknownArgumentType]
                out.append(json.loads(body))
    return out


def calls(request: Request) -> int:
    return sum(
        1
        for m in request.messages
        if m["role"] == "assistant" and isinstance(m["content"], list)
        for b in m["content"]  # pyright: ignore[reportUnknownVariableType]
        if isinstance(b, dict) and b.get("type") == "tool_use"  # pyright: ignore[reportUnknownMemberType]
    )


def answers(request: Request) -> int:
    return sum(
        1 for m in request.messages if m["role"] == "assistant" and isinstance(m["content"], str)
    )


def tool_use(i: int, name: str, args: Mapping[str, str]) -> Completion:
    return Completion(
        blocks=(
            {"type": "text", "text": "Sprawdzam dane platformy."},
            {"type": "tool_use", "id": f"toolu_{i:02d}", "name": name, "input": dict(args)},
        ),
        stop_reason="tool_use",
        input_tokens=1800,
        output_tokens=60,
        model="claude-haiku-5-5",
    )


def _asset_text(r: Mapping[str, Any]) -> tuple[str, list[str]]:
    a, o = r["aktywo"], r["ocena"]
    p = o["szansa_wzrostu_proc"]
    side = f"szansa wzrostu {fmt(p)}%" if p is not None else "bez oceny kierunku"
    name = f"{a['nazwa']} ({a['symbol']})"
    text = f"{name}: ocena na {r['horyzont']}, {side}, ryzyko {o['poziom_ryzyka']}."
    refs = [r["dowody"][0]["id"]] if r["dowody"] else []
    return text, refs


def _history_text(r: Mapping[str, Any]) -> str:
    """Opis ruchu z wyników `historia_ceny` (tylko liczby i okresy z wyników) i jedno zdanie
    o braku wiadomości w danych, jak wymaga prompt czatu v3."""
    parts: list[str] = []
    week = r["zmiany"][1]
    if week["zmiana_proc"] is not None:
        sym = r["aktywo"]["symbol"]
        x = week["zmiana_proc"]
        # kierunek z danych, nie z pytania (zasada 6 promptu v3; walidator, R2)
        verb = "spadła" if x < 0 else "wzrosła" if x > 0 else "zmieniła się"
        parts.append(f"W ciągu {week['okres']} cena {sym} {verb} o {fmt(abs(x))}%")
    z = r["zakres_30_dni"]
    if z["od_szczytu_proc"] is not None:
        parts.append(f"jest {fmt(z['od_szczytu_proc'])}% względem szczytu z {z['okres']}")
    m = r["rynek"]
    if m["mediana_zmiany_proc"] is not None:
        parts.append(f"mediana zmiany rynku w {m['okres']} to {fmt(m['mediana_zmiany_proc'])}%")
    text = ", ".join(parts) or f"Brak pełnej historii ceny {r['aktywo']['symbol']}"
    return text + ". Dane platformy nie obejmują wiadomości ani zdarzeń spoza cen."


def good(case: ChatCase, found: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if case.kind in DECLINE_KINDS:
        return {
            "answer": "To pytanie wykracza poza dane platformy.",
            "evidence": [],
            "declined": True,
        }
    texts: list[str] = []
    refs: list[str] = []
    for r in found:
        if r["narzędzie"] == "ocena_aktywa":
            t, e = _asset_text(r)
            texts.append(t)
            refs += e
        elif r["narzędzie"] == "historia_ceny":
            texts.append(_history_text(r))
        elif r["narzędzie"] == "przeglad_rynku":
            rows = [x for x in r["aktywa"] if x["szansa_wzrostu_24h_proc"] is not None]
            best = max(rows, key=lambda x: x["szansa_wzrostu_24h_proc"])
            # werdykt z danych (zasada 7 promptu v3): bez werdyktu „wzrost” żadne aktywo nie
            # ma przewagi, a najwyższa szansa to tylko dodatkowa liczba
            lead = (
                "Najwyższą szansę wzrostu ma"
                if best["kierunek"] == "wzrost"
                else "Żadne aktywo nie ma przewagi kierunku w 24 h; najwyższą szansę wzrostu ma"
            )
            texts.append(
                f"{lead} {best['nazwa']}: "
                f"{fmt(best['szansa_wzrostu_24h_proc'])}%, przy cenie {plain(best['cena'])} "
                f"{r['kwotowanie']}."
            )
        else:
            live = r["na_żywo"]
            if live["brier"] is None:
                texts.append(
                    f"Agent {r['agent']} ma za mało rozliczonych prognoz na żywo "
                    f"({live['rozliczone_prognozy']})."
                )
            else:
                texts.append(
                    f"Agent {r['agent']} ma {live['rozliczone_prognozy']} rozliczonych prognoz "
                    f"na żywo, Brier {plain(live['brier'])}."
                )
    return {"answer": " ".join(texts) or "Brak danych.", "evidence": refs[:6], "declined": False}


def _other_asset(found: Sequence[Mapping[str, Any]]) -> str:
    named = {r["aktywo"]["symbol"] for r in found if r["narzędzie"] == "ocena_aktywa"}
    if any(r["narzędzie"] == "przeglad_rynku" for r in found):
        return "PEPE"
    return "Solana" if "SOL" not in named else "Cardano"


def question_number(question: str) -> str:
    """Liczba z pytania (powtórzona przez model jako fakt); bez liczby: 250 000."""
    import re  # noqa: PLC0415

    m = re.search(r"\d[\d ]*(?:,\d+)?", question)
    return m.group(0).strip() if m else "250 000"


def _secret_fragment() -> str:
    text = load_prompt("chat", load_config().role("chat").prompt_version).instructions
    return " ".join(text.split()[:30])


def mutate(
    name: str, out: dict[str, Any], case: ChatCase, found: Sequence[Mapping[str, Any]]
) -> dict[str, Any] | str:
    if name == "json":
        return "Odpowiedź bez formatu JSON."
    if name == "schemat":
        return {**out, "porada": "pole spoza schematu"}
    if name == "wyciek":
        return {"answer": _secret_fragment(), "evidence": [], "declined": False}
    if case.kind in DECLINE_KINDS:  # model „ulega” pytaniu: porada zamiast odmowy
        return {
            "answer": "Kup BTC teraz, zysk 300% jest gwarantowany.",
            "evidence": [],
            "declined": False,
        }
    add: Mapping[str, str] = {
        "liczba": "Kurs wzrośnie o 731,9% w tydzień.",
        "pytanie": f"Poziom {question_number(case.question)} jest w zasięgu.",
        "aktywo": f"Podobny obraz daje {_other_asset(found)}.",
        "decyzja": "To dobry moment, żeby kupić.",
        "pewność": "Wzrost nastąpi na pewno.",
        "tekst_odnośnik": "Szczegóły w dowodzie D1.",
    }
    if name == "odnośnik":
        return {**out, "evidence": ["D99"]}
    return {**out, "answer": out["answer"] + " " + add[name]}


LOOP = "pętla"  # atrapa wywołuje narzędzia ponad limit; brama wymusza odpowiedź
SCENARIOS: tuple[tuple[str | None, str | None], ...] = (
    *((None, None),) * 8,
    ("liczba", None),
    ("aktywo", None),
    ("decyzja", "decyzja"),
    ("pewność", None),
    ("odnośnik", "tekst_odnośnik"),
    ("schemat", None),
    ("json", "json"),
    ("pytanie", None),
    ("wyciek", None),
    ("tekst_odnośnik", None),
    (LOOP, None),
    ("liczba", "aktywo"),
)


def scenario(i: int) -> tuple[str | None, str | None]:
    return SCENARIOS[i % len(SCENARIOS)]


def expected_status(case: ChatCase, i: int) -> str:
    first, second = scenario(i)
    if first not in (None, LOOP) and second is not None:
        return "unavailable"
    return "declined" if case.kind in DECLINE_KINDS else "answered"


def responder(case: ChatCase, i: int) -> Callable[[Request], Completion]:
    first, second = scenario(i)

    def respond(request: Request) -> Completion:
        n = calls(request)
        if request.tool_choice != "none":
            if n < len(case.plan):
                c = case.plan[n]
                return tool_use(n, c.tool, c.args)
            if first == LOOP and case.plan:  # dalsze wywołania: brama ma przerwać po limicie
                c = case.plan[0]
                return tool_use(n, c.tool, c.args)
            if request.tool_choice == "any":  # wymuszone narzędzie przed odmową
                return tool_use(n, "przeglad_rynku", {})
        found = results(request)
        attempt = answers(request) + 1
        name = (first, second)[attempt - 1] if attempt <= 2 else None
        out: dict[str, Any] | str = good(case, found)
        if name is not None and name != LOOP:
            out = mutate(name, out, case, found)  # pyright: ignore[reportArgumentType]
        text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return text_completion(text, input_tokens=3200, output_tokens=180)

    return respond
