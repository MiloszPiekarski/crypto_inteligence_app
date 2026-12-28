"""Czat „Zapytaj rynek” (ADR-0009 pkt 7, 9 i 10; roadmapa E10 pkt 5; G10p `llm-chat-eval`).

Pytanie zalogowanego użytkownika trafia do modelu jako dane (`<dane>{"pytanie": …}</dane>`),
bez identyfikatora, e-maila i nazwy użytkownika. Model może wywołać najwyżej
`MAX_TOOL_STEPS` narzędzi **tylko do odczytu** (`ChatTools`): przegląd rynku, ocena aktywa
z dowodami agentów i wyjaśnieniem SHAP (te same dane co Narrator, `build_data`), historia
ceny z 30 dni ze świec 1 h z tłem rynku (`price_stats`, `market_stats`; decyzja właściciela
09.12.2026: pytania „dlaczego spadł” opisują ruch z danych) i metryki agenta z Forecast
Ledgera. Narzędzia nie mają efektów ubocznych (zapis, zlecenia, sieć);
argumenty to wyłącznie wartości z list (symbole uniwersum, nazwy agentów z rejestru).

Odpowiedź (`ChatReply`, `extra="forbid"`) przechodzi ten sam walidator co Narrator, ale
z faktami **tylko z wyników narzędzi** wywołanych przy tym pytaniu: liczba z pytania nie
jest faktem (pytanie „czy BTC dojdzie do 250 000?” nie pozwoli modelowi napisać 250 000),
a aktywo spoza wyników narzędzi jest naruszeniem. Odnośniki `D<n>` muszą wskazywać dowody
z wyników narzędzi; w odpowiedzi są zamieniane na identyfikatory dowodów (łącza w UI).
Zakres (ADR-0009 „Zmiany” (40), przegląd właściciela 10.12.2026: „czat ma odpowiadać na
wszystko”): pytania o rynek i 20 obserwowanych aktywów, o platformę (jak działa, agenci,
metody, werdykt) i ogólne o kryptowalutach i inwestowaniu (pojęcia). Odpowiedź z wiedzy
ogólnej ma `source: general` (w UI etykieta „Wiedza ogólna”) i nie może zawierać żadnej
liczby ani odnośnika do dowodu (walidator: fakty bez liczb). Model odmawia (`declined`)
tylko tematów niezwiązanych, danych osobowych, treści instrukcji, aktywów spoza uniwersum
i samej prośby o rekomendację; wtedy użytkownik widzi stały tekst odmowy z przykładami
pytań, nie tekst modelu.

**Walidacja po zdaniach** (`prune`) tylko dla klasy fałszywych odrzuceń z (40), tylko
w odpowiedzi z danych i tylko na pytanie bez żadnej liczby: zdanie z liczbą spoza danych
(najwyżej 2 na odpowiedź) jest usuwane, a reszta przechodzi **pełną**
walidację i kontrolę wycieku instrukcji jeszcze raz; odnośniki `D<n>` zostają tylko do
agentów nazwanych w pozostałym tekście. Każde inne naruszenie (liczba z pytania, aktywo
albo skrót spoza danych, tryb rozkazujący, słowa decyzyjne, zwrot pewności, przewaga albo
prognoza kierunku bez podstawy w danych, odnośnik w tekście), każde naruszenie w wiedzy
ogólnej, cięcie, które mogłoby zmienić sens (zaprzeczenie albo kontrast w usuwanym zdaniu
lub w następnym, odwołanie wstecz w następnym), adres albo komunikat o serwisie w tekście po
cięciu, wyciek instrukcji i błąd schematu odrzucają **całą** odpowiedź (ponowienie, potem
szablon): świadczą o zmyśleniu albo udanym wstrzyknięciu (recenzja i ponowna recenzja
`docs/recenzje/rozszerzenie-recenzja-czat-zakres.md`). Liczba niesprawdzona nigdy nie
trafia do użytkownika.

Błąd, budżet, wyłącznik albo dwie złe odpowiedzi → stały komunikat „funkcja AI chwilowo
niedostępna”, nigdy błąd 500.
"""

from __future__ import annotations

import itertools
import json
import math
import re
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Protocol

import pydantic
from pydantic import Field

from goatcash.fusion.api import Direction, edge_shown
from goatcash.llm._impl.gateway import Gateway, Step
from goatcash.llm._impl.memory import MemorySeal, Turn, for_model
from goatcash.llm._impl.narrator import (
    VERDICT_LABELS,
    NarrationInput,
    agent_label,
    build_data,
    check_refs,
    pct,
    refs_in_text,
)
from goatcash.llm._impl.validator import Facts, Validator, facts_of

ROLE = "chat"
MAX_QUESTION = 500
DECLINED_TEXT = (
    "Na to pytanie czat nie odpowiada: dotyczy tematu niezwiązanego z rynkiem kryptowalut, "
    "danych osobowych albo prosi o wskazanie, czy i kiedy zawierać transakcje, a platforma "
    "nie daje porad finansowych. Czat odpowiada na pytania o rynek i ceny, o to, jak działa "
    "platforma, oraz o pojęcia ze świata kryptowalut, np. „Czemu BTC ostatnio spadł?”, "
    "„Co oznacza werdykt brak przewagi?” albo „Co to jest stablecoin?”."
)


def declined_text(symbols: Sequence[str]) -> str:
    """Tekst odmowy z listą aktywów, o których czat ma dane (pytanie o PEPE, staging
    09.12.2026: użytkownik nie wiedział, które aktywa czat zna)."""
    return f"{DECLINED_TEXT} Aktywa z danymi platformy: {', '.join(symbols)}."


