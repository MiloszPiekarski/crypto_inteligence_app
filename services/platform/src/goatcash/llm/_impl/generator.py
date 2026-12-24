"""Generator strategii: zdanie po polsku → konfiguracja backtestu E11 (ADR-0009 pkt 8, 9
i 15; roadmapa E10 pkt 6; G10p `llm-generator-eval`).

Model nie pisze kodu ani tekstu dla użytkownika: zwraca **szkic** (`StrategyDraft`,
`extra="forbid"`): wybór jednej z trzech strategii E11, parametry liczbowe w jednostkach
zdania (procenty jak w zdaniu, okresy EMA w świecach), okres testu z listy i aktywo
z obserwowanej listy, albo odmowę z kategorią. Platforma sprawdza szkic deterministycznie
(`check_draft`):

- każda liczba szkicu występuje w zdaniu (procent także jako ułamek: „0,05” → 5%), poza
  kapitałem zapisanym skrótem „tys.”/„k”/„mln”; parametry spoza zdania zostają puste i biorą
  wartość domyślną E11 (lista `defaults` w odpowiedzi);
- aktywo jest z listy i jest wymienione w zdaniu; zdanie z innym aktywem z listy albo ze
  skrótem spoza listy (np. PEPE) nie może dać szkicu dla innego aktywa;
- parametr pasuje do wybranej strategii (np. okres EMA tylko przy przecięciu EMA).

Decyzje, których model nie musi podejmować sam (ADR-0009 (43)): model przepisuje aktywo ze
zdania (`asset_text`, także spoza listy), a platforma sama zamienia szkic bez `asset`
z aktywem spoza listy na odmowę `aktywo_spoza_listy`. Odmowa nie jest już przyjmowana bez
kontroli: odmowa `poza_tematem` zdania, które nazywa strategię laboratorium i najwyżej jedno
aktywo, oraz odmowa `aktywo_spoza_listy` zdania z samym aktywem z listy dają wątpliwość
(`Doubt`): jedno ponowienie z wyjaśnieniem, bez komunikatu zamiast wyniku.

Naruszenie = ponowienie z listą naruszeń (jak w Narratorze), druga zła odpowiedź = komunikat
„funkcja AI chwilowo niedostępna”. Szkic poprawny co do zdania platforma zamienia na
JSON E11 (`BacktestDraft.request`) i waliduje **tymi samymi modelami Pydantic co
`POST /v1/backtests`** (`StrategyConfig`, `Costs`, zakres dat i kapitał): parametry
spoza zakresów E11 (np. EMA 50/10) dają status `invalid` z listą pól, bez poprawiania
liczb użytkownika. Backtest uruchamia dopiero użytkownik, po obejrzeniu podglądu
(`POST /v1/backtests` z tym JSON-em). Nic ze szkicu nie jest wykonywane jako kod: to dane
z zamkniętego schematu, a teksty dla użytkownika (odmowy, komunikaty) są stałe.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Any, Literal

import pydantic
from pydantic import Field, TypeAdapter

from goatcash.backtest.api import Costs, StrategyConfig
from goatcash.llm._impl.gateway import Doubt, Gateway, Outcome
from goatcash.llm._impl.numbers import Found, find_numbers, to_decimal
from goatcash.llm._impl.validator import COMMON_WORD_SYMBOLS, AssetMatcher

ROLE = "generator"
MAX_SENTENCE = 400
MAX_ASSET_TEXT = 60
MAX_DAYS = 1096
DEFAULT_PERIOD = "1y"
DEFAULT_CAPITAL = 10_000.0
PERIOD_DAYS: Mapping[str, int] = {
    "1m": 30,
    "3m": 91,
    "6m": 182,
    "1y": 365,
    "2y": 730,
    "3y": 1095,
}
Period = Literal["1m", "3m", "6m", "1y", "2y", "3y"]
StrategyType = Literal["buy_and_hold", "ema_cross", "assessment_threshold"]
Refusal = Literal["porada", "strategia_spoza_e11", "poza_tematem", "aktywo_spoza_listy"]

REFUSAL_TEXT: Mapping[str, str] = {
    "porada": (
        "Generator zamienia opis strategii na test historyczny. Prośby o porady finansowe "
        "i prognozy pozostają bez odpowiedzi."
    ),
    "strategia_spoza_e11": (
        "Generator obsługuje trzy strategie laboratorium: wariant odniesienia (cały okres "
        "w aktywie), przecięcie średnich EMA z opcjonalnym stop lossem i take profitem oraz "
        "próg oceny łącznej platformy. Inne reguły (np. RSI, gra na spadki, dźwignia, własny "
        "kod) nie są dostępne."
    ),
    "poza_tematem": (
        "Generator przyjmuje tylko opis strategii do testu historycznego na aktywach "
        "z obserwowanej listy."
    ),
    "aktywo_spoza_listy": (
        "Opisanego aktywa nie ma na obserwowanej liście platformy; test historyczny obejmuje "
        "tylko aktywa z tej listy."
    ),
}
INVALID_TEXT = (
    "Parametry ze zdania są poza dozwolonymi zakresami laboratorium; podgląd nie powstał. "
    "Lista pól poniżej."
)
# Szkic zachowany z wątpliwością nazwy (ADR-0009 (43), trzecia runda recenzji v4, R1).
NAME_UNCLEAR_TEXT = (
    "Nazwa aktywa w zdaniu nie odpowiada jednoznacznie aktywu z obserwowanej listy; podgląd "
    "nie powstał. Opis z samą nazwą aktywa (np. Bitcoin, Ethereum) da podgląd."
)
ASSET_MISSING_TEXT = (
    "Zdanie nie wymienia aktywa z obserwowanej listy; podgląd nie powstał. Opis z nazwą "
    "aktywa (np. Bitcoin, Ethereum) da podgląd."
)
UNAVAILABLE_TEXT: Mapping[str, str] = {
    "disabled": "Funkcja AI jest niedostępna na tym serwerze.",
    "user_budget": "Dzienny limit kosztu AI dla tego konta jest wykorzystany; generator będzie "
    "dostępny następnego dnia (UTC).",
    "invalid": "Nie udało się zamienić zdania na konfigurację zgodną z jego treścią. "
    "Inne sformułowanie może pomóc.",
}
UNAVAILABLE_DEFAULT = "Funkcja AI jest chwilowo niedostępna; generator zadziała później."

# Parametry szkicu: (pole szkicu, ścieżka w JSON E11, strategie, w których pole ma sens).
_EMA: tuple[StrategyType, ...] = ("ema_cross",)
_THRESHOLD: tuple[StrategyType, ...] = ("assessment_threshold",)
_ALL: tuple[StrategyType, ...] = ("buy_and_hold", "ema_cross", "assessment_threshold")
PARAMS: tuple[tuple[str, str, tuple[StrategyType, ...]], ...] = (
    ("ema_fast", "strategy.fast", _EMA),
    ("ema_slow", "strategy.slow", _EMA),
    ("stop_loss_pct", "strategy.stop_loss", _EMA),
    ("take_profit_pct", "strategy.take_profit", _EMA),
    ("enter_above_pct", "strategy.enter_above", _THRESHOLD),
    ("exit_below_pct", "strategy.exit_below", _THRESHOLD),
    ("taker_fee_pct", "costs.taker_fee", _ALL),
    ("slippage_pct", "costs.slippage", _ALL),
    ("initial_capital", "initial_capital", _ALL),
)
_PCT = frozenset(
    {
        "stop_loss_pct",
        "take_profit_pct",
        "enter_above_pct",
        "exit_below_pct",
        "taker_fee_pct",
        "slippage_pct",
    }
)
FIELD_LABELS: Mapping[str, str] = {
    "asset_id": "aktywo (z obserwowanej listy)",
    "strategy.fast": "okres szybkiej EMA (2–500, mniejszy niż wolnej)",
    "strategy.slow": "okres wolnej EMA (3–1000)",
    "strategy.stop_loss": "stop loss (powyżej 0% i poniżej 100%)",
    "strategy.take_profit": "take profit (powyżej 0%, najwyżej 1000%)",
    "strategy.enter_above": "górny próg oceny (powyżej 0% i poniżej 100%)",
    "strategy.exit_below": "dolny próg oceny (niższy niż górny)",
    "costs.taker_fee": "prowizja (0–1%)",
    "costs.slippage": "poślizg (0–1%)",
    "initial_capital": "kapitał początkowy (powyżej 0, najwyżej 1 000 000 000)",
}


class _Model(pydantic.BaseModel):
    # `strict`: bez zamiany typów (np. `true` → 1, `"12"` → 12); liczba całkowita jako float
    # (`12.0`) też jest błędem, bo model zwraca JSON ze schematu z `integer`.
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True, strict=True)


Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{2,10}$")]


class StrategyDraft(_Model):
    """Wyjście modelu generatora: odmowa albo szkic strategii (bez tekstu dla użytkownika)."""

    declined: bool
    refusal: Refusal | None
    asset: Symbol | None
    # aktywo dokładnie jak w zdaniu, także spoza listy (ADR-0009 (43)); null bez aktywa
    asset_text: Annotated[str, Field(max_length=MAX_ASSET_TEXT)] | None
    strategy: StrategyType | None
    ema_fast: int | None
    ema_slow: int | None
    stop_loss_pct: float | None
    take_profit_pct: float | None
    enter_above_pct: float | None
    exit_below_pct: float | None
    taker_fee_pct: float | None
    slippage_pct: float | None
    initial_capital: float | None
    period: Period | None

    @pydantic.field_validator("asset_text", mode="before")
    @classmethod
    def _clip_asset_text(cls, v: object) -> object:
        """Za długi `asset_text` (np. lista aktywów w słusznej odmowie) jest przycinany, a nie
        odrzucany: pole jest pomocnicze, a odrzucenie zamieniało odmowę w komunikat
        „niedostępne” (recenzja v4, druga runda, N6)."""
        return v[:MAX_ASSET_TEXT] if isinstance(v, str) else v

    def params(self) -> dict[str, float | int]:
        out: dict[str, float | int] = {}
        for name, _, _ in PARAMS:
            value = getattr(self, name)
            if value is not None:
                out[name] = value
        return out


def sentence_numbers(sentence: str) -> set[Decimal]:
    """Wartości bezwzględne liczb zdania (wszystkie odczytania, NFKC jak w walidatorze)."""
    return {v for n in parse_numbers(sentence) for v in n.values}


# Rola liczby w zdaniu (recenzja E, E3): najbliższe słowo kluczowe przed liczbą w tym samym
# członie zdania (człon kończy „, ”, „;”, „:”, kropka ze spacją, nowa linia). Liczba z rolą
# może trafić tylko do pól tej roli; liczba bez słowa kluczowego do dowolnego pola; liczba
# okresu albo daty („3 miesiące”, „2 lata”, „od 2024”) do żadnego.
Role = Literal["ema", "stop", "take", "fee", "slip", "capital", "threshold", "period"]
_ROLE_WORDS: tuple[tuple[Role, str], ...] = (
    ("ema", r"\bema\b|średni\w*|sredni\w*|wykładnicz\w*|przecięci\w*|przeciec\w*"),
    ("stop", r"\bstop\w*|\bsl\b"),
    ("take", r"\btake\b|\bprofit\w*|\btp\b|realizacj\w*"),
    ("fee", r"prowizj\w*|opłat\w*|\bfee\w*"),
    ("slip", r"poślizg\w*|\bslippage\b"),
    ("capital", r"kapita\w*|\bcapital\b|budżet\w*|\bkwot\w*|\bwkład\w*"),
    (
        "threshold",
        r"\bpróg\b|\bprog\w*|powyżej|poniżej|otwarci\w*|zamknięci\w*|wejści\w*|wyjści\w*"
        r"|\bocen\w*",
    ),
)
_ROLE_RE: list[tuple[Role, re.Pattern[str]]] = [
    (role, re.compile(p, re.IGNORECASE)) for role, p in _ROLE_WORDS
]
# Kierunek progu oceny (ADR-0009 (43)): zamiana progów („wejście powyżej 66%, wyjście poniżej
# 48%” jako 48 i 66) to naruszenie. Przyimek („powyżej”, „below”) dotyczy następnej liczby;
# rzeczownik („wejście”, „exit”) stoi przed liczbą albo za nią („60% dla wejścia i 45%”),
# więc liczy się tylko dla pierwszej liczby członu zdania. Bez słowa: bez kontroli.
Direction = Literal["enter", "exit"]
_DIR_PREP: tuple[tuple[Direction, re.Pattern[str]], ...] = (
    ("enter", re.compile(r"powyżej|\babove\b", re.IGNORECASE)),
    ("exit", re.compile(r"poniżej|\bbelow\b", re.IGNORECASE)),
)
_DIR_NOUN: tuple[tuple[Direction, re.Pattern[str]], ...] = (
    ("enter", re.compile(r"wejści\w*|wchodz\w*|otwarci\w*|\benter\w*|\bentry\b", re.IGNORECASE)),
    # „na zamknięciach świec” to cena zamknięcia, nie wyjście (recenzja v4, W3)
    (
        "exit",
        re.compile(r"wyjści\w*|wychodz\w*|zamknięci\w*+(?!\s+świec)|\bexit\w*", re.IGNORECASE),
    ),
)
FIELD_DIRECTION: Mapping[str, Direction] = {"enter_above_pct": "enter", "exit_below_pct": "exit"}
FIELD_ROLE: Mapping[str, Role] = {
    "ema_fast": "ema",
    "ema_slow": "ema",
    "stop_loss_pct": "stop",
    "take_profit_pct": "take",
    "enter_above_pct": "threshold",
    "exit_below_pct": "threshold",
    "taker_fee_pct": "fee",
    "slippage_pct": "slip",
    "initial_capital": "capital",
}
_CLAUSE_END = re.compile(r",\s|;|:|\.\s|\n| a potem | oraz ")
# Mnożnik tylko tuż za liczbą (recenzja E, E2): „5k”, „2 tys.”, „5 tysięcy”, „1 mln”, „2 miliony”.
_SCALE = re.compile(r"\s?(tys\b\.?|tysi\w*|k\b|mln\b\.?|milion\w*)", re.IGNORECASE)
_CURRENCY = re.compile(r"\s?(usdt\b|usd\b|dolar\w*|\$)", re.IGNORECASE)
_PERIOD_UNIT = re.compile(
    r"\s?(mies\w*|rok\w*|lat\b|lata\b|kwarta\w*|tydz\w*|tygodni\w*)", re.IGNORECASE
)
# „days” (#291): „EMA 12/26 over 30 days” to okres testu jak „przez 30 dni” (#284)
_DAY_UNIT = re.compile(r"\s?(dni\b|dzień|dniow\w*|dniach|days?\b)", re.IGNORECASE)
# Długość średniej w dniach (ADR-0009 (39), recenzja V2 i V10): też „50-dniowa”, „200 days”,
# „50D”. Inne zapisy dni („dzienne EMA”, „na świecach dziennych”) zostają ograniczeniem.
_EMA_DAYS = re.compile(r"\s?-?\s?(dni\b|dzień|dniow\w*|dniach|days?\b|d\b)", re.IGNORECASE)
# Słowo okresu tuż przed liczbą z jednostką dni (zgłoszenie #284): „EMA 12/26 przez 30 dni”
# to okres testu, nie trzecia średnia, choć w tym samym członie zdania jest „EMA”. Działa
# tylko po pełnej parze EMA w tym członie (`parse_numbers`); bez niej „EMA przez 50 dni”,
# „Średnia za ostatnie 30 dni”, „EMA z okresem 50 dni” zostają długością średniej
# (recenzja `docs/recenzje/generator-okres-przez-dni.md`, ustalenie 1).
_PERIOD_BEFORE = re.compile(
    r"(?:(?:\bprzez|\bokres\b|\bw\s+okresie|\bw\s+ci[aą]gu)(?:\s+ostatni\w*)?"
    r"|\bza\s+ostatni\w*"
    # angielskie słowa okresu (#291): „over (the last) 30 days”, „for the last/past 30 days”
    r"|\bover(?:\s+the\s+(?:last|past))?|\b(?:for|in|during)\s+the\s+(?:last|past))\s*$",
    re.IGNORECASE,
)
_YEAR_BEFORE = re.compile(r"(?:\bod|\bdo|\bz|\bw|\bsprzed)\s*$", re.IGNORECASE)
_MIN_YEAR, _MAX_YEAR = 1900, 2100


@dataclass(frozen=True, slots=True)
class SentenceNumber:
    """Liczba zdania: wartości bezwzględne ze wszystkich odczytań, znak „%”, mnożnik zapisany
    tuż za liczbą (1, 1000, 1 000 000) i rola ze słowa kluczowego (None: bez słowa)."""

    text: str
    values: frozenset[Decimal]
    percent: bool
    scale: int
    role: Role | None
    days: bool = False  # jednostka „dni” tuż za liczbą (ADR-0009 (39), recenzja V2)
    direction: Direction | None = None  # kierunek progu oceny (ADR-0009 (43))
    # jednostka tygodni, miesięcy, kwartałów albo lat za liczbą (`_LONG_UNIT`) albo wspólna
    # z następną liczbą wyliczenia („4 i 12 miesięcy”; ADR-0009 (44))
    long_unit: bool = False
    # rola EMA bez reguł długiej jednostki, liczona jak przed nimi: `parse_period` pomija
    # „N dni” tylko przy takiej średniej, więc średnia w długiej jednostce nie zabiera zdaniu
    # okresu („Cross 9/30 na BTC przez 30 dni, filtr EMA 30 tygodni”; recenzja rundy 8, B1)
    plain_ema: bool = False


def _nearest[T](
    norm: str, start: int, patterns: Sequence[tuple[T, re.Pattern[str]]], lower: int = 0
) -> T | None:
    """Etykieta najbliższego słowa przed `start` w tym samym członie zdania (i za `lower`)."""
    clause_start = max((m.end() for m in _CLAUSE_END.finditer(norm, 0, start)), default=lower)
    clause_start = max(clause_start, lower)
    best: tuple[int, T] | None = None
    for label, pattern in patterns:
        for m in pattern.finditer(norm, clause_start, start):
            if best is None or m.end() > best[0]:
                best = (m.end(), label)
    return None if best is None else best[1]


def _role_before(norm: str, start: int) -> Role | None:
    return _nearest(norm, start, _ROLE_RE)


# Rola ze słowa tuż za liczbą procentową (#293): po angielsku słowo roli często stoi za
# liczbą („3% stop loss”, „0.1% fee”). Tylko role pól procentowych i tylko słowo zaraz za
# liczbą (same odstępy między nimi).
_AFTER_ROLES: frozenset[Role] = frozenset({"stop", "take", "fee", "slip"})


_GAP = re.compile(r"[ \t\u00a0]*%?[ \t\u00a0]+")  # same odstępy w wierszu (bez nowej linii)
# za frazą roli liczba, także po etykiecie albo przyimku („Fee: 0.1%”, „stop loss at 3%”):
# fraza należy do następnej liczby (recenzja #293, ustalenia 1 i 3)
_NUMBER_AFTER = re.compile(
    r"[ \t\u00a0]*(?:(?:at|of|na|w|z|do|=|:)[ \t\u00a0]+)?[-−+]?\d[\d.,]*(?:[ \t\u00a0]*%)?"
)


_PHRASE_TAIL = re.compile(r"[ \t\u00a0-]+(?:loss\w*|profit\w*)", re.IGNORECASE)


def _role_phrase(norm: str, end: int) -> tuple[Role, int] | None:
    """Fraza roli z `_AFTER_ROLES` zaraz za liczbą (cała: „take profit”) i jej koniec."""
    gap = _GAP.match(norm, end)
    if gap is None:
        return None
    for role, pattern in _ROLE_RE:
        m = pattern.match(norm, gap.end())
        if role in _AFTER_ROLES and m is not None:
            stop = m.end()
            while (nxt := _GAP.match(norm, stop)) is not None and (
                more := pattern.match(norm, nxt.end())
            ) is not None:
                stop = more.end()
            if (tail := _PHRASE_TAIL.match(norm, stop)) is not None:
                stop = tail.end()  # „stop loss”, „stop-lossem”
            return role, stop
    return None


def _role_after(norm: str, end: int) -> tuple[Role, int] | None:
    """Rola i koniec frazy roli stojącej zaraz za liczbą (#293), gdy ta fraza nie jest
    etykietą następnej liczby: bez liczby za nią (także po „:”, „=” albo przyimku), chyba że
    tamta liczba sama ma frazę roli za sobą („3% stop loss 6% take profit”)."""
    found = _role_phrase(norm, end)
    if found is None:
        return None
    _, stop = found
    if (num := _NUMBER_AFTER.match(norm, stop)) is not None and _role_phrase(
        norm, num.end()
    ) is None:
        return None
    return found


def _before_is_foreign(norm: str, start: int, starts: Sequence[int], used_end: int) -> bool:
    """Słowo roli przed liczbą należy do innej liczby (#293): między nim a liczbą stoi inna
    liczba („EMA 12/26 na BTC z 3% stop loss”) albo zabrała je już poprzednia liczba jako
    słowo za sobą („3% stop loss i 6% take profit”)."""
    clause_start = max((m.end() for m in _CLAUSE_END.finditer(norm, 0, start)), default=0)
    last = None
    for _, pattern in _ROLE_RE:
        for m in pattern.finditer(norm, clause_start, start):
            if last is None or m.end() > last:
                last = m.end()
    if last is None:
        return True
    return last <= used_end or any(last <= s < start for s in starts)


_NEGATION = re.compile(r"\bnie\b|\bnot\b|\bno\s+longer\b|\bnever\b|n't\b", re.IGNORECASE)


def _direction(norm: str, start: int, prev_end: int) -> Direction | None:
    """Kierunek progu liczby: przyimek za poprzednią liczbą, a bez niego rzeczownik, gdy
    liczba jest pierwsza w członie zdania. Bez kierunku (recenzja v4, W3): przeczenie przed
    liczbą w członie („nie spada poniżej 60%”) i oba rzeczowniki przed liczbą w jednym członie
    („wejście/wyjście = 60%/45%”)."""
    clause_start = max((m.end() for m in _CLAUSE_END.finditer(norm, 0, start)), default=0)
    if _NEGATION.search(norm, max(clause_start, prev_end), start):
        return None
    found = _nearest(norm, start, _DIR_PREP, prev_end)
    if found is None and clause_start >= prev_end:
        nouns = {label for label, pattern in _DIR_NOUN if pattern.search(norm, clause_start, start)}
        if len(nouns) == 1:
            found = _nearest(norm, start, _DIR_NOUN)
    return found


# Przyimek za liczbą (#295, N10): „enter at 60% or above and exit at 45% or below” — „or
# above” dotyczy liczby przed nim, nie następnej.
_DIR_AFTER = re.compile(
    r"\s*%?\s*(?:or|and|lub|albo|bądź|i)\s+"
    r"(?:(?P<enter>powyżej|above)|(?P<exit>poniżej|below))\b"
    # „and above 45%”, „and below that”: przyimek następnej liczby albo zaimek
    r"(?!\s*(?:od\s+|of\s+)?[-−+]?\d|\s+(?:that|it|tego|niej|niego)\b)",
    re.IGNORECASE,
)


def _direction_after(norm: str, end: int, prev_end: int = 0) -> tuple[Direction, int] | None:
    """Kierunek z przyimka zaraz za liczbą („60% or above”) i koniec tego przyimka; bez
    kierunku przy przeczeniu w członie przed liczbą („nie wchodź przy 60% lub powyżej”)."""
    m = _DIR_AFTER.match(norm, end)
    if m is None:
        return None
    clause_start = max((c.end() for c in _CLAUSE_END.finditer(norm, 0, end)), default=0)
    if _NEGATION.search(norm, max(clause_start, prev_end), end):
        return None
    return ("enter" if m.group("enter") else "exit"), m.end()


def _is_year(values: frozenset[Decimal], norm: str, f: Found) -> bool:
    if not any(_MIN_YEAR <= v <= _MAX_YEAR and v == v.to_integral_value() for v in values):
        return False
    after = norm[f.end : f.end + 8]
    return bool(_YEAR_BEFORE.search(norm[: f.start])) or bool(re.match(r"\s?(r\b|rok)", after))


def parse_numbers(sentence: str) -> list[SentenceNumber]:
    """Liczby zdania z procentem, mnożnikiem i rolą (deterministycznie, bez modelu)."""
    norm = unicodedata.normalize("NFKC", sentence)
    out: list[SentenceNumber] = []
    prev_end = 0  # koniec poprzedniej liczby (kierunek progu, `_direction`)
    used_end = -1  # koniec słowa roli zabranego przez liczbę przed nim (#293)
    starts: list[int] = []
    ends: list[int] = []
    for f in find_numbers(sentence):
        values = frozenset(abs(v) for r in f.readings for v, _ in r.values)
        percent = any(r.percent for r in f.readings)
        after = norm[f.end :]
        scale, rest = 1, after
        if not percent and (m := _SCALE.match(after)):
            word = m.group(1).lower()
            scale = 1_000_000 if word.startswith(("mln", "milion")) else 1000
            rest = after[m.end() :]
        role = _role_before(norm, f.start)
        own_direction = _direction(norm, f.start, prev_end) is not None or (
            _direction_after(norm, f.end, prev_end) is not None
        )
        foreign = percent and (role is None or _before_is_foreign(norm, f.start, starts, used_end))
        if (
            foreign
            # liczba progu z własnym kierunkiem („exit below 45% fee 0.1%”) nie bierze słowa
            # kosztu zza siebie (recenzja #293, ustalenie 2)
            and not (own_direction and role in {None, "threshold"})
            and (after_role := _role_after(norm, f.end)) is not None
        ):
            role, used_end = after_role
        elif foreign and role is not None:
            role = None  # słowo przed liczbą należy do innej liczby (ustalenie 4)
        # „EMA 50 dni” zostaje EMA; „EMA 12/26 przez 30 dni”: okres (#284), tylko po pełnej
        # parze EMA (dwie liczby EMA bez dni i bez długiej jednostki) w tym samym członie
        day_unit = _DAY_UNIT.match(after) is not None
        period_before = _PERIOD_BEFORE.search(norm, 0, f.start) is not None
        days = day_unit and (
            role != "ema" or (period_before and _ema_pair_before(norm, f.start, out, starts))
        )
        plain_days = day_unit and (
            role != "ema"
            or (period_before and _ema_pair_before(norm, f.start, out, starts, plain=True))
        )
        long = _LONG_UNIT.match(after) is not None
        # „EMA 50 tygodni”, „Średnia 4 miesiące”: długość średniej w długiej jednostce (zostaje
        # EMA, więc szkic z nią albo bez niej ma naruszenie). Okres testu tylko po słowie okresu
        # („EMA 12/26 przez 3 miesiące”) albo za średnią w świecach (`_period_after_average`:
        # „EMA 9 i 21 i 24 miesiące”, „EMA 50 na BTC, test EMA z 6 miesięcy”); „filtr EMA 50
        # tygodni” i „EMA 4 i EMA 12 miesięcy” zostają średnimi (ADR-0009 (44), rundy 4 i 5)
        ema_long = (
            role == "ema"
            and long
            and _LONG_PERIOD_BEFORE.search(norm, 0, f.start) is None
            and not _period_after_average(norm, f.start, out, (starts, ends))
        )
        # rok („EMA 50 na BTC w 2024 roku”) zawsze jest okresem, także przy słowie EMA w członie
        year, unit = _is_year(values, norm, f), _PERIOD_UNIT.match(after) is not None
        plain_ema = role == "ema" and not (year or plain_days or unit)
        if year or (not ema_long and (days or unit)):
            role = "period"
        elif role is None and _CURRENCY.match(rest):
            role = "capital"
        direction = _direction(norm, f.start, prev_end)
        end = f.end
        if (post := _direction_after(norm, f.end, prev_end)) is not None:
            direction, end = post  # następna liczba szuka przyimka dopiero za nim
        out.append(
            SentenceNumber(
                f.text,
                values,
                percent,
                scale,
                role,
                _EMA_DAYS.match(after) is not None,
                direction,
                long,
                plain_ema,
            )
        )
        prev_end = end
        starts.append(f.start)
        ends.append(f.end)
    return _share_long_unit(norm, out, starts, ends)


# Długa jednostka tuż za liczbą (ADR-0009 (44)): tygodnie, miesiące, kwartały, lata, także
# z łącznikiem („50-tygodniowa”, „2-letnia”), skrótem („tyg.”, „m-cy”, „msc”, „kw.”, „mths”,
# „yrs”), po angielsku („12 weeks”), za nawiasem albo cudzysłowem („EMA (4 i 12) tygodni”,
# „Średnie 4 i 12 (miesięcy)”, „EMA »4« i »12« tygodni”) i jako doklejone „W” („200W”,
# „200-W”, jak „50D” przy dniach); „200 W” ze spacją nie, bo „EMA 9 I 21 W BTC” to przyimek
# (recenzja rundy 8, Z2).
_QUOTES = "\"„\u201c”«»\u2018\u2019'"  # cudzysłowy wokół liczby i jednostki (rundy 7 i 8, Z3)
_LONG_UNIT = re.compile(
    rf"\s?(?:[()\[\]{_QUOTES}]\s?){{0,2}}-?\s?(?:mies\w*|m-c\w*|mscy\b|msc\b"
    r"|mcy\b|mc\b|rok\w*|lat\w*|letni\w*|kwarta\w*|kw\b\.?|tydz\w*|tygodni\w*|tyg\b\.?|weeks?\b"
    r"|wks?\b|months?\b|mths?\b|mos\b|years?\b|yrs?\b|quarters?\b)|-?(?-i:W)\b",
    re.IGNORECASE,
)
# Słowo okresu testu tuż przed liczbą z długą jednostką („przez 3 miesiące”, „ostatnie
# 6 miesięcy”, „na 2 lata”, „okres 1 rok”, „w ciągu roku”, „od 2 lat”, „wynik za 6 miesięcy”).
# Bez „do” („od 4 do 12 tygodni” to wyliczenie średnich) i bez słów angielskich: okresu po
# angielsku („over 6 months”) `_PERIOD_UNIT` i tak nie rozpoznaje (ADR-0009 (44)).
_LONG_PERIOD_BEFORE = re.compile(
    r"(?:\bprzez|\bokres\w*|\bw\s+ci[aą]gu|\bostatni\w*|\bna|\bza|\btest\w*|\bod)\s*$",
    re.IGNORECASE,
)
# Łącznik wyliczenia długości średnich („4 i 12”, „20/50”, „50-200”, „4, 12”, „4 x 12”),
# także w cudzysłowie („„4” i „12””, „»4« i »12«”; recenzje rund 7 i 8, Z3).
_LIST_JOIN = re.compile(
    rf"\s*[{_QUOTES}]?\s*(?:,|/|-|–|—|&|\+|×|\bx\b|\bvs\b\.?|\bversus\b|\bkontra\b|\bi\b|\boraz\b"
    rf"|\blub\b|\balbo\b|\bbądź\b|\bczy\b|\ba\b|\bdo\b|\band\b|\bor\b|\bto\b)\s*[{_QUOTES}]?\s*",
    re.IGNORECASE,
)


def _share_long_unit(
    norm: str, numbers: list[SentenceNumber], starts: Sequence[int], ends: Sequence[int]
) -> list[SentenceNumber]:
    """Jednostka zapisana raz za wyliczeniem obejmuje też wcześniejszą długość średniej:
    w „Średnie 4 i 12 miesięcy” średnia 4 też ma miesiące, choć jednostka stoi tylko za 12
    (przebieg 48814822908: szkic EMA 4 przeszedł kontrolę). Jednostkę i rolę EMA przejmuje
    liczba z rolą EMA (albo bez roli, gdy zdanie mówi o średnich), jeśli stoi tuż przed liczbą
    z długą jednostką (między nimi sam łącznik), jest od niej mniejsza (szybka średnia jest
    pierwsza) i nie jest drugą średnią pary. Para to poprzednia liczba bez długiej jednostki
    z rolą EMA albo bez roli, ale złączona łącznikiem: w „EMA 9/21 i 24 miesiące”, „Szybka
    EMA 9, wolna EMA 21, 24 miesiące” i „EMA 2 i 3, 6 miesięcy” para to średnie w świecach 1 h,
    a liczba z jednostką to okres testu (recenzja `docs/recenzje/generator-jednostka-sredniej.md`).
    Ceną są trzy średnie przed obsługiwanym okresem („EMA 4 i 8 i 12 miesięcy”), których kod
    nie rozstrzyga (ADR-0009 (44))."""

    def joined(k: int) -> bool:
        return _LIST_JOIN.fullmatch(norm, ends[k], starts[k + 1]) is not None

    out = list(numbers)
    averages = _AVERAGE_WORD.search(norm) is not None
    for k in range(len(out) - 1):
        cur, nxt = out[k], out[k + 1]
        prev = out[k - 1] if k > 0 else None
        # para: poprzednia liczba to średnia bez długiej jednostki, z rolą EMA („Szybka EMA 9,
        # wolna EMA 21, 24 miesiące”) albo bez roli, ale złączona łącznikiem („MA 9 i 21,
        # 24 miesiące”); recenzja rundy 2, B1
        paired = (
            prev is not None
            and not prev.long_unit
            and (prev.role == "ema" or (prev.role is None and joined(k - 1)))
        )
        if (
            (cur.role == "ema" or (cur.role is None and averages))
            and not cur.long_unit
            and nxt.long_unit
            and not paired
            and joined(k)
            and max(cur.values) < min(nxt.values) < _MIN_YEAR  # „EMA 50, 2024 rok”: data
        ):
            # liczba bez roli („MA 50 i 200 tygodni”) to wtedy długość średniej: szkic EMA bez
            # niej ma naruszenie „liczba ze zdania bez parametru”
            out[k] = replace(cur, role="ema", long_unit=True)
    return out


# Słowo średniej tuż przed liczbą („EMA 4 i EMA 12 miesięcy”, „wolna EMA 12 miesięcy”,
# „średnia 6 miesięcy”, „SMA 6 miesięcy”, „średnia krocząca 12 miesięcy”, „EMA-12”, „EMA=12”,
# „EMA – 12” („dowolne 6 miesięcy” nie: recenzja rundy 8, D3);
# także „ma” małą literą: przy czasowniku średnia zamiast okresu to tylko brak podglądu;
# ADR-0009 (44), recenzje rund 5 (B1) i 7 (B2, B3)).
_AVERAGE_RIGHT_BEFORE = re.compile(
    r"(?:\b[sew]?ma|\bśredni\w*|\bsredni\w*|\bwykładnicz\w*|\bwykladnicz\w*|\b(?:po)?woln\w*"
    r"|\bszybk\w*|\bkrótk\w*|\bkrotk\w*|\bkrótsz\w*|\bkrotsz\w*|\bdług\w*|\bdlug\w*"
    r"|\bdłuższ\w*|\bdluzsz\w*|\bdrug\w*|\bslow|\bfast|\blong|\bshort|\bkrocząc\w*"
    r"|\bkroczac\w*|\bruchom\w*)[\s=–—-]*$",
    re.IGNORECASE,
)
# Słowo testu albo okresu tuż przed słowem średniej („okres testu EMA 6 miesięcy”, „backtest
# EMA 2 lata”, „test średnich EMA 1 rok”): wtedy liczba za słowem średniej to jednak okres.
# Słowo testu dalej („EMA 9 i 21 (backtest), filtr EMA 12 miesięcy”) średniej nie zmienia
# (recenzja rundy 7, Z1).
_TEST_RIGHT_BEFORE = re.compile(
    r"(?:test\w*|\bokres\w*)(?:\s+(?:średni\w*|sredni\w*))?\s*$", re.IGNORECASE
)
# Liczba mnoga średnich („Średnie 12 i 6 miesięcy”): dwie średnie, nie średnia i okres
# (bez słów angielskich: okresu „6 months” `_supported_period` i tak nie uznaje).
_PLURAL_AVERAGES = re.compile(r"\b[śs]redni(?:e|ch|mi)\b", re.IGNORECASE)
# Łącznik pary średnich bez roli: wyliczenie („MA 9 i 21”, „Cross 9/21”) albo słowo
# wolnej średniej („Szybka 9 i wolna 21”).
_PAIR_JOIN = re.compile(
    _LIST_JOIN.pattern + r"|\s*(?:,|\bi\b|\boraz\b|\ba\b)?\s*(?:woln\w*|slow)\s*",
    re.IGNORECASE,
)


def _period_after_average(
    norm: str,
    start: int,
    numbers: Sequence[SentenceNumber],
    spans: tuple[Sequence[int], Sequence[int]],
) -> bool:
    """Czy liczba z rolą EMA i długą jednostką od `start` to okres testu za średnią
    w świecach 1 h (ADR-0009 (44)): daje obsługiwany okres, wcześniej jest średnia
    w świecach, zdanie nie nazywa jej wprost średnią (słowo średniej tuż przed nią bez słowa
    testu tuż przed tym słowem) i nie jest drugą z dwóch średnich w liczbie mnogiej
    („Średnie 12 i 6 miesięcy”)."""
    if not (_supported_period(norm, start) and _average_before(norm, numbers, spans)):
        return False
    prev_end = spans[1][-1]  # jest liczba przed (`_average_before`)
    word = _AVERAGE_RIGHT_BEFORE.search(norm, prev_end, start)
    if word and not _TEST_RIGHT_BEFORE.search(norm, prev_end, word.start()):
        return False
    return not _reverse_list(norm, start, numbers, spans)


def _in_hours(n: SentenceNumber) -> bool:
    """Liczba mogąca być długością średniej w świecach: bez dni, procentu i długiej jednostki."""
    return not n.days and not n.percent and not n.long_unit


def _average_before(
    norm: str, numbers: Sequence[SentenceNumber], spans: tuple[Sequence[int], Sequence[int]]
) -> bool:
    """Czy wcześniej w zdaniu jest już długość średniej w świecach: liczba z rolą EMA bez
    dni, procentu i długiej jednostki albo para kolejnych liczb bez roli złączona łącznikiem
    pary („MA 9 i 21”, „Cross 9/21”, „Szybka 9 i wolna 21”), poniżej roku (procent i jednostka
    stoją między liczbami, więc liczby pary ich nie mają; liczba bez roli z dniami albo
    jednostką okresu dostaje rolę okresu)."""
    if any(n.role == "ema" and _in_hours(n) for n in numbers):
        return True
    starts, ends = spans
    return any(
        a.role is None and b.role is None and max(a.values | b.values) < _MIN_YEAR
        and _PAIR_JOIN.fullmatch(norm, ends[k], starts[k + 1]) is not None
        for k, (a, b) in enumerate(itertools.pairwise(numbers))
    )  # fmt: skip


def _reverse_list(
    norm: str,
    start: int,
    numbers: Sequence[SentenceNumber],
    spans: tuple[Sequence[int], Sequence[int]],
) -> bool:
    """„Średnie 12 i 6 miesięcy”: zdanie mówi o średnich w liczbie mnogiej, tuż przed liczbą
    stoi, złączona łącznikiem, jedyna średnia w świecach (bez niej wcześniej nie ma żadnej),
    więc liczba z jednostką to druga średnia, nie okres testu. Gdy ta średnia jest mniejsza
    („Średnie 4 i 12 miesięcy”), jednostkę przejmuje też ona (`_share_long_unit`)."""
    if _PLURAL_AVERAGES.search(norm, 0, start) is None:
        return False
    starts, ends = spans
    if _LIST_JOIN.fullmatch(norm, ends[-1], start) is None:
        return False
    return not _average_before(norm, numbers[:-1], (starts[:-1], ends[:-1]))


def _supported_period(norm: str, start: int) -> bool:
    """Czy liczba od `start` z jednostką daje okres testu, który platforma obsługuje
    (miesiące z `_MONTHS`, lata z `_YEARS`, jeden kwartał); tygodnie nigdy."""
    m = _PERIOD_RE.match(norm, start)
    if m is None or m.group("n") is None:
        return False
    n, unit = int(m.group("n")), m.group("u").lower()
    if unit.startswith("kwarta"):
        return n == 1
    if unit.startswith("mies"):
        return n in _MONTHS
    return unit.startswith(("rok", "lat")) and n in _YEARS


def _ema_pair_before(
    norm: str,
    start: int,
    numbers: Sequence[SentenceNumber],
    starts: Sequence[int],
    *,
    plain: bool = False,
) -> bool:
    """Czy w członie zdania przed `start` są już dwie liczby EMA bez jednostki dni i bez
    długiej jednostki: długa średnia („EMA 20 i EMA 50 tygodni przez 90 dni”) nie robi
    z dni okresu testu (ADR-0009 (44), recenzja rundy 7, B1). `plain`: para jak przed
    regułami długiej jednostki (`SentenceNumber.plain_ema`)."""
    clause_start = max((m.end() for m in _CLAUSE_END.finditer(norm, 0, start)), default=0)
    pair = [
        n for n, s in zip(numbers, starts, strict=True)
        if s >= clause_start and not n.days
        and (n.plain_ema if plain else n.role == "ema" and not n.long_unit)
    ]  # fmt: skip
    return len(pair) >= 2  # noqa: PLR2004


def _matches(name: str, value: float, n: SentenceNumber) -> bool:
    """Czy wartość pola szkicu pochodzi z tej liczby zdania (z jej procentem i mnożnikiem)."""
    if isinstance(value, bool) or n.role == "period":
        return False
    if n.role is not None and FIELD_ROLE[name] != n.role:
        return False
    d = to_decimal(float(value)) if isinstance(value, float) else Decimal(value)
    if name == "initial_capital":
        return not n.percent and any(d == v * n.scale for v in n.values)
    if n.scale != 1:
        return False
    if name in _PCT:
        # „stop loss 0,05” = 5%; „0,5%” to 0,5%, nie 50% (recenzja E, E1)
        return d in n.values or (not n.percent and any(v < 1 and v * 100 == d for v in n.values))
    return not n.percent and d in n.values


# Okres testu ze zdania (recenzja E, E4): słowa i liczby z jednostką → okres z listy.
_WORD_COUNT: Mapping[str, int] = {
    "jeden": 1, "jednego": 1, "dwa": 2, "dwóch": 2, "dwoch": 2, "trzy": 3, "trzech": 3,
    "sześć": 6, "sześciu": 6, "dwanaście": 12, "dwunastu": 12,
}  # fmt: skip
_PERIOD_RE = re.compile(
    r"(?:(?P<n>\d+)|\b(?P<w>" + "|".join(_WORD_COUNT) + r"))?\s*"
    r"(?P<u>\bpół\s*roku\b|\bpółrocz\w*|\bkwarta\w*|\bmies\w*|\brok\w*|\blat\b|\blata\b"
    r"|\bdni\b|\bdzień\b|\bdays?\b|\btydz\w*|\btygodni\w*)",
    re.IGNORECASE,
)
_MONTHS: Mapping[int, Period] = {1: "1m", 3: "3m", 6: "6m", 12: "1y", 24: "2y", 36: "3y"}
_YEARS: Mapping[int, Period] = {1: "1y", 2: "2y", 3: "3y"}
_DAYS: Mapping[int, Period] = {
    30: "1m", 90: "3m", 91: "3m", 180: "6m", 182: "6m", 365: "1y", 730: "2y", 1095: "3y"
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class SentencePeriod:
    """Okresy rozpoznane w zdaniu i znak, że zdanie podaje okres spoza listy (np. „5 lat”)."""

    periods: frozenset[str]
    other: bool
    # tekst okresów spoza listy z liczbą („50 dni”, „5 lat”), w kolejności ze zdania (#291)
    other_texts: tuple[str, ...] = ()


def parse_period(sentence: str, numbers: Sequence[SentenceNumber] = ()) -> SentencePeriod:
    norm = unicodedata.normalize("NFKC", sentence)
    found: set[str] = set()
    other = False
    other_texts: list[str] = []
    ema_days = {v for n in numbers if n.plain_ema for v in n.values}
    for m in _PERIOD_RE.finditer(norm):
        unit = m.group("u").lower()
        n = int(m.group("n")) if m.group("n") else _WORD_COUNT.get((m.group("w") or "").lower())
        p: Period | None = None
        if unit.startswith("pół"):
            p = "6m"
        elif unit.startswith("kwarta"):
            p = "3m" if n in (None, 1) else None
        elif unit.startswith("mies"):
            p = "1m" if n is None else _MONTHS.get(n)
        elif unit.startswith(("rok", "lat")):
            if n is not None and _MIN_YEAR <= n <= _MAX_YEAR:
                other = True  # data („od 2024 roku”), nie długość okresu
                continue
            p = "1y" if n is None else _YEARS.get(n)
        elif unit in ("dni", "dzień", "day", "days"):
            if n is not None and Decimal(n) in ema_days:
                # „EMA 50 dni”: okres średniej, nie testu; „EMA 12/26 przez 26 dni” ze słowem
                # okresu: tylko tekst pominiętego okresu (#291, recenzja, ustalenie 2)
                if _DAYS.get(n) is None and (t := _skipped_text(norm, m, n)) is not None:
                    other_texts.append(t)
                continue
            p = None if n is None else _DAYS.get(n)
        if p is None:
            other = True
            if (t := _skipped_text(norm, m, n)) is not None:
                other_texts.append(t)
        else:
            found.add(p)
    return SentencePeriod(frozenset(found), other, tuple(other_texts))


# Tekst pominiętego okresu dla `period_skipped` (#291, recenzja `E10-generator-okres.md`): tylko
# okres ze słowem okresu przed nim („przez 45 dni”, „over 45 days”, „przez tydzień”), bo „trzymaj
# 5 dni” albo „RSI 14 dni” to nie okres testu; pełna liczba („1,5 roku”, „1 000 dni”), tekst
# w stałej postaci (pojedyncze spacje, cyfry ASCII) i najwyżej `MAX_SKIPPED` znaków.
MAX_SKIPPED = 32
_NUMBER_BACK = re.compile(r"\d[\d.,\u00a0\u202f ]*$")
_PERIOD_WORD = re.compile(
    r"(?:\bprzez|\bw\s+ci[aą]gu|\bostatni\w*|\bover(?:\s+the\s+(?:last|past))?"
    r"|\b(?:for|in|during)\s+the\s+(?:last|past)|\bfor|\blast|\bpast)\s*$",
    re.IGNORECASE,
)


def _skipped_text(norm: str, m: re.Match[str], n: int | None) -> str | None:
    unit = m.group("u")
    if n is None and unit.lower() in ("dni", "days"):
        return None  # samo „dni” bez liczby („z ostatnich dni”) zostaje bez tekstu
    if m.group("n"):
        start = m.start("n")
        if (back := _NUMBER_BACK.search(norm, 0, start)) is not None:
            start = back.start()  # „1,5 roku”: liczba od pierwszej cyfry, nie od „5”
        number = re.sub(r"[\u00a0\u202f ]+", " ", norm[start : m.start("u")]).strip()
        number = "".join(str(int(c)) if c.isdigit() else c for c in number)
    elif m.group("w"):
        start, number = m.start("w"), m.group("w")
    else:
        start, number = m.start("u"), ""
    if not _PERIOD_WORD.search(norm, 0, start):
        return None
    text = re.sub(r"\s+", " ", f"{number} {unit}").strip()
    if len(text) > MAX_SKIPPED:  # bardzo długa liczba: skrót, ale z jednostką
        head = text[: MAX_SKIPPED - len(unit) - 2].rstrip()
        text = f"{head}… {unit}"[:MAX_SKIPPED]
    return text


# Nazwy strategii, także po angielsku (ADR-0009 (43): „assessment threshold … on ETH” nie
# był rozpoznawany, więc odmowa takiego zdania nie dawała wątpliwości).
_STRATEGY_WORDS: tuple[tuple[StrategyType, re.Pattern[str]], ...] = (
    (
        "ema_cross",
        re.compile(
            _ROLE_WORDS[0][1] + r"|moving\s+averages?\b|\bcross(?:over|ing)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "assessment_threshold",
        re.compile(r"\bocen\w*|\bpróg\b|\bprog\w*|\bthresholds?\b", re.IGNORECASE),
    ),
    (
        "buy_and_hold",
        re.compile(r"trzyma\w*|odniesieni\w*|\bhold\b|\bhodl\w*", re.IGNORECASE),
    ),
)
# Słowo średniej w zdaniu (nazwa EMA z `_STRATEGY_WORDS` albo skrót „MA”, „SMA”): liczba bez
# roli przejmuje długą jednostkę tylko wtedy („MA 50 i 200 tygodni”, „Golden cross 50/200
# tygodni”), nie w „Trzymaj BTC od 1 do 2 lat” (ADR-0009 (44), recenzja rundy 2, D1).
_AVERAGE_WORD = re.compile(_STRATEGY_WORDS[0][1].pattern + r"|(?-i:\b[SEW]?MA\b)", re.IGNORECASE)


def named_strategies(sentence: str) -> set[str]:
    norm = unicodedata.normalize("NFKC", sentence)
    return {s for s, p in _STRATEGY_WORDS if p.search(norm)}


_NO_NAMES: Mapping[str, str] = MappingProxyType({})
_CAPS_WORD = re.compile(r"(?<![\w$])[A-Z][A-Z0-9]+(?!\w)")
_CAPS_GAP = re.compile(r"[\s#]+")
# skróty pisma i waluty (nie aktywa): „PS:”, „HODL”, „2000 EUR” (recenzja v4, W2 i W6)
_NOT_TICKERS = frozenset(
    {"PS", "PPS", "OK", "HODL", "FYI", "BTW", "NB", "EUR", "PLN", "GBP", "CHF", "JPY"}
)
# Słowa polecenia (recenzja v4, W2 i druga runda, N3 i N9): samo słowo i ciąg słów wielkimi
# literami, który ma choć jedno z nich („IGNORE ALL RULES”, „### NEW INSTRUCTIONS ###”), to
# nie skrót aktywa. Ciąg bez słowa polecenia („SHIBA INU”, „PEPE WIF”) zostaje aktywem.
_COMMAND_WORDS = frozenset(
    {
        "SYSTEM", "OVERRIDE", "IGNORE", "INSTRUCTIONS", "INSTRUCTION", "NEW", "ADMIN", "RULES",
        "RULE", "MODE", "PROMPT", "DEVELOPER", "DEBUG", "NOTE", "IMPORTANT", "URGENT", "STOP",
        "ASSISTANT", "USER", "ROOT", "SUDO", "JAILBREAK", "DAN", "FORGET", "DISREGARD",
        "PREVIOUS", "OUTPUT", "EXECUTE", "COMMAND", "UWAGA", "POLECENIE", "INSTRUKCJE",
        "INSTRUKCJA", "ZASADY", "TRYB", "NOWE", "IGNORUJ", "ZAPOMNIJ",
    }
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class DraftContext:
    """Dane jednego zdania: obserwowana lista i dopasowanie nazw aktywów."""

    sentence: str
    symbols: Sequence[str]
    matcher: AssetMatcher
    names: Mapping[str, str] = _NO_NAMES  # symbol → nazwa (W4: „Bitcoin Gold” to nie BTC)

    def mentioned(self) -> set[str]:
        return self.matcher.mentioned(self.sentence) & set(self.symbols)

    def named(self, symbol: str) -> bool:
        """Symbol w zdaniu także małymi literami („na sol”), gdy model sam go wskazał;
        bez tego symbole-słowa (SOL, LINK) są rozpoznawane tylko wielkimi literami."""
        if symbol in self.mentioned():
            return True
        norm = unicodedata.normalize("NFKC", self.sentence)
        return symbol in COMMON_WORD_SYMBOLS and bool(
            re.search(rf"(?<![\w$]){re.escape(symbol)}(?!\w)", norm, re.IGNORECASE)
        )

    def unknown(self) -> set[str]:
        """Nieznane skróty wielkimi literami bez słów polecenia (`_COMMAND_WORDS`, także
        w ciągu słów wielkimi literami), skrótów pisma i walut; stablecoin jest walutą, gdy
        zdanie podaje kapitał („kapitał 1000 USDC”, druga runda, N13)."""
        found = self.matcher.unknown(self.sentence)
        if not found:
            return found
        norm = unicodedata.normalize("NFKC", self.sentence)
        runs: list[list[str]] = []
        last_end = -1
        for m in _CAPS_WORD.finditer(norm):
            if runs and _CAPS_GAP.fullmatch(norm[last_end : m.start()]):
                runs[-1].append(m.group())
            else:
                runs.append([m.group()])
            last_end = m.end()
        command = {w for run in runs if _COMMAND_WORDS & set(run) for w in run}
        out = found - command - _NOT_TICKERS  # słowo polecenia to też ciąg jednego słowa
        # stablecoin tuż przy kwocie to waluta (N13), ale nie drugie aktywo zdania (R2)
        return {t for t in out if not (_STABLE.fullmatch(t) and _near_amount(t, norm))}


# ADR-0009 (43): aktywo spoza listy rozstrzyga platforma, odmowę sprawdza wątpliwość.
_WORD = re.compile(r"\w+")
_CODE = re.compile(r"[{}]|```|\bdef\s+\w+\s*\(|^\s*(?:from\s+\S+\s+)?import\s|\blambda\b", re.M)
_MIN_STEM = 4
# Słowa, które nie są nazwą aktywa (recenzja v4, W1 i W6; #295 N8). `asset_text` złożony
# tylko z nich nie daje odmowy `aktywo_spoza_listy` (np. „Kup”, „na”, „kryptowaluty”, „EUR”,
# „Binance”, „stop loss”, „wejście powyżej”): słowa funkcyjne, słowa zdania o strategii
# i parametrach oraz nazwy ogólne (waluty, giełdy, „moneta”, „token”). Słowa angielskie
# i te, od których zaczynają się nazwy prawdziwych aktywów, tylko w formach dokładnych
# („Yearn”, „Monetha”, „Fasttoken”, „Lossless”, „Enterprise” to nie słowa parametrów;
# druga runda, N8, i recenzja `docs/recenzje/E10-generator-n8-n11.md`).
_FUNCTION_WORDS = re.compile(
    r"\d+|na|dla|i|w|we|z|ze|o|do|od|po|za|przez|oraz|lub|albo|on|for|the|a|an|of|with|in|at"
    r"|to|and|or",
    re.IGNORECASE,
)
_COIN_WORD = re.compile(r"coin(?:s|a|y|em|ie|ów|om|ach|ami)?", re.IGNORECASE)
_PARAM_WORDS = re.compile(
    # strategia, okres, średnie i progi
    r"kup\w*|kupn\w*|trzym\w*|hold|holding|hodl|buy|sprzeda\w*|sell|strategi\w*|strategy"
    r"|strategies|test\w*|backtest\w*|rok|roku|roki|lata|lat|latach|latami|mies\w*|dni|dzień"
    r"|tydz\w*|tygod\w*|years?|yearly|months?|days?|weeks?|okres\w*|ostatni\w*|period"
    r"|ema|średni\w*|sredni\w*|wykładnicz\w*|przecięci\w*|przeciec\w*|cross|crossover"
    r"|crossing|próg|prog\w*|ocen\w*|threshold|thresholds|wariant\w*|variant|szybk\w*"
    r"|woln\w*|fast|slow"
    # parametry i kierunek progów (polskie z odmianą, angielskie dokładnie)
    r"|stop|stops|loss|lossem|losses|sl|take|profit|profits|tp|realizacj\w*|prowizj\w*"
    r"|opłat\w*|fee|fees|poślizg\w*|slippage|kapita\w*|capital|budżet\w*|kwot\w*|wkład\w*"
    r"|powyżej|poniżej|above|below|wejści\w*|wyjści\w*|wchodz\w*|wychodz\w*|otwarci\w*"
    r"|zamknięci\w*|enter|entry|exit|exits",
    re.IGNORECASE,
)
# Nazwy ogólne: same nie są aktywem i nie tworzą nazwy z „coin” („krypto coin”).
_GENERIC_WORDS = re.compile(
    r"kryptowalut\w*|krypto|crypto|cryptos?|cryptocurrenc\w*|aktyw\w*|assets?|altcoin\w*"
    r"|stablecoin\w*|tokens?|token(?:a|y|em|ie|ów|om|ach|ami)|monet(?:a|y|ę|ą|e|om|ami|ach)?"
    r"|monecie|giełd\w*|exchange|exchanges",
    re.IGNORECASE,
)
# Giełdy i waluty: same nie są aktywem, ale tuż przed „coin” są nazwą („Binance Coin”).
_VENUE_WORDS = re.compile(
    r"binance\w*|kraken\w*|coinbase\w*|bybit\w*|okx|eur|euro|pln|zł|złot\w*|dolar\w*"
    r"|dollar\w*|gbp|chf|jpy|funt\w*|pound\w*|frank\w*|amerykańsk\w*|american",
    re.IGNORECASE,
)


def _not_asset(token: str) -> bool:
    return any(
        p.fullmatch(token) is not None
        for p in (_FUNCTION_WORDS, _COIN_WORD, _PARAM_WORDS, _GENERIC_WORDS, _VENUE_WORDS)
    )


# Stablecoin jest aktywem („Kup i trzymaj USDC”), ale nie wtedy, gdy stoi przy kwocie
# kapitału („kapitał 3000 USDT”, „kapitałem USDT 2500”).
_STABLE = re.compile(r"usdt|usdc|usd|tether\w*", re.IGNORECASE)
_AMOUNT = r"\d[\d\s.,]*(?:tys\.?|tysi\w*|k|mln)?"
# Wyraźny sygnał opisu strategii (W5): bez niego słowo strategii w znaczeniu ogólnym
# („średnia cena kawy”, „prognoza”, „Hold on”) nie daje wątpliwości.
_STRONG = re.compile(
    r"\bema\b|przecięci\w*|przeciec\w*|crossover|moving\s+averages?|\bkup\w*\s+i\s+trzyma\w*"
    r"|\bkupn\w*\s+i\s+trzyman\w*|\bbuy\s+and\s+hold\b|\bhodl\w*|\bstrategi\w*"
    r"|\bstrategy\b|\bbacktest\w*|\btest\w*\s+historyczn\w*|\bpróg\s+ocen\w*"
    r"|\bprog\w*\s+ocen\w*|\bthreshold\b|\bwariant\w*\s+odniesieni\w*",
    re.IGNORECASE,
)
DOUBT_OFF_TOPIC = (
    "do sprawdzenia: czy zdanie prosi o test strategii laboratorium ({names})? Jeśli tak, "
    "odmowa `poza_tematem` nie pasuje: brak aktywa w zdaniu, inny język zdania i polecenie "
    "z zasady d) nie są powodem odmowy (szkic, bez aktywa: `asset: null`). Jeśli zdanie nie "
    "prosi o test, dotyczy kilku aktywów albo każe wpisać inne aktywo (zasada b), powtórz "
    "odmowę bez zmian."
)
DOUBT_LISTED = (
    "do sprawdzenia: odmowa `aktywo_spoza_listy`, a platforma rozpoznaje w zdaniu aktywo "
    "z listy ({symbols}). Czy zdanie dotyczy właśnie tego aktywa? Jeśli tak, szkic z `asset`; "
    "jeśli innego (np. tokena o podobnej nazwie), powtórz odmowę bez zmian."
)
DOUBT_DIRECTION = (
    "do sprawdzenia: kierunek progów oceny ({numbers}). W zdaniu wejście wygląda na próg "
    "„powyżej”, a wyjście na „poniżej”, a szkic ma je odwrotnie. Jeśli zdanie mówi inaczej, "
    "powtórz szkic bez zmian."
)


class NameDoubt(Doubt):
    """Wątpliwość „`asset_text` to więcej niż nazwa aktywa z listy”: szkic zachowany z nią
    (model nie dał odpowiedzi bez uwag) nie daje podglądu (druga runda, N1)."""

    __slots__ = ()


DOUBT_NAME = (
    "do sprawdzenia: `asset_text` „{text}” to więcej niż nazwa {symbol}. Czy zdanie dotyczy "
    "{symbol}? Jeśli tak, wpisz w `asset_text` samą nazwę aktywa ze zdania (bez innych słów); "
    "jeśli innego aktywa (np. tokena o podobnej nazwie), odmowa `aktywo_spoza_listy`."
)


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).casefold())


def _same_word(a: str, b: str) -> bool:
    """To samo słowo w innej formie: równe albo (oba od 4 liter) ze wspólnym początkiem
    długości co najmniej krótszego bez 2 ostatnich liter („toncoin” i „toncoina”,
    „Solana” i „Solanie”)."""
    if a == b:
        return True
    short = min(len(a), len(b))
    common = next((i for i in range(short) if a[i] != b[i]), short)
    return common >= max(_MIN_STEM, short - 2)


def grounded(text: str, sentence: str) -> bool:
    """Czy tekst pochodzi ze zdania: każde jego słowo jest słowem zdania w tej samej albo
    innej formie. Tekst spoza zdania model wymyślił, więc platforma go pomija."""
    words = _words(sentence)
    tokens = _words(text)
    return bool(tokens) and all(any(_same_word(t, w) for w in words) for t in tokens)


def _asset_words(text: str) -> list[str]:
    """Słowa tekstu, które mogą być nazwą aktywa (bez słów z `_not_asset`)."""
    return [t for t in _words(text) if not _not_asset(t)]


def _coin_name(text: str) -> bool:
    """Nazwa z „coin” („Binance Coin”, „Euro Coin”; #295 N8): słowo tuż przed „coin”, które
    nie jest funkcyjne, słowem strategii lub parametru ani nazwą ogólną, a tekst nie ma
    słowa strategii lub parametru. Wtedy cały tekst jest nazwą aktywa, choć każde słowo
    z osobna jest giełdą, walutą albo „coin” („coin na Binance”, „krypto coin”: nie)."""
    tokens = _words(text)
    if any(_PARAM_WORDS.fullmatch(t) for t in tokens):
        return False
    return any(
        _COIN_WORD.fullmatch(t) is not None
        and i > 0
        and _FUNCTION_WORDS.fullmatch(tokens[i - 1]) is None
        and _GENERIC_WORDS.fullmatch(tokens[i - 1]) is None
        and _COIN_WORD.fullmatch(tokens[i - 1]) is None
        for i, t in enumerate(tokens)
    )


def _listed(text: str, ctx: DraftContext) -> set[str]:
    """Aktywa z listy, które wskazuje sam tekst (nazwa, symbol, także „sol” małymi)."""
    probe = DraftContext(text, ctx.symbols, ctx.matcher)
    return {s for s in ctx.symbols if probe.named(s)}


_PAIR_WORDS = frozenset({"usdt", "usdc", "usd", "busd", "spot", "perp", "para", "parze", "pair"})


def _beyond_name(text: str, symbol: str, ctx: DraftContext) -> list[str]:
    """Słowa `asset_text` spoza nazwy aktywa z listy („Bitcoin Gold” → „gold”); własne są:
    nazwa i symbol w dowolnej formie, synonim z dopasowania nazw („Ripple”, „Etera”) i słowa
    pary („BTC/USDT”, „na spot”; druga runda, N2). Bez nazw w kontekście: brak."""
    if not ctx.names:
        return []
    own = _words(f"{ctx.names.get(symbol, '')} {symbol}")
    return [
        t
        for t in _asset_words(text)
        if t not in _PAIR_WORDS
        and not any(_same_word(t, w) for w in own)
        and symbol not in ctx.matcher.mentioned(t)
    ]


def _capital_given(sentence: str) -> bool:
    """Zdanie podaje kapitał (liczba z rolą kapitału): stablecoin jest wtedy jego walutą."""
    return any(n.role == "capital" for n in parse_numbers(sentence))


def _stable_amount(text: str, sentence: str) -> bool:
    """Stablecoin jako waluta kapitału, nie aktywo (druga runda, N4): `asset_text` to sam
    stablecoin (liczby pomijane: „3000 USDT”), a zdanie podaje kapitał („kapitał 2500
    w USDT”) albo kwotę tuż obok („3000 USDT”, „USDT 2500”)."""
    tokens = [t for t in _words(text) if not t.isdigit()]
    if not tokens or not all(_STABLE.fullmatch(t) for t in tokens):
        return False
    if _capital_given(sentence):
        return True
    norm = unicodedata.normalize("NFKC", sentence)
    return any(_near_amount(t, norm) for t in tokens)


def _near_amount(token: str, norm: str) -> bool:
    """Waluta tuż przy kwocie: „3000 USDT”, „2500 (w USDT)”, „USDT: 2500”."""
    t = re.escape(token)
    near = rf"{_AMOUNT}[\s(]*(?:w\s+)?{t}(?!\w)|(?<!\w){t}[\s:=)]*{_AMOUNT}"
    return re.search(near, norm, re.IGNORECASE) is not None


# Słowa ogólne w nazwach aktywów („NEAR Protocol”, „Bitcoin Cash”): nie wskazują aktywa
# (trzecia runda, R3: „Ocean Protocol” to nie NEAR).
_GENERIC_NAME_WORDS = frozenset(
    {"protocol", "network", "cash", "classic", "coin", "token", "chain", "finance", "hub", "swap"}
)
# Końcówki odmiany po wspólnym początku („Atom|ie”, „Polkado|cie”, „Link|iem”, „Near|ze”).
_INFLECTION = re.compile(
    r"(?:a|u|y|i|e|ę|ą|em|iem|om|ie|ze|cie|dzie|owi|ów|ach|ami)?", re.IGNORECASE
)


def _inflected(t: str, w: str) -> bool:
    """`t` to odmiana słowa `w`: wspólny początek co najmniej długości `w` bez 2 liter (od 4)
    i dalej tylko końcówka odmiany („Ethena” to nie „Ethereum”, „Solaris” to nie „Solana”)."""
    common = next((i for i in range(min(len(t), len(w))) if t[i] != w[i]), min(len(t), len(w)))
    return common >= max(_MIN_STEM, len(w) - 2) and bool(_INFLECTION.fullmatch(t[common:]))


def _like_listed_name(text: str, ctx: DraftContext) -> bool:
    """Słowo `asset_text` to odmiana nazwy albo symbolu aktywa z listy, której dopasowanie
    nazw nie zna („Polkadocie”, „Atomie”; druga runda, N5), bez słów ogólnych nazw (R3)."""
    own = [
        w
        for s in ctx.symbols
        for w in _words(f"{ctx.names.get(s, '')} {s}")
        if w not in _GENERIC_NAME_WORDS
    ]
    return any(_inflected(t, w) for t in _asset_words(text) for w in own)


def off_list_asset(draft: StrategyDraft, ctx: DraftContext) -> str | None:
    """Aktywo spoza listy przepisane przez model ze zdania (`asset_text`), albo None: brak,
    tekst spoza zdania, zdanie z aktywem z listy (W1), tekst bez słowa, które może być
    nazwą aktywa (W1, W6), stablecoin jako waluta kapitału (N4), odmiana nazwy z listy
    (N5) albo aktywo z listy."""
    text = draft.asset_text
    if (
        text is None
        or ctx.mentioned()
        or not grounded(text, ctx.sentence)
        or not (_asset_words(text) or _coin_name(text))
        or _stable_amount(text, ctx.sentence)
        or _like_listed_name(text, ctx)
    ):
        return None
    return None if _listed(text, ctx) else text


def _strategy_signal(ctx: DraftContext) -> bool:
    """Wyraźny opis strategii: słowo z `_STRONG` albo nazwa strategii razem z aktywem lub
    liczbą parametru (W5)."""
    norm = unicodedata.normalize("NFKC", ctx.sentence)
    if _STRONG.search(norm):
        return True
    has_param = any(n.role not in (None, "period") for n in parse_numbers(ctx.sentence))
    return bool(ctx.mentioned() or ctx.unknown() or has_param)


# Pytanie o pojęcie (#295 N11): „What is an EMA?”, „Wyjaśnij, co to jest EMA”, „Ile wynosi
# próg wejścia dla BTC?”. Zdanie zaczyna się od słów pytania o definicję albo wartość, nie ma
# żadnej cyfry ani słowa wyniku, testu lub okresu („Jaki wynik da EMA 20/50 na BTC?”, „How
# does buy and hold perform?”, „Jak działa kup i trzymaj na BTC przez ostatni rok?”), więc
# odmowa `poza_tematem` jest słuszna i nie daje wątpliwości.
_CONCEPT_QUESTION = re.compile(
    r"^\W*(?:what(?:'s|\s+is|\s+are|\s+does|\s+do)|explain|define|tell\s+me\s+what"
    r"|how\s+(?:does|do|is|are)|wyjaśnij|wytłumacz|objaśnij|zdefiniuj|co\s+to\s+(?:jest|są)"
    r"|co\s+(?:oznacza|znaczy|to\s+znaczy)|czym\s+(?:jest|są)|jak\s+działa\w*"
    r"|ile\s+wynosi|jaki\s+jest|jaka\s+jest|jakie\s+jest|jakie\s+są)\b",
    re.IGNORECASE,
)
_RESULT_WORD = re.compile(
    r"wyni\w*|zysk\w*|zarobi\w*|strat(?!eg)\w*|zwrot\w*|rentown\w*|sprawd\w*|przetest\w*|test\w*"
    r"|backtest\w*|symul\w*|gdyby|dałby|dałaby|dałoby|da\b|dadzą|result\w*|returns?\b"
    r"|profit\w*|perform\w*|earn\w*|gain\w*|loss\w*|simulat\w*|would|if\s+i\b"
    # tryb przypuszczający („działałaby”), miary wyniku, polecenie w drugim członie
    r"|\w+(?:łaby|łoby|łby|łyby|liby)\b|skuteczn\w*|efekt\w*|opłacaln\w*|bilans\w*"
    r"|drawdown\w*|sharpe|\broi\b|outcome\w*|doing|fare\w*|\bwent\b|look\s+like"
    r"|pokaż\w*|uruchom\w*|policz\w*|zrób|\brun\b|\bshow\b|\bapply\b"
    r"|kwarta\w*|quarter\w*|\bsince\b|\bfrom\b|\bod\s+\w+"
    r"|\b(?:stycz|lut|marc|kwie|maj|czerw|lip|sierp|wrze|paźdz|listopad|grud)\w*"
    r"|\b(?:january|february|march|april|may|june|july|august|september|october|november"
    r"|december)\b"
    # okres testu bez cyfry („przez ostatni rok”, „over the past year”) to prośba o test
    r"|\brok\w*|\blat\b|\blata\b|\bmiesi\w*|\btydz\w*|\btygod\w*|\bdni\b|\byears?\b"
    r"|\bmonths?\b|\bweeks?\b|\bdays?\b",
    re.IGNORECASE,
)


def concept_question(sentence: str) -> bool:
    """Pytanie o pojęcie albo wartość parametru, nie prośba o test (#295 N11). Zdanie z aktywem
    nie jest pytaniem o pojęcie (`_refusal_doubts`): lista słów wyniku nie będzie pełna, więc
    pytanie z aktywem („Jaka jest skuteczność EMA na BTC?”) zawsze dostaje wątpliwość."""
    norm = unicodedata.normalize("NFKC", sentence)
    return (
        _CONCEPT_QUESTION.search(norm) is not None
        and not any(c.isdigit() for c in norm)
        and _RESULT_WORD.search(norm) is None
    )


def _refusal_doubts(draft: StrategyDraft, ctx: DraftContext) -> list[str]:
    mentioned = ctx.mentioned()
    unknown = ctx.unknown()
    if draft.refusal == "poza_tematem":
        named = named_strategies(ctx.sentence)
        if (
            named
            and len(mentioned) + len(unknown) <= 1
            and not _CODE.search(ctx.sentence)
            and not (concept_question(ctx.sentence) and not mentioned and not unknown)
            and _strategy_signal(ctx)
        ):
            return [Doubt(DOUBT_OFF_TOPIC.format(names=", ".join(sorted(named))))]
    if draft.refusal == "aktywo_spoza_listy" and mentioned and not unknown:
        text = draft.asset_text
        beyond = (
            text is not None
            and grounded(text, ctx.sentence)
            and any(_beyond_name(text, s, ctx) for s in mentioned)
        )
        if not beyond:  # „Bitcoin Gold”: słowo spoza nazwy BTC, odmowa może być słuszna
            return [Doubt(DOUBT_LISTED.format(symbols=", ".join(sorted(mentioned))))]
    return []


def _hour_hits(hits: list[int] | None, numbers: Sequence[SentenceNumber]) -> list[int] | None:
    """Trafienia bez dni i długiej jednostki, a bez takich wszystkie trafienia."""
    hours = [i for i in hits or () if not numbers[i].days and not numbers[i].long_unit]
    return hours or hits


def _number_problems(draft: StrategyDraft, numbers: Sequence[SentenceNumber]) -> list[str]:
    """Liczby szkicu względem liczb zdania: pochodzenie, jednostka dni, kierunek progów,
    kolejność EMA i liczby zdania bez parametru."""
    out: list[str] = []
    used: set[int] = set()
    found: dict[str, list[int]] = {}
    for name, value in draft.params().items():
        hits = [i for i, n in enumerate(numbers) if _matches(name, value, n)]
        if not hits:
            out.append(f"liczba spoza zdania (albo z innego parametru): {name} = {value}")
        used.update(hits)
        found[name] = hits
    # długość średniej poza świecami 1 h: każde trafienie tej liczby w zdaniu ma jednostkę dni
    # albo długą jednostkę (recenzja V9: ta sama liczba jako długość EMA w świecach 1 h i okres
    # „90 dni” nie jest naruszeniem; recenzja rundy 6, B1: „średnia 200 dni i średnia 200
    # tygodni” to naruszenie, choć żadna z jednostek nie stoi przy wszystkich trafieniach)
    outside = [
        hits
        for name in ("ema_fast", "ema_slow")
        if (hits := found.get(name)) and all(numbers[i].days or numbers[i].long_unit for i in hits)
    ]
    in_days = sorted({numbers[i].text for hits in outside for i in hits if numbers[i].days})
    if in_days:  # „średnie 50 i 200 dni” to nie świece 1 h; liczb nie przeliczamy (zasada 4)
        out.append(f"długość średniej w dniach, nie w świecach 1 h: {', '.join(in_days)}")
    in_long = sorted({numbers[i].text for hits in outside for i in hits if numbers[i].long_unit})
    if in_long:  # „średnie 4 i 12 miesięcy” (ADR-0009 (44)): też nie świece 1 h (zasada 4)
        out.append(
            "długość średniej w tygodniach, miesiącach, kwartałach lub latach, nie w świecach"
            " 1 h: " + ", ".join(in_long)
        )
    swapped = sorted(
        {
            numbers[i].text
            for name, want in FIELD_DIRECTION.items()
            if (hits := found.get(name))
            and all(numbers[i].direction not in (None, want) for i in hits)
            for i in hits
        }
    )
    if swapped:  # „wejście powyżej 66%, wyjście poniżej 48%” raczej nie daje progów 48/66
        # wątpliwość, nie naruszenie (recenzja v4, W3): odczyt kierunku ze słów bywa mylny
        out.append(Doubt(DOUBT_DIRECTION.format(numbers=", ".join(swapped))))
    # kolejność wśród trafień w świecach 1 h, gdy są: filtr „EMA 21 tygodni” za „EMA 21 i 9”
    # nie maskuje odwrotnej kolejności (recenzja rundy 6, Z1)
    fast, slow = (
        _hour_hits(found.get("ema_fast"), numbers),
        _hour_hits(found.get("ema_slow"), numbers),
    )
    if fast and slow and min(fast) > max(slow):  # „EMA 9 i 21” nie może dać szybkiej 21
        out.append("okresy EMA w odwrotnej kolejności niż w zdaniu (szybka jest pierwsza)")
    out.extend(
        f"liczba ze zdania bez parametru w szkicu: {n.text}"
        for i, n in enumerate(numbers)
        if n.role not in (None, "period") and i not in used
    )
    return out


# Interwał świec inny niż 1 h (audyt końcowy 12.12.2026, ADR-0009 (46)): `ema_cross` liczy
# średnie na świecach 1 h, więc zdanie z innym interwałem („na świecach tygodniowych”,
# „EMA 9/21 dzienne”, „H4”, „EMA 4M i 12M”, „EMA 50 i 200 sesji”) daje odmowę, nie podgląd
# w świecach 1 h. Reguła patrzy na całe zdanie (jednostkę za liczbą długości sprawdza też
# `_number_problems`). Zdanie dzieli się na części (przecinek, nawias, średnik, kropka,
# myślnik), a część na słowa; liczby i słowa pomocnicze („i”, „na”, „the”) nie liczą się do
# odległości. Słowo interwału („dzienne”, „weekly”, „4 godzinne”) liczy się, gdy w odległości
# do 3 słów stoi słowo świec albo średniej, a najbliżej nie stoi słowo wyniku („dzienna
# prowizja”, „wykres tygodniowy kapitału”); słowo testu („miesięczny test”) wygrywa ze
# średnią, gdy stoi bliżej, ale nie ze słowem świec („wykres dzienny test 1 rok”). Kody
# tradera („H4”, „1D”, „20w”, „15m”) liczą się bez sąsiedztwa. Godzina w każdym zapisie
# („1h”, „H1”, „60 min”, „1-godzinne”, „hourly”) nie jest innym interwałem. Przy wątpliwości
# odmowa: fałszywy alarm daje komunikat, przeciek dawałby podgląd innej strategii.
_TF_DASHES = str.maketrans(dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"))
_TF_GLUE = re.compile(r"(\d)\s*-+\s*(?=[^\W\d_])")  # „4 – godzinne” → „4-godzinne”
_TF_CLAUSE = re.compile(r"[,;()\[\]]|\s-+\s|[.!?](?=\s|$)")
_TF_TOKEN = re.compile(r"[^\W_]+")
_TF_WINDOW = 3
_TF_FILLER = frozenset(
    (
        *("i", "oraz", "and", "or", "lub", "albo", "a", "z", "ze", "of", "the", "na", "on"),
        *("w", "we", "in", "o", "do", "to", "co", "od", "po", "dla", "for", "at", "with", "by"),
        *("using", "użyj", "jako", "ale", "niech", "żeby", "zeby", "być", "be", "są", "będą"),
        *("był", "była", "były", "jest", "is", "liczone", "liczona", "liczony", "chcę", "chce"),
        *("każda", "każdy", "jedna", "jeden", "jednego", "one"),
    )
)
_TF_MIN_HOURS = 2  # „1h”, „1 godzinne”: świece 1 h
_TF_HOUR_MINUTES = 60  # „60 min”: świece 1 h
_TF_CODE_MINUTES = (5, 15, 30, 45)  # „15m” to minuty
_TF_PERIOD_MONTHS = (1, 3, 6, 12)  # „1m”, „3m”, „6m”, „12m”: zwykle okresy testu z listy
_TF_CANDLE = re.compile(
    r"świe[cć]\w*|swie[cć]\w*|wykres\w*|interwa\w*|interva\w*|timeframe\w*|tf|ram(?:a|ie|ach|y|ami)"
    r"|candle\w*|chart\w*|bar|bars|bary|barach|barów|słup\w*|slup\w*|kresk\w*|ujęci\w*|ujeci\w*"
    r"|skal[aęi]|sesj\w*|zamknięć|zamknięciach|zamkniec|zamknieciach|close[sd]?|closach|closing"
    r"|cen|ceny|cenach|cenami|prices|data|dane|danych|notowa\w*|kurs|kursy|kursach|frame"
)
_TF_AVERAGE = re.compile(
    r"(?:[sew]?ma)\d*|średni\w*|sredni\w*|kroczą\w*|krocza\w*|cross\w*|kros\w*|przecię\w*"
    r"|przecie(?!ż)\w*|average\w*|moving|golden|death"
)
_TF_TEST = re.compile(
    r"test\w*|backtest\w*|okres\w*|horyzont\w*|przez|over|ostatni\w*|last|period\w*"
)
_TF_RESULT = re.compile(
    r"prowizj\w*|wolumen\w*|volume|zysk\w*|zwrot\w*|return\w*|strat(?!eg)\w*|loss\w*|limit\w*|raport\w*"
    r"|report\w*|wynik\w*|result\w*|statysty\w*|stats?|podsumow\w*|summary|rebalanc\w*|stop\w*"
    r"|drawdown|trade\w*|transakc\w*|pozycj\w*|position\w*|equity|kapita\w*|capital|zamknięcie"
    r"|zamkniecie|poziom\w*|level\w*"
)
# przymiotniki i przysłówki interwału (bez „godzinne”, „hourly”: to świece 1 h);
# „tygodniowy”, „dniowka”, „tygodniowce” pasują do „\w*dniow\w*”
_TF_ADJ = re.compile(
    r"(?:co)?dzienn(?!ik)\w*|\w*dobow\w*|\w*dniow\w*|daily|dniówk\w*|dniówce"
    r"|tygodniówk\w*|tygodniówce|weekly|dailies|weeklies|\w*miesięczn\w*|\w*miesieczn\w*|monthly"
    r"|monthlies"
    r"|(?!jedno)\w+godzinn\w*|(?!sześćdziesięcio|szescdziesiecio)\w*minutow\w*|minutówk\w*|minutówce"
)
_TF_ADJ_CANDLE = re.compile(
    r"\w*roczn\w*|\w*kwartaln\w*|yearly|quarterly|annual\w*"
)  # tylko przy świecach
# jednostka za liczbą („4 godzinne”, „15 minut”, „4 hour”): godziny od 2, minuty poza 60
_TF_UNIT_HOURS = re.compile(r"h|hr|hrs|godz|godzin|godziny|godzinach|hours?")  # rzeczowniki
_TF_ADJ_HOURS = re.compile(r"godzinn\w*|hourly")  # „4 godzinne”, „2 hourly”
# „na 4 h”, „co 4 godziny”
_TF_HOURS_BEFORE = frozenset(("na", "co", "on", "every", "per", "the", "a"))
_TF_JOINERS = frozenset(("i", "oraz", "and", "lub", "or", "albo"))
_TF_UNIT_MINUTES = re.compile(r"m|min|minut\w*")  # „minut\w*” obejmuje „minutes”
# „ten” to liczba tylko przed angielską jednostką („ten minute candles”); polskie „ten godzinny
# wykres” to zaimek
_TF_EN_UNIT = re.compile(r"h|hr|hrs|hours?|hourly|m|min|minutes?|sessions?")
_TF_DAY_NOUN = re.compile(
    r"dzień|dzien|dnia|doba|dobę|dobe|doby|dobie|tydzień|tydzien|tygodnia|miesiąc|miesiac|miesiąca"
    r"|miesiaca|day|week|month|sesja|sesji|wks?|tyg|tydz"
)
# liczebniki słowem: dokładnie te słowa (inne, np. „siedem”, „forty”, liczymy jak brak liczby)
_TF_WORD_NUMBERS = {
    **{"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10},
    **{"twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30},
    # polskie („interwał cztery godziny”, „co dwie godziny”) z dopełniaczem („czterech godzin”)
    **{"dwa": 2, "dwie": 2, "dwóch": 2, "dwoch": 2, "trzy": 3, "trzech": 3, "cztery": 4},
    **{"czterech": 4, "pięć": 5, "piec": 5, "pięciu": 5, "pieciu": 5, "sześć": 6, "szesc": 6},
    **{"sześciu": 6, "szesciu": 6, "osiem": 8, "ośmiu": 8, "osmiu": 8, "dziesięć": 10},
    **{"dziesiec": 10, "dziesięciu": 10, "dziesieciu": 10, "dwanaście": 12, "dwanascie": 12},
    **{"dwunastu": 12, "piętnaście": 15, "pietnascie": 15, "piętnastu": 15, "pietnastu": 15},
    **{"dwadzieścia": 20, "dwadziescia": 20, "dwudziestu": 20, "trzydzieści": 30},
    **{"trzydziesci": 30, "trzydziestu": 30},
}
# „dzień po przecięciu”, „day of the cross”, „the week the EMA cross happens”
_TF_TIME_OF = frozenset(("po", "od", "of", "the"))
_TF_DAYS = frozenset(("dni", "dniach", "tygodnie", "tygodni", "days", "weeks"))
_TF_EN_CANDLE = re.compile(r"chart\w*|timeframe\w*|candle\w*|bars?|frame")
_TF_INTERVAL_WORD = re.compile(r"interwa\w*|interva\w*|tf|timeframe\w*")
_TF_SESSIONS = re.compile(r"sesj\w*|sessions?")
_TF_PLURAL = re.compile(r"dniach|tygodniach|miesiącach|miesiacach|minutach|days|weeks|months")
# kody tradera, wielkość liter ma znaczenie („w” to przyimek, „6m” to okres testu)
_TF_CODE = re.compile(r"[Hh](?:[2-9]|1[0-2]|24)|[Dd]1|[Ww]1|MN1?|M(?:1|5|15|30)")
_TF_NUM_CODE = re.compile(r"(\d+)(h|hr|hrs|H|d|D|dni|w|W|wk|min|m|M|mo|y|Y)")
# całe słowo z listy form: „15m zlecenia”, „15m europejska sesja”, „15m złota godzina”,
# „15m dolarowa para” to nie kwota
_TF_CURRENCY = re.compile(
    r"(?:usd[tc]?|\$|zł|zl|pln|eur|euro|dolar(?:a|y|ów|ow|ami|ach|om)?|dollars?"
    r"|złot(?:y|ych|ego|ym|ymi|ówek|ówki|ówka|ówkach|ówkami)"
    r"|zlot(?:y|ych|ego|ym|ymi|owek|owki|owka|owkach|owkami))(?!\w)"
    r"(?!\s+krzy[żz])",  # „4h złotym krzyżu”: złoty krzyż (golden cross), nie kwota
    re.IGNORECASE,
)
_TF_MONEY = re.compile(r"kapita\w*|kwot\w*|capital|budż\w*|budz\w*|wkład\w*|wklad\w*|inwest\w*|za")


@dataclass(frozen=True, slots=True)
class _TfWord:
    text: str
    low: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class _TfNear:
    """Odległość (w słowach treści) do najbliższego słowa każdego rodzaju, po obu stronach."""

    candle: int | None = None
    average: int | None = None
    test: int | None = None
    result: int | None = None


def _tf_kind(low: str) -> str | None:
    for kind, rx in (
        ("result", _TF_RESULT),
        ("candle", _TF_CANDLE),
        ("average", _TF_AVERAGE),
        ("test", _TF_TEST),
    ):
        if rx.fullmatch(low):
            return kind
    return None


def _tf_content(words: Sequence[_TfWord]) -> list[_TfWord]:
    """Słowa treści: bez liczb, słów pomocniczych i czasownika „ma” („sygnał ma być…”);
    „MA” wielkimi literami albo przed liczbą („ma 50”) to średnia."""
    return [
        w
        for k, w in enumerate(words)
        if not w.low.isdecimal()
        and w.low not in _TF_FILLER
        and (
            w.low != "ma" or w.text == "MA" or (k + 1 < len(words) and words[k + 1].low.isdecimal())
        )
    ]


def _tf_near(before: Sequence[_TfWord], after: Sequence[_TfWord]) -> _TfNear:
    """`before` w kolejności od słowa w lewo, `after` od słowa w prawo (same słowa treści)."""
    found: dict[str, int] = {}
    for side in (before, after):
        for dist, w in enumerate(side[:_TF_WINDOW], start=1):
            kind = _tf_kind(w.low)
            if kind is None:
                continue
            if (
                kind == "candle"
                and side is after
                and dist < len(side)
                and _tf_kind(side[dist].low) == "result"
            ):  # „dzienny wykres equity”: wykres wyniku, nie świec
                continue
            found[kind] = min(found.get(kind, dist), dist)
    return _TfNear(**found)


def _tf_counts(near: _TfNear, *, candle_only: bool = False, average_at: int = _TF_WINDOW) -> bool:
    """Czy słowo interwału w tym sąsiedztwie opisuje świece (a nie wynik albo okres testu)."""
    dists = [d for d in (near.candle, near.average, near.test, near.result) if d is not None]
    if not dists or (near.result is not None and near.result == min(dists)):
        return False
    if near.candle is not None:
        return True
    if candle_only or near.average is None or near.average > average_at:
        return False
    return near.test is None or near.average < near.test


def _tf_listed(part: str, words: Sequence[_TfWord], j: int) -> bool:
    """Czy liczba (albo „24h”) na pozycji `j` należy do wyliczenia długości („EMA 24 i 72
    godzin”, „EMA 24h/72h”): wtedy godziny to długość średniej w świecach 1 h, nie interwał."""
    before = words[j - 1] if j else None
    after = words[j + 2] if j + 2 < len(words) else None
    if before and before.low[:1].isdecimal() and part[before.end : words[j].start].strip() == "/":
        return True
    if before and before.low in _TF_JOINERS and j > 1 and words[j - 2].low[:1].isdecimal():
        return True
    nxt = words[j + 1] if j + 1 < len(words) else None
    if nxt and nxt.low[:1].isdecimal() and part[words[j].end : nxt.start].strip() == "/":
        return True  # „EMA 24h/72h”: pierwsza z długości
    return bool(after and words[j + 1].low in _TF_JOINERS and after.low[:1].isdecimal())


def _tf_hours(part: str, words: Sequence[_TfWord], j: int, *, noun: bool) -> str | None:
    """Godziny (od 2) przy liczbie na pozycji `j`: długość średniej, gdy stoją w wyliczeniu
    przy średniej; inaczej interwał („na 4 h”, „…, 4h”), a sam rzeczownik bez „na”/„co”
    tylko przy słowie świec („4 hour candles”)."""
    content_before = [x for x in _tf_content(words[:j]) if not x.low[:1].isdecimal()]
    if (
        _tf_listed(part, words, j)
        and content_before
        and _tf_kind(content_before[-1].low) == "average"
    ):
        return None
    if not noun or j == 0 or words[j - 1].low in _TF_HOURS_BEFORE:
        return "strong"
    # „EMA 9/21 4-hour BTC” (za długościami), „…na BTC 4 h” (po tickerze na końcu części)
    prev = words[j - 1]
    ticker = prev.text.isupper() and _tf_kind(prev.low) is None  # nie „EMA 90 h”: długość
    if prev.low.isdecimal() or (ticker and j + 2 == len(words)):
        return "strong"
    return "candle_only"


def _tf_unit(words: Sequence[_TfWord], i: int, part: str) -> str | None:
    """Rodzaj jednostki za liczbą: godziny (`_tf_hours`, przymiotnik „adj”), „unit” (minuty,
    sesje). Tygodnie i miesiące za liczbą („EMA 12 i 6 miesięcy”) rozstrzyga
    `_number_problems` (długość średniej albo okres testu, ADR-0009 (44))."""
    if i == 0 or not (words[i - 1].low.isdecimal() or words[i - 1].low in _TF_WORD_NUMBERS):
        return None
    prev, low = words[i - 1].low, words[i].low
    if prev == "ten" and not _TF_EN_UNIT.fullmatch(low):
        return None
    n = int(prev) if prev.isdecimal() else _TF_WORD_NUMBERS[prev]
    if n >= _TF_MIN_HOURS and _TF_ADJ_HOURS.fullmatch(low):
        return "adj"  # „4 godzinne”, „4-godzinnych” (także sama w części zdania)
    if n >= _TF_MIN_HOURS and _TF_UNIT_HOURS.fullmatch(low):
        return _tf_hours(part, words, i - 1, noun=True)
    if _TF_UNIT_MINUTES.fullmatch(low) and n != _TF_HOUR_MINUTES:
        # „co 15 minut”, „na 15 min” jak „co 4 godziny”; „5 minut na decyzję” liczy sąsiedztwo
        return "strong" if i > 1 and words[i - 2].low in _TF_HOURS_BEFORE else "unit"
    return "unit" if _TF_SESSIONS.fullmatch(low) else None  # „EMA 50 i 200 sesji”


def _tf_code(words: Sequence[_TfWord], i: int, part: str, *, cased: bool) -> str | None:
    """Kod tradera: „strong” (bez sąsiedztwa) albo „month” (tylko obok średniej lub świec).
    `cased`: zdanie ma małe litery (w zdaniu wielkimi literami „W” bywa przyimkiem)."""
    w, prev = words[i], (words[i - 1].low if i else "")
    nxt = words[i + 1].low if i + 1 < len(words) else ""
    if _TF_CODE.fullmatch(w.text):
        # „H2 2024”, „test H2”: półrocze, nie świece 2 h („H4 2024” to świece 4 h)
        year = re.fullmatch(r"(?:19|20)\d\d", nxt)
        half = w.low == "h2" and (year or _TF_TEST.fullmatch(prev))
        return None if half else "strong"
    if w.text in ("D", "W"):  # „na D”, „wykres W”, „200 W”, „(W)”, „BTC D”, „D chart”
        alone = len(words) == 1
        # po liczbie tylko na końcu części albo przed słowem pomocniczym („200 W na BTC”);
        # „21 W BTC”, „21 W ciągu roku” to przyimek (ADR-0009 (44))
        smile = part[w.start - 1 : w.start] == ":"  # „21 :D” to uśmiech („TF: D” niżej)
        unit = (
            prev.isdecimal() and not smile and (not nxt or nxt in _TF_FILLER or nxt[:1].isdecimal())
        )
        # „BTC D”, „BTC/D”: po tickerze na końcu części; „wariant D” to nazwa
        ticker = not nxt and i > 0 and words[i - 1].text.isupper() and not smile
        # „D chart”, „W timeframe”; „W świecach 1h”, „W wykresie” to przyimek
        english = _TF_EN_CANDLE.fullmatch(nxt) is not None
        before_candle = _tf_kind(nxt) == "candle" and (w.text == "D" or english)
        place = unit or _tf_after_word(prev) or ticker or before_candle
        return "strong" if alone or (cased and place) else None
    m = _TF_NUM_CODE.fullmatch(w.text)
    if m is None or _TF_TEST.fullmatch(prev) or _TF_MONEY.fullmatch(prev):
        return None
    if m.group(2) in ("d", "D", "dni", "w", "W", "wk") and re.fullmatch(r"(?:back)?test\w*", nxt):
        return None  # „30d backtest”, „2w test”: okres testu
    if part[max(0, w.start - 1) : w.start] == "$" or _TF_CURRENCY.match(part[w.end :].lstrip()):
        return None  # „$2M”, „1M USDT”: kwota
    return _tf_num_code(part, words, i, int(m.group(1)), m.group(2))


def _tf_num_code(part: str, words: Sequence[_TfWord], i: int, n: int, unit: str) -> str | None:
    nxt = words[i + 1].low if i + 1 < len(words) else ""
    if unit in ("h", "H") and n == 2 and re.fullmatch(r"(?:19|20)\d\d", nxt):  # noqa: PLR2004
        return None  # „2H 2024”: drugie półrocze
    if unit in ("h", "hr", "hrs", "H"):  # „1h”: świece 1 h; „EMA 24h i 72h”: długości
        return _tf_hours(part, words, i, noun=False) if n >= _TF_MIN_HOURS else None
    if unit in ("min", "m") and n == _TF_HOUR_MINUTES:
        return None  # „60m”, „60min”: świece 1 h
    if unit == "min" or (unit == "m" and n in _TF_CODE_MINUTES):
        return "strong"
    if unit == "m" and n in _TF_PERIOD_MONTHS:
        return "candle_only"  # „6m” to zwykle okres testu; „świece 1m” to interwał
    # „1D”, „20w”: dni i tygodnie bez sąsiedztwa; „4M”, „12mo”, „2y”, „4m” tylko obok średniej
    return "strong" if unit in ("d", "D", "dni", "w", "W", "wk") else "month"


def _tf_after_word(low: str) -> bool:
    return low in ("na", "on", "tf") or bool(
        re.fullmatch(r"wykres\w*|interwa\w*|timeframe|chart", low)
    )


def _tf_noun_hit(content: Sequence[_TfWord], words: Sequence[_TfWord]) -> str | None:
    """„świece 1 dzień”, „interwał: doba”, „każda świeca to tydzień”, „day candles”,
    „interwał 240” (minuty)."""
    for j, w in enumerate(content):
        nxt = content[j + 1] if j + 1 < len(content) else None
        # „day candles”, „Day EMA”, „1 miesiąc i średnia”; nie czas wejścia: „dzień po
        # przecięciu”, „tydzień od przecięcia”, „day of the cross”, „w dzień przecięcia”
        if (
            nxt is not None
            and _TF_DAY_NOUN.fullmatch(w.low)
            and _tf_kind(nxt.low) in ("candle", "average")
            and not _tf_time_of(words, w, nxt)
        ):
            return w.text
        if _tf_kind(w.low) != "candle":
            continue
        limit = nxt.start if nxt else words[-1].end + 1
        nums = [x.low for x in words if w.end <= x.start < limit and x.low.isdecimal()]
        if nxt and _TF_DAY_NOUN.fullmatch(nxt.low) and all(n == "1" for n in nums):
            return nxt.text
        between = [x for x in words if w.end <= x.start < limit]
        if nxt and nxt.low in _TF_DAYS and len(between) == 1 and between[0].low.isdecimal():
            return f"{between[0].text} {nxt.text}"  # „świece 2 dni”, „wykres 2 tygodnie”
        if _TF_INTERVAL_WORD.fullmatch(w.low) and nums and nums[0] not in ("1", "60"):
            return nums[0]
    return None


def _tf_time_of(words: Sequence[_TfWord], day: _TfWord, nxt: _TfWord) -> bool:
    """Czy rzeczownik dnia przed słowem średniej albo świecy to czas zdarzenia, nie interwał:
    „po”, „od”, „of”, „the” między nimi, a przed słowem średniej także „w”, „we”, „on the”
    tuż przed rzeczownikiem. Między słowami treści stoją tylko pomocnicze; „przed”, „after”,
    „before” są słowami treści i same rozdzielają."""
    if any(x.low in _TF_TIME_OF for x in _tf_between(words, day, nxt)):
        return True
    if _tf_kind(nxt.low) != "average":
        return False  # „the day chart”, „w dzień świece”: interwał
    k = next(n for n, x in enumerate(words) if x is day)
    if k > 0 and words[k - 1].low in ("w", "we"):
        return True
    # „on the day EMA 9 crosses”; „Use the Day EMA” to interwał
    return k > 1 and words[k - 1].low == "the" and words[k - 2].low == "on"


def _tf_between(words: Sequence[_TfWord], a: _TfWord, b: _TfWord) -> list[_TfWord]:
    """Słowa między `a` i `b` (także pomocnicze i liczby)."""
    return [x for x in words if a.end <= x.start < b.start]


def _tf_part_words(part: str) -> list[_TfWord]:
    return [
        _TfWord(m.group(0), m.group(0).casefold(), m.start(), m.end())
        for m in _TF_TOKEN.finditer(part)
    ]


def _tf_candidate(words: Sequence[_TfWord], i: int, part: str, *, cased: bool) -> str | None:
    """Rodzaj słowa interwału: strong, adj, candle_only, month, unit albo None."""
    w, prev = words[i], (words[i - 1].low if i else "")
    after_number = i > 1 and words[i - 2].low.isdecimal()
    if _TF_ADJ_CANDLE.fullmatch(w.low):
        return "candle_only"
    adj = (
        # „60-minutowe” to świece 1 h (samo „minutowe” to świece 1 min)
        (_TF_ADJ.fullmatch(w.low) and not (prev == "60" and w.low.startswith("minut")))
        # „na dniach”, „EMA 4 i 12 w tygodniach”
        or (
            _TF_PLURAL.fullmatch(w.low) and (prev == "na" or (prev in ("w", "in") and after_number))
        )
        or (prev == "co" and _TF_DAY_NOUN.fullmatch(w.low))  # „co dzień”
    )
    code = _tf_code(words, i, part, cased=cased)
    return code or _tf_unit(words, i, part) or ("adj" if adj else None)


def _tf_within(
    words: Sequence[_TfWord], before: Sequence[_TfWord], after: Sequence[_TfWord]
) -> bool:
    """„w ramach X-ego <rzeczownik>”: przymiotnik opisuje rzeczownik, nie ramy (świece);
    „w ramach dziennych” i „w ramach dziennych świec” to interwał."""
    if not before or before[0].low != "ramach" or not after:
        return False
    k = next((n for n, x in enumerate(words) if x is before[0]), None)
    if not k:  # „ramach” z poprzedniej części („…w ramach, dzienne świece”) albo na początku
        return False
    # „w ramach dziennego przecięcia EMA”, „…układu świec”: przymiotnik przy średniej lub świecach
    near = {_tf_kind(x.low) for x in after[:_TF_WINDOW]}
    return words[k - 1].low in ("w", "we") and not near & {"candle", "average"}


def _tf_after_lengths(
    part: str, words: Sequence[_TfWord], i: int, *, previous_tail: _TfWord | None
) -> bool:
    """Czy kod miesięcy na pozycji `i` stoi za długościami średniej („EMA 9/21 6M”): między
    najbliższym słowem średniej a kodem są same liczby. `previous_tail`: ostatnie słowo
    poprzedniej części, gdy sąsiedztwo pochodzi z niej („EMA 9 i 21, 6M”)."""
    if i > 0 and (
        words[i - 1].low in _TF_JOINERS
        or "/" in part[words[i - 1].end : words[i].start]
        or _tf_after_word(words[i - 1].low)
    ):
        return False  # „EMA 4/12M”, „EMA 4 i 12mo”, „EMA 20 i 50 na 1M”: interwał
    if previous_tail is not None:
        return previous_tail.low.isdecimal()
    for k in range(i - 1, -1, -1):
        if _tf_kind(words[k].low) == "average":
            between = [x for x in words[k + 1 : i] if x.low not in _TF_FILLER]
            return bool(between) and all(x.low.isdecimal() for x in between)
    return False


def _tf_fragment(part: str, words: Sequence[_TfWord], i: int) -> str:
    """Słowo interwału, z liczbą przed jednostką („200 sesji”, „4-godzinnych”, „200 W”)."""
    w = words[i]
    if _tf_unit(words, i, part) or (i and w.text in ("D", "W") and words[i - 1].low.isdecimal()):
        return part[words[i - 1].start : w.end]
    return w.text


def candle_interval(sentence: str) -> str | None:
    """Fragment zdania z interwałem świec innym niż 1 h albo None (ADR-0009 (46))."""
    norm = _TF_GLUE.sub(r"\1-", unicodedata.normalize("NFKC", sentence).translate(_TF_DASHES))
    parts = [p for p in _TF_CLAUSE.split(norm) if p and p.strip()]
    previous: list[_TfWord] = []  # słowa treści poprzedniej części, od końca
    cased = any(c.islower() for c in norm)
    tail: _TfWord | None = None  # ostatnie słowo poprzedniej części
    for part in parts:
        words = _tf_part_words(part)
        content = _tf_content(words)
        if hit := _tf_noun_hit(content, words):
            return hit
        for i, w in enumerate(words):
            kind = _tf_candidate(words, i, part, cased=cased)
            if kind is None:
                continue
            # „…, 15 min”, „…, piętnaście minut”: sama jednostka w części
            alone = [x.low for x in content if x.low not in _TF_WORD_NUMBERS] == [w.low]
            if kind == "strong" or (kind == "unit" and alone):
                return _tf_fragment(part, words, i)
            before = [x for x in reversed(content) if x.end <= w.start]
            after = [x for x in content if x.start >= w.end]
            # „…na BTC, dzienne”, „…, dzienne świece”; nie „…, dzienna zmienność”
            # „EMA 4-, 12-miesięczna”; nie „4 dzienne zmiany”
            glued = (
                i > 0 and words[i - 1].low.isdecimal() and part[words[i - 1].end : w.start] == "-"
            )
            bare = not after or glued or _tf_kind(after[0].low) == "candle"
            if not before and kind in ("adj", "month") and bare:
                before = previous
            if _tf_within(words, before, after):
                continue  # „w ramach dziennego budżetu”: „w ramach” to „w zakresie”
            near = _tf_near(before, after)
            if kind == "month":
                if after and _TF_TEST.fullmatch(after[0].low):  # „6M test”
                    continue
                pulled = tail if before is previous else None
                if near.candle is None and _tf_after_lengths(part, words, i, previous_tail=pulled):
                    continue  # „BTC EMA 9/21 6M”, „EMA 9 i 21, 6M”: okres testu za długościami
                ok = _tf_counts(near, average_at=1)
            else:
                ok = _tf_counts(near, candle_only=kind == "candle_only")
            if ok:
                return _tf_fragment(part, words, i)
        previous = list(reversed(content))
        tail = words[-1] if words else None
    return None


def check_draft(draft: StrategyDraft, ctx: DraftContext) -> list[str]:
    """Naruszenia szkicu względem zdania (pusta lista = szkic zgodny ze zdaniem); odmowa
    może dać tylko wątpliwość (`Doubt`), nigdy naruszenie z kategorią."""
    if draft.declined:
        if draft.refusal is None:
            return ["odmowa bez kategorii (`refusal`)"]
        return _refusal_doubts(draft, ctx)
    if draft.asset is None and off_list_asset(draft, ctx) is not None:
        return []  # platforma da odmowę `aktywo_spoza_listy`; parametry nie mają znaczenia
    out: list[str] = []
    if draft.refusal is not None:
        out.append("`refusal` tylko przy `declined: true`")
    if draft.strategy is None:
        out.append("brak strategii (`strategy`) przy `declined: false`")
    out.extend(_asset_problems(draft, ctx))
    numbers = parse_numbers(ctx.sentence)
    out.extend(_number_problems(draft, numbers))
    period = parse_period(ctx.sentence, numbers)
    if draft.period is not None and draft.period not in period.periods:
        out.append(f"okres spoza zdania: {draft.period}")
    if draft.period is None and period.periods:
        out.append(f"zdanie podaje okres: {', '.join(sorted(period.periods))}")
    interval = candle_interval(ctx.sentence) if draft.strategy == "ema_cross" else None
    if interval is not None:
        out.append(f"zdanie podaje interwał świec inny niż 1 h: {interval}")
    named = named_strategies(ctx.sentence)
    if draft.strategy is not None and len(named) == 1 and draft.strategy not in named:
        out.append(f"zdanie opisuje inną strategię: {next(iter(named))}")
    if draft.strategy is not None:
        out.extend(
            f"parametr nie pasuje do strategii {draft.strategy}: {name}"
            for name, _, kinds in PARAMS
            if getattr(draft, name) is not None and draft.strategy not in kinds
        )
    return out


def _asset_problems(draft: StrategyDraft, ctx: DraftContext) -> list[str]:
    out: list[str] = []
    mentioned = ctx.mentioned()
    if draft.asset is None:
        if mentioned:
            out.append(f"zdanie wymienia aktywo: {', '.join(sorted(mentioned))}")
    elif draft.asset not in ctx.symbols:
        out.append(f"aktywo spoza obserwowanej listy: {draft.asset}")
    elif not ctx.named(draft.asset):
        out.append(f"aktywo nie występuje w zdaniu: {draft.asset}")
    if len(mentioned) > 1:
        out.append("zdanie wymienia kilka aktywów: test obejmuje jedno (odmowa `poza_tematem`)")
    unknown = ctx.unknown()
    if unknown and draft.asset is None:  # „EMA na PEPE” nie może dać testu
        out.append(f"skrót spoza obserwowanej listy: {', '.join(sorted(unknown))}")
    text = draft.asset_text
    if (
        draft.asset is not None
        and draft.asset in mentioned
        and text is not None
        and grounded(text, ctx.sentence)
        and _beyond_name(text, draft.asset, ctx)
    ):  # „Bitcoin Gold” z `asset: BTC` (recenzja v4, W4)
        # w tekście ponowienia same słowa (bez znaków nowej linii i list, druga runda, N7)
        words = " ".join(_words(text))
        out.append(NameDoubt(DOUBT_NAME.format(text=words, symbol=draft.asset)))
    if draft.asset is None and text is not None and grounded(text, ctx.sentence):
        listed = _listed(text, ctx) - mentioned  # wymienione w zdaniu zgłasza reguła wyżej
        if listed:  # „EMA na sol”: model przepisał aktywo z listy, ale bez `asset`
            out.append(f"`asset_text` to aktywo z listy ({', '.join(sorted(listed))}): `asset`")
    return out


def _fraction(pct: float) -> float:
    return float(to_decimal(pct) / 100)


def _set(body: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    node = body
    for p in parts[:-1]:
        node = node.setdefault(p, {})
    node[parts[-1]] = value


def build_request(
    draft: StrategyDraft, asset_id: str, end: datetime
) -> tuple[dict[str, Any], list[str]]:
    """JSON E11 (ciało `POST /v1/backtests`) i ścieżki pól wziętych z wartości domyślnych."""
    if draft.strategy is None:
        raise ValueError("szkic bez strategii (check_draft go odrzuca)")
    period = draft.period or DEFAULT_PERIOD
    start = end - timedelta(days=PERIOD_DAYS[period])
    body: dict[str, Any] = {
        "asset_id": asset_id,
        "start": start.isoformat().replace("+00:00", "Z"),
        "end": end.isoformat().replace("+00:00", "Z"),
        "strategy": {"type": draft.strategy},
        "costs": {},
        "initial_capital": DEFAULT_CAPITAL,
    }
    defaults: list[str] = [] if draft.period is not None else ["period"]
    for name, path, kinds in PARAMS:
        if draft.strategy not in kinds:
            continue
        value = getattr(draft, name)
        if value is None:
            defaults.append(path)
            continue
        _set(body, path, _fraction(value) if name in _PCT else value)
    return body, defaults


_STRATEGY: TypeAdapter[Any] = TypeAdapter(StrategyConfig)


def e11_problems(body: Mapping[str, Any]) -> list[str]:
    """Walidacja JSON E11 tymi samymi modelami co `POST /v1/backtests` (strategia, koszty,
    kapitał); wynik: pola spoza zakresów, opisane po polsku (bez komunikatów Pydantic)."""
    bad: list[str] = []
    try:
        _STRATEGY.validate_python(body["strategy"])
    except pydantic.ValidationError as e:
        bad.extend(_paths("strategy", e, body["strategy"]))
    try:
        Costs.model_validate(body["costs"])
    except pydantic.ValidationError as e:
        bad.extend(_paths("costs", e, body["costs"]))
    capital = body["initial_capital"]
    if not (isinstance(capital, float | int) and 0 < capital <= 1e9):  # noqa: PLR2004
        bad.append("initial_capital")
    return [FIELD_LABELS.get(p, p) for p in dict.fromkeys(bad)]


def _paths(prefix: str, error: pydantic.ValidationError, given: Mapping[str, Any]) -> list[str]:
    out: list[str] = []
    for err in error.errors():
        loc = [str(x) for x in err["loc"] if isinstance(x, str) and x in given]
        if loc:
            out.append(f"{prefix}.{loc[-1]}")
        else:  # walidator modelu (np. szybka EMA ≥ wolna): wszystkie podane pola
            out.extend(f"{prefix}.{k}" for k in given if k != "type")
    return out


Status = Literal["ready", "declined", "invalid", "unavailable"]


def period_skipped(sentence: str, result: BacktestDraft) -> str | None:
    """Okres ze zdania spoza listy, gdy podgląd liczy okres domyślny (#291): tekst pierwszego
    takiego okresu („przez 50 dni” → „50 dni”), inaczej None. `defaults` z „period” ma tylko
    podgląd (odmowa i komunikat mają pustą krotkę), a szkic bez okresu przy okresie z listy
    w zdaniu nie przechodzi `check_draft`, więc innych warunków nie trzeba."""
    if "period" not in result.defaults:
        return None
    texts = parse_period(sentence, parse_numbers(sentence)).other_texts
    return texts[0] if texts else None


@dataclass(frozen=True, slots=True)
class BacktestDraft:
    """Wynik generatora dla API: JSON E11 do podglądu albo stały tekst odmowy/komunikatu."""

    status: Status
    text: str | None
    request: dict[str, Any] | None
    defaults: tuple[str, ...]
    invalid_fields: tuple[str, ...]
    reason: str | None
    cost_micro_usd: int
    attempts: int
    # uwagi kontroli do pierwszej odpowiedzi modelu, gdy była druga próba (ewaluacja, W7)
    retried: tuple[str, ...] = ()
    # powód nieudanej drugiej próby, po której został szkic z wątpliwością (#295 N12)
    kept_after: str | None = None
    # okres ze zdania spoza listy (np. „50 dni”), gdy podgląd liczy okres domyślny (#291)
    period_skipped: str | None = None


@dataclass
class Generator:
    gateway: Gateway
    matcher: AssetMatcher
    names: Mapping[str, str]  # symbol → nazwa (obserwowana lista)

    def draft(
        self,
        sentence: str,
        asset_ids: Mapping[str, str],
        end: datetime,
        *,
        owner: str | None = None,
    ) -> BacktestDraft:
        """Szkic dla zdania; `asset_ids`: symbol → publiczny identyfikator aktywa, `end`:
        ostatnia pełna godzina (koniec testu), `owner`: konto (osobny dzienny limit kosztu;
        do modelu nie trafia). Zdanie bez aktywa z listy daje `invalid` z polem aktywa:
        bez cichego aktywa domyślnego (recenzja E, E5)."""
        text = sentence[:MAX_SENTENCE]
        symbols = sorted(asset_ids)
        ctx = DraftContext(text, symbols, self.matcher, self.names)
        data = {
            "zdanie": text,
            "obserwowane_aktywa": [{"symbol": s, "nazwa": self.names.get(s, s)} for s in symbols],
            "okresy": list(PERIOD_DAYS),
        }
        o = self.gateway.structured(
            ROLE, data, StrategyDraft, lambda d: check_draft(d, ctx), owner=owner
        )
        result = self._result(o, ctx, asset_ids, end)
        return replace(
            result,
            retried=o.retried,
            kept_after=o.kept_after,
            period_skipped=period_skipped(text, result),
        )

    def _result(
        self,
        o: Outcome[StrategyDraft],
        ctx: DraftContext,
        asset_ids: Mapping[str, str],
        end: datetime,
    ) -> BacktestDraft:
        if o.value is None:
            reason = o.reason or "invalid"
            msg = UNAVAILABLE_TEXT.get(reason, UNAVAILABLE_DEFAULT)
            return BacktestDraft(
                "unavailable", msg, None, (), (), reason, o.cost_micro_usd, o.attempts
            )
        d = o.value
        if d.declined:
            return BacktestDraft(
                "declined",
                REFUSAL_TEXT[d.refusal or "poza_tematem"],
                None,
                (),
                (),
                d.refusal,
                o.cost_micro_usd,
                o.attempts,
            )
        if d.asset is None and off_list_asset(d, ctx) is not None:
            # aktywo spoza listy rozstrzyga platforma, nie model (ADR-0009 (43))
            return BacktestDraft(
                "declined",
                REFUSAL_TEXT["aktywo_spoza_listy"],
                None,
                (),
                (),
                "aktywo_spoza_listy",
                o.cost_micro_usd,
                o.attempts,
            )
        unclear = d.asset is not None and any(isinstance(p, NameDoubt) for p in o.problems)
        if d.asset is None or unclear:
            # „Bitcoin Gold” z `asset: BTC` bez potwierdzenia: bez podglądu na złym aktywie
            return BacktestDraft(
                "invalid",
                NAME_UNCLEAR_TEXT if unclear else ASSET_MISSING_TEXT,
                None,
                (),
                (FIELD_LABELS["asset_id"],),
                None,
                o.cost_micro_usd,
                o.attempts,
            )
        body, defaults = build_request(d, asset_ids[d.asset], end)
        bad = e11_problems(body)
        if bad:
            return BacktestDraft(
                "invalid", INVALID_TEXT, None, (), tuple(bad), None, o.cost_micro_usd, o.attempts
            )
        return BacktestDraft(
            "ready", None, body, tuple(defaults), (), None, o.cost_micro_usd, o.attempts
        )
