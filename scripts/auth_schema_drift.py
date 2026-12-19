"""G6p2 `auth-schema-drift` (ADR-0004 pkt 5): tabele Better Auth tworzą migracje Alembic, nie
`better-auth migrate`, więc trzeba sprawdzać, że schemat wymagany przez opcje panelu
(`apps/web/lib/auth.ts`, z wtyczkami) jest w bazie po `alembic upgrade head`.

1. Postgres (ten sam obraz co testy kont) i `alembic upgrade head`;
2. `getMigrations` Better Auth (test Vitest `lib/auth.schema-drift.test.ts`) na tej bazie:
   brak tabel, kolumn i indeksów do dodania, brak problemów schematu;
3. typy, NOT NULL, UNIQUE i klucze obce z akcją przy usunięciu: `getMigrations` ich nie
   porównuje (recenzja logowania panelu, F2), więc skrypt porównuje schemat z opcji Better Auth
   (`getSchema`, zapisany przez test) z katalogiem Postgresa (`information_schema`,
   `pg_index`, `pg_constraint`); usunięcie konta w API polega na kaskadzie do `"user"`;
4. kontrola kontroli: każdy rodzaj dryfu osobno (zły typ, kolumna nullable, brak UNIQUE, brak
   kaskady; w transakcji wycofywanej po sprawdzeniu) daje błąd, a po usunięciu kolumny
   `session."ipAddress"` i tabeli `jwks` test pokazuje oba braki (bez tego pusty wynik mógłby
   znaczyć, że kontrola nic nie czyta);
5. konto bazy panelu `goatcash_panel` (prawdziwy `ensure-writer-role.sh panel`, wdrożenie
   logowania): Better Auth działa tym kontem (test Vitest `lib/auth.panel-db.test.ts`: stan
   OAuth, użytkownik i konto OAuth, sesja, klucz JWKS i podpis JWT), a po odebraniu kontu
   DELETE na sesjach test pada (kontrola kontroli: test naprawdę łączy się tym kontem).

    uv run python scripts/auth_schema_drift.py      # Docker; albo GOATCASH_TEST_DB_URL
                                                    # z bazą PO migracjach (krok 3 ją zmienia)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, LiteralString

import psycopg
from alembic import command
from alembic.config import Config
from psycopg.conninfo import conninfo_to_dict
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT / "services" / "platform"
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
TEST = "lib/auth.schema-drift.test.ts"
PANEL_TEST = "lib/auth.panel-db.test.ts"
# typ pola Better Auth → typ kolumny Postgresa (information_schema.columns.data_type)
TYPES = {
    "string": {"text"},
    "boolean": {"boolean"},
    "date": {"timestamp with time zone"},
    "number": {"integer", "bigint", "double precision", "numeric"},
}
ON_DELETE = {"cascade": "c", "set null": "n", "restrict": "r", "no action": "a", "set default": "d"}
COLUMNS = """
SELECT column_name, data_type, is_nullable FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = %s
"""
UNIQUE = """
SELECT a.attname FROM pg_index i
JOIN pg_class c ON c.oid = i.indrelid JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = i.indkey[0]
WHERE n.nspname = 'public' AND c.relname = %s AND i.indisunique AND i.indnatts = 1
  AND i.indpred IS NULL
"""
FOREIGN = """
SELECT a.attname, fc.relname, fa.attname, con.confdeltype FROM pg_constraint con
JOIN pg_class c ON c.oid = con.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_class fc ON fc.oid = con.confrelid
JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = con.conkey[1]
JOIN pg_attribute fa ON fa.attrelid = con.confrelid AND fa.attnum = con.confkey[1]
WHERE con.contype = 'f' AND n.nspname = 'public' AND c.relname = %s
  AND array_length(con.conkey, 1) = 1