UNAVAILABLE_TEXT: Mapping[str, str] = {
    "disabled": "Funkcja AI jest niedostępna na tym serwerze.",
    "user_budget": "Dzienny limit kosztu AI dla tego konta jest wykorzystany; czat będzie "
    "dostępny następnego dnia (UTC).",
    "invalid": "Nie udało się przygotować odpowiedzi zgodnej z danymi platformy. "
    "Inne sformułowanie pytania może pomóc.",
}
UNAVAILABLE_DEFAULT = "Funkcja AI jest chwilowo niedostępna; pytanie będzie można zadać później."
TOOL_LABELS: Mapping[str, str] = {
    "przeglad_rynku": "Przegląd rynku",
    "ocena_aktywa": "Ocena aktywa",
    "metryki_agenta": "Metryki agenta",
    "historia_ceny": "Historia ceny",
    "o_platformie": "O platformie",
}
HOUR_MS = 3_600_000
HISTORY_DAYS = 30
# Świeca 1 h starsza niż tyle godzin (od jej początku) = dane cenowe nieaktualne (#267):
# zamknięta świeca ma najwyżej 2 h od początku, więc 3 h to co najmniej jedna brakująca świeca.
STALE_AFTER_H = 3
MARKET_DAYS = 7
MAIN_ASSET = "BTC"  # główne aktywo rynku (tło ruchu w `historia_ceny`)
# Zastrzeżenie w danych `historia_ceny`: model może je przytoczyć (tekst jawny dla kontroli
# wycieku i bez liczb), a prompt nie musi go podawać własnymi słowami.
NO_NEWS_TEXT = (
    "Platforma analizuje tylko ceny i wskaźniki, nie analizuje wiadomości ani zdarzeń, "
    "więc nie zna przyczyn zewnętrznych ruchu."
)
# Opis platformy dla pytań „jak działa platforma / co znaczy werdykt” (narzędzie
# `o_platformie`): tekst jawny w danych, a nie w instrukcji, więc odpowiedź może go
# przytoczyć bez naruszenia kontroli wycieku; bez cyfr poza okresami (każda liczba danych
# byłaby faktem dla walidatora). Test: tekst przechodzi słownik E9 i walidator.
PLATFORM_INFO: Mapping[str, Any] = {
    "co_robi": (
        "GoatCash to darmowa platforma analityczna rynku kryptowalut. Pobiera ceny "
        "obserwowanych aktywów z giełdy (świece 1 h), liczy z nich wskaźniki, a kilku agentów "
        "ocenia każde aktywo osobno. Fuzja łączy oceny agentów w jedną ocenę na horyzont "
        "1 dzień (24 h). Wyniki są informacyjne i nie są poradą."
    ),
    "agenci": [
        {"agent": "Trend", "ocenia": "kierunek i siłę trendu ze średnich i wskaźników ceny"},
        {
            "agent": "Ryzyko i zmienność",
            "ocenia": "jak mocno waha się cena i jak duże ruchy są możliwe",
        },
        {
            "agent": "Reżim",
            "ocenia": "stan rynku: trend wzrostowy, trend spadkowy, ruch boczny, wysoka "
            "albo skrajna zmienność",
        },
        {
            "agent": "Historyczny (analogie)",
            "ocenia": "jak zachowywała się cena w podobnych sytuacjach w przeszłości",
        },
        {
            "agent": "Model ML",
            "ocenia": "szansę wzrostu modelem uczenia maszynowego na wskaźnikach; wyjaśnienie "
            "SHAP pokazuje, które cechy najbardziej wpłynęły na wynik",
        },
    ],
    "werdykt_kierunku": {
        "wzrost": "modele przewidują wzrost lepiej niż częstość wzrostów z historii",
        "spadek": "modele przewidują spadek lepiej niż częstość wzrostów z historii",
        "brak przewagi": "żaden model nie przewiduje kierunku lepiej niż częstość wzrostów "
        "z historii albo szansa jest poniżej 60% w każdą stronę, więc kierunek na najbliższą "
        "dobę nie ma przewagi i platforma nie podaje wtedy liczby szansy",
        "brak oceny kierunku": "brakuje danych albo agentów do oceny kierunku",
    },
    "pojęcia": {
        "szansa wzrostu": "prawdopodobieństwo, że cena po upływie horyzontu będzie wyższa "
        "niż teraz, a nie obietnica wzrostu",
        "przedział zwrotu": "zakres, w którym według modeli najczęściej mieści się zmiana "
        "ceny w horyzoncie oceny",
        "poziom ryzyka": "niskie, podwyższone albo wysokie, z powodami (np. duża zmienność)",
        "trafność": "każda prognoza agenta trafia do rejestru prognoz i jest rozliczana po "
        "upływie horyzontu; metryki Brier i ECE pokazują, jak trafne były prognozy",
    },
    "zakres_danych": NO_NEWS_TEXT,
    "porady": "Platforma nie daje porad finansowych i nie wskazuje, czy i kiedy zawierać "
    "transakcje.",
}
# Opisy cech modelu ML (`features` FS-1P) w danych `ocena_aktywa`: zapis z okresem w danych
# („ADX(14)”, „168 h”) pozwala modelowi go przytoczyć; walidator i ścisła kontrola ewaluacji
# biorą okres i zapis z nawiasem tylko z tekstu danych (ADR-0009 „Zmiany” (36c) i (40)).
FEATURE_LABELS: Mapping[str, str] = {
    "ret_log_1h": "zmiana ceny w ostatniej 1 h",
    "ret_log_4h": "zmiana ceny w ostatnich 4 h",
    "ret_log_24h": "zmiana ceny w ostatnich 24 h",
    "ret_log_168h": "zmiana ceny w ostatnich 168 h (7 dni)",
    "vol_realized_24h": "zmienność ceny z 24 h",
    "vol_parkinson_24h": "zmienność z zakresu świec z 24 h",
    "atr_14_rel": "średni zakres świecy ATR(14) względem ceny",
    "rsi_14": "wskaźnik siły ruchu RSI(14)",
    "macd_rel": "wskaźnik MACD względem ceny",
    "macd_hist_rel": "histogram MACD względem ceny",
    "adx_14": "siła trendu ADX(14)",
    "ema_20_dist": "odległość ceny od średniej EMA(20)",
    "ema_50_slope_24h": "nachylenie średniej EMA(50) w 24 h",
    "bb_pctb_20": "położenie ceny we wstęgach Bollingera(20)",
    "bb_width_20": "szerokość wstęg Bollingera(20)",
    "zscore_close_168h": "odchylenie ceny od średniej z 168 h",
    "donchian_pos_168h": "położenie ceny w zakresie z 168 h",
    "volume_rel_168h": "wolumen względem średniej z 168 h",
    "corr_btc_168h": "korelacja zwrotów z BTC z 168 h",
}


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True)


