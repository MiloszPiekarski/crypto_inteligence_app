"""Kolejka backtestów (E11-7, rozmowa 06): zlecenie tylko dla zalogowanych, limit 10 dziennie
na konto, wynik tylko dla właściciela, worker na strumieniu Valkey (atrapa w pamięci), błędy
w języku użytkownika, zlecenie przerwane restartem bez ponownego liczenia, zapis w JSON."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import auth_data as ad
import pytest
from api_data import START_MS, backtest_data, clock, reader
from test_api_chat import MemoryLimits

from goatcash.http_api import auth, backtest_jobs
from goatcash.http_api.app import create_app
from goatcash.marketdata.api import asset_public_id

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))
DAY = timedelta(days=1)
T0 = datetime.fromtimestamp(START_MS / 1000, UTC)
BTC = str(asset_public_id("BTC"))
JOB_USER = next(r for r in auth.LIMITS["backtest_job"] if r.scope == "user")


class ValkeyDownError(ConnectionError):
    pass


class FakeJobValkey:
    """Atrapa części Valkey używanej przez kolejkę: klucze, jeden strumień, jedna grupa."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}
        self.ttls: dict[str, int] = {}
        self.stream: list[tuple[bytes, dict[bytes, bytes]]] = []
        self.group = False
        self.delivered = 0
        self.pending: dict[bytes, str] = {}
        self.idle_ms = 0
        self.down = False
        self.waiting_override: int | None = None

    def _check(self) -> None:
        if self.down:
            raise ValkeyDownError("Valkey niedostępny")

    def get(self, name: str) -> Any:
        self._check()
        return self.data.get(name)

    def set(self, name: str, value: bytes, ex: int) -> Any:
        self._check()
        self.data[name] = value
        self.ttls[name] = ex
        return True

    def incr(self, name: str) -> Any:
        self._check()
        value = int(self.data.get(name, b"0")) + 1
        self.data[name] = str(value).encode()
        return value

    def decr(self, name: str) -> Any:
        self._check()
        value = int(self.data.get(name, b"0")) - 1
        self.data[name] = str(value).encode()
        return value

    def expire(self, name: str, time: int) -> Any:
        self._check()
        self.ttls[name] = time
        return True

    def xadd(self, name: str, fields: dict[str, str], maxlen: int, approximate: bool) -> Any:
        self._check()
        entry_id = f"{len(self.stream) + 1}-0".encode()
        self.stream.append((entry_id, {k.encode(): v.encode() for k, v in fields.items()}))
        return entry_id

    def xinfo_groups(self, name: str) -> Any:
        self._check()
        if not self.stream and not self.group:
            raise RuntimeError("no such key")
        if not self.group:
            return []
        lag = len(self.stream) - self.delivered
        if self.waiting_override is not None:
            return [{"name": backtest_jobs.GROUP, "lag": self.waiting_override, "pending": 0}]
        return [{"name": backtest_jobs.GROUP, "lag": lag, "pending": len(self.pending)}]

    def xgroup_create(self, name: str, groupname: str, id: str, mkstream: bool) -> Any:
        self._check()
        if self.group:
            raise RuntimeError("BUSYGROUP Consumer Group name already exists")
        self.group = True
        return True

    def xreadgroup(
        self, groupname: str, consumername: str, streams: dict[str, str], count: int, block: int
    ) -> Any:
        self._check()
        out = self.stream[self.delivered : self.delivered + count]
        self.delivered += len(out)
        for entry_id, _ in out:
            self.pending[entry_id] = consumername
        return [[backtest_jobs.STREAM.encode(), out]] if out else []

    def xack(self, name: str, groupname: str, *ids: str) -> Any:
        self._check()
        for i in ids:
            self.pending.pop(i.encode(), None)
        return len(ids)

    def xautoclaim(
        self, name: str, groupname: str, consumername: str, min_idle_time: int, start_id: str
    ) -> Any:
        self._check()
        if self.idle_ms < min_idle_time:
            return [b"0-0", [], []]
        claimed = [(i, f) for i, f in self.stream if i in self.pending]
        return [b"0-0", claimed, []]


