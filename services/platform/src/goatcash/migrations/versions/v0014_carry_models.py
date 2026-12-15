"""Modele carry z cotygodniowego treningu w workerze (krok S11, decyzja S30).

Revision ID: 0014
Poprzednia: 0013
Utworzono: 2026-12-15

Tabela `carry_models`: każdy trening carry w workerze (raz na tydzień, na danych z bazy) zapisuje
wynik walk-forward (`config`, ten sam format co `config/carry/carry.json` w pakiecie) i artefakt
modelu (`files`: manifest i pliki przypięte SHA-256 w manifeście). Worker i api biorą najnowszy
poprawny zapis; wiersz raz zapisany się nie zmienia (wyzwalacz), więc historia treningów jest
dowodem, kiedy i z jakim wynikiem typ się włączał i wyłączał. Zapis kontem worker (INSERT,
SELECT), odczyt kontem api (SELECT).
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_UP = """
CREATE TABLE carry_models (
    model_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    artifact_id     text NOT NULL UNIQUE CHECK (artifact_id ~ '^carry_168h_[0-9a-f]{12}$'),
    manifest_sha256 text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    trained_at      timestamptz NOT NULL,
    config          jsonb NOT NULL,
    files           jsonb NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (artifact_id = 'carry_168h_' || left(manifest_sha256, 12)),
    -- COALESCE: brak klucza daje NULL, a CHECK z NULL przechodzi (recenzja S11, D1)
    CHECK (COALESCE(config -> 'model' ->> 'manifest_sha256' = manifest_sha256, false)),
    CHECK (COALESCE(config -> 'model' ->> 'artifact_id' = artifact_id, false)),
    CHECK (COALESCE(config ->> 'status' IN ('testowy', 'potwierdzony', 'wyłączony'), false)),
    CHECK (config ?& ARRAY['trained_at', 'walk_forward', 'recent_365d', 'entry_1h',
                           'features_version']),
    CHECK (jsonb_typeof(files) = 'object'
           AND files ?& ARRAY['manifest.json', 'model.txt', 'calibration.json']),
    -- zapis zaraz po treningu (bez dat z przyszłości i bez dopisywania starych wyników)
    CHECK (trained_at <= created_at + INTERVAL '5 minutes'
           AND trained_at >= created_at - INTERVAL '1 day')
);
CREATE INDEX carry_models_trained ON carry_models (trained_at DESC);

CREATE FUNCTION carry_models_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'carry_models: zapisany model się nie zmienia';
END $$;
CREATE TRIGGER carry_models_immutable BEFORE UPDATE ON carry_models
    FOR EACH ROW EXECUTE FUNCTION carry_models_immutable();

GRANT SELECT ON carry_models TO goatcash_readonly;
"""

_DOWN = """
DROP TABLE carry_models;
DROP FUNCTION carry_models_immutable();
"""


def upgrade() -> None:
    op.execute(_UP)


def downgrade() -> None:
    op.execute(_DOWN)