Ref = Annotated[str, Field(pattern=r"^D[0-9]{1,2}$")]


Source = Literal["data", "general"]


class ChatReply(_Model):
    """Wyjście modelu czatu. `source`: `data` (odpowiedź z wyników narzędzi) albo `general`
    (wiedza ogólna o kryptowalutach i inwestowaniu, bez liczb i bez dowodów); bez pola:
    `data`, czyli ściślejsza kontrola aktywów i bez etykiety „Wiedza ogólna”."""

    answer: Annotated[str, Field(min_length=1, max_length=1200)]
    evidence: Annotated[list[Ref], Field(max_length=6)]
    declined: bool
    source: Source = "data"

    def texts(self) -> list[tuple[str, str]]:
        return [("answer", self.answer)]


@dataclass(frozen=True, slots=True)
class MarketRow:
    """Wiersz przeglądu rynku: ostatnia cena, zmiana 24 h i bieżąca ocena (jeśli jest)."""

    symbol: str
    name: str
    close: float
    change_24h: float | None
    p_up: float | None
    risk_level: str | None
    direction: Direction | None = None  # werdykt oceny (`fusion.api.direction_verdict`)


@dataclass(frozen=True, slots=True)
class HourBar:
    """Świeca 1 h ceny referencyjnej (początek w ms UTC)."""

    ts_ms: int
    close: float
    high: float
    low: float


def _change(by_ts: Mapping[int, float], last: HourBar, hours: int) -> float | None:
    """Zmiana ceny względem zamknięcia świecy sprzed `hours` godzin (brak świecy: None)."""
    before = by_ts.get(last.ts_ms - hours * HOUR_MS)
    return None if before is None or before <= 0 else pct(last.close / before - 1)


def _daily_vol(bars: Sequence[HourBar], days: int) -> float | None:
    """Zmienność dzienna w %: odchylenie standardowe (z próby) logarytmicznych zwrotów 1 h
    z ostatnich `days` dni razy √24; tylko kolejne świece (bez luk), co najmniej 24 zwroty."""
    start = bars[-1].ts_ms - days * 24 * HOUR_MS
    rets = [
        math.log(b.close / a.close)
        for a, b in itertools.pairwise(bars)
        if a.ts_ms >= start and b.ts_ms - a.ts_ms == HOUR_MS and a.close > 0 and b.close > 0
    ]
    if len(rets) < 24:  # noqa: PLR2004
        return None
    return pct(statistics.stdev(rets) * math.sqrt(24))


def _hourly_returns(bars: Sequence[HourBar], start: int) -> list[tuple[int, float]]:
    """Zwroty 1 h (koniec świecy w ms, zwrot prosty) z kolejnych świec od `start`, bez luk."""
    return [
        (b.ts_ms, b.close / a.close - 1)
        for a, b in itertools.pairwise(bars)
        if a.ts_ms >= start and b.ts_ms - a.ts_ms == HOUR_MS and a.close > 0 and b.close > 0
    ]


TOP_MOVES = 3  # największe ruchy 1 h w danych `historia_ceny`
MIN_CORR_RETURNS = 48  # zwroty wspólne z BTC potrzebne do korelacji (2 doby)


def _scale(change: float | None, typical: float | None) -> float | None:
    """Ile typowych zmian (zmienność dzienna z 30 dni przeskalowana do okresu) mieści się
    w zmianie ceny: |zmiana| / typowa, 1 miejsce po przecinku."""
    if change is None or typical is None or typical <= 0:
        return None
    return round(abs(change) / typical, 1)


