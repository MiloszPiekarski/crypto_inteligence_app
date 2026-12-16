"""Nowe darmowe źródła danych (krok S17, decyzja S35): wejście hipotezy H2 trybu cienia.

H2 (`docs/praca/preregistracja-s16.md`) to model z eksperymentu S15 (`ml/sygnaly/kierunek_s15.py`),
uczony na danych, których platforma dotąd nie zbierała. Proces ingest co godzinę (po świecach,
derywatach i kontraktach kwartalnych) uzupełnia je od `HISTORY_FROM`:

- świece 1 h spot Binance (20 par uniwersum, */USDT) z wolumenem agresorów kupna
  (`taker_buy`, pole 9 odpowiedzi `klines`): model S15 liczył cechy z cen Binance, a nie
  z mediany OKX i Bybit (`candles_ref`);
- świece 1 h Coinbase BTC-USD i ETH-USD (premia Coinbase wobec Binance);
- dzienne metryki on-chain Coin Metrics Community (BTC i ETH; licencja CC BY-NC 4.0, strona
  podaje źródło), podaż stablecoinów DefiLlama (suma w USD) i indeks strachu i chciwości
  (alternative.me).

Tylko zamknięte świece (początek + 1 h ≤ teraz) i dni już zakończone (dzień < dzisiaj UTC; dla
strachu i chciwości dzisiejsza wartość jest publikowana o 00:00 UTC, więc dzień ≤ dzisiaj).
Wartości dzienne są zapisywane punktowo w czasie: pierwsza wartość i chwila, w której ją
zobaczyliśmy, zostają, a poprawka źródła (Coin Metrics poprawia dni historyczne) zmienia tylko
bieżącą wartość z chwilą poprawki (tabela `ext_daily`, migracja 0017); worker w S18 bierze
do decyzji tylko to, co było znane przed nią. Błąd jednego źródła nie zatrzymuje pozostałych
ani świec; uzupełnianie wstecz ma limit zapytań na cykl, więc pierwsze dni po wdrożeniu
nadrabiają historię kilka godzin.
"""

from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol, cast

import psycopg

from goatcash.marketdata._impl.derivatives import HOUR_MS, Call

DAY_MS = 24 * HOUR_MS
HISTORY_FROM_MS = int(datetime(2019, 1, 1, tzinfo=UTC).timestamp() * 1000)
BINANCE_LIMIT = 500  # świec na zapytanie `klines`: domyślny limit Binance (bez `limit`, który
# ccxt chce jako liczbę, jak w S12a); od `startTime` albo od notowania pary, jeśli później
BINANCE_PAGES = 16  # zapytań na parę w jednym cyklu (uzupełnianie wstecz)
COINBASE_LIMIT = 300  # świec na zapytanie Coinbase
COINBASE_PAGES = 40
COINBASE_PRODUCTS = ("BTC", "ETH")  # BTC-USD, ETH-USD
CM_ASSETS = ("btc", "eth")
CM_METRICS = (
    "AdrActCnt", "CapMVRVCur", "FeeTotNtv", "FlowInExNtv", "FlowOutExNtv", "HashRate",
    "SplyExNtv", "SplyCur", "TxCnt",
)  # fmt: skip
CM_REVISE_DAYS = 30  # ostatnie dni pobierane ponownie (poprawki Coin Metrics)
USER_AGENT = "goatcash-ingest"
FNG_URL = "https://api.alternative.me/fng/?limit={n}&format=json"
STABLE_URL = "https://stablecoins.llama.fi/stablecoincharts/all"
CM_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
CB_URL = "https://api.exchange.coinbase.com/products/{p}/candles"