def app(
    queue: FakeJobValkey | None, limits: MemoryLimits | None = None, *, data: Any = None
) -> ad.Api:
    return ad.Api(
        create_app(
            reader(),
            backtest_data=data if data is not None else backtest_data(),
            clock=clock,
            verifier=ad.verifier(ad.JwksSource([KEYS])),
            accounts=ad.store(),
            ratelimit=limits if limits is not None else MemoryLimits(),
            backtest_queue=queue,
        )
    )


def body(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "asset_id": BTC,
        "start": (T0 + DAY).isoformat(),
        "end": (T0 + 9 * DAY).isoformat(),
        "strategy": {"type": "buy_and_hold"},
    }
    return base | over


def work(queue: FakeJobValkey, *, data: Any = None, time_limit_s: float | None = None) -> int:
    source = data if data is not None else backtest_data()
    if time_limit_s is None:
        return backtest_jobs.work_once(queue, "w1", store=reader(), source=source, clock=clock)
    done = 0
    reply = queue.xreadgroup(backtest_jobs.GROUP, "w1", {}, count=1, block=0)
    for _s, entries in reply:
        for entry_id, fields in entries:
            backtest_jobs.run_job(
                queue,
                fields[b"id"].decode(),
                store=reader(),
                source=source,
                clock=clock,
                time_limit_s=time_limit_s,
            )
            queue.xack(backtest_jobs.STREAM, backtest_jobs.GROUP, entry_id.decode())
            done += 1
    return done


def submit(c: ad.Api, token: dict[str, str] = A, **over: object) -> Any:
    return c.post("/v1/backtests/jobs", json=body(**over), headers=token)


def test_requires_login() -> None:
    c = app(FakeJobValkey())
    assert c.post("/v1/backtests/jobs", json=body()).status_code == 401
    assert c.get("/v1/backtests/" + "0" * 32).status_code == 401


def test_submit_then_owner_reads_result_equal_to_sync_backtest() -> None:
    q = FakeJobValkey()
    c = app(q)
    r = submit(c)
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["status"] == "queued"
    assert len(job["id"]) == backtest_jobs.JOB_ID_HEX
    assert int(job["id"], 16) >= 0
    assert c.get(f"/v1/backtests/{job['id']}", headers=A).json()["status"] == "queued"
    assert work(q) == 1
    got = c.get(f"/v1/backtests/{job['id']}", headers=A)
    assert got.status_code == 200
    done = got.json()
    assert done["status"] == "done"
    assert done["error"] is None
    assert done["finished_at"] is not None
    sync = c.post("/v1/backtests", json=body())
    assert sync.status_code == 200
    assert done["result"] == sync.json()
    assert not q.pending  # potwierdzone (XACK)


def test_other_user_and_unknown_ids_get_404() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    assert c.get(f"/v1/backtests/{job_id}", headers=B).status_code == 404
    assert c.get("/v1/backtests/" + "f" * 32, headers=A).status_code == 404
    for bad in ("x" * 32, job_id.upper(), job_id[:-1], "../" + job_id):
        assert c.get(f"/v1/backtests/{bad}", headers=A).status_code == 404


def test_stored_as_json_with_ttl() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    raw = q.data[backtest_jobs.KEY_PREFIX + job_id]
    stored = json.loads(raw)
    assert stored["owner"] == ad.ALICE
    assert stored["request"]["asset_id"] == BTC
    assert q.ttls[backtest_jobs.KEY_PREFIX + job_id] == backtest_jobs.RESULT_TTL_S
    work(q)
    assert q.ttls[backtest_jobs.KEY_PREFIX + job_id] == backtest_jobs.RESULT_TTL_S


def test_daily_limit_per_account() -> None:
    q = FakeJobValkey()
    c = app(q, MemoryLimits())
    assert JOB_USER.limit == 10
    for _ in range(JOB_USER.limit):
        assert submit(c).status_code == 202
        work(q)  # zlecenie rozliczone: miejsce w toku wraca
    over = submit(c)
    assert over.status_code == 429
    assert "Retry-After" in over.headers
    assert submit(c, B).status_code == 202  # inne konto ma własny limit