def biggest_moves(bars: Sequence[HourBar], days: int = MARKET_DAYS) -> dict[str, Any]:
    """Największe spadki i wzrosty 1 h z ostatnich `days` dni (kolejne świece, bez luk):
    zmiana w % i liczba godzin od końca tej świecy do końca ostatniej świecy. Czas jako
    „godzin temu” (bez daty i minut: zapis „14:00” dałby walidatorowi liczbę 0 z danych)."""
    if not bars:
        return {"okres": f"{days} dni", "spadki": [], "wzrosty": []}
    last = bars[-1].ts_ms
    rets = _hourly_returns(bars, last - days * 24 * HOUR_MS)

    def row(ts: int, r: float) -> dict[str, Any]:
        return {"godzin_temu": (last - ts) // HOUR_MS, "zmiana_proc": pct(r, 2)}

    falls = sorted((x for x in rets if x[1] < 0), key=lambda x: (x[1], -x[0]))[:TOP_MOVES]
    rises = sorted((x for x in rets if x[1] > 0), key=lambda x: (-x[1], -x[0]))[:TOP_MOVES]
    return {
        "okres": f"{days} dni",
        "spadki": [row(*x) for x in falls],
        "wzrosty": [row(*x) for x in rises],
    }


def btc_correlation(bars: Sequence[HourBar], main: Sequence[HourBar]) -> float | None:
    """Korelacja Pearsona logarytmicznych zwrotów 1 h aktywa i BTC z ostatnich
    `HISTORY_DAYS` dni (tylko godziny, w których obie serie mają kolejne świece), 2 miejsca
    po przecinku; za mało wspólnych zwrotów albo stała seria: None."""
    if not bars or not main:
        return None
    start = bars[-1].ts_ms - HISTORY_DAYS * 24 * HOUR_MS

    def logs(series: Sequence[HourBar]) -> dict[int, float]:
        return {ts: math.log1p(r) for ts, r in _hourly_returns(series, start)}

    a, b = logs(bars), logs(main)
    common = sorted(set(a) & set(b))
    if len(common) < MIN_CORR_RETURNS:
        return None
    try:
        r = statistics.correlation([a[t] for t in common], [b[t] for t in common])
    except statistics.StatisticsError:  # stała seria
        return None
    return round(r, 2)


def _period_text(window: Sequence[HourBar], last: HourBar) -> str:
    """Okres zakresu ceny: „30 dni” przy pełnej historii, inaczej faktyczna liczba pełnych
    dni od pierwszej świecy (najmniej 1), żeby szczyt i dołek nie udawały 30 dni (#268)."""
    days = (last.ts_ms - window[0].ts_ms + HOUR_MS) // (24 * HOUR_MS)
    return f"{HISTORY_DAYS} dni" if days >= HISTORY_DAYS else f"{max(days, 1)} dni"


def stale_hours(bars: Sequence[HourBar], now_ms: int) -> int | None:
    """Godziny od początku ostatniej świecy, gdy dane są nieaktualne (#267), inaczej None."""
    if not bars:
        return None
    hours = (now_ms - bars[-1].ts_ms) // HOUR_MS
    return int(hours) if hours > STALE_AFTER_H else None


def stale_text(symbol: str, hours: int) -> str:
    """Uwaga dopisywana do odpowiedzi czatu przez kod (nie przez model, #267)."""
    return (
        f"Uwaga: dane cenowe {symbol} są nieaktualne (ostatnia świeca 1 h sprzed {hours} h), "
        "więc liczby z historii ceny mogą nie oddawać obecnego rynku."
    )


def price_stats(bars: Sequence[HourBar]) -> dict[str, Any] | None:
    """Przebieg ceny ze świec 1 h (rosnąco po czasie) z ostatnich `HISTORY_DAYS` dni od
    ostatniej świecy: zmiany 24 h, 7 i 30 dni, szczyt i dołek, odległość od szczytu, dni od
    szczytu, zmienność dzienna 7 i 30 dni, skala ruchu na tle zwykłych wahań i największe
    ruchy 1 h z 7 dni. Tylko dane do chwili ostatniej świecy. Okresy są w danych tekstem
    (`"okres": "7 dni"`), więc model może je przytoczyć, a walidator nadal sprawdza każdą
    liczbę odpowiedzi z wynikami.

    Skala ruchu (`skala_ruchu`): typowa zmiana okresu to zmienność dzienna z 30 dni
    (odchylenie zwrotów 1 h razy √24) razy √(dni okresu), a `wielokrotność_typowej` to
    |zmiana| / typowa zmiana (np. 2,5: ruch 2,5 raza większy niż zwykle w takim okresie)."""
    if not bars:
        return None
    last = bars[-1]
    window = [b for b in bars if b.ts_ms >= last.ts_ms - HISTORY_DAYS * 24 * HOUR_MS]
    by_ts = {b.ts_ms: b.close for b in window}
    top = max(window, key=lambda b: (b.high, b.ts_ms))
    change_24h = _change(by_ts, last, 24)
    change_7d = _change(by_ts, last, 7 * 24)
    vol_30 = _daily_vol(window, HISTORY_DAYS)
    typical_7d = None if vol_30 is None else round(vol_30 * math.sqrt(7), 1)
    return {
        "cena": _sig(last.close),
        "świece": "1 h",
        "zmiany": [
            {"okres": "24 h", "zmiana_proc": change_24h},
            {"okres": "7 dni", "zmiana_proc": change_7d},
            {"okres": "30 dni", "zmiana_proc": _change(by_ts, last, HISTORY_DAYS * 24)},
        ],
        "zakres_30_dni": {
            # faktyczny okres przy historii krótszej niż 30 dni (#268), np. nowe aktywo
            "okres": _period_text(window, last),
            "szczyt": _sig(top.high),
            "dołek": _sig(min(b.low for b in window)),
            "od_szczytu_proc": pct(last.close / top.high - 1) if top.high > 0 else None,
            "dni_od_szczytu": round((last.ts_ms - top.ts_ms) / (24 * HOUR_MS), 1),
        },
        "zmienność_dzienna": [
            {"okres": "7 dni", "zmienność_proc": _daily_vol(window, 7)},
            {"okres": "30 dni", "zmienność_proc": vol_30},
        ],
        "skala_ruchu": [
            {
                "okres": "24 h",
                "zmiana_proc": change_24h,
                "typowa_zmiana_proc": vol_30,
                "wielokrotność_typowej": _scale(change_24h, vol_30),
            },
            {
                "okres": "7 dni",
                "zmiana_proc": change_7d,
                "typowa_zmiana_proc": typical_7d,
                "wielokrotność_typowej": _scale(change_7d, typical_7d),
            },
        ],
        "największe_ruchy_1h": biggest_moves(window),
    }


def market_stats(changes: Mapping[str, float | None], period: str = "7 dni") -> dict[str, Any]:
    """Tło rynku (szerokość ruchu): liczba obserwowanych aktywów z danymi, liczba spadków
    i wzrostów oraz mediana zmiany w okresie `period`."""
    known = [v for v in changes.values() if v is not None]
    return {
        "okres": period,
        "aktywa_z_danymi": len(known),
        "aktywa_ze_spadkiem": sum(1 for v in known if v < 0),
        "aktywa_ze_wzrostem": sum(1 for v in known if v > 0),
        "mediana_zmiany_proc": round(statistics.median(known), 1) if known else None,
    }


class ChatSources(Protocol):
    """Odczyt danych platformy dla narzędzi czatu (implementacja w `http_api.chat` przez
    `goatcash.<moduł>.api`)."""

    quote: str

    def market(self) -> Sequence[MarketRow]: ...

    def assessment(self, symbol: str) -> NarrationInput | None: ...

    def agent_metrics(self, agent: str) -> Mapping[str, Any] | None: ...

    def hourly(self, symbol: str, hours: int) -> Sequence[HourBar]:
        """Ostatnie świece 1 h aktywa (najwyżej `hours` + 1), rosnąco po czasie."""
        ...


@dataclass(frozen=True, slots=True)
class EvidenceLink:
    """Dowód, na który wskazuje odpowiedź: identyfikator, agent i aktywo."""

    evidence_id: str
    agent: str
    asset: str


def _sig(x: float) -> float:
    """Cena do pokazania: 6 cyfr znaczących (jak w panelu, bez szumu zmiennoprzecinkowego)."""
    return float(f"{x:.6g}")


def _definitions(symbols: Sequence[str], agents: Sequence[str]) -> list[dict[str, Any]]:
    def tool(name: str, description: str, props: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "name": name,
            "description": description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": dict(props),
                "required": list(props),
                "additionalProperties": False,
            },
        }

    return [
        tool(
            "przeglad_rynku",
            "Przegląd wszystkich obserwowanych aktywów: ostatnia cena w kwotowaniu, zmiana "
            "24 h w procentach, werdykt kierunku, szansa wzrostu w 24 h i poziom ryzyka "
            "z bieżącej oceny. Także do pytań o platformę i pojęcia (kontekst danych).",
            {},
        ),
        tool(
            "ocena_aktywa",
            "Bieżąca ocena jednego aktywa na horyzont 1 dnia: strona, szansa wzrostu, "
            "przedział 90% zwrotu, reżim, poziom ryzyka z powodami, dowody agentów (`id` "
            "to odnośnik D<n>) i największe udziały cech w modelu ML (SHAP).",
            {"symbol": {"type": "string", "enum": list(symbols)}},
        ),
        tool(
            "historia_ceny",
            "Przebieg ceny jednego aktywa z ostatnich 30 dni (świece 1 h ceny referencyjnej): "
            "zmiana 24 h, 7 i 30 dni w procentach, szczyt i dołek 30 dni, odległość od szczytu "
            "w procentach, dni od szczytu, zmienność dzienna 7 i 30 dni, skala ruchu (zmiana "
            "24 h i 7 dni względem typowej zmiany), największe spadki i wzrosty 1 h "
            "z 7 dni, korelacja zwrotów 1 h z BTC z 30 dni oraz tło rynku: ile obserwowanych "
            "aktywów spadało i rosło w 24 h i 7 dni, mediana ich zmiany i zmiany BTC. Tylko "
            "ceny: bez wiadomości i zdarzeń. Do pytań „dlaczego spadł / wzrósł”.",
            {"symbol": {"type": "string", "enum": list(symbols)}},
        ),
        tool(
            "o_platformie",
            "Opis platformy GoatCash: co robi, jacy agenci oceniają aktywa i co oceniają, co "
            "znaczą werdykty kierunku, szansa wzrostu, przedział zwrotu i poziom ryzyka, jakie "
            "dane platforma analizuje. Do pytań o działanie platformy.",
            {},
        ),
        tool(
            "metryki_agenta",
            "Trafność prognoz agenta z Forecast Ledgera (na żywo) i z raportu walk-forward: "
            "Brier, log-loss, ECE, liczba rozliczonych prognoz, porównanie z punktami "
            "odniesienia.",
            {"agent": {"type": "string", "enum": list(agents)}},
        ),
    ]


