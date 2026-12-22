#!/usr/bin/env bash
# ensure-api-role.sh TAG: konto logowania procesu api (E6, decyzja właściciela 28.11.2026).
# api jest wystawione do internetu, więc nie łączy się kontem postgres z SET ROLE (RESET ROLE
# przywróciłby superużytkownika), tylko kontem goatcash_api: LOGIN, bez członkostw w innych
# rolach, SELECT wyłącznie na tabelach, które czyta API: rynkowych (public.assets,
# instruments, candles_ref, dq_status; E6) i analizy (agents, evidence, forecast_outcomes;
# E7, dowody i metryki Ledgera; assessments: E9, oceny aktywów, decyzja właściciela
# 03.12.2026, P8; narratives: narracje ocen, rozszerzenie 07.12.2026, ADR-0009 pkt 6;
# signals: Ledger sygnałów, E19a, ADR-0011; carry_signals: dziennik carry, S9, decyzja S25;
# futures_basis: premia kontraktów kwartalnych, S12a, decyzja S28;
# funding_rates: prognoza fundingu na stronie waluty, S10b, decyzja S27;
# carry_models: wynik ostatniego treningu carry, S11, decyzja S30;
# forecast_guard: wynik prognoz na żywo i stan strażnika, S14, decyzja S32;
# shadow_ledger: dziennik trybu cienia hipotez kierunkowych, S16, decyzja S34;
# volatility_ledger: dziennik prognoz wahań, S27b, decyzja S47;
# quarterly_ledger: dziennik kontraktów z datą wygaśnięcia, S26b);
# recenzja E6: goatcash_readonly widzi też tabele z user_id.
# Bez atrybutów uprzywilejowanych, sesja tylko do odczytu, limit połączeń.
# Po migracjach (tabele muszą istnieć; migracja tworząca tabelę od nowa zgubiłaby
# uprawnienie, więc są nadawane przy każdym wdrożeniu). Idempotentne, w jednej transakcji
# (psql -1: błąd asercji cofa też zmianę hasła i REVOKE). Na końcu asercja: członkostwo,
# atrybut uprzywilejowany, jakiekolwiek uprawnienie (także do kolumn, TRUNCATE, sekwencji,
# schematu bot) poza SELECT na tych 16 tabelach, opcja GRANT, MAINTAIN, wpis ACL konta
# w _timescaledb_internal poza SELECT na chunkach tych tabel i funkcja SECURITY DEFINER spoza
# rozszerzeń (recenzja #165) = błąd i wdrożenie się przerywa.
#
# Hasło z ./env/api-read.env (PGPASSWORD; tworzy je deploy.sh na serwerze), nie z repo.
# Plik jest czytany bez wykonywania (sed, nie `.`). Hasło idzie do psql przez stdin
# (`\set`), nie w argumentach procesu (widocznych w `ps` na hoście), a sesja wyłącza
# zapis tekstu poleceń w logu serwera (błędy, polecenia, czas trwania, próbkowanie)
# i w pg_stat_statements (recenzje E6: W1 i I1).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TAG="${1:?Użycie: ensure-api-role.sh sha-<commit>}"
PASS="$(sed -n 's/^PGPASSWORD=//p' ./env/api-read.env | head -n 1)"
case "$PASS" in
  "" | *[!0-9a-f]*) echo "env/api-read.env: PGPASSWORD musi być niepusty i mieć tylko [0-9a-f]"; exit 1 ;;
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
SELECT 'CREATE ROLE goatcash_api LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'goatcash_api') \gexec
SELECT format('ALTER ROLE goatcash_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE '
              'NOREPLICATION NOBYPASSRLS INHERIT CONNECTION LIMIT 20 PASSWORD %L', :'pass') \gexec
SELECT format('ALTER ROLE goatcash_api IN DATABASE %I RESET ALL', current_database()) \gexec
ALTER ROLE goatcash_api SET default_transaction_read_only = on;
ALTER ROLE goatcash_api SET statement_timeout = '5s';
REVOKE ALL ON ALL TABLES IN SCHEMA public, bot FROM goatcash_api;
SELECT 'REVOKE ALL ON ALL TABLES IN SCHEMA _timescaledb_internal FROM goatcash_api'
WHERE EXISTS (SELECT FROM pg_namespace WHERE nspname = '_timescaledb_internal') \gexec
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public, bot FROM goatcash_api;
REVOKE ALL ON SCHEMA bot FROM goatcash_api;
GRANT SELECT ON public.assets, public.instruments, public.candles_ref, public.dq_status,
    public.agents, public.evidence, public.forecast_outcomes, public.assessments,
    public.narratives, public.signals, public.carry_signals, public.futures_basis,
    public.funding_rates, public.carry_models, public.forecast_guard,
    public.shadow_ledger, public.volatility_ledger, public.quarterly_ledger TO goatcash_api;