HOSTS = frozenset(urllib.parse.urlparse(u).netloc for u in (FNG_URL, STABLE_URL, CM_URL, CB_URL))
MAX_BYTES = 20 * 1024 * 1024  # DefiLlama ok. 1,4 MB (16.12.2026)
DAILY_EVERY_MS = 6 * HOUR_MS  # ponowne pobranie dni już zapisanych (poprawki), recenzja D7
CM_EARLY_UNTIL_H = 6  # Coin Metrics co cykl do 06:00 UTC (decyzja H2, recenzja S18, W1)
BUDGET_MS = 600_000  # czas uzupełniania historii w jednym cyklu (recenzja S17, D4)

Fetch = Callable[[str], Any]  # adres → zdekodowany JSON


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Bez przekierowań (recenzja S17, D3): odpowiedź tylko ze stałego adresu https."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def http_json(url: str, timeout: float = 30.0) -> Any:
    """GET bez klucza, z ogólną nazwą klienta (bez danych właściciela), bez przekierowań
    i z limitem rozmiaru odpowiedzi (`MAX_BYTES`)."""
    if not url.startswith("https://") or urllib.parse.urlparse(url).netloc not in HOSTS:
        raise ValueError("tylko https i znane źródła")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 (https, stałe adresy)
    with _OPENER.open(req, timeout=timeout) as resp:
        body = resp.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("odpowiedź za duża")
    return json.loads(body.decode("utf-8"))


@dataclass(frozen=True, slots=True)
class KlineRow:
    source: str  # binance | coinbase
    base: str
    quote: str  # USDT | USD
    ts_ms: int  # początek świecy 1 h
    open: float
    high: float
    low: float
    close: float
    volume: float
    taker_buy: float | None  # tylko Binance


@dataclass(frozen=True, slots=True)
class DailyRow:
    source: str  # coinmetrics | defillama | alternative
    series: str
    asset: str  # symbol albo "" (cały rynek)
    day_ms: int  # 00:00 UTC dnia
    value: float


def _finite(x: float) -> bool:
    return math.isfinite(x)


def _kline_ok(r: KlineRow) -> bool:
    return (
        all(_finite(v) for v in (r.open, r.high, r.low, r.close, r.volume))
        and min(r.open, r.high, r.low, r.close) > 0
        and r.low <= min(r.open, r.close)
        and r.high >= max(r.open, r.close)
        and r.volume >= 0
        and (r.taker_buy is None or (_finite(r.taker_buy) and 0 <= r.taker_buy <= r.volume))
        and r.ts_ms % HOUR_MS == 0
    )


def binance_klines(raw: Any, base: str, now_ms: int) -> list[KlineRow]:
    """Zamknięte świece z odpowiedzi `klines` (lista list, pola jak w dokumentacji Binance)."""
    out: list[KlineRow] = []
    for k in cast(list[list[Any]], raw if isinstance(raw, list) else []):
        ts = int(k[0])
        if ts + HOUR_MS > now_ms:
            continue  # świeca jeszcze trwa
        r = KlineRow("binance", base, "USDT", ts, float(k[1]), float(k[2]), float(k[3]),
                     float(k[4]), float(k[5]), float(k[9]))  # fmt: skip
        if _kline_ok(r):
            out.append(r)
    return out


def coinbase_candles(raw: Any, base: str, now_ms: int) -> list[KlineRow]:
    """Zamknięte świece z odpowiedzi Coinbase (`[czas s, low, high, open, close, volume]`,
    od najnowszej), rosnąco."""
    out: list[KlineRow] = []
    for k in cast(list[list[Any]], raw if isinstance(raw, list) else []):
        ts = int(k[0]) * 1000
        if ts + HOUR_MS > now_ms:
            continue
        r = KlineRow("coinbase", base, "USD", ts, float(k[3]), float(k[2]), float(k[1]),
                     float(k[4]), float(k[5]), None)  # fmt: skip
        if _kline_ok(r):
            out.append(r)
    return sorted(out, key=lambda r: r.ts_ms)


def _day(ms: int) -> int:
    return ms // DAY_MS * DAY_MS