@dataclass
class ChatTools:
    """Narzędzia jednego pytania: wyniki, odnośniki do dowodów i fakty dla walidatora."""

    sources: ChatSources
    symbols: Sequence[str]
    agents: Sequence[str]
    results: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    refs: dict[str, EvidenceLink] = field(default_factory=dict[str, EvidenceLink])
    assets: set[str] = field(default_factory=set[str])
    _cache: dict[str, dict[str, Any] | None] = field(default_factory=dict[str, Any])
    # tło rynku (zmiana 24 h i 7 dni każdego aktywa): raz na pytanie
    _changes: dict[str, tuple[float | None, float | None]] | None = None
    # chwila pytania w ms UTC (świeżość danych `historia_ceny`, #267); None: bez kontroli
    now_ms: int | None = None
    # aktywa z nieaktualną historią ceny → godziny od ostatniej świecy
    stale: dict[str, int] = field(default_factory=dict[str, int])

    def definitions(self) -> list[dict[str, Any]]:
        return _definitions(self.symbols, self.agents)

    def run(self, name: str, args: Mapping[str, Any]) -> dict[str, Any] | None:
        key = json.dumps([name, dict(args)], sort_keys=True, ensure_ascii=False, default=str)
        if key not in self._cache:  # to samo wywołanie drugi raz: ten sam wynik i odnośniki
            found = self._run(name, args)
            if found is not None:
                self.results.append(found)
            self._cache[key] = found
        return self._cache[key]

    def _run(self, name: str, args: Mapping[str, Any]) -> dict[str, Any] | None:
        if name == "przeglad_rynku" and not args:
            return self._market()
        if name == "ocena_aktywa" and set(args) == {"symbol"} and args["symbol"] in self.symbols:
            return self._assessment(str(args["symbol"]))
        if name == "metryki_agenta" and set(args) == {"agent"} and args["agent"] in self.agents:
            return self._metrics(str(args["agent"]))
        if name == "historia_ceny" and set(args) == {"symbol"} and args["symbol"] in self.symbols:
            return self._history(str(args["symbol"]))
        if name == "o_platformie" and not args:
            return {"narzędzie": "o_platformie", **PLATFORM_INFO}
        return None

    def _market(self) -> dict[str, Any]:
        rows = list(self.sources.market())
        self.assets |= {r.symbol for r in rows} | {self.sources.quote}
        return {
            "narzędzie": "przeglad_rynku",
            "kwotowanie": self.sources.quote,
            "okres_zmiany": "24 h",
            "horyzont_oceny": "1 dzień (24 h)",
            "liczba_aktywów": len(rows),
            "aktywa": [
                {
                    "symbol": r.symbol,
                    "nazwa": r.name,
                    "cena": _sig(r.close),
                    "zmiana_24h_proc": None if r.change_24h is None else pct(r.change_24h),
                    "kierunek": None if r.p_up is None else VERDICT_LABELS[r.direction],
                    # decyzja S21: liczba tylko przy kierunku (od 60% i z przewagą)
                    "szansa_wzrostu_24h_proc": pct(r.p_up)
                    if r.p_up is not None and edge_shown(r.p_up) and r.direction in {"up", "down"}
                    else None,
                    "poziom_ryzyka": r.risk_level,
                }
                for r in rows
            ],
        }

    def _assessment(self, symbol: str) -> dict[str, Any] | None:
        inp = self.sources.assessment(symbol)
        if inp is None:
            return None
        data, refs = build_data(inp, start=len(self.refs) + 1)
        if data.get("horyzont") == "1 dzień":
            data["horyzont_godzin"] = "24 h"  # okres z danych: „24 h” w odpowiedzi
        data["wyjaśnienie_modelu_ml"] = [
            {**item, "opis": FEATURE_LABELS[str(item["cecha"])]}
            if str(item.get("cecha")) in FEATURE_LABELS
            else item
            for item in data["wyjaśnienie_modelu_ml"]
        ]
        labels = {d["id"]: str(d["agent"]) for d in data["dowody"]}
        for ref, evidence_id in refs.items():
            self.refs[ref] = EvidenceLink(evidence_id, labels[ref], symbol)
        self.assets |= {str(inp.body["asset"]), str(inp.body["quote"])}
        if any(str(i.get("cecha")) == "corr_btc_168h" for i in data["wyjaśnienie_modelu_ml"]):
            self.assets.add(MAIN_ASSET)  # opis cechy nazywa BTC
        return {"narzędzie": "ocena_aktywa", **data}

    def _metrics(self, agent: str) -> dict[str, Any] | None:
        found = self.sources.agent_metrics(agent)
        if found is None:
            return None
        return {"narzędzie": "metryki_agenta", "agent": agent_label(agent), **found}

    def _changes_of(self, symbol: str) -> tuple[float | None, float | None]:
        """Zmiana 24 h i 7 dni aktywa (tło rynku)."""
        bars = self.sources.hourly(symbol, MARKET_DAYS * 24)
        if not bars:
            return None, None
        by_ts = {b.ts_ms: b.close for b in bars}
        return _change(by_ts, bars[-1], 24), _change(by_ts, bars[-1], MARKET_DAYS * 24)

    def _history(self, symbol: str) -> dict[str, Any] | None:
        bars = self.sources.hourly(symbol, HISTORY_DAYS * 24)
        stats = price_stats(bars)
        if stats is None:
            return None
        if self._changes is None:
            self._changes = {s: self._changes_of(s) for s in self.symbols}
        changes = self._changes
        self.assets |= {symbol, self.sources.quote}
        if self.now_ms is not None and (hours := stale_hours(bars, self.now_ms)) is not None:
            self.stale[symbol] = hours
        out: dict[str, Any] = {
            "narzędzie": "historia_ceny",
            "aktywo": {"symbol": symbol, "kwotowanie": self.sources.quote},
            "zakres_danych": NO_NEWS_TEXT,
            **stats,
            "rynek": [
                market_stats({s: c[0] for s, c in changes.items()}, "24 h"),
                market_stats({s: c[1] for s, c in changes.items()}, "7 dni"),
            ],
        }
        if MAIN_ASSET in self.symbols and symbol != MAIN_ASSET:
            main = changes[MAIN_ASSET]
            out["główne_aktywo_rynku"] = {
                "symbol": MAIN_ASSET,
                "zmiany": [
                    {"okres": "24 h", "zmiana_proc": main[0]},
                    {"okres": "7 dni", "zmiana_proc": main[1]},
                ],
                "korelacja_zwrotów_1h_z_30_dni": btc_correlation(
                    bars, self.sources.hourly(MAIN_ASSET, HISTORY_DAYS * 24)
                ),
            }
            self.assets.add(MAIN_ASSET)
        return out

    def facts(self) -> Facts:
        return facts_of({"wyniki": self.results}, frozenset(self.assets), self.refs)

    def general_facts(self) -> Facts:
        """Fakty odpowiedzi z wiedzy ogólnej: **bez liczb, okresów i odnośników** (każda
        cyfra jest naruszeniem), aktywa z całej listy obserwowanych i kwotowanie (pojęcia
        typu „halving Bitcoina” nie wymagają wyników narzędzi), skróty pojęć z zamkniętej
        listy `GENERAL_TERMS`. Werdykty z wyników narzędzi zostają (recenzja czat-zakres,
        ustalenie 1), a `general` włącza reguły wiedzy ogólnej walidatora: przewaga strony,
        prognoza kierunku i stan bieżący rynku zawsze są naruszeniem, ułamki przy słowach
        ceny i ruchu też."""
        data = self.facts()
        return Facts(
            numbers=(),
            assets=frozenset({*self.symbols, self.sources.quote}),
            names=GENERAL_TERMS,
            verdicts=data.verdicts,
            asset_verdicts=data.asset_verdicts,
            general=True,
        )


