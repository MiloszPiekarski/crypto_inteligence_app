#!/usr/bin/env bash
# ensure-ingest-role.sh TAG: konto logowania procesu ingest (zgłoszenie #141, decyzja właściciela
# 30.11.2026). Wcześniej ingest łączył się kontem postgres i robił SET ROLE goatcash_app, więc
# RESET ROLE po błędzie w kodzie (np. w parsowaniu odpowiedzi giełdy) przywracał
# superużytkownika. Teraz konto goatcash_ingest: LOGIN, członek wyłącznie goatcash_app (zapis
# danych rynkowych) i goatcash_readonly (raport danych, data-report.yml), bez własnych
# uprawnień do tabel, sekwencji i schematów, bez atrybutów uprzywilejowanych, limit połączeń.
# Po migracjach (role grupowe powstają w migracji 0001). Idempotentne, w jednej transakcji
# (psql -1). Na końcu asercja: inne członkostwo albo opcja ADMIN, atrybut uprzywilejowany, własność
# obiektu albo jakiekolwiek własne uprawnienie (pg_shdepend) = błąd i wdrożenie się przerywa.
#
# Hasło z ./env/ingest-db.env (PGPASSWORD; tworzy je deploy.sh na serwerze), nie z repo; czytane
# bez wykonywania pliku, do psql przez stdin, sesja bez zapisu poleceń w logu serwera
# i w pg_stat_statements (ten sam wzorzec co ensure-api-role.sh, recenzje E6).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TAG="${1:?Użycie: ensure-ingest-role.sh sha-<commit>}"
PASS="$(sed -n 's/^PGPASSWORD=//p' ./env/ingest-db.env | head -n 1)"
case "$PASS" in
  "" | *[!0-9a-f]*) echo "env/ingest-db.env: PGPASSWORD musi być niepusty i mieć tylko [0-9a-f]"; exit 1 ;;
esac
{
  printf '\\set pass %s\n' "$PASS"
  cat <<'SQL'
SET client_min_messages = warning;
SET log_min_messages = panic;
SET log_min_error_statement = panic;
SET log_statement = none;
SET log_min_duration_statement = -1;
SET log_min_duration_sample = -1;
SET log_transaction_sample_rate = 0;
SET pg_stat_statements.track_utility = off;
SELECT 'CREATE ROLE goatcash_ingest LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'goatcash_ingest') \gexec
SELECT format('ALTER ROLE goatcash_ingest LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE '
              'NOREPLICATION NOBYPASSRLS INHERIT CONNECTION LIMIT 10 PASSWORD %L', :'pass') \gexec
SELECT format('ALTER ROLE goatcash_ingest IN DATABASE %I RESET ALL', current_database()) \gexec
ALTER ROLE goatcash_ingest RESET ALL;
REVOKE ALL ON ALL TABLES IN SCHEMA public, bot FROM goatcash_ingest;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public, bot FROM goatcash_ingest;
REVOKE ALL ON SCHEMA public, bot FROM goatcash_ingest;
SELECT format('REVOKE %I FROM goatcash_ingest GRANTED BY %I', r.rolname, g.rolname)
FROM pg_auth_members m
JOIN pg_roles r ON r.oid = m.roleid
JOIN pg_roles u ON u.oid = m.member
JOIN pg_roles g ON g.oid = m.grantor
WHERE u.rolname = 'goatcash_ingest'
  AND NOT (r.rolname IN ('goatcash_app', 'goatcash_readonly') AND g.rolname = current_user
           AND NOT m.admin_option AND m.inherit_option AND m.set_option) \gexec
GRANT goatcash_app, goatcash_readonly TO goatcash_ingest;
DO $$
DECLARE
    me CONSTANT oid := 'goatcash_ingest'::regrole;
BEGIN
    IF EXISTS (
        SELECT FROM pg_roles r
        WHERE pg_has_role('goatcash_ingest', r.oid, 'MEMBER')
          AND r.rolname NOT IN ('goatcash_ingest', 'goatcash_app', 'goatcash_readonly')
    ) OR (
        SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls
        FROM pg_roles WHERE rolname = 'goatcash_ingest'
    ) THEN
        RAISE EXCEPTION 'goatcash_ingest: nadmiarowe uprawnienia (członkostwo albo atrybut)';
    END IF;
    -- członkostwa tylko zwykłe: bez ADMIN (nadawanie ról innym), z INHERIT i SET (recenzja #141, W1)
    IF EXISTS (
        SELECT FROM pg_auth_members
        WHERE member = me AND (admin_option OR NOT inherit_option OR NOT set_option)
    ) THEN
        RAISE EXCEPTION 'goatcash_ingest: nadmiarowe uprawnienia (opcje członkostwa)';
    END IF;
    -- żadnej zależności w pg_shdepend (cały klaster): własność obiektów, wpisy ACL do tabel,
    -- kolumn, schematów, sekwencji, funkcji, bazy, parametrów i uprawnienia domyślne;
    -- uprawnienia wyłącznie przez role grupowe (recenzja #141, W2)
    IF EXISTS (
        SELECT FROM pg_shdepend
        WHERE refclassid = 'pg_authid'::regclass AND refobjid = me
    ) THEN
        RAISE EXCEPTION 'goatcash_ingest: nadmiarowe uprawnienia (własność albo własne uprawnienie do obiektu)';
    END IF;
END $$;
SQL
} | GOATCASH_IMAGE_TAG="$TAG" docker compose exec -T postgres \
  psql -q -1 -v ON_ERROR_STOP=1 -U postgres -d postgres
echo "konto goatcash_ingest: gotowe (tylko goatcash_app i goatcash_readonly, bez superużytkownika)"
