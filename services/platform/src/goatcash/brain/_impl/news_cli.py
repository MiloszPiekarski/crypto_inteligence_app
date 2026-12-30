"""`python -m goatcash.brain news`: usługa analityka newsów (BA6, część 3).

Co minutę czyta tytuły z pliku procesu `stream-history` i zapisuje rekordy kontem `goatcash_news`,
które umie tylko dopisać newsa. Model rusza dopiero z kluczem i budżetem większym od zera
(`config/news.yaml`, W3). `--check` mówi, czy oba są; `--count` liczy newsy z archiwum i koszt ich
oceny, bez modelu i bez sieci.

Moduł modelu językowego ładuje się dopiero w poleceniu, bo proces decyzji nie może go mieć.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg

from goatcash.brain._impl.news import RUNS, NewsItem, coin_finder, parse_item, read_items
from goatcash.brain._impl.service import DB_OPTIONS, URL_VAR
from goatcash.brain._impl.tape import TapeError
from goatcash.stream.api import NEWS_FILE, iter_archive

if TYPE_CHECKING:
    from goatcash.brain._impl.news_model import Analyst
    from goatcash.llm.api import Gateway

LOG = logging.getLogger("goatcash.brain")
VALKEY_VAR = "GOATCASH_VALKEY_URL"
HEARTBEAT = Path("/tmp/brain-news-heartbeat")  # noqa: S108 (tmpfs kontenera)
PASS_S = 60.0
DAY_MS = 86_400_000
SWITCHED_OFF = 5  # jak `detector`: to nie błąd, tylko jeszcze nie włączone
KEY_PREFIX = "sk-ant-"


def why_off(env: Mapping[str, str]) -> str:
    """Powód, dla którego analiza nie działa, albo pusty tekst."""
    from goatcash.brain._impl.news_model import ROLE, news_config  # noqa: PLC0415
    from goatcash.llm.api import API_KEY_ENV  # noqa: PLC0415

    if news_config().role(ROLE).budget_micro_usd == 0:
        return "budżet roli to 0 USD"
    if not env.get(API_KEY_ENV, "").strip().startswith(KEY_PREFIX):
        return "brak klucza modelu"
    return ""


def finder() -> Callable[[str], tuple[str, ...]]:
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    return coin_finder({a.symbol: a.name for a in load_universe().bases})


def run_loop(  # noqa: PLR0913
    analyst: Analyst,
    connect: Callable[[], psycopg.Connection],
    *,
    news: Path,
    heartbeat: Path,
    stop: threading.Event,
    clock: Callable[[], int],
    pause_s: float = PASS_S,
) -> None:
    """Przebiegi aż do `stop`. Awaria bazy albo zepsuty plik przerywa tylko ten przebieg."""

    def go_on() -> bool:
        heartbeat.touch()
        return not stop.is_set()

    while go_on():
        try:
            waiting = analyst.waiting(read_items(news, clock()), clock())
            if waiting:
                with connect() as conn:
                    done = analyst.run(conn, waiting, clock, go_on)
                LOG.info(
                    "newsy: zapisane %d, bez rekordu %d, koszt %.6f USD%s",
                    done.saved,
                    len(done.failed),
                    done.cost_micro_usd / 1_000_000,
                    f", przerwa: {done.stopped}" if done.stopped else "",
                )
        except TapeError as exc:
            LOG.warning("newsy: %s", exc)
        except psycopg.Error as exc:
            # treść błędu zawiera adres bazy albo tytuł newsa, więc tylko nazwa
            LOG.error("newsy: baza (%s)", type(exc).__name__)
        stop.wait(pause_s)


# --- ile to kosztuje (bez modelu) -----------------------------------------------------------


def archived(root: Path, since_ms: int, now_ms: int) -> Iterator[NewsItem]:
    """Newsy z archiwum `stream` od `since_ms`, każdy raz."""
    day = datetime.fromtimestamp(since_ms / 1000, tz=UTC).date()
    last = datetime.fromtimestamp(now_ms / 1000, tz=UTC).date()
    seen: set[str] = set()
    while day <= last:
        for path in sorted((root / "news" / day.isoformat()).glob("*.jsonl.gz")):
            for _, received, raw in iter_archive(path):
                try:
                    item = parse_item(json.loads(raw), now_ms)
                except (ValueError, RecursionError):
                    continue
                if item is not None and received >= since_ms and item.key not in seen:
                    seen.add(item.key)
                    yield item
        day += timedelta(days=1)


def price_micro_usd(title: str) -> tuple[int, int]:
    """Koszt newsa: gdy każda z pięciu odpowiedzi jest dobra (ale najdłuższa) i najgorszy, gdy każda
    wymaga ponowienia, a cały news drugiej próby."""
    from goatcash.brain._impl.news import Answer  # noqa: PLC0415
    from goatcash.brain._impl.news_model import (  # noqa: PLC0415
        MAX_TRIES,
        ROLE,
        news_config,
        news_prompt,
    )
    from goatcash.llm.api import json_schema  # noqa: PLC0415

    role = news_config().role(ROLE)
    prompt = news_prompt(ROLE, role.prompt_version)
    chars = len(prompt.system) + len(json.dumps(json_schema(Answer))) + len(title) + 200
    usual = RUNS * role.worst_case_micro_usd(chars)
    # ponowienie niesie poprzednią odpowiedź (najwyżej `max_tokens`) i listę uwag
    again = RUNS * role.worst_case_micro_usd(chars + len(prompt.retry) + 4 * role.max_tokens + 500)
    return usual, MAX_TRIES * (usual + again)


def count(root: Path, days: int, now_ms: int) -> str:
    """Newsy z ostatnich pełnych dób: ile, ile o naszych walutach, ile kosztowałaby ocena."""
    today = now_ms // DAY_MS * DAY_MS
    find = finder()
    every, ours = Counter[str](), Counter[str]()
    usual = worst = 0
    titles: list[str] = []
    for item in archived(root, today - days * DAY_MS, now_ms):
        if item.received_ms >= today:
            continue
        day = datetime.fromtimestamp(item.received_ms / 1000, tz=UTC).date().isoformat()
        every[day] += 1
        # stary wpis zebrany po starcie zbierania nie byłby oceniany
        if item.received_ms - item.published_ms >= DAY_MS or not find(item.title):
            continue
        ours[day] += 1
        a, b = price_micro_usd(item.title)
        usual, worst = usual + a, worst + b
        # „##” zaczyna polecenie dziennika GitHub Actions, a tytuł to obcy tekst
        titles.append(f"- {day} {item.source}: {item.title.replace('#', '')}")
    lines = [f"{day}: newsów {every[day]}, o naszych walutach {ours[day]}" for day in sorted(every)]
    if every:
        for name, cost in (("bez ponowień", usual), ("najgorszy przypadek", worst)):
            a_day = cost / len(every) / 1_000_000
            lines.append(f"ocena, {name}: {a_day:.4f} USD na dobę, {a_day * 30:.2f} USD na 30 dni")
    return "\n".join([*lines, *titles]) or "archiwum bez newsów"


# --- polecenie ------------------------------------------------------------------------------


def _gateway(env: Mapping[str, str]) -> Gateway:
    from goatcash.brain._impl.news_model import news_config, news_prompt  # noqa: PLC0415
    from goatcash.llm.api import (  # noqa: PLC0415
        Gateway,
        ValkeyGuard,
        provider_from_env,
        valkey_client,
    )

    guard = ValkeyGuard(valkey_client(env[VALKEY_VAR], timeout_s=1.0))
    return Gateway(provider_from_env(env), news_config(), guard, prompts=news_prompt)


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


def news_from_args(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m goatcash.brain news")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--count", type=Path, metavar="ARCHIWUM")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--stream-status-dir", type=Path, default=Path("/data/status"))
    parser.add_argument("--heartbeat", type=Path, default=HEARTBEAT)
    args = parser.parse_args(argv)
    if args.count is not None:
        sys.stdout.write(count(args.count, args.days, _now_ms()) + "\n")
        return 0
    off = why_off(os.environ)
    if args.check or off:
        sys.stdout.write(f"analiza newsów wyłączona: {off}\n" if off else "analiza newsów gotowa\n")
        return SWITCHED_OFF if off else 0
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for chatty in ("httpx", "goatcash.llm"):  # linia na każdą odpowiedź; sumę podaje przebieg
        logging.getLogger(chatty).setLevel(logging.WARNING)
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url or not os.environ.get(VALKEY_VAR):
        LOG.error("newsy: brak zmiennej %s albo %s", URL_VAR, VALKEY_VAR)
        return 2
    from goatcash.brain._impl.news_model import Analyst  # noqa: PLC0415

    stop = threading.Event()

    def end(_sig: int, _frame: object) -> None:
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, end)
    run_loop(
        Analyst(_gateway(os.environ), finder()),
        lambda: psycopg.connect(url, autocommit=True, connect_timeout=5, options=DB_OPTIONS),
        news=args.stream_status_dir / NEWS_FILE,
        heartbeat=args.heartbeat,
        stop=stop,
        clock=_now_ms,
    )
    return 0