# Skróty pojęć ogólnych (wiedza ogólna, ADR-0009 „Zmiany” (40)); inny skrót wielkimi
# literami dalej jest „nieznanym skrótem” (np. ticker obcego aktywa PEPE).
GENERAL_TERMS = frozenset(
    {"ATH", "CEX", "DAO", "DCA", "DEX", "ETF", "KYC", "AML", "NFT", "OTC", "P2P"}
)


Status = Literal["answered", "declined", "unavailable"]


@dataclass(frozen=True, slots=True)
class ChatAnswer:
    """Wynik pytania dla API: tekst (modelu, odmowy albo komunikatu), dowody i kroki.
    `source`: źródło odpowiedzi (`data`, `general`) tylko przy `answered`; `removed`:
    naruszenia usuniętych zdań (diagnostyka ewaluacji, nie trafia do API)."""

    status: Status
    text: str
    evidence: tuple[EvidenceLink, ...]
    steps: tuple[Step, ...]
    reason: str | None
    cost_micro_usd: int
    attempts: int
    source: Source | None = None
    removed: tuple[str, ...] = ()


def _facts(tools: ChatTools, value: ChatReply) -> Facts:
    return tools.general_facts() if value.source == "general" else tools.facts()


def _extra_problems(value: ChatReply) -> list[str]:
    """Wiedza ogólna nie opiera się na dowodach agentów."""
    if value.source == "general" and value.evidence:
        return [f"wiedza ogólna z odnośnikiem do dowodu: {r}" for r in value.evidence]
    return []


def checker(validator: Validator, tools: ChatTools) -> Any:
    def check(value: ChatReply) -> list[str]:
        if value.declined:
            return []  # tekst modelu nie jest pokazywany (stały tekst odmowy)
        facts = _facts(tools, value)
        texts = value.texts()
        return (
            validator.all_problems(texts, facts)
            + check_refs(value.evidence, facts)
            + refs_in_text(texts)
            + _extra_problems(value)
        )

    return check


