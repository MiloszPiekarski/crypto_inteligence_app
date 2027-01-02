"""Priorytety CPU usług stagingu (beta10 31.12.2026, rozmowa koordynacyjna ścieżki produktu).

W cyklu godzinnym worker agentów dzielił CPU z api i czytniki api przekraczały termin
(503 na ocenie i prognozie). Usługi obsługujące użytkownika zostają przy domyślnych 1024
udziałach; praca w tle, która może trwać dłużej, dostaje mniej.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "infra/compose/staging/compose.yaml"
DOMYSLNE = 1024  # docker: cpu_shares bez ustawienia


def _uslugi() -> dict[str, dict[str, object]]:
    dane = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return cast(dict[str, dict[str, object]], dane["services"])


def _udzialy(usluga: dict[str, object]) -> int:
    return cast(int, usluga.get("cpu_shares", DOMYSLNE))


def test_api_ma_pierwszenstwo_przed_workerem() -> None:
    uslugi = _uslugi()
    assert _udzialy(uslugi["api"]) == DOMYSLNE
    assert _udzialy(uslugi["worker"]) < _udzialy(uslugi["api"])


def test_worker_nie_jest_zaglodzony() -> None:
    # Worker ma heartbeat 15 min; zbyt mały udział mógłby go zatrzymać przy długiej rywalizacji.
    assert _udzialy(_uslugi()["worker"]) >= 256


def test_kompaktacja_ustepuje_workerowi_i_api() -> None:
    # Soak 3 (E15, 02.01.2027): kompaktacja dnia 00:16–00:45 UTC z domyślnymi 1024 udziałami
    # zbiegła się z porcjami k6 ponad progiem; ma mniej udziałów niż worker i api.
    uslugi = _uslugi()
    kompaktacja = _udzialy(uslugi["stream-compact"])
    assert kompaktacja < _udzialy(uslugi["worker"]) < _udzialy(uslugi["api"])
    # Bez zagłodzenia: dzień musi się policzyć przed następnym (ok. 29 min na pełnym rdzeniu).
    assert kompaktacja >= 128
    # Limit rdzenia zostaje (G20a: kompaktacja nie zabiera procesora zbieraniu na żywo).
    assert uslugi["stream-compact"]["cpus"] == 1.0