"""
# Kontrola kontroli: każdy rodzaj dryfu, którego `getMigrations` nie widzi, i oczekiwany błąd.
DRIFTS: tuple[tuple[LiteralString, str], ...] = (
    ('ALTER TABLE session ALTER COLUMN "expiresAt" TYPE text', 'session."expiresAt": typ'),
    ("ALTER TABLE session ALTER COLUMN token DROP NOT NULL", "session.token: NULL"),
    ("ALTER TABLE session DROP CONSTRAINT session_token_key", "session.token: brak UNIQUE"),
    ('ALTER TABLE session DROP CONSTRAINT "session_userId_fkey"', 'session."userId": brak klucza'),
    (
        'ALTER TABLE account DROP CONSTRAINT "account_userId_fkey", ADD FOREIGN KEY ("userId") '
        'REFERENCES "user"',
        'account."userId": przy usunięciu',
    ),
)


@contextmanager
def database() -> Generator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


def plan(url: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "plan.json"
        env = {**os.environ, "AUTH_SCHEMA_DRIFT_URL": url, "AUTH_SCHEMA_DRIFT_OUT": str(out)}
        cmd = ["pnpm", "--filter", "@goatcash/web", "exec", "vitest", "run", TEST]
        done = subprocess.run(  # noqa: S603 - argumenty z tego skryptu
            cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False
        )
        if done.returncode != 0 or not out.is_file():
            print(done.stdout[-4000:], done.stderr[-4000:], sep="\n")
            raise SystemExit("FAIL getMigrations nie zwrócił planu (test Vitest nie przeszedł)")
        result: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
        return result


def panel_works(panel: str, *, quiet: bool = False) -> tuple[bool, str]:
    """Test Vitest Better Auth kontem panelu (adres URL, bo `pg` w Node nie czyta conninfo).

    Zwraca wynik i wyjście testu (kontrola ujemna sprawdza w nim przyczynę porażki)."""
    env = {**os.environ, "AUTH_PANEL_DB_URL": panel}
    cmd = ["pnpm", "--filter", "@goatcash/web", "exec", "vitest", "run", PANEL_TEST]
    done = subprocess.run(  # noqa: S603 - argumenty z tego skryptu
        cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False
    )
    ok = done.returncode == 0 and "1 passed" in done.stdout
    if not ok and not quiet:
        print(done.stdout[-3000:], done.stderr[-3000:], sep="\n")
    return ok, done.stdout + done.stderr


def panel_url(url: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        c = conninfo_to_dict(writer_account(url, Path(tmp) / "compose", "panel"))
    return (
        f"postgresql://{c['user']}:{c['password']}@{c.get('host', 'localhost')}:"
        f"{c.get('port', 5432)}/{c['dbname']}"
    )


def problems(p: dict[str, Any]) -> list[str]:
    keys = ("toBeCreated", "toBeAdded", "toBeAddedIndexes", "unsafeChanges", "schemaProblems")
    return [f"{k}: {p[k]}" for k in keys if p[k]]


def catalog_problems(conn: psycopg.Connection[Any], tables: dict[str, Any]) -> list[str]:
    """Różnice między schematem z opcji Better Auth a katalogiem Postgresa (F2)."""
    out: list[str] = []
    for table, fields in tables.items():
        cols = {r[0]: (r[1], r[2]) for r in conn.execute(COLUMNS, (table,)).fetchall()}
        unique = {r[0] for r in conn.execute(UNIQUE, (table,)).fetchall()}
        foreign = {r[0]: r[1:] for r in conn.execute(FOREIGN, (table,)).fetchall()}
        for name, field in fields.items():
            where = f'{table}."{name}"' if name != name.lower() else f"{table}.{name}"
            if name not in cols:
                out.append(f"{where}: brak kolumny")
                continue
            data_type, nullable = cols[name]
            if data_type not in TYPES[field["type"]]:
                out.append(f"{where}: typ {data_type}, wymagany {field['type']}")
            if field["required"] and nullable == "YES":
                out.append(f"{where}: NULL dozwolony przy polu wymaganym")
            if field["unique"] and name not in unique:
                out.append(f"{where}: brak UNIQUE")
            ref = field["references"]
            if ref is None:
                continue
            if name not in foreign:
                out.append(f"{where}: brak klucza obcego do {ref['model']}.{ref['field']}")
                continue
            target, target_col, action = foreign[name]
            if (target, target_col) != (ref["model"], ref["field"]):
                out.append(f"{where}: klucz obcy do {target}.{target_col}")
            if action != ON_DELETE[ref["onDelete"]]:
                out.append(f"{where}: przy usunięciu {action}, wymagane {ref['onDelete']}")
    return out


def main() -> int:  # noqa: PLR0911 (kolejne kontrole, każda z własnym FAIL)
    with database() as url:
        clean = plan(url)
        found = problems(clean)
        for f in found:
            print(f"FAIL schemat Better Auth różni się od migracji Alembic: {f}")
        if found:
            print(clean["sql"])
            return 1
        print("PASS getMigrations po alembic upgrade head: 0 tabel, kolumn i indeksów do dodania")
        tables: dict[str, Any] = clean["tabele"]
        # two_factor i passkey: TOTP i passkeys (E6-1, E6-2, migracja 0021)
        expected = {"user", "session", "account", "verification", "jwks", "two_factor", "passkey"}
        if set(tables) != expected:
            print(f"FAIL nieoczekiwany zestaw tabel Better Auth: {sorted(tables)}")
            return 1
        with psycopg.connect(url) as conn:
            found = catalog_problems(conn, tables)
            for f in found:
                print(f"FAIL schemat Better Auth różni się od migracji Alembic: {f}")
            if found:
                return 1
            print("PASS typy, NOT NULL, UNIQUE i klucze obce z kaskadą zgodne z Better Auth")
            for ddl, expected in DRIFTS:
                conn.execute(ddl)
                seen = catalog_problems(conn, tables)
                conn.rollback()
                if not any(expected in p for p in seen):
                    print(f"FAIL kontrola nie wykryła dryfu ({ddl}): {seen}")
                    return 1
            print(f"PASS kontrola wykrywa każdy z {len(DRIFTS)} rodzajów dryfu poza getMigrations")
        panel = panel_url(url)
        if not panel_works(panel)[0]:
            print("FAIL Better Auth nie działa kontem goatcash_panel (ensure-writer-role.sh panel)")
            return 1
        print("PASS Better Auth działa kontem goatcash_panel: OAuth, sesja, JWKS, JWT")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("REVOKE DELETE ON session FROM goatcash_panel")
        works, out = panel_works(panel, quiet=True)
        if works:
            print("FAIL test konta panelu przechodzi bez DELETE na sesjach (nie używa konta?)")
            return 1
        # pada właśnie z braku uprawnienia, nie z innego powodu (recenzja wdrożenia, R9)
        if "permission denied for table session" not in out:
            print(out[-3000:])
            print("FAIL test konta panelu pada bez DELETE na sesjach, ale z innej przyczyny")
            return 1
        print("PASS kontrola: bez DELETE na sesjach test konta panelu pada (permission denied)")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute('ALTER TABLE session DROP COLUMN "ipAddress"')
            conn.execute("DROP TABLE jwks")
        broken = plan(url)
        added = {t["table"]: t["fields"] for t in broken["toBeAdded"]}
        if "jwks" not in broken["toBeCreated"] or "ipAddress" not in added.get("session", []):
            print(f"FAIL kontrola nie wykryła usuniętej tabeli i kolumny: {problems(broken)}")
            return 1
        print("PASS kontrola wykrywa brak: tabela jwks i kolumna session.ipAddress")
    return 0


if __name__ == "__main__":
    sys.exit(main())