SELECT format('REVOKE %I FROM goatcash_api GRANTED BY %I', r.rolname, g.rolname)
FROM pg_auth_members m
JOIN pg_roles r ON r.oid = m.roleid
JOIN pg_roles u ON u.oid = m.member
JOIN pg_roles g ON g.oid = m.grantor
WHERE u.rolname = 'goatcash_api' \gexec
-- #140 (recenzja PR #137, D3; pełny E6, rozmowa 02): bez tabel tymczasowych, połączenia
-- z template1 i zapisu large objects z uprawnień PUBLIC (po wstrzyknięciu SQL: zajęcie dysku).
-- Pozostałe konta procesów też ich nie używają (tabele tymczasowe tworzą tylko skrypty
-- wdrożenia kontem postgres); odczyt istniejących large objects zostaje (nikt ich nie ma).
SELECT format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database()) \gexec
REVOKE CONNECT ON DATABASE template1 FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION lo_from_bytea(oid, bytea), lo_create(oid), lo_creat(integer),
    lo_put(oid, bigint, bytea) FROM PUBLIC;
DO $$
DECLARE
    market CONSTANT text[] := ARRAY['assets', 'instruments', 'candles_ref', 'dq_status',
                                    'agents', 'evidence', 'forecast_outcomes', 'assessments',
                                    'narratives', 'signals', 'carry_signals',
                                    'futures_basis', 'funding_rates', 'carry_models',
                                    'forecast_guard', 'shadow_ledger',
                                    'volatility_ledger', 'quarterly_ledger'];
