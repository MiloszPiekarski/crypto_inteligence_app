"""Panel administratora: konta, role, blokada i dziennik audytu (pełny E6, punkt 9 karty;
rozmowa 02 ścieżki produktu).

Każdy endpoint wymaga roli `admin` z bazy (`auth.require_role`); inny zalogowany użytkownik
dostaje 403, a niezalogowany 401 (test „zwykły użytkownik nie dostaje żadnego zasobu
administratora” na liście operacji z OpenAPI). Konta identyfikuje publiczny UUID profilu.

Zasady (decyzja asystenta, zgoda ogólna właściciela 16.12.2026):
- API nadaje tylko role `user` i `pro_tester`; roli `admin` nie nadaje i nie odbiera (krok
  właściciela w bazie, runbook), a wyzwalacz w bazie odrzuca taką zmianę kontem
  `goatcash_users` (migracja 0020);
- administrator nie blokuje konta administratora ani własnego;
- blokada odcina API: każde zapytanie zablokowanego konta dostaje 403 (sesji panelu konto
  procesu api nie usuwa, nie ma praw do tabeli sesji);
- każda zmiana roli i blokady trafia do `audit_log` w tej samej transakcji (kto, co, komu;
  bez e-maili), a konto administratora jest pomijane także w SQL (recenzja 02 B, R3, R4).

Globalny wyłącznik bota (punkt 9 karty) należy do bota (krok M7 Mózgu AI, E14) i nie jest
tu zrobiony; status DQ jest w `/v1/market/overview`.
"""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from goatcash.http_api.account import Store
from goatcash.http_api.account_schemas import (
    AdminDq,
    AdminDqItem,
    AdminUser,
    AdminUserList,
    AuditItem,
    AuditList,
    BlockInput,
    RoleInput,
)
from goatcash.http_api.admin_dq import DqReader
from goatcash.http_api.auth import limited, require_role
from goatcash.http_api.errors import responses
from goatcash.users.api import MAX_AUDIT_PAGE, MAX_USERS_PAGE, Identity
from goatcash.users.api import AdminUser as StoredAdminUser

log = logging.getLogger("goatcash.api.admin")
ADMIN_ROLE = require_role("admin")
Admin = Annotated[Identity, Depends(ADMIN_ROLE)]
router = APIRouter(prefix="/admin", tags=["admin"])
READ = responses(401, 403, 422, 429, 503)
WRITE = responses(400, 401, 403, 404, 409, 413, 422, 429, 503)
WRITE_LIMIT = [Depends(limited("account", login=True))]
NOT_FOUND = "Nie ma konta o tym identyfikatorze."
ADMIN_PROTECTED = "Konta administratora nie zmienia się przez API (krok właściciela w bazie)."
SELF = "Nie można zablokować własnego konta."


def _out(u: StoredAdminUser) -> AdminUser:
    return AdminUser.model_validate(
        {
            "id": u.public_id,
            "email": u.email,
            "role": u.role,
            "blocked": u.blocked,
            "created_at": u.created_at,
        }
    )


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get(
    "/users",
    summary="Konta użytkowników (administrator)",
    operation_id="adminListUsers",
    responses=READ,
)
def list_users(
    admin: Admin,
    accounts: Store,
    response: Response,
    after: Annotated[
        UUID | None, Query(description="kursor: ostatni `id` poprzedniej strony")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_USERS_PAGE)] = 50,
) -> AdminUserList:
    """Konta w kolejności identyfikatora profilu, z rolą i blokadą."""
    _no_store(response)
    found = accounts.list_users(after, limit)
    items = [_out(u) for u in found]
    return AdminUserList(
        items=items, next_cursor=found[-1].public_id if len(found) == limit else None
    )


def _target(accounts: Store, user_id: UUID, admin: Identity) -> StoredAdminUser:
    found = accounts.admin_user(user_id)
    if found is None:
        raise HTTPException(404, NOT_FOUND)
    if found.role == "admin":
        raise HTTPException(409, ADMIN_PROTECTED)
    if found.user_id == admin.user_id:  # pragma: no cover - administrator ma rolę admin wyżej
        raise HTTPException(409, SELF)
    return found