def test_validation_before_queue() -> None:
    q = FakeJobValkey()
    c = app(q)
    unknown = submit(c, asset_id="00000000-0000-4000-8000-000000000000")
    assert unknown.status_code == 404
    future = submit(c, end=(datetime.now(UTC) + DAY).isoformat())
    assert future.status_code == 422
    assert submit(c, strategy={"type": "nie_ma"}).status_code == 422
    assert not q.stream


def test_queue_unavailable_full_or_not_configured_is_503() -> None:
    assert submit(app(None)).status_code == 503
    assert app(None).get("/v1/backtests/" + "0" * 32, headers=A).status_code == 503
    q = FakeJobValkey()
    c = app(q)
    q.down = True
    r = submit(c)
    assert r.status_code == 503
    assert r.headers["Retry-After"] == backtest_jobs.RETRY_AFTER_S
    assert c.get("/v1/backtests/" + "0" * 32, headers=A).status_code == 503
    q.down = False
    backtest_jobs.ensure_group(q)
    q.waiting_override = backtest_jobs.MAX_PENDING
    assert submit(c).status_code == 503
    q.waiting_override = backtest_jobs.MAX_PENDING - 1
    assert submit(c).status_code == 202


def test_failures_are_reported_without_internals() -> None:
    q = FakeJobValkey()
    c = app(q)
    early = T0 - 30 * DAY
    no_data = submit(c, start=early.isoformat(), end=(early + DAY).isoformat()).json()["id"]
    slow = submit(c, initial_capital=12_345.0).json()["id"]  # inna konfiguracja: bez cache
    work(q)
    work(q, time_limit_s=-1.0)
    got = c.get(f"/v1/backtests/{no_data}", headers=A).json()
    assert got == got | {"status": "failed", "result": None}
    assert got["error"] == "Brak świec referencyjnych aktywa w zakresie testu."
    got = c.get(f"/v1/backtests/{slow}", headers=A).json()
    assert got["status"] == "failed"
    assert got["error"] == "Backtest przekroczył limit czasu -1 s."


def test_worker_handles_missing_asset_bad_request_and_unexpected_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(backtest_jobs, "MAX_INFLIGHT", 3)
    q = FakeJobValkey()
    c = app(q)
    ids = [submit(c).json()["id"] for _ in range(3)]
    stored = json.loads(q.data[backtest_jobs.KEY_PREFIX + ids[0]])
    stored["request"]["asset_id"] = "00000000-0000-4000-8000-000000000000"
    backtest_jobs.save(q, ids[0], stored)
    stored = json.loads(q.data[backtest_jobs.KEY_PREFIX + ids[1]])
    stored["request"]["strategy"] = {"type": "nie_ma"}
    backtest_jobs.save(q, ids[1], stored)

    class Broken:
        def until(self, deadline: float) -> Any:
            raise RuntimeError("sekret: host=db password=x")

    work(q)
    work(q)
    work(q, data=Broken())
    errors = [c.get(f"/v1/backtests/{i}", headers=A).json()["error"] for i in ids]
    assert errors == ["Nie ma aktywa.", "Niepoprawne zlecenie.", "Błąd wewnętrzny backtestu."]


def test_redelivered_or_expired_job_is_not_recomputed() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    work(q)
    before = q.data[backtest_jobs.KEY_PREFIX + job_id]
    backtest_jobs.run_job(q, job_id, store=reader(), source=backtest_data(), clock=clock)
    assert q.data[backtest_jobs.KEY_PREFIX + job_id] == before
    del q.data[backtest_jobs.KEY_PREFIX + job_id]  # wygasło
    backtest_jobs.run_job(q, job_id, store=reader(), source=backtest_data(), clock=clock)
    assert backtest_jobs.KEY_PREFIX + job_id not in q.data


def test_interrupted_job_fails_instead_of_retrying() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    q.xreadgroup(backtest_jobs.GROUP, "padly-worker", {}, count=1, block=0)  # bez XACK
    assert backtest_jobs.reclaim_stale(q, "w2", clock) == 0  # jeszcze nie przeterminowane
    q.idle_ms = backtest_jobs.STALE_AFTER_MS
    assert backtest_jobs.reclaim_stale(q, "w2", clock) == 1
    got = c.get(f"/v1/backtests/{job_id}", headers=A).json()
    assert got["status"] == "failed"
    assert got["error"] == backtest_jobs.INTERRUPTED
    assert not q.pending


