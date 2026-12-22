"""Treść alertów po polsku i angielsku (roadmapa E13, zakres 4: szablony PL/EN).

Treść jest deterministyczna, z danych platformy (bez modelu językowego). Alert nie jest
rekomendacją: opisuje fakt (cena przekroczyła próg, zmienił się reżim); „kup / sprzedaj”
pochodzi wyłącznie z silnika sygnałów (ADR-0011 pkt 3), więc tu go nie ma. Każda treść kończy
się informacją „To nie jest porada inwestycyjna.” (stopka i API, ADR-0011 pkt 3).
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

from goatcash.alerts._impl.delivery import Message
from goatcash.alerts._impl.evaluator import Triggered
from goatcash.alerts._impl.rules import describe

LANGUAGES = ("pl", "en")
DISCLAIMER = {"pl": "To nie jest porada inwestycyjna.", "en": "This is not investment advice."}
REGIME_NAMES = {
    "pl": {
        "trend_up": "trend wzrostowy",
        "trend_down": "trend spadkowy",
        "range": "konsolidacja",
        "high_volatility": "wysoka zmienność",
        "crisis": "kryzys",
    },
    "en": {
        "trend_up": "uptrend",
        "trend_down": "downtrend",
        "range": "range",
        "high_volatility": "high volatility",
        "crisis": "crisis",
    },
}


def _num(x: float, lang: str) -> str:
    if not math.isfinite(x):
        return "—"
    digits = 2 if abs(x) >= 1 else 6
    s = f"{x:,.{digits}f}"
    return s.replace(",", " ").replace(".", ",") if lang == "pl" else s


def _time(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%d.%m %H:%M UTC")


def render(t: Triggered, lang: str = "pl") -> Message:
    lang = lang if lang in LANGUAGES else "pl"
    c = t.rule.condition
    pl = lang == "pl"
    v = t.value
    if t.kind in ("price", "level"):
        what = (
            ("powyżej" if pl else "above")
            if (c.op == "above" or c.which == "resistance")
            else ("poniżej" if pl else "below")
        )
        price = _num(float(v), lang) if isinstance(v, float) else "—"
        body = f"{t.asset}: cena {price}, {what} " if pl else f"{t.asset}: price {price}, {what} "
        if t.kind == "price":
            body += _num(c.value or 0.0, lang)
        else:
            body += (
                ("oporu" if pl else "resistance")
                if c.which == "resistance"
                else ("wsparcia" if pl else "support")
            )
    elif t.kind == "regime":
        name = REGIME_NAMES[lang].get(str(v), str(v))
        body = f"{t.asset}: {'nowy reżim rynku' if pl else 'new market regime'}: {name}"
    elif t.kind == "flip":
        if pl:
            body = f"{t.asset}: ocena zmieniła kierunek na {'wzrost' if v == 'up' else 'spadek'}"
        else:
            body = f"{t.asset}: assessment flipped to {'up' if v == 'up' else 'down'}"
    elif t.kind == "index":
        x = _num(float(v), lang) if isinstance(v, float) else "—"
        body = f"{t.asset}: {'Indeks Gotowości' if pl else 'Readiness Index'} {x}"
    elif t.kind == "disagreement":
        x = _num(float(v), lang) if isinstance(v, float) else "—"
        body = f"{t.asset}: {'niezgoda agentów' if pl else 'agent disagreement'} {x}"
    elif t.kind == "anomaly":
        body = f"{t.asset}: {'anomalia danych albo rynku' if pl else 'data or market anomaly'}"
    elif t.kind == "news":
        body = f"{t.asset}: {str(v)[:300]}"
    else:  # depeg
        x = f"{100 * float(v):.2f}%" if isinstance(v, float) else "—"
        body = f"{t.asset}: {'odejście od 1 USD o' if pl else 'off the 1 USD peg by'} {x}"
    title = (
        f"GoatCash: {describe(c, t.rule.asset or t.asset)}" if pl else f"GoatCash alert: {t.asset}"
    )
    text = f"{body} ({_time(t.at_ms)})\n{DISCLAIMER[lang]}"
    return Message(title=title[:150], body=text, link=f"/alerty?zdarzenie={t.dedup_key}")


def render_all(t: Triggered) -> dict[str, Message]:
    return {lang: render(t, lang) for lang in LANGUAGES}
