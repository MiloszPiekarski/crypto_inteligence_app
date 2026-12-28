"""Kolejka backtestów (roadmapa E11, inwentaryzacja E11-7; rozmowa 06 ścieżki produktu).

`POST /v1/backtests/jobs` przyjmuje to samo ciało co `POST /v1/backtests`, tylko od
zalogowanego użytkownika (limit 10 zleceń dziennie na konto, akcja `backtest_job`), i od razu
zwraca 202 z identyfikatorem. Worker (`python -m goatcash.http_api.backtest_worker`, usługa
`backtest-worker` na stagingu) liczy zlecenia po jednym, z limitem czasu `JOB_TIME_LIMIT_S`
zamiast 10 s endpointu synchronicznego. `GET /v1/backtests/{id}` zwraca stan i wynik tylko
właścicielowi zlecenia; cudze albo nieistniejące zlecenie to 404 (bez zdradzania, że istnieje).

Dlaczego nie arq (decyzja asystenta, zgoda ogólna właściciela 16.12.2026; zapis w
`docs/produkt/stan/06.md`): arq 0.28 wymaga `redis<6`, a platforma używa `redis` 8.1. Kolejka
to strumień Valkey z grupą konsumentów (XADD, XREADGROUP, XACK, XAUTOCLAIM); zlecenie i wynik
to JSON (bez pickle, więc zawartość Valkey nie może wykonać kodu w workerze), z czasem życia
`RESULT_TTL_S`. Zlecenie przerwane restartem workera nie jest powtarzane (mogłoby w pętli
zabijać worker): po `STALE_AFTER_MS` dostaje stan `failed`.

Ochrona kolejki (recenzja `docs/recenzje/produkt-06-kolejka-recenzja.md`): najwyżej
`MAX_INFLIGHT` zleceń w toku na konto (jedno konto nie zajmie workera), najwyżej
`DAILY_CAP` zleceń dziennie łącznie (pamięć Valkey ograniczona), najwyżej `MAX_PENDING`
czekających; pełność kolejki jest sprawdzana przed limitem dziennym konta, więc odmowa 503 nie
zużywa jego 10 prób. Prywatność: zlecenie (losowy identyfikator konta i parametry strategii,
bez e-maila) wygasa najpóźniej 24 h po ostatniej zmianie, także po usunięciu konta.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError

from goatcash.backtest.api import BacktestData, BacktestTimeoutError, NoDataError
from goatcash.http_api import backtests
from goatcash.http_api.auth import CurrentUser, limited
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader
from goatcash.http_api.schemas import Backtest, BacktestJob, BacktestRequest
from goatcash.marketdata.api import MarketReader

log = logging.getLogger("goatcash.api.backtest_jobs")

STREAM = "bt:jobs"
GROUP = "backtest-workers"
KEY_PREFIX = "bt:job:"
RESULT_TTL_S = 24 * 3600  # zlecenie i wynik w Valkey przez dobę od ostatniej zmiany stanu
MAX_PENDING = 100  # więcej czekających zleceń: 503 (kolejka nie rośnie bez końca)
STREAM_MAXLEN = 1000
JOB_TIME_LIMIT_S = 120.0
BLOCK_MS = 5000
STALE_AFTER_MS = 15 * 60 * 1000  # zlecenie bez potwierdzenia dłużej: worker padł w trakcie
JOB_ID_HEX = 32
QUEUE_DOWN = "Kolejka backtestów jest chwilowo niedostępna; spróbuj za chwilę."
QUEUE_FULL = "Kolejka backtestów jest pełna; spróbuj za kilka minut."
NOT_FOUND = "Nie ma zlecenia o tym identyfikatorze na tym koncie."
INTERRUPTED = "Zlecenie przerwane (restart workera); zleć backtest ponownie."
RETRY_AFTER_S = "60"
MAX_INFLIGHT = 2  # zlecenia czekające albo liczone jednego konta naraz
DAILY_CAP = 300  # zlecenia dziennie łącznie (wyniki do ok. 2 MB przez dobę: najwyżej ok. 600 MB)
INFLIGHT_PREFIX = "bt:inflight:"
DAY_PREFIX = "bt:day:"
TOO_MANY_INFLIGHT = (
    f"Masz już {MAX_INFLIGHT} backtesty w kolejce; poczekaj na wynik jednego z nich."
)
DAILY_FULL = "Dzienny limit kolejki backtestów jest wyczerpany; spróbuj jutro."
EXPIRED = "Wynik wygasł albo pochodzi ze starszej wersji; zleć backtest ponownie."

router = APIRouter(tags=["backtest"])


class JobValkey(Protocol):
    """Część klienta redis-py używana przez kolejkę (atrapa w testach ma te same metody)."""

    def get(self, name: str) -> Any: ...
    def set(self, name: str, value: bytes, ex: int) -> Any: ...
    def incr(self, name: str) -> Any: ...
    def decr(self, name: str) -> Any: ...
    def expire(self, name: str, time: int) -> Any: ...
    def xadd(self, name: str, fields: dict[str, str], maxlen: int, approximate: bool) -> Any: ...
    def xinfo_groups(self, name: str) -> Any: ...
    def xgroup_create(self, name: str, groupname: str, id: str, mkstream: bool) -> Any: ...
    def xreadgroup(
        self, groupname: str, consumername: str, streams: dict[str, str], count: int, block: int
    ) -> Any: ...
    def xack(self, name: str, groupname: str, *ids: str) -> Any: ...
    def xautoclaim(
        self, name: str, groupname: str, consumername: str, min_idle_time: int, start_id: str
    ) -> Any: ...


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _key(job_id: str) -> str:
    return KEY_PREFIX + job_id


def _valid_id(job_id: str) -> bool:
    return len(job_id) == JOB_ID_HEX and all(c in "0123456789abcdef" for c in job_id)


def load(valkey: JobValkey, job_id: str) -> dict[str, Any] | None:
    raw = valkey.get(_key(job_id)) if _valid_id(job_id) else None
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None  # uszkodzony wpis: jak wygasły (recenzja, ustalenie 4)
    return cast(dict[str, Any], data) if isinstance(data, dict) else None


def save(valkey: JobValkey, job_id: str, job: dict[str, Any]) -> None:
    valkey.set(_key(job_id), json.dumps(job, separators=(",", ":")).encode(), ex=RESULT_TTL_S)


def waiting(valkey: JobValkey) -> int:
    """Zlecenia nieodebrane i w trakcie (`lag` + `pending` grupy workerów); bez strumienia
    albo grupy: 0 (pierwsze zlecenie przed startem workera)."""
    try:
        groups = cast(list[dict[Any, Any]], valkey.xinfo_groups(STREAM))
    except Exception as exc:
        if "no such key" in str(exc).lower():
            return 0
        raise
    for group in groups:
        name = _text(group.get("name", group.get(b"name", b"")))
        if name == GROUP:
            lag = group.get("lag", group.get(b"lag"))
            pending = group.get("pending", group.get(b"pending", 0))
            return int(lag or 0) + int(pending or 0)
    return 0


def inflight_key(owner: str) -> str:
    return INFLIGHT_PREFIX + hashlib.sha256(owner.encode()).hexdigest()[:32]


def _bump(valkey: JobValkey, key: str, limit: int, ttl_s: int) -> bool:
    """Licznik z limitem: przy przekroczeniu cofnięty i `False`."""
    value = int(valkey.incr(key))
    valkey.expire(key, ttl_s)
    if value > limit:
        valkey.decr(key)
        return False
    return True


def release(valkey: JobValkey, owner: str) -> None:
    """Zlecenie rozliczone: miejsce w toku konta wraca (bez zejścia poniżej zera)."""
    key = inflight_key(owner)
    if int(valkey.decr(key)) < 0:
        valkey.set(key, b"0", ex=RESULT_TTL_S)


def ensure_room(valkey: JobValkey) -> None:
    if waiting(valkey) >= MAX_PENDING:
        raise HTTPException(503, QUEUE_FULL, headers={"Retry-After": RETRY_AFTER_S})


def submit(valkey: JobValkey, owner: str, body: BacktestRequest, now: datetime) -> BacktestJob:
    """Zapis zlecenia i wpis do strumienia (najpierw zlecenie, potem strumień: worker nie
    trafi na wpis bez zlecenia)."""
    ensure_room(valkey)
    if not _bump(valkey, DAY_PREFIX + now.strftime("%Y%m%d"), DAILY_CAP, 2 * 24 * 3600):
        raise HTTPException(503, DAILY_FULL, headers={"Retry-After": "3600"})
    if not _bump(valkey, inflight_key(owner), MAX_INFLIGHT, RESULT_TTL_S):
        raise HTTPException(429, TOO_MANY_INFLIGHT, headers={"Retry-After": RETRY_AFTER_S})
    job_id = secrets.token_hex(JOB_ID_HEX // 2)
    job: dict[str, Any] = {
        "owner": owner,
        "status": "queued",
        "created_at": _iso(now),
        "request": body.model_dump(mode="json"),
    }
    save(valkey, job_id, job)
    valkey.xadd(STREAM, {"id": job_id}, maxlen=STREAM_MAXLEN, approximate=True)
    return BacktestJob(id=job_id, status="queued", created_at=now)


def public(job_id: str, job: dict[str, Any]) -> BacktestJob:
    try:
        return _public(job_id, job)
    except (ValidationError, KeyError, TypeError, ValueError):
        # wynik zapisany przez starszą wersję schematu (recenzja, ustalenie 5)
        created = job.get("created_at")
        try:
            created_at = datetime.fromisoformat(str(created))
        except ValueError:
            created_at = datetime(1970, 1, 1, tzinfo=UTC)
        return BacktestJob(id=job_id, status="failed", created_at=created_at, error=EXPIRED)


def _public(job_id: str, job: dict[str, Any]) -> BacktestJob:
    result = job.get("result")
    return BacktestJob(
        id=job_id,
        status=job["status"],
        created_at=datetime.fromisoformat(job["created_at"]),
        finished_at=(
            datetime.fromisoformat(job["finished_at"]) if job.get("finished_at") else None
        ),
        result=Backtest.model_validate(result) if result is not None else None,
        error=job.get("error"),
    )


def queue(request: Request) -> JobValkey:
    found: JobValkey | None = getattr(request.app.state, "backtest_jobs", None)
    if found is None:
        raise HTTPException(503, QUEUE_DOWN, headers={"Retry-After": RETRY_AFTER_S})
    return found


def room(request: Request, user: CurrentUser) -> None:
    """Zależność przed limitem dziennym konta: pełna albo niedostępna kolejka to 503 bez
    zużycia próby (recenzja, ustalenie 2). Najpierw logowanie i blokada konta (401, 403),
    dopiero potem stan kolejki."""
    del user
    valkey = queue(request)
    try:
        ensure_room(valkey)
    except HTTPException:
        raise
    except Exception as exc:
        log.warning("kolejka backtestów niedostępna: %s", type(exc).__name__)
        raise HTTPException(503, QUEUE_DOWN, headers={"Retry-After": RETRY_AFTER_S}) from exc


@router.post(
    "/backtests/jobs",
    summary="Zlecenie backtestu w kolejce",
    operation_id="submitBacktestJob",
    status_code=202,
    responses=responses(400, 401, 403, 404, 413, 422, 429, 503),
    dependencies=[Depends(room), Depends(limited("backtest_job", login=True))],
)
def submit_backtest_job(
    body: BacktestRequest, store: Reader, request: Request, user: CurrentUser
) -> BacktestJob:
    """To samo ciało co `POST /v1/backtests`, liczone w tle (dłuższy limit czasu niż 10 s);
    tylko dla zalogowanych, 10 zleceń dziennie i najwyżej 2 w toku na konto. Odpowiedź 202
    z identyfikatorem; stan i wynik: `GET /v1/backtests/{id}` przez dobę. To nie jest porada
    inwestycyjna."""
    valkey = queue(request)
    backtests.tested_asset(body, store, request)  # 404 i 422 od razu, nie po kolejce
    try:
        return submit(valkey, user.user_id, body, request.app.state.clock())
    except HTTPException:
        raise
    except Exception as exc:  # Valkey niedostępny albo za wolny
        log.warning("kolejka backtestów niedostępna: %s", type(exc).__name__)
        raise HTTPException(503, QUEUE_DOWN, headers={"Retry-After": RETRY_AFTER_S}) from exc


@router.get(
    "/backtests/{job_id}",
    summary="Stan i wynik zlecenia backtestu",
    operation_id="getBacktestJob",
    responses=responses(401, 403, 404, 429, 503),
)
def get_backtest_job(job_id: str, request: Request, user: CurrentUser) -> BacktestJob:
    """Stan zlecenia z `POST /v1/backtests/jobs` i wynik po zakończeniu; tylko dla właściciela
    (cudze albo wygasłe zlecenie: 404). To nie jest porada inwestycyjna."""
    valkey = queue(request)
    try:
        job = load(valkey, job_id)
    except Exception as exc:
        log.warning("kolejka backtestów niedostępna: %s", type(exc).__name__)
        raise HTTPException(503, QUEUE_DOWN, headers={"Retry-After": RETRY_AFTER_S}) from exc
    if job is None or not secrets.compare_digest(str(job.get("owner", "")), user.user_id):
        raise HTTPException(404, NOT_FOUND)
    return public(job_id, job)


# --- worker -----------------------------------------------------------------------------


def _finish(valkey: JobValkey, job_id: str, job: dict[str, Any], now: datetime, **kw: Any) -> None:
    job.update(kw)
    job["finished_at"] = _iso(now)
    save(valkey, job_id, job)
    release(valkey, str(job.get("owner", "")))


def run_job(  # noqa: PLR0913 (zależności workera jawnie; testy podają atrapy)
    valkey: JobValkey,
    job_id: str,
    *,
    store: MarketReader,
    source: BacktestData,
    clock: Callable[[], datetime],
    time_limit_s: float = JOB_TIME_LIMIT_S,
) -> None:
    """Jedno zlecenie: stan `running`, backtest, wynik albo błąd w języku użytkownika
    (bez szczegółów wyjątków, które mogłyby zdradzić budowę systemu)."""
    job = load(valkey, job_id)
    if job is None or job.get("status") != "queued":
        return  # wygasło albo już rozliczone (np. dostarczone drugi raz)
    job["status"] = "running"
    save(valkey, job_id, job)
    try:
        body = BacktestRequest.model_validate(job["request"])
        asset = store.get_asset(body.asset_id)
        if asset is None:
            _finish(valkey, job_id, job, clock(), status="failed", error="Nie ma aktywa.")
            return
        deadline = time.monotonic() + time_limit_s
        res = backtests.compute(body, asset, source.until(deadline), deadline)
        model = backtests.backtest_model(res, body, asset)
        _finish(valkey, job_id, job, clock(), status="done", result=model.model_dump(mode="json"))
    except ValidationError:
        _finish(valkey, job_id, job, clock(), status="failed", error="Niepoprawne zlecenie.")
    except NoDataError:
        error = "Brak świec referencyjnych aktywa w zakresie testu."
        _finish(valkey, job_id, job, clock(), status="failed", error=error)
    except BacktestTimeoutError:
        error = f"Backtest przekroczył limit czasu {time_limit_s:g} s."
        _finish(valkey, job_id, job, clock(), status="failed", error=error)
    except Exception:
        log.exception("zlecenie backtestu %s: nieoczekiwany błąd", job_id)
        _finish(valkey, job_id, job, clock(), status="failed", error="Błąd wewnętrzny backtestu.")


def ensure_group(valkey: JobValkey) -> None:
    try:
        valkey.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except Exception as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def reclaim_stale(valkey: JobValkey, consumer: str, clock: Callable[[], datetime]) -> int:
    """Zlecenia przerwane w trakcie (worker padł): stan `failed`, bez ponownego liczenia."""
    reply = valkey.xautoclaim(STREAM, GROUP, consumer, min_idle_time=STALE_AFTER_MS, start_id="0")
    entries = cast(list[Any], reply[1]) if reply else []
    for entry_id, fields in entries:
        try:
            if fields:
                job_id = _text(fields.get(b"id", fields.get("id", b"")))
                job = load(valkey, job_id)
                if job is not None and job.get("status") in ("queued", "running"):
                    _finish(valkey, job_id, job, clock(), status="failed", error=INTERRUPTED)
        except Exception:
            log.exception("przerwane zlecenie backtestu: błąd rozliczenia")
        valkey.xack(STREAM, GROUP, _text(entry_id))  # zawsze: bez pętli na złym wpisie
    return len(entries)


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def work_once(  # noqa: PLR0913 (zależności workera jawnie)
    valkey: JobValkey,
    consumer: str,
    *,
    store: MarketReader,
    source: BacktestData,
    clock: Callable[[], datetime],
    block_ms: int = BLOCK_MS,
) -> int:
    """Jedno czytanie strumienia (najwyżej jedno zlecenie); zwraca liczbę obsłużonych."""
    reply = cast(
        list[tuple[Any, list[tuple[Any, dict[Any, Any]]]]] | None,
        valkey.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=1, block=block_ms),
    )
    done = 0
    for _stream, entries in reply or []:
        for entry_id, fields in entries:
            try:
                job_id = _text(fields.get(b"id", fields.get("id", b"")))
                run_job(valkey, job_id, store=store, source=source, clock=clock)
            except Exception:
                log.exception("zlecenie backtestu: błąd obsługi wpisu %s", _text(entry_id))
            valkey.xack(STREAM, GROUP, _text(entry_id))  # zawsze: bez pętli na złym wpisie
            done += 1
    return done
