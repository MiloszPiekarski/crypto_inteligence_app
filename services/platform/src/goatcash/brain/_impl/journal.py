"""Dziennik decyzji z odtwarzaniem (Mózg AI, krok M4, BA2; zasada 6 z `testy.md` 3c).

Wpis = pełne wejście cyklu, karty i odcisk silnika w kanonicznym JSON z sumą SHA-256.
`record` sam wywołuje `decide_cycle`, więc nie da się zapisać karty, która nie przeszła przez silnik
i strażnika. `replay` sprawdza sumę, liczy decyzje od nowa i porównuje je co do bajtu.

Typy są zapisane dokładnie: `Decimal` jako napis (z liczbą miejsc), czas jako int; nieznane
albo brakujące pole i zły typ to błąd, nigdy wartość domyślna. `NaN` i nieskończoność w danych
rynku zapisują się tak, jak przyszły: strażnik odmawia przy nich z powodem, a odmowa też ma się
dać odtworzyć. `record` przed decyzją sprawdza, że zapisane wejście da się odczytać z powrotem.

Suma wykrywa uszkodzenie i niespójność wpisu. Nie wykryje podmiany całego wpisu razem z sumą
ani jego usunięcia: przed tym ma chronić tabela tylko do dopisywania (zapis w bazie).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, fields, is_dataclass
from decimal import Decimal, InvalidOperation
from types import NoneType, UnionType
from typing import Any, Literal, Union, cast, get_args, get_origin, get_type_hints

from goatcash.bot_core.api import CEILINGS
from goatcash.brain._impl.classes import ClassThresholds
from goatcash.brain._impl.decision import (
    ALLOWED_REGIMES,
    ENTRY_VALID_MS,
    EVENT_NAMES,
    LATENCY_MS,
    MAX_HOLD_MS,
    MAX_HOLDS,
    MAX_PLAN_CHANGE,
    MAX_REGIME_AGE_MS,
    MAX_SIGNAL_AGE_MS,
    SCALED_FAMILIES,
    SURE_REGIME,
    CycleInput,
    CycleOutput,
    decide_cycle,
)
from goatcash.brain._impl.desk import DESK_RULES
from goatcash.brain._impl.proven import PROVEN_FAMILIES, is_proven

SCHEMA = "brain-decision-1"
# Odcisk decyzji wzorca (`decision-golden.json`). Zmiana reguł silnika albo strażnika zmienia
# decyzje, a test wymusza wpisanie nowego odcisku tutaj, więc wpisy dostają nową wersję silnika.
RULES = "df89ef0c9c9c"
ENGINE = "be-2"


class JournalError(ValueError):
    """Wpis uszkodzony, zmieniony albo z innej wersji silnika."""


@dataclass(frozen=True, slots=True)
class Entry:
    output: CycleOutput
    text: str  # kanoniczny JSON do zapisu
    digest: str


def engine_id() -> str:
    """Wersja silnika i odcisk stałych, od których zależy wynik."""
    config = {
        "rules": RULES,
        "desk": DESK_RULES,
        "regimes": {"/".join(k): sorted(v) for k, v in ALLOWED_REGIMES.items()},
        "proven": sorted(PROVEN_FAMILIES),
        "scaled": sorted(SCALED_FAMILIES),
        "thresholds": asdict(ClassThresholds()),
        "ceilings": {k: [str(a), str(b)] for k, (a, b) in CEILINGS.items()},
        "times": [ENTRY_VALID_MS, LATENCY_MS, MAX_SIGNAL_AGE_MS, MAX_REGIME_AGE_MS],
        "holds": [MAX_HOLD_MS, MAX_HOLDS, sorted(EVENT_NAMES)],
        "shares": [str(SURE_REGIME), str(MAX_PLAN_CHANGE)],
    }
    return f"{ENGINE}-{hashlib.sha256(canonical(config).encode()).hexdigest()[:12]}"


def record(cycle: CycleInput) -> Entry:
    """Policz decyzje cyklu i przygotuj wpis do dziennika. Wejście, którego nie da się zapisać
    albo odczytać, to `JournalError` przed decyzją: cykl przepada, więc nie ma też zgód."""
    stored = encode(cycle)
    try:
        canonical(stored).encode()
    except UnicodeEncodeError as exc:
        raise JournalError("tekst w wejściu cyklu nie jest poprawnym Unicode") from exc
    if encode(decode(CycleInput, stored)) != stored:
        raise JournalError("wejścia cyklu nie da się odtworzyć z zapisu")
    return _entry(cycle, decide_cycle(cycle))


def _entry(cycle: CycleInput, output: CycleOutput) -> Entry:
    for card in output.cards:
        klass = card.klass if card.klass != "Obserwacja" else card.order.klass
        if klass != "Obserwacja" and not is_proven(card.family, card.horizon):
            raise JournalError(f"klasa {klass} dla rodziny bez dowodu: {card.family}")
    body = {
        "schema": SCHEMA,
        "engine": engine_id(),
        "input": encode(cycle),
        "output": encode(output),
    }
    digest = hashlib.sha256(canonical(body).encode()).hexdigest()
    return Entry(output, canonical({**body, "digest": digest}), digest)


def replay(text: str) -> CycleOutput:
    """Odtwórz decyzje z wpisu; każda różnica i każdy uszkodzony wpis to `JournalError`."""
    try:
        return _replay(text)
    except JournalError:
        raise
    except (ValueError, TypeError, LookupError, ArithmeticError, RecursionError) as exc:
        raise JournalError(f"wpisu nie da się odczytać: {type(exc).__name__}: {exc}") from exc


def _replay(text: str) -> CycleOutput:
    doc: Any = json.loads(text)
    if not isinstance(doc, dict) or cast("dict[str, Any]", doc).get("schema") != SCHEMA:
        raise JournalError("nieznany schemat wpisu")
    body = cast("dict[str, Any]", doc)
    digest = body.pop("digest", None)
    if hashlib.sha256(canonical(body).encode()).hexdigest() != digest:
        raise JournalError("suma wpisu się nie zgadza: wpis zmieniony po zapisie")
    if body.get("engine") != engine_id():
        raise JournalError(f"wpis z innej wersji silnika: {body.get('engine')} ≠ {engine_id()}")
    cycle = decode(CycleInput, body.get("input"))
    entry = _entry(cycle, decide_cycle(cycle))
    if entry.text != text:
        raise JournalError("odtworzone decyzje różnią się od zapisanych")
    return entry.output


def canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


# --- zapis i odczyt typów -----------------------------------------------------------------


def encode(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: encode(getattr(value, f.name)) for f in fields(value)}
    if type(value) is tuple:
        return [encode(v) for v in cast("tuple[Any, ...]", value)]
    if type(value) is Decimal:
        return str(value)
    if value is None or type(value) in {int, float, bool, str}:
        return value
    raise JournalError(f"nie umiem zapisać typu {type(value).__name__}")


def decode[T](kind: type[T], value: Any) -> T:
    return _decode(kind, value, kind.__name__)


def _decode(kind: Any, value: Any, where: str) -> Any:
    origin = get_origin(kind)
    if origin in {Union, UnionType}:
        inner = [a for a in get_args(kind) if a is not NoneType]
        return None if value is None else _decode(inner[0], value, where)
    if origin is Literal:
        if type(value) is not str or value not in get_args(kind):
            raise JournalError(f"{where}: wartość spoza zbioru")
        return value
    if origin is tuple:
        if not isinstance(value, list):
            raise JournalError(f"{where}: oczekiwana lista")
        item = get_args(kind)[0]
        items = cast("list[Any]", value)
        return tuple(_decode(item, v, f"{where}[{i}]") for i, v in enumerate(items))
    if is_dataclass(kind):
        return _decode_dataclass(kind, value, where)
    if kind is Decimal:
        return _decode_decimal(value, where)
    if type(value) is not kind:
        raise JournalError(f"{where}: zły typ {type(value).__name__}")
    return value


def _decode_dataclass(kind: Any, value: Any, where: str) -> Any:
    names = [f.name for f in fields(kind)]
    if not isinstance(value, dict) or set(cast("dict[str, Any]", value)) != set(names):
        raise JournalError(f"{where}: inne pola niż w schemacie")
    hints = get_type_hints(kind)
    try:
        return kind(**{n: _decode(hints[n], value[n], f"{where}.{n}") for n in names})
    except JournalError:
        raise
    except ValueError as exc:
        raise JournalError(f"{where}: {exc}") from exc


def _decode_decimal(value: Any, where: str) -> Decimal:
    if type(value) is not str:
        raise JournalError(f"{where}: liczba musi być napisem")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise JournalError(f"{where}: to nie jest liczba") from exc
    if number.is_snan() or str(number) != value:
        raise JournalError(f"{where}: liczba w niekanonicznym zapisie")
    return number