def fear_greed(raw: Any, now_ms: int) -> list[DailyRow]:
    """Strach i chciwość: wartość dnia publikowana o 00:00 UTC (dzień ≤ dzisiaj)."""
    out: list[DailyRow] = []
    for r in cast(list[dict[str, Any]], cast(dict[str, Any], raw).get("data", [])):
        day = int(r["timestamp"]) * 1000
        v = float(r["value"])
        if day % DAY_MS == 0 and day <= _day(now_ms) and 0 <= v <= 100:  # noqa: PLR2004
            out.append(DailyRow("alternative", "fng", "", day, v))
    return out


def stablecoins(raw: Any, now_ms: int) -> list[DailyRow]:
    """Podaż stablecoinów w USD (suma, `totalCirculatingUSD.peggedUSD`), dni zakończone."""
    out: list[DailyRow] = []
    for r in cast(list[dict[str, Any]], raw if isinstance(raw, list) else []):
        day = int(r["date"]) * 1000
        usd = cast(dict[str, Any], r.get("totalCirculatingUSD") or {}).get("peggedUSD")
        if usd is None:
            continue
        v = float(usd)
        if day % DAY_MS == 0 and day < _day(now_ms) and _finite(v) and v > 0:
            out.append(DailyRow("defillama", "stable_usd", "", day, v))
    return out


def coinmetrics(raw: Any, now_ms: int) -> list[DailyRow]:
    """Metryki dzienne Coin Metrics Community (wartości tekstowe), dni zakończone."""
    out: list[DailyRow] = []
    for r in cast(list[dict[str, Any]], cast(dict[str, Any], raw).get("data", [])):
        t = datetime.fromisoformat(str(r["time"])[:19]).replace(tzinfo=UTC)
        day = int(t.timestamp() * 1000)
        if day % DAY_MS != 0 or day >= _day(now_ms):
            continue
        asset = str(r["asset"]).upper()
        for m in CM_METRICS:
            v = r.get(m)
            if v in (None, ""):
                continue
            x = float(cast(str, v))
            if _finite(x):
                out.append(DailyRow("coinmetrics", m, asset, day, x))
    return out


class ExternalStore(Protocol):
    def last_kline(self, source: str, base: str, quote: str) -> int | None: ...
    def write_klines(self, rows: Sequence[KlineRow]) -> int: ...
    def last_day(self, source: str) -> int | None: ...
    def write_daily(self, rows: Sequence[DailyRow]) -> tuple[int, int]: ...


@dataclass
class ExternalResult:
    klines: dict[str, int] = field(default_factory=lambda: {})
    daily: dict[str, int] = field(default_factory=lambda: {})
    revised: dict[str, int] = field(default_factory=lambda: {})
    failed: dict[str, str] = field(default_factory=lambda: {})


def _err(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc)[:200]}"


