"""Prośby właściciela z panelu: „zatrzymaj”, „zatrzymaj i zamknij”, „zmniejsz ryzyko” (E21b, BA8;
`docs/mozg-ai/zespol-i-ekran.md`).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-25

Panel tylko dopisuje prośbę (rodzaj i publiczny identyfikator konta). Wykonuje ją mózg, w jednej
transakcji z wpisem dziennika. Wznowienia tu nie ma: to polecenie na serwerze. Baza sama pilnuje,
że czeka najwyżej jedna prośba danego rodzaju, a „zmniejsz ryzyko” jest najwyżej 3 razy na dobę.
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE brain_requests (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind          text NOT NULL CHECK (kind IN ('stop', 'stop_flatten', 'reduce_risk')),
    requested_by  uuid NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
    done_at       timestamptz,
    outcome       text CHECK (outcome IN ('done', 'expired', 'superseded')),
    seq           bigint,
    CHECK ((done_at IS NULL) = (outcome IS NULL)),
    CHECK ((seq IS NOT NULL) = (outcome IS NOT NULL AND outcome = 'done'))
);
CREATE UNIQUE INDEX brain_requests_waiting ON brain_requests (kind) WHERE done_at IS NULL;

CREATE FUNCTION brain_requests_guard() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.created_at := clock_timestamp();
        IF NEW.done_at IS NOT NULL THEN
            RAISE EXCEPTION 'brain_requests: nowa prośba nie może być już wykonana'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.kind = 'reduce_risk' AND (
            SELECT count(*) FROM brain_requests r
             WHERE r.kind = 'reduce_risk' AND r.created_at > NEW.created_at - interval '24 hours'
        ) >= 3 THEN
            RAISE EXCEPTION 'brain_requests: ryzyko można zmniejszyć 3 razy na dobę'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.done_at IS NULL AND NEW.done_at IS NOT NULL
       AND (NEW.id, NEW.kind, NEW.requested_by, NEW.created_at)
           = (OLD.id, OLD.kind, OLD.requested_by, OLD.created_at) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'brain_requests: prośbę można tylko raz oznaczyć jako wykonaną';
END $$;
CREATE TRIGGER brain_requests_guard BEFORE INSERT OR UPDATE OR DELETE ON brain_requests
    FOR EACH ROW EXECUTE FUNCTION brain_requests_guard();
CREATE TRIGGER brain_requests_no_truncate BEFORE TRUNCATE ON brain_requests
    FOR EACH STATEMENT EXECUTE FUNCTION brain_requests_guard();

GRANT SELECT ON brain_requests TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE brain_requests;
DROP FUNCTION brain_requests_guard();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