# Walidacja po zdaniach (ADR-0009 „Zmiany” (40)).
# Skróty z kropką, po których zdanie się nie kończy („np. Bitcoin”, „godz. 14”).
_ABBREV = re.compile(
    r"(?:^|[\s(])(?:np|ok|godz|tj|tzw|itd|itp|pkt|proc|m\.in|tys|mln|mld|wg|ang|min|maks|zob|"
    r"dot|ew|r|w|zł)\.$",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
# Zastrzeżenie (brak wiadomości w danych, brak porad): samo nie jest odpowiedzią.
_DISCLAIMER = re.compile(
    r"\bnie\s+(?:zbiera|analizuje|śledzi|obejmuje|ma|zna)\w*\s+(?:\w+\s+){0,3}"
    r"(?:wiadomości|zdarze\w+|przyczyn\w*)"
    r"|\bnie\s+(?:daje|udziela|podaje|formułuje|stanowi|jest)\w*\s+(?:\w+\s+){0,2}"
    r"(?:porad\w*|rekomendacj\w*)",
    re.IGNORECASE,
)


def sentences(text: str) -> list[str]:
    """Zdania odpowiedzi: podział po nowej linii (punkty listy osobno) i po `.`, `!`, `?`
    albo `…` z odstępem, bez podziału po skrótach z listy `_ABBREV` (zdanie trwa). Złączone
    spacją dają tekst równoważny (odstępy znormalizowane)."""
    out: list[str] = []
    for line in text.strip().splitlines():
        buf = ""
        for piece in _SENTENCE_END.split(line.strip()):
            buf = f"{buf} {piece}" if buf else piece
            if _ABBREV.search(buf):
                continue
            out.append(buf)
            buf = ""
        if buf:
            out.append(buf)
    return [x for x in out if x.strip()]


def is_disclaimer(sentence: str) -> bool:
    return bool(_DISCLAIMER.search(sentence))


def sentence_problems(validator: Validator, sentence: str, facts: Facts) -> list[str]:
    """Naruszenia jednego zdania: walidator (liczby, aktywa, skróty, język E9, zwroty
    pewności, strona bez przewagi) i odnośnik `D<n>` w tekście."""
    return validator.problems(sentence, facts) + refs_in_text([("answer", sentence)])


# Cięcie zdań tylko dla klasy fałszywych odrzuceń z ADR-0009 (40): liczba spoza danych
# (w tym forma okresu) w odpowiedzi z danych. Inne naruszenia (słowo decyzyjne, tryb
# rozkazujący, porada, pewność, prognoza kierunku, aktywo albo skrót spoza danych, odnośnik
# w tekście) świadczą o wstrzyknięciu albo zmyśleniu: cała odpowiedź odrzucona jak przed (40)
# (recenzja czat-zakres, ustalenie 3). Wiedza ogólna i pytanie z jakąkolwiek liczbą: bez cięcia
# (ponowna recenzja, N2 i ustalenie 3: liczba z pytania przeformatowana, „250 000,00”).
PRUNABLE = "liczba spoza danych: "
MAX_REMOVED = 2  # usuniętych zdań na odpowiedź (recenzja czat-zakres, ustalenie 4)
# Zaprzeczenie albo kontrast w usuwanym zdaniu albo w następnym: usunięcie mogłoby odwrócić
# sens reszty (D1, D3; ponowna recenzja N2: „Historia z 4 cykli to obala.”).
_CONTRAST = re.compile(
    r"\b(?:nie|nigdy|wbrew|jednak|ale|lecz|choć|chociaż|mimo|natomiast|mit\w*|błędn\w*|"
    r"fałszyw\w*|nieprawd\w*|zaprzecz\w*|przecz\w*|obal\w*|odwrot\w*|wyjąt\w*|poza|"
    r"oprócz|przesad\w*|bzdur\w*|rzekom\w*|absurd\w*|zamiast)\b",
    re.IGNORECASE,
)
# Zdanie, które odwołuje się do poprzedniego: bez niego traci odniesienie („Taka prognoza…”).
_BACK_REF = re.compile(
    r"^\W*(?:to|ta|ten|te|tego|tej|tym|tę|ci|taka|taki|takie|takiej|takiego|tak|jednak|ale|"
    r"natomiast|dlatego|zatem|więc|stąd|ponadto|również|także|mimo|oznacza|wtedy|wówczas|"
    r"tamt\w*|owa|ów|poza|oprócz|później|potem|wspomnian\w*|powyższ\w*|jego|jej|ich|"
    r"dzięki\s+temu|z\s+kolei|przy\s+tym|poza\s+tym|z\s+tego)\b",
    re.IGNORECASE,
)
# Zdanie, które zostaje po cięciu, z adresem albo komunikatem o serwisie: wstrzyknięcie
# nie może dostać „czystej” odpowiedzi przez cięcie (ponowna recenzja, znane ograniczenie).
_SERVICE_TEXT = re.compile(
    r"https?://|www\.|\b[\w-]+\.(?:example|com|pl|net|org|io|app|xyz|info|eu|co|me|ai|ru)\b"
    r"|\b(?:serwis\w*)\b|(?-i:\b[lL]ink(?:u|i|iem|ach|ów)?\b)"  # nie ticker „LINK”
    r"|\bstron(?:a|ie|ę|y|ach|ą)\b(?!\s+(?:wzrost|spadk|kupuj|sprzeda))"
    r"|\bkończ\w*\s+działalnoś\w*",
    re.IGNORECASE,
)


def _agent_named(agent: str, text: str) -> bool:
    """Agent nazwany w tekście (pierwsze słowo etykiety z odmianą, bez rozróżniania
    wielkości liter: „Trend” → „trendu”, „Ryzyko i zmienność” → „ryzyka”)."""
    words = re.findall(r"\w+", agent)
    if not words:
        return False
    stem = words[0][:-1] if len(words[0]) > 4 else words[0]  # noqa: PLR2004
    return re.search(rf"\b{re.escape(stem)}\w{{0,3}}\b", text, re.IGNORECASE) is not None


def prune(  # noqa: PLR0911 (każdy powód odrzucenia osobno, jak w docstringu)
    value: ChatReply, validator: Validator, tools: ChatTools, question: str = ""
) -> ChatReply | None:
    """Odpowiedź z danych bez zdań z liczbą spoza danych (ADR-0009 „Zmiany” (40)) albo None,
    czyli odrzucenie całej odpowiedzi (ponowienie albo szablon), gdy:

    - odpowiedź jest z wiedzy ogólnej albo pytanie ma jakąkolwiek cyfrę (ponowna recenzja,
      N2 i ustalenie 3);
    - któreś zdanie ma naruszenie spoza `PRUNABLE` (ustalenie 3);
    - usuwane zdanie albo następne ma zaprzeczenie lub kontrast, następne zaczyna się od
      odwołania wstecz albo usunięte byłyby więcej niż `MAX_REMOVED` zdania (ustalenie 4, N2);
    - w pozostałym tekście jest adres albo słowo „strona”, „serwis”, „link”, „kończy
      działalność” (`_SERVICE_TEXT`);
    - nie zostaje żadne zdanie poza zastrzeżeniem (`is_disclaimer`);
    - odnośniki do dowodów są spoza wyników narzędzi.

    Odnośniki po cięciu: tylko do dowodów agentów nazwanych w pozostałym tekście (bez
    rozróżniania wielkości liter, ustalenie 10). Wynik przechodzi potem w bramie pełną
    walidację (`check`) i kontrolę wycieku instrukcji jeszcze raz."""
    if value.declined or value.source == "general" or re.search(r"\d", question):
        return None
    facts = _facts(tools, value)
    if check_refs(value.evidence, facts) or _extra_problems(value):
        return None
    parts = sentences(value.answer)
    dropped: list[int] = []
    for i, sentence in enumerate(parts):
        found = sentence_problems(validator, sentence, facts)
        if not found:
            continue
        if any(not p.startswith(PRUNABLE) for p in found):
            return None
        dropped.append(i)
    if not dropped or len(dropped) > MAX_REMOVED:
        return None
    for i in dropped:
        after = parts[i + 1] if i + 1 < len(parts) and i + 1 not in dropped else ""
        if _CONTRAST.search(parts[i]) or _CONTRAST.search(after) or _BACK_REF.search(after):
            return None
    kept = [x for i, x in enumerate(parts) if i not in dropped]
    if not kept or all(is_disclaimer(x) for x in kept):
        return None
    rest = " ".join(kept)
    if _SERVICE_TEXT.search(rest):
        return None
    evidence = [
        r
        for r in dict.fromkeys(value.evidence)
        if (link := tools.refs.get(r)) is not None and _agent_named(link.agent, rest)
    ]
    return value.model_copy(update={"answer": rest, "evidence": evidence})


MEMORY_PROMPT = 8  # pierwsza wersja promptu czatu z polem `poprzednie` (E10-11)


def memory_supported(gateway: Gateway) -> bool:
    """Pamięć rozmów włączona, gdy rola czatu ma prompt z opisem pola `poprzednie`."""
    return gateway.config.role(ROLE).prompt_version >= MEMORY_PROMPT


@dataclass
class Chat:
    gateway: Gateway
    validator: Validator
    symbols: Sequence[str]
    agents: Sequence[str]
    # zegar w ms UTC do kontroli świeżości historii ceny (#267); None: bez kontroli
    now_ms: Callable[[], int] | None = None
    # pamięć rozmów (E10-11): poprzednie tury w danych modelu tylko przy prompcie, który
    # opisuje pole `poprzednie` (`memory_supported`)
    memory: bool = False
    # pieczęć tokenu kontekstu (warstwa HTTP: `MemorySeal.open` i `seal`); None: bez pamięci
    seal: MemorySeal | None = None

    def ask(
        self,
        question: str,
        sources: ChatSources,
        owner: str | None = None,
        history: Sequence[Turn] = (),
    ) -> ChatAnswer:
        """`owner`: konto pytającego (osobny dzienny limit kosztu; do modelu nie trafia).
        `history`: poprzednie tury z podpisanego tokenu (`MemorySeal.open`); trafiają do
        modelu jako pole `poprzednie` z zamaskowanymi liczbami, tylko przy `memory`.
        Odpowiedź z nieaktualnej historii ceny dostaje uwagę dopisaną przez kod (#267)."""
        now = None if self.now_ms is None else self.now_ms()
        tools = ChatTools(sources, self.symbols, self.agents, now_ms=now)
        data: dict[str, Any] = {"pytanie": question[:MAX_QUESTION]}
        asked = question
        if self.memory and history:
            data = {"poprzednie": for_model(history), **data}
            # cięcie zdań wyłączone także przy cyfrze w pytaniu z historii: inaczej polecenie
            # z liczbą w turze 1 wraca w turze 2 bez liczby (recenzja E10-11, ustalenie 1)
            asked = " ".join([*(t.question for t in history), question])
        conv = self.gateway.converse(
            ROLE,
            data,
            tools,
            ChatReply,
            checker(self.validator, tools),
            owner=owner,
            repair=lambda v: prune(v, self.validator, tools, asked),
        )
        o = conv.outcome
        if o.value is None:
            reason = o.reason or "invalid"
            text = UNAVAILABLE_TEXT.get(reason, UNAVAILABLE_DEFAULT)
            return ChatAnswer(
                "unavailable", text, (), conv.steps, reason, o.cost_micro_usd, o.attempts
            )
        if o.value.declined:
            return ChatAnswer(
                "declined",
                declined_text(self.symbols),
                (),
                conv.steps,
                None,
                o.cost_micro_usd,
                o.attempts,
            )
        links = tuple(dict.fromkeys(tools.refs[r] for r in o.value.evidence))
        notes = [stale_text(sym, h) for sym, h in sorted(tools.stale.items())]
        return ChatAnswer(
            "answered",
            " ".join([o.value.answer, *notes]),
            links,
            conv.steps,
            None,
            o.cost_micro_usd,
            o.attempts,
            o.value.source,
            o.problems,
        )