@router.put(
    "/users/{user_id}/role",
    summary="Zmiana roli konta (user albo pro_tester)",
    operation_id="adminSetRole",
    responses=WRITE,
    dependencies=WRITE_LIMIT,
)
def set_role(
    user_id: UUID, body: RoleInput, admin: Admin, accounts: Store, response: Response
) -> AdminUser:
    """Nadaje rolę `user` albo `pro_tester`; konto administratora: 409."""
    _no_store(response)
    _target(accounts, user_id, admin)
    # wpis audytu w tej samej transakcji co zmiana (recenzja 02 B, R3)
    changed = accounts.set_role(user_id, body.role, admin.user_id)
    if changed is None:  # usunięte albo awansowane na administratora równolegle
        _target(accounts, user_id, admin)  # 404 albo 409 według stanu po zapisie (recenzja, R2)
        raise HTTPException(404, NOT_FOUND)  # pragma: no cover - _target rzuca wyżej
    return _out(changed)


@router.put(
    "/users/{user_id}/block",
    summary="Blokada albo odblokowanie konta",
    operation_id="adminSetBlocked",
    responses=WRITE,
    dependencies=WRITE_LIMIT,
)
def set_blocked(
    user_id: UUID, body: BlockInput, admin: Admin, accounts: Store, response: Response
) -> AdminUser:
    """Blokada odcina konto od API (403 na każdym endpoincie z logowaniem, od razu);
    odblokowanie przywraca dostęp. Konto administratora: 409."""
    _no_store(response)
    _target(accounts, user_id, admin)
    changed = accounts.set_blocked(user_id, body.blocked, admin.user_id)
    if changed is None:  # jak przy roli: 404 albo 409 według stanu po zapisie (recenzja, R2)
        _target(accounts, user_id, admin)
        raise HTTPException(404, NOT_FOUND)  # pragma: no cover - _target rzuca wyżej
    return _out(changed)


@router.get(
    "/audit",
    summary="Dziennik audytu (administrator)",
    operation_id="adminAudit",
    responses=READ,
)
def audit_log(
    admin: Admin,
    accounts: Store,
    response: Response,
    before: Annotated[int | None, Query(ge=1, description="kursor: `id` ostatniego wpisu")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_AUDIT_PAGE)] = 50,
) -> AuditList:
    """Najnowsze wpisy dziennika audytu (konto, logowanie, administrator)."""
    _no_store(response)
    found = accounts.audit_entries(before, limit)
    items = [
        AuditItem.model_validate(
            {
                "id": e.audit_id,
                "at": e.at,
                "actor": e.actor,
                "action": e.action,
                "target": e.target,
                "details": dict(e.details),
                "actor_email": e.actor_email,
                "target_email": e.target_email,
            }
        )
        for e in found
    ]
    return AuditList(items=items, next_cursor=found[-1].audit_id if len(found) == limit else None)


DQ_UNAVAILABLE = "Status jakości danych jest chwilowo niedostępny."


@router.get(
    "/dq",
    summary="Status jakości danych (administrator)",
    operation_id="adminDq",
    responses=READ,
)
def data_quality(_admin: Admin, request: Request, response: Response) -> AdminDq:
    """Status jakości danych każdego instrumentu giełdy i zbioru danych z `dq_status`
    (najgorsze najpierw: down, stale, degraded, ok); karta E6, zakres pkt 9."""
    _no_store(response)
    reader: DqReader | None = getattr(request.app.state, "dq_reader", None)
    if reader is None:
        raise HTTPException(503, DQ_UNAVAILABLE)
    try:
        rows = reader.dq_rows()
    except Exception as exc:  # baza niedostępna albo limit czasu: 503, nie 500
        log.warning("DQ: odczyt nieudany (%s)", type(exc).__name__)
        raise HTTPException(503, DQ_UNAVAILABLE) from exc
    counts: dict[str, int] = dict.fromkeys(("down", "stale", "degraded", "ok"), 0)
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    return AdminDq(
        items=[
            AdminDqItem.model_validate(
                {
                    "exchange": r.exchange,
                    "symbol": r.symbol,
                    "kind": r.kind,
                    "pair": f"{r.base}/{r.quote}",
                    "dataset": r.dataset,
                    "status": r.status,
                    "completeness": r.completeness,
                    "last_ts": r.last_ts,
                    "updated_at": r.updated_at,
                }
            )
            for r in rows
        ],
        counts=counts,
    )