class ExternalJob:
    """Krok w cyklu ingest: każde źródło osobno, błąd jednego nie zatrzymuje reszty."""

    def __init__(  # noqa: PLR0913 (źródła wstrzykiwane w testach)
        self,
        store: ExternalStore,
        bases: Sequence[str],
        *,
        binance: Call | None,
        fetch: Fetch = http_json,
        history_from_ms: int = HISTORY_FROM_MS,
        binance_pages: int = BINANCE_PAGES,
        coinbase_pages: int = COINBASE_PAGES,
        clock: Callable[[], float] = time.monotonic,
        budget_ms: int = BUDGET_MS,
    ) -> None:
        self.store = store
        self.bases = list(bases)
        self.binance = binance
        self.fetch = fetch
        self.history_from_ms = history_from_ms
        self.binance_pages = binance_pages
        self.coinbase_pages = coinbase_pages
        self.clock = clock
        self.budget_ms = budget_ms
        self._deadline = math.inf
        self._fetched: dict[str, int] = {}  # źródło dzienne → chwila ostatniego pobrania
        self._beat: Callable[[], None] = lambda: None

    def _time_left(self) -> bool:
        """Czy zostało czasu na kolejne zapytanie uzupełniania historii (recenzja S17, D4)."""
        self._beat()
        return self.clock() * 1000 < self._deadline

    def _written(self, rows: Sequence[KlineRow], source: str, base: str, quote: str) -> int:
        n = self.store.write_klines(rows)
        if n == 0 and self.store.last_kline(source, base, quote) is None:
            # recenzja S17, D2: bez aktywa w `assets` zapis jest pusty, a każdy cykl pobierałby
            # historię od początku
            raise ValueError(f"brak aktywa {base} w tabeli assets")
        return n

    def _binance(self, base: str, now_ms: int) -> int:
        assert self.binance is not None  # noqa: S101
        last = self.store.last_kline("binance", base, "USDT")
        start = self.history_from_ms if last is None else last + HOUR_MS
        n = 0
        for _ in range(self.binance_pages):
            if start + HOUR_MS > now_ms or not self._time_left():
                break
            raw = self.binance(
                "publicGetKlines",
                {"symbol": f"{base}USDT", "interval": "1h", "startTime": str(start)},
            )  # fmt: skip
            rows = binance_klines(raw, base, now_ms)
            if not rows:  # nic zamkniętego po `start` (Binance zwraca świece od notowania)
                break
            n += self._written(rows, "binance", base, "USDT")
            start = rows[-1].ts_ms + HOUR_MS
        return n

    def _coinbase(self, base: str, now_ms: int) -> int:
        last = self.store.last_kline("coinbase", base, "USD")
        start = self.history_from_ms if last is None else last + HOUR_MS
        n = 0
        for _ in range(self.coinbase_pages):
            if start + HOUR_MS > now_ms or not self._time_left():
                break
            end = min(start + (COINBASE_LIMIT - 1) * HOUR_MS, now_ms // HOUR_MS * HOUR_MS - HOUR_MS)
            q = urllib.parse.urlencode({
                "granularity": 3600,
                "start": datetime.fromtimestamp(start / 1000, UTC).isoformat(),
                "end": datetime.fromtimestamp(end / 1000, UTC).isoformat(),
            })  # fmt: skip
            rows = coinbase_candles(self.fetch(f"{CB_URL.format(p=f'{base}-USD')}?{q}"), base,
                                    now_ms)  # fmt: skip
            if rows:
                n += self._written(rows, "coinbase", base, "USD")
            start = end + HOUR_MS  # okno bez świec (brak transakcji): dalej
        return n

    def _daily(self, now_ms: int, failed: dict[str, str]) -> dict[str, list[DailyRow]]:
        """Wiersze dzienne każdego źródła; błąd jednego źródła trafia do `failed`."""
        out: dict[str, list[DailyRow]] = {}
        steps: dict[str, Callable[[], list[DailyRow]]] = {
            "alternative": lambda: self._fng(now_ms),
            "defillama": lambda: self._recent(
                "defillama", stablecoins(self.fetch(STABLE_URL), now_ms)
            ),
            "coinmetrics": lambda: self._coinmetrics(now_ms),
        }
        for name, step in steps.items():
            if not self._daily_due(name, now_ms):
                continue
            try:
                out[name] = step()
                self._fetched[name] = now_ms
            except Exception as exc:
                failed[name] = _err(exc)
        return out

    def _recent(self, source: str, rows: list[DailyRow]) -> list[DailyRow]:
        """Po uzupełnieniu historii tylko ostatnie `CM_REVISE_DAYS` dni (źródło zwraca całą
        historię, ok. 3300 dni; recenzja S17, D7)."""
        last = self.store.last_day(source)
        if last is None:
            return rows
        return [r for r in rows if r.day_ms >= last - CM_REVISE_DAYS * DAY_MS]

    def _daily_due(self, source: str, now_ms: int) -> bool:
        """Źródło dzienne pobieramy, gdy brakuje ostatniego zakończonego dnia albo minęło
        `DAILY_EVERY_MS` od ostatniego pobrania (poprawki); recenzja S17, D7. Coin Metrics
        między 00:00 a 06:00 UTC co cykl: przepływy giełdowe dnia poprzedniego dochodzą
        później niż reszta metryk (ok. 02:00–03:00 UTC), a decyzja H2 o 06:00 potrzebuje
        pełnego wiersza (recenzja S18, W1)."""
        last = self.store.last_day(source)
        want = _day(now_ms) if source == "alternative" else _day(now_ms) - DAY_MS
        fetched = self._fetched.get(source)
        every = DAILY_EVERY_MS
        if source == "coinmetrics" and now_ms - _day(now_ms) < CM_EARLY_UNTIL_H * HOUR_MS:
            every = HOUR_MS - 10 * 60_000  # każdy cykl ingest (co godzinę)
        return last is None or last < want or fetched is None or now_ms - fetched >= every

    def _fng(self, now_ms: int) -> list[DailyRow]:
        last = self.store.last_day("alternative")
        n = 0 if last is None else max(3, (_day(now_ms) - last) // DAY_MS + 3)  # 0: cała historia
        return fear_greed(self.fetch(FNG_URL.format(n=n)), now_ms)

    def _coinmetrics(self, now_ms: int) -> list[DailyRow]:
        last = self.store.last_day("coinmetrics")
        start = (
            self.history_from_ms - 400 * DAY_MS if last is None else last - CM_REVISE_DAYS * DAY_MS
        )
        q = urllib.parse.urlencode({
            "assets": ",".join(CM_ASSETS),
            "metrics": ",".join(CM_METRICS),
            "frequency": "1d",
            "start_time": datetime.fromtimestamp(start / 1000, UTC).strftime("%Y-%m-%d"),
            "page_size": 10000,
        })  # fmt: skip
        rows: list[DailyRow] = []
        url: str | None = f"{CM_URL}?{q}"
        for _ in range(20):  # strony (`next_page_url`)
            if url is None:
                break
            page = cast(dict[str, Any], self.fetch(url))
            rows += coinmetrics(page, now_ms)
            nxt = page.get("next_page_url")
            url = str(nxt) if isinstance(nxt, str) and nxt.startswith(CM_URL) else None
        return rows

    def run(
        self, now_ms: int, log: Callable[[str], None] = print,
        on_progress: Callable[[], None] | None = None,
    ) -> ExternalResult:  # fmt: skip
        res = ExternalResult()
        self._beat = on_progress or (lambda: None)
        self._deadline = self.clock() * 1000 + self.budget_ms
        for base in self.bases if self.binance is not None else []:
            try:
                res.klines[f"binance:{base}"] = self._binance(base, now_ms)
            except Exception as exc:
                res.failed[f"binance:{base}"] = _err(exc)
        for base in COINBASE_PRODUCTS:
            try:
                res.klines[f"coinbase:{base}"] = self._coinbase(base, now_ms)
            except Exception as exc:
                res.failed[f"coinbase:{base}"] = _err(exc)
        for name, rows in self._daily(now_ms, res.failed).items():
            try:
                res.daily[name], res.revised[name] = self.store.write_daily(rows)
            except Exception as exc:
                res.failed[name] = _err(exc)
        log(
            f"ingest: nowe źródła: świece {sum(res.klines.values())}, dzienne "
            f"{sum(res.daily.values())} (poprawki {sum(res.revised.values())}), błędy "
            f"{len(res.failed)}"
        )
        for key, err in res.failed.items():
            log(f"ingest: nowe źródła {key} BŁĄD {err}")
        return res


class InMemoryExternalStore:
    """Magazyn w pamięci (testy): ta sama zasada punktowa w czasie co `ext_daily`."""

    def __init__(self) -> None:
        self.klines: dict[tuple[str, str, str, int], KlineRow] = {}
        # (źródło, seria, aktywo, dzień) → (wartość, pierwsza wartość, poprawiona)
        self.daily: dict[tuple[str, str, str, int], tuple[float, float, bool]] = {}

    def last_kline(self, source: str, base: str, quote: str) -> int | None:
        ts = [k[3] for k in self.klines if k[:3] == (source, base, quote)]
        return max(ts) if ts else None

    def write_klines(self, rows: Sequence[KlineRow]) -> int:
        n = 0
        for r in rows:
            k = (r.source, r.base, r.quote, r.ts_ms)
            if k not in self.klines:
                self.klines[k] = r
                n += 1
        return n

    def last_day(self, source: str) -> int | None:
        days = [k[3] for k in self.daily if k[0] == source]
        return max(days) if days else None

    def write_daily(self, rows: Sequence[DailyRow]) -> tuple[int, int]:
        new = revised = 0
        for r in rows:
            k = (r.source, r.series, r.asset, r.day_ms)
            old = self.daily.get(k)
            if old is None:
                self.daily[k] = (r.value, r.value, False)
                new += 1
            elif old[0] != r.value:
                self.daily[k] = (r.value, old[1], True)
                revised += 1
        return new, revised


class PostgresExternalStore:
    """Zapis kontem ingest: INSERT na `ext_klines`; INSERT i UPDATE(value) na `ext_daily`
    (pierwszą wartość, chwilę jej zobaczenia i chwilę poprawki ustawia baza)."""

    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        conn.autocommit = True
        self._conn = conn

    def last_kline(self, source: str, base: str, quote: str) -> int | None:
        row = self._conn.execute(
            "SELECT max(k.ts) FROM ext_klines k JOIN assets a ON a.asset_id = k.asset_id "
            "WHERE k.source = %s AND a.symbol = %s AND k.quote = %s",
            (source, base, quote),
        ).fetchone()
        return None if row is None or row[0] is None else int(row[0].timestamp() * 1000)

    def write_klines(self, rows: Sequence[KlineRow]) -> int:
        if not rows:
            return 0
        with self._conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, "
                "volume, taker_buy) SELECT %(s)s, a.asset_id, %(q)s, "
                "to_timestamp(%(ts)s / 1000.0), %(o)s, %(h)s, %(l)s, %(c)s, %(v)s, %(tb)s "
                "FROM assets a WHERE a.symbol = %(b)s ON CONFLICT DO NOTHING",
                [
                    {"s": r.source, "q": r.quote, "ts": r.ts_ms, "o": r.open, "h": r.high,
                     "l": r.low, "c": r.close, "v": r.volume, "tb": r.taker_buy, "b": r.base}
                    for r in rows
                ],
            )  # fmt: skip
            return max(cur.rowcount, 0)

    def last_day(self, source: str) -> int | None:
        row = self._conn.execute(
            "SELECT max(day) FROM ext_daily WHERE source = %s", (source,)
        ).fetchone()
        if row is None or row[0] is None:
            return None
        return int(datetime(row[0].year, row[0].month, row[0].day, tzinfo=UTC).timestamp() * 1000)

    def write_daily(self, rows: Sequence[DailyRow]) -> tuple[int, int]:
        """(nowe dni, poprawione dni): nowa wartość przy różnicy, pierwsza zostaje."""
        if not rows:
            return 0, 0
        new = revised = 0
        with self._conn.transaction(), self._conn.cursor() as cur:
            for r in rows:
                cur.execute(
                    "INSERT INTO ext_daily (source, series, asset, day, value, first_value) "
                    "VALUES (%(s)s, %(se)s, %(a)s, (to_timestamp(%(d)s / 1000.0) AT TIME ZONE "
                    "'UTC')::date, %(v)s, %(v)s) ON CONFLICT (source, series, asset, day) "
                    "DO UPDATE SET value = EXCLUDED.value "
                    "WHERE ext_daily.value IS DISTINCT FROM EXCLUDED.value "
                    "RETURNING (xmax = 0)",
                    {"s": r.source, "se": r.series, "a": r.asset, "d": r.day_ms, "v": r.value},
                )
                got = cur.fetchone()
                if got is None:
                    continue  # bez zmian
                if bool(got[0]):
                    new += 1
                else:
                    revised += 1
        return new, revised