def test_group_creation_is_idempotent_and_waiting_counts() -> None:
    q = FakeJobValkey()
    assert backtest_jobs.waiting(q) == 0  # brak strumienia przed pierwszym zleceniem
    backtest_jobs.ensure_group(q)
    backtest_jobs.ensure_group(q)  # BUSYGROUP pomijane
    c = app(q)
    submit(c)
    submit(c)
    assert backtest_jobs.waiting(q) == 2
    q.xreadgroup(backtest_jobs.GROUP, "w1", {}, count=1, block=0)
    assert backtest_jobs.waiting(q) == 2

    class Other(FakeJobValkey):
        def xgroup_create(self, name: str, groupname: str, id: str, mkstream: bool) -> Any:
            raise RuntimeError("WRONGTYPE")

    with pytest.raises(RuntimeError, match="WRONGTYPE"):
        backtest_jobs.ensure_group(Other())


def test_inflight_limit_per_account() -> None:
    q = FakeJobValkey()
    c = app(q)
    for _ in range(backtest_jobs.MAX_INFLIGHT):
        assert submit(c).status_code == 202
    over = submit(c)
    assert over.status_code == 429
    assert over.json()["detail"] == backtest_jobs.TOO_MANY_INFLIGHT
    assert submit(c, B).status_code == 202  # inne konto
    work(q)  # pierwsze zlecenie Alicji rozliczone
    assert submit(c).status_code == 202
    owner_key = backtest_jobs.inflight_key(ad.ALICE)
    assert ad.ALICE not in owner_key  # identyfikator konta tylko jako skrót


def test_full_queue_does_not_spend_daily_attempts() -> None:
    q = FakeJobValkey()
    limits = MemoryLimits()
    c = app(q, limits)
    backtest_jobs.ensure_group(q)
    q.waiting_override = backtest_jobs.MAX_PENDING
    for _ in range(JOB_USER.limit + 5):
        assert submit(c).status_code == 503
    q.waiting_override = None
    for _ in range(JOB_USER.limit):
        assert submit(c).status_code == 202
        work(q)
    assert submit(c).status_code == 429


def test_daily_cap_for_all_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backtest_jobs, "DAILY_CAP", 3)
    q = FakeJobValkey()
    c = app(q)
    tokens = [A, B, A]
    for t in tokens:
        assert submit(c, t).status_code == 202
        work(q)
    r = submit(c, B)
    assert r.status_code == 503
    assert r.json()["detail"] == backtest_jobs.DAILY_FULL
    assert backtest_jobs.inflight_key(ad.BOB) in q.data
    assert int(q.data[backtest_jobs.inflight_key(ad.BOB)]) == 0  # odmowa nie zajmuje miejsca


def test_corrupted_entry_is_acknowledged_without_crash() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    q.data[backtest_jobs.KEY_PREFIX + job_id] = b"{nie json"
    assert work(q) == 1
    assert not q.pending
    assert c.get(f"/v1/backtests/{job_id}", headers=A).status_code == 404
    q.data[backtest_jobs.KEY_PREFIX + job_id] = b"[1, 2]"
    assert backtest_jobs.load(q, job_id) is None


def test_old_schema_result_reads_as_failed_not_500() -> None:
    q = FakeJobValkey()
    c = app(q)
    job_id = submit(c).json()["id"]
    work(q)
    stored = json.loads(q.data[backtest_jobs.KEY_PREFIX + job_id])
    del stored["result"]["benchmark"]
    backtest_jobs.save(q, job_id, stored)
    got = c.get(f"/v1/backtests/{job_id}", headers=A)
    assert got.status_code == 200
    assert got.json() == got.json() | {"status": "failed", "error": backtest_jobs.EXPIRED}


def test_interrupted_job_releases_inflight_slot() -> None:
    q = FakeJobValkey()
    c = app(q)
    submit(c)
    submit(c)
    assert submit(c).status_code == 429
    q.xreadgroup(backtest_jobs.GROUP, "padly", {}, count=2, block=0)
    q.idle_ms = backtest_jobs.STALE_AFTER_MS
    assert backtest_jobs.reclaim_stale(q, "w2", clock) == 2
    assert submit(c).status_code == 202