BEGIN
    IF EXISTS (
        SELECT FROM pg_roles r
        WHERE pg_has_role('goatcash_api', r.oid, 'MEMBER') AND r.rolname <> 'goatcash_api'
    ) OR (
        SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls
        FROM pg_roles WHERE rolname = 'goatcash_api'
    ) THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (członkostwo albo atrybut)';
    END IF;
    IF EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
          AND n.nspname NOT LIKE 'pg\_%' AND n.nspname NOT LIKE '\_timescaledb%'
          AND n.nspname NOT LIKE 'timescaledb\_%'
          AND (
              (c.relkind IN ('r', 'p', 'v', 'm', 'f')
               AND (has_table_privilege('goatcash_api', c.oid,
                        'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
                    OR has_any_column_privilege('goatcash_api', c.oid,
                        'INSERT, UPDATE, REFERENCES')
                    OR (NOT (n.nspname = 'public' AND c.relname = ANY (market))
                        AND has_any_column_privilege('goatcash_api', c.oid, 'SELECT'))))
              OR (c.relkind = 'S'
                  AND has_sequence_privilege('goatcash_api', c.oid, 'USAGE, SELECT, UPDATE'))
          )
    ) OR has_schema_privilege('goatcash_api', 'bot', 'USAGE, CREATE')
      OR has_schema_privilege('goatcash_api', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (tabela, kolumna, sekwencja albo schemat)';
    END IF;
    -- opcja GRANT (konto mogłoby nadać SELECT dalej, np. PUBLIC) i MAINTAIN od PG17 (LOCK,
    -- CLUSTER, REINDEX) od dowolnego nadającego (recenzja #165, M1, M2); CASE: planista nie
    -- wywoła funkcji uprawnień dla obiektu innego rodzaju ani MAINTAIN na starszym serwerze
    IF EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
          AND n.nspname NOT LIKE 'pg\_%' AND n.nspname NOT LIKE '\_timescaledb%'
          AND n.nspname NOT LIKE 'timescaledb\_%'
          AND CASE WHEN c.relkind NOT IN ('r', 'p', 'v', 'm', 'f') THEN false
                   WHEN has_any_column_privilege('goatcash_api', c.oid,
                                                 'SELECT WITH GRANT OPTION') THEN true
                   WHEN current_setting('server_version_num')::int < 170000 THEN false
                   ELSE has_table_privilege('goatcash_api', c.oid, 'MAINTAIN') END
    ) THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (opcja GRANT albo MAINTAIN)';
    END IF;
    -- _timescaledb_internal (recenzja #165, I1): wpis ACL konta tylko SELECT bez opcji GRANT
    -- na chunku tabeli z listy (rodzic w pg_inherits) albo na danych kompresji takiego chunka
    -- (X_compressed obok chunka X); wiązanie po nazwie łapie przypadkowe nadanie, tabelę w tym
    -- schemacie tworzy tylko właściciel rozszerzenia albo superużytkownik (recenzja P3)
    IF EXISTS (
        SELECT FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = '_timescaledb_internal'
        CROSS JOIN LATERAL (
            SELECT e.privilege_type, e.is_grantable, e.grantee FROM aclexplode(c.relacl) AS e
            UNION ALL
            SELECT e.privilege_type, e.is_grantable, e.grantee
            FROM pg_attribute a, aclexplode(a.attacl) AS e
            WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
        ) AS x
        LEFT JOIN LATERAL (
            SELECT pc.relname AS parent, pn.nspname AS parent_schema
            FROM pg_inherits i
            JOIN pg_class pc ON pc.oid = i.inhparent
            JOIN pg_namespace pn ON pn.oid = pc.relnamespace
            WHERE i.inhrelid = c.oid
            LIMIT 1
        ) AS par ON true
        WHERE x.grantee = 'goatcash_api'::regrole
          AND (x.is_grantable OR x.privilege_type <> 'SELECT' OR NOT coalesce(
              (par.parent_schema = 'public' AND par.parent = ANY (market))
              -- dane kompresji chunka X to tabela X_compressed bez dziedziczenia; X musi być
              -- chunkiem tabeli z listy
              OR (c.relname LIKE '%\_compressed' AND EXISTS (
                  SELECT FROM pg_class src
                  JOIN pg_inherits i ON i.inhrelid = src.oid
                  JOIN pg_class pc ON pc.oid = i.inhparent
                  JOIN pg_namespace pn ON pn.oid = pc.relnamespace AND pn.nspname = 'public'
                  WHERE src.relnamespace = c.relnamespace AND pc.relname = ANY (market)
                    AND src.relname = left(c.relname, -length('_compressed')))), false))
    ) THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (_timescaledb_internal)';
    END IF;
    -- funkcja SECURITY DEFINER spoza rozszerzeń z EXECUTE dla konta (domyślnie PUBLIC) działa
    -- z prawami właściciela, np. czyta dane użytkowników (recenzja #165, M3)
    IF EXISTS (
        SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema')
          AND NOT EXISTS (SELECT FROM pg_depend d
                          WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid
                            AND d.deptype = 'e')
          AND has_function_privilege('goatcash_api', p.oid, 'EXECUTE')
    ) THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (funkcja SECURITY DEFINER)';
    END IF;
    -- pg_shdepend (cały klaster): poza SELECT na 16 tabelach z listy żadnej własności obiektu
    -- ani uprawnienia do funkcji, bazy, parametrów, uprawnień domyślnych (recenzja #141, W2)
    IF EXISTS (
        SELECT FROM pg_shdepend d
        WHERE d.refclassid = 'pg_authid'::regclass AND d.refobjid = 'goatcash_api'::regrole
          AND NOT (d.deptype = 'a' AND d.classid = 'pg_class'::regclass
                   AND d.dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
                   AND (d.objid IN ('public.assets'::regclass, 'public.instruments'::regclass,
                                    'public.candles_ref'::regclass, 'public.dq_status'::regclass,
                                    'public.agents'::regclass, 'public.evidence'::regclass,
                                    'public.forecast_outcomes'::regclass,
                                    'public.assessments'::regclass,
                                    'public.narratives'::regclass,
                                    'public.signals'::regclass,
                                    'public.carry_signals'::regclass,
                                    'public.futures_basis'::regclass,
                                    'public.funding_rates'::regclass,
                                    'public.carry_models'::regclass,
                                    'public.forecast_guard'::regclass,
                                    'public.shadow_ledger'::regclass,
                                    'public.volatility_ledger'::regclass,
                                    'public.quarterly_ledger'::regclass)
                        -- chunki hypertable: Timescale przenosi GRANT z candles_ref na chunki
                        -- w _timescaledb_internal (sprawdza je kontrola wyżej); nie katalog ani
                        -- konfiguracja Timescale (_timescaledb_config: zadania w tle)
                        OR EXISTS (SELECT FROM pg_class c JOIN pg_namespace n
                                       ON n.oid = c.relnamespace
                                   WHERE c.oid = d.objid AND c.relkind = 'r'
                                     AND n.nspname = '_timescaledb_internal')))
    ) OR EXISTS (
        SELECT FROM pg_auth_members WHERE member = 'goatcash_api'::regrole
    ) THEN
        RAISE EXCEPTION 'goatcash_api: nadmiarowe uprawnienia (własność, funkcja, baza albo parametr)';
    END IF;
    -- #140: tabele tymczasowe, template1 i zapis large objects (uprawnienia PUBLIC)
    IF has_database_privilege('goatcash_api', current_database(), 'TEMPORARY')
       OR has_database_privilege('goatcash_api', 'template1', 'CONNECT')
       OR has_function_privilege('goatcash_api', 'lo_from_bytea(oid, bytea)', 'EXECUTE')
       OR has_function_privilege('goatcash_api', 'lo_create(oid)', 'EXECUTE')
       OR has_function_privilege('goatcash_api', 'lo_creat(integer)', 'EXECUTE')
       OR has_function_privilege('goatcash_api', 'lo_put(oid, bigint, bytea)', 'EXECUTE') THEN
        RAISE EXCEPTION 'goatcash_api: tabele tymczasowe, template1 albo large objects (#140)';
    END IF;
END $$;
SQL
} | GOATCASH_IMAGE_TAG="$TAG" docker compose exec -T postgres \
  psql -q -1 -v ON_ERROR_STOP=1 -U postgres -d postgres
echo "konto goatcash_api: gotowe (SELECT tylko na tabelach rynkowych i analizy, sesja tylko do odczytu)"
