"""Ocena pełnego skanu OWASP ZAP stagingu (E15, G15; job `zap-full-staging`).

Warunek: oba skany odwiedziły aplikację (wydruk „Total of N URLs” ≥ minimum; recenzja
E15-pr3, R5) i nie ma alertu wysokiego poza listą fałszywych alarmów
`tests/zap/falszywe-alarmy.json`.

Alert wysoki pomijamy tylko wtedy, gdy KAŻDE jego wystąpienie pasuje do wpisu z listy:
ta sama reguła (`pluginid`), metoda, dokładny adres (`uri`) i parametr (`param`), a raport
zawiera wszystkie wystąpienia alertu (`count`). Wpis musi mieć uzasadnienie, odwołanie do dowodu
(plik w repo) i datę ważności nie dalszą niż `MAX_VALID_DAYS` od dziś; wpis przeterminowany
albo niepełny to błąd całej oceny, nie ciche pominięcie. Wystąpienia alertów wysokich
i średnich wypisujemy (reguła, metoda, adres, parametr, atak, dowód), żeby ocenić je
z logu joba bez pobierania artefaktu.

    python3 scripts/zap_ocena.py --fp tests/zap/falszywe-alarmy.json \
        zap/zap-api.log:20:zap/zap-api.json zap/zap-app.log:5:zap/zap-app.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

MAX_VALID_DAYS = 120
_FIELDS = ("pluginid", "method", "uri", "param", "uzasadnienie", "dowod", "wazny_do")
_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_SHOWN = 300  # znaków ataku i dowodu w wydruku


class InvalidError(Exception):
    """Błędny plik listy albo raportu: ocena kończy się FAIL."""


@dataclass(frozen=True)
class FalsePositive:
    pluginid: str
    method: str
    uri: str
    param: str
    reason: str
    proof: str
    valid_to: date

    def matches(self, pluginid: str, inst: dict[str, Any]) -> bool:
        return (
            pluginid == self.pluginid
            and str(inst.get("method", "")).upper() == self.method
            and inst.get("uri") == self.uri
            and inst.get("param") == self.param
        )


def _check_proof(where: str, value: str, root: Path) -> None:
    """Dowód to test w repo (recenzja R4): bez ścieżek absolutnych, `..` i plików spoza repo."""
    proof = value.split("#", 1)[0]
    target = (root / proof).resolve()
    if (
        Path(proof).is_absolute()
        or ".." in Path(proof).parts
        or not target.is_relative_to(root.resolve())
        or target.suffix != ".py"
        or not target.is_file()
    ):
        raise InvalidError(f"{where}: dowód {proof} nie jest plikiem testu .py w repo")


def load_fps(path: Path, root: Path, today: date) -> list[FalsePositive]:
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise InvalidError(f"lista fałszywych alarmów {path}: {e}") from e
    if not isinstance(raw, list):
        raise InvalidError(f"{path}: oczekiwana lista wpisów")
    out: list[FalsePositive] = []
    for i, item in enumerate(cast(list[object], raw)):
        if not isinstance(item, dict):
            raise InvalidError(f"{path}[{i}]: wpis nie jest obiektem")
        entry = cast(dict[str, object], item)
        # każde pole to niepusty tekst; `param` obowiązkowy (recenzja E15-pr4, R2 i R5):
        # wpis bez parametru obejmowałby każde wystąpienie reguły na tym adresie
        missing = [
            f for f in _FIELDS if not isinstance(entry.get(f), str) or not str(entry[f]).strip()
        ]
        if missing:
            raise InvalidError(f"{path}[{i}]: brak pól albo nie tekst {missing}")
        if not str(entry["pluginid"]).isdigit():
            raise InvalidError(f"{path}[{i}]: pluginid {entry['pluginid']!r} to nie liczba")
        if str(entry["method"]).upper() not in _METHODS:
            raise InvalidError(f"{path}[{i}]: metoda {entry['method']!r} spoza {sorted(_METHODS)}")
        extra = set(entry) - set(_FIELDS)
        if extra:
            raise InvalidError(f"{path}[{i}]: nieznane pola {sorted(extra)}")
        try:
            valid_to = date.fromisoformat(str(entry["wazny_do"]))
        except ValueError as e:
            raise InvalidError(f"{path}[{i}]: wazny_do {entry['wazny_do']!r}: {e}") from e
        if valid_to < today:
            raise InvalidError(f"{path}[{i}]: wpis wygasł {valid_to} (sprawdź ponownie albo usuń)")
        if valid_to > today + timedelta(days=MAX_VALID_DAYS):
            raise InvalidError(f"{path}[{i}]: wazny_do {valid_to} dalej niż {MAX_VALID_DAYS} dni")
        _check_proof(f"{path}[{i}]", str(entry["dowod"]), root)
        uri = str(entry["uri"])
        if not re.fullmatch(r"https://[a-z0-9.-]+(/[^\s?#*]*)?(\?[^\s#*]*)?", uri):
            raise InvalidError(f"{path}[{i}]: uri {uri!r} musi być dokładnym adresem https bez *")
        out.append(
            FalsePositive(
                pluginid=str(entry["pluginid"]),
                method=str(entry["method"]).upper(),
                uri=uri,
                param=str(entry["param"]),
                reason=str(entry["uzasadnienie"]),
                proof=str(entry["dowod"]),
                valid_to=valid_to,
            )
        )
    return out


def visited(log: Path) -> int:
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise InvalidError(f"brak logu {log}: {e}") from e
    found = re.findall(r"Total of (\d+) URLs", text)
    return int(found[-1]) if found else -1


def _short(value: object) -> str:
    text = _CONTROL.sub(" ", str(value or ""))  # bez poleceń przebiegu w logu (recenzja R6)
    return text if len(text) <= _SHOWN else text[:_SHOWN] + "…"


def evaluate(report_path: Path, fps: list[FalsePositive]) -> tuple[int, list[str]]:
    """Liczba alertów wysokich poza listą i wiersze wydruku."""
    try:
        report: object = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise InvalidError(f"brak raportu {report_path} (skan się nie odbył): {e}") from e
    sites = cast(dict[str, Any], report).get("site") if isinstance(report, dict) else None
    if not sites:
        raise InvalidError(f"raport {report_path} bez witryny (skan się nie odbył)")
    alerts: list[dict[str, Any]] = [
        a for s in cast(list[dict[str, Any]], sites) for a in s.get("alerts", [])
    ]
    for a in alerts:  # nieznana ważność to błąd, nie ciche pominięcie (recenzja R7)
        if str(a.get("riskcode")) not in ("0", "1", "2", "3"):
            raise InvalidError(f"{report_path}: nieznany riskcode {a.get('riskcode')!r}")
    counts = {r: sum(1 for a in alerts if str(a.get("riskcode")) == r) for r in "3210"}
    lines = [
        f"{report_path}: wysokie {counts['3']}, średnie {counts['2']}, "
        f"niskie {counts['1']}, informacyjne {counts['0']}"
    ]
    high = 0
    for a in alerts:
        risk = str(a.get("riskcode"))
        if risk not in ("3", "2"):
            continue
        pid = str(a.get("pluginid", ""))
        instances: list[dict[str, Any]] = a.get("instances") or []
        lines.append(
            f"  [{_short(a.get('riskdesc'))}] {_short(a.get('name'))} [{_short(pid)}] "
            f"({len(instances)} z {_short(a.get('count'))} wystąpień)"
        )
        for inst in instances:
            lines.append(
                f"    {_short(inst.get('method'))} {_short(inst.get('uri'))} "
                f"param={_short(inst.get('param'))!r} "
                f"atak={_short(inst.get('attack'))!r} dowód={_short(inst.get('evidence'))!r}"
            )
        if risk != "3":
            continue
        covered = [next((f for f in fps if f.matches(pid, i)), None) for i in instances]
        # pomijamy tylko, gdy raport zawiera wszystkie wystąpienia (recenzja R1: ZAP może
        # obciąć listę wystąpień, a niewypisane mogłyby być prawdziwym alertem)
        complete = str(a.get("count")) == str(len(instances))
        if instances and complete and all(covered):
            refs = sorted({f"{f.proof} (do {f.valid_to})" for f in covered if f})
            lines.append(f"    POMINIĘTY jako fałszywy alarm: {', '.join(refs)}")
        else:
            high += 1
    return high, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--fp", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    parser.add_argument("scans", nargs="+", help="log:minimum:raport")
    args = parser.parse_args(argv)
    try:
        fps = load_fps(args.fp, args.root, args.today)
        print(f"lista fałszywych alarmów: {len(fps)} wpisów ({args.fp})")
        high = 0
        for spec in args.scans:
            log, minimum, report = spec.split(":", 2)
            n = visited(Path(log))
            if n < int(minimum):
                raise InvalidError(
                    f"{log}: odwiedzone adresy {n if n >= 0 else 'brak'} < {minimum} "
                    "(blokada albo skan się nie odbył)"
                )
            print(f"{log}: odwiedzone adresy {n}")
            found, lines = evaluate(Path(report), fps)
            print("\n".join(lines))
            high += found
    except InvalidError as e:
        print(f"FAIL ZAP: {e}")
        return 1
    if high:
        print(f"FAIL ZAP: {high} alertów wysokich poza listą fałszywych alarmów")
        return 1
    print("PASS ZAP pełny skan: 0 alertów wysokich poza listą fałszywych alarmów")
    return 0


if __name__ == "__main__":
    sys.exit(main())
