"""`ml_forecaster` w rejestrze agentów E7 (lista „Po G7p”, punkty 2 i 6; G8p, `forecaster`).

- Bez przypiętego artefaktu (`config/ml_forecaster.json`) albo bez plików na wolumenie agent
  jest wyłączony z powodem (jawny stan), pozostali agenci działają bez zmian.
- Wczytanie sprawdza SHA-256 plików i przypięty identyfikator: podmieniony manifest albo plik
  modelu = agent wyłączony z powodem, nie model „jakiś”.
- `/v1/agents`: status agenta ML z przypięcia (disabled, active, experimental) i identyfikator
  artefaktu jako `model_version`.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from ml_helpers import PAIRS, SMALL, synthetic_source, until

from goatcash.agents.__main__ import main as agents_main
from goatcash.agents._impl import registry as reg
from goatcash.agents.api import (
    MlConfig,
    MlForecasterAgent,
    build_agents,
    load_ml_artifact,
    load_ml_config,
    load_params,
    load_registry,
)
from goatcash.features.api import MarketView
from goatcash.http_api import analysis
from goatcash.ml._impl.artifact import canonical
from goatcash.ml.api import Artifact, build_dataset, run, save

DAYS = 400


@pytest.fixture(scope="module")
def models(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Artifact]:
    """Katalog jak wolumen serwera: <root>/<artifact_id>/ z plikami artefaktu."""
    result = run(build_dataset(synthetic_source(days=DAYS, beta=0.4), until(DAYS)), SMALL)
    root = tmp_path_factory.mktemp("models")
    tmp = root / "tmp"
    art = save(result, tmp, commit="abc")
    tmp.rename(root / art.artifact_id)
    return root, art


def test_repo_config_is_valid_and_pin_well_formed() -> None:
    cfg = load_ml_config()
    if cfg.artifact_id is None:
        assert cfg.manifest_sha256 is None
    else:
        assert len(cfg.artifact_id) == 16
        assert cfg.manifest_sha256 is not None
        assert cfg.manifest_sha256.startswith(cfg.artifact_id)


def test_disabled_without_pin() -> None:
    art, reason = load_ml_artifact(MlConfig(None, None), Path("/nie-ma"))
    assert art is None
    assert "brak przypiętego artefaktu" in reason
    built = build_agents(load_registry(), load_params(), PAIRS, ml_artifact=art, ml_missing=reason)
    assert built.disabled["ml_forecaster"] == reason
    assert "ml_forecaster" not in {a.name for a in built.agents}
    # pozostali agenci bez zmian; Trend 1.1.0 (E7 pełne) czeka na ponowną kalibrację, gdy
    # config/params.json ma jeszcze parametry wersji 1.0.0
    trend: set[str] = set() if "trend" in built.disabled else {"trend"}
    assert {a.name for a in built.agents} == trend | {
        "risk",
        "regime",
        "historical",
        "baseline_50",
        "baseline_freq",
        "mean_reversion",
        "levels",
        "baseline_persistence",
        "baseline_vol",
        "derivatives",
    }


def test_disabled_when_files_missing(models: tuple[Path, Artifact], tmp_path: Path) -> None:
    _, art = models
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None), tmp_path)
    assert found is None
    assert f"brak artefaktu modelu ML {art.artifact_id}" in reason


def test_enabled_with_pinned_artifact(models: tuple[Path, Artifact]) -> None:
    root, art = models
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, False), root)
    assert reason == ""
    assert found is not None
    assert found.artifact_id == art.artifact_id
    built = build_agents(load_registry(), load_params(), PAIRS, ml_artifact=found)
    agent = built.by_name("ml_forecaster")
    assert isinstance(agent, MlForecasterAgent)
    assert "ml_forecaster" not in built.disabled
    src = synthetic_source(days=DAYS, beta=0.4)
    ev = agent.run(MarketView(src, until(DAYS) - 5 * 3_600_000), PAIRS[0])
    assert ev.agent.name == "ml_forecaster"
    assert ev.model_version == art.artifact_id


def test_tampered_artifact_disables_agent(models: tuple[Path, Artifact], tmp_path: Path) -> None:
    root, art = models
    bad = tmp_path / art.artifact_id
    shutil.copytree(root / art.artifact_id, bad)
    manifest = json.loads((bad / "manifest.json").read_text())
    manifest["conformal_offsets"]["q10-q90"] = 0.0  # podmiana poprawki CQR
    (bad / "manifest.json").write_text(json.dumps(manifest))
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None), tmp_path)
    assert found is None
    assert "odrzucony" in reason
    (bad / "manifest.json").write_text((root / art.artifact_id / "manifest.json").read_text())
    (bad / "q50.txt").write_text((bad / "q50.txt").read_text() + "\n")
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None), tmp_path)
    assert found is None
    assert "q50.txt" in reason


def test_config_rejects_malformed_id(monkeypatch: pytest.MonkeyPatch) -> None:
    def bad(_: str) -> str:
        return '{"artifact_id": "../etc"}'

    monkeypatch.setattr(reg, "_config_text", bad)
    with pytest.raises(ValueError, match="zły identyfikator"):
        load_ml_config()


@pytest.mark.parametrize(
    ("config", "status"),
    [
        (MlConfig(None, None), "disabled"),
        (MlConfig("0123456789abcdef", False), "active"),
        (MlConfig("0123456789abcdef", True), "experimental"),
    ],
)
def test_api_lists_ml_status_from_pin(
    monkeypatch: pytest.MonkeyPatch, config: MlConfig, status: str
) -> None:
    monkeypatch.setattr(analysis, "load_ml_config", lambda: config)
    agents = {a.name: a for a in analysis.list_agents()}
    ml = agents["ml_forecaster"]
    assert ml.status == status
    assert ml.kind == "ml"
    assert ml.model_version == config.artifact_id
    assert agents["trend"].kind == "trend"  # agenci E7 bez zmian


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('{"artifact_id": "0123456789abcdef"}', "manifest_sha256"),
        ('{"artifact_id": "0123456789abcdef", "manifest_sha256": "0123456789abcdef"}', "64 znaki"),
        ('{"artifact_id": "0123456789abcdef", "manifest_sha256": "' + "f" * 64 + '"}', "zaczyna"),
        ('{"artifact_id": null, "manifest_sha256": "' + "0" * 64 + '"}', "bez artifact_id"),
    ],
    ids=["brak-sha", "krotki-sha", "sha-innego-manifestu", "sha-bez-id"],
)
def test_config_requires_full_manifest_sha256(
    monkeypatch: pytest.MonkeyPatch, text: str, message: str
) -> None:
    def config_text(_: str) -> str:
        return text

    monkeypatch.setattr(reg, "_config_text", config_text)
    with pytest.raises(ValueError, match=message):
        load_ml_config()


def test_config_with_full_pin(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "0123456789abcdef" + "a" * 48
    text = json.dumps({"artifact_id": sha[:16], "manifest_sha256": sha, "experimental": True})

    def config_text(_: str) -> str:
        return text

    monkeypatch.setattr(reg, "_config_text", config_text)
    assert load_ml_config() == MlConfig(sha[:16], True, sha)


@pytest.mark.parametrize("ident", ["../etc/passwd", "AAAAAAAAAAAAAAAA", "0123456789abcde"])
def test_load_rejects_malformed_id(models: tuple[Path, Artifact], ident: str) -> None:
    """Druga linia obrony: identyfikator spoza wzorca nie trafia do ścieżki."""
    root, _ = models
    found, reason = load_ml_artifact(MlConfig(ident, None), root)
    assert found is None
    assert "zły identyfikator" in reason


def test_full_sha256_pin(models: tuple[Path, Artifact]) -> None:
    root, art = models
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None, art.manifest_sha256), root)
    assert found is not None, reason
    assert found.manifest_sha256 == art.manifest_sha256
    # Ten sam 16-znakowy prefiks, inny pełny skrót (podrobiony manifest) = odmowa.
    forged = (
        art.manifest_sha256[:16]
        + ("0" if art.manifest_sha256[16] != "0" else "1")
        + (art.manifest_sha256[17:])
    )
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None, forged), root)
    assert found is None
    assert "odrzucony" in reason
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None, "0" * 64), root)
    assert found is None
    assert "zły SHA-256" in reason


@pytest.mark.parametrize(
    "manifest",
    ["[]", '"x"', '{"format": 1, "files": []}', "[" * 200_000 + "]" * 200_000],
    ids=["lista", "napis", "files-lista", "glebokie-zagniezdzenie"],
)
def test_malformed_manifest_disables_agent_not_worker(
    models: tuple[Path, Artifact], tmp_path: Path, manifest: str
) -> None:
    """Zły manifest pod przypiętym ID wyłącza tylko agenta ML (worker nie pada)."""
    root, art = models
    bad = tmp_path / art.artifact_id
    shutil.copytree(root / art.artifact_id, bad)
    (bad / "manifest.json").write_text(manifest)
    found, reason = load_ml_artifact(MlConfig(art.artifact_id, None), tmp_path)
    assert found is None
    assert "odrzucony" in reason


def test_agent_rejects_features_outside_fs1p(models: tuple[Path, Artifact]) -> None:
    _, art = models
    spec = next(s for s in load_registry() if s.name == "ml_forecaster")
    alien = Artifact(
        manifest={**art.manifest, "feature_names": [*art.feature_names, "future_ret_24h"]},
        models=art.models,
    )
    with pytest.raises(ValueError, match="spoza fs-1p"):
        MlForecasterAgent(spec, None, alien)
    with pytest.raises(ValueError, match="wymaga artefaktu"):
        MlForecasterAgent(spec, None, None)


def test_ml_check_exit_codes(
    models: tuple[Path, Artifact], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`ml-check` (install-model.sh, ml-model.yml): kod 0 tylko dla poprawnego artefaktu."""
    root, art = models
    assert agents_main(["ml-check", "--dir", str(root), "--id", art.artifact_id]) == 0
    assert agents_main(["ml-check", "--dir", str(root), "--id", art.manifest_sha256]) == 0
    assert f"manifest {art.manifest_sha256}" in capsys.readouterr().out
    # Ten sam 16-znakowy prefiks, inny pełny skrót: `--id` z 64 znakami nie jest obcinany.
    forged = art.artifact_id + ("0" * 48 if art.manifest_sha256[16:] != "0" * 48 else "1" * 48)
    assert agents_main(["ml-check", "--dir", str(root), "--id", forged]) == 1
    assert agents_main(["ml-check", "--dir", str(root), "--id", "0" * 64]) == 1
    assert agents_main(["ml-check", "--dir", str(tmp_path), "--id", art.artifact_id]) == 1
    assert "ml-check: BŁĄD: brak artefaktu" in capsys.readouterr().out


def test_unparsable_model_with_consistent_manifest_disables_agent(
    models: tuple[Path, Artifact], tmp_path: Path
) -> None:
    """Spójny manifest (SHA-256 się zgadzają), ale plik modelu nie do sparsowania przez LightGBM:
    błąd parsera (nie `ValueError`) wyłącza tylko agenta, worker działa dalej."""
    root, art = models
    work = tmp_path / "work"
    shutil.copytree(root / art.artifact_id, work)
    (work / "q50.txt").write_text("to nie jest model LightGBM\n")
    manifest = json.loads((work / "manifest.json").read_text())
    manifest["files"]["q50.txt"] = hashlib.sha256((work / "q50.txt").read_bytes()).hexdigest()
    (work / "manifest.json").write_bytes(canonical(manifest))
    full = hashlib.sha256(canonical(manifest)).hexdigest()
    work.rename(tmp_path / full[:16])
    found, reason = load_ml_artifact(MlConfig(full[:16], None, full), tmp_path)
    assert found is None
    assert "odrzucony" in reason


def test_ml_description_states_result_honestly() -> None:
    # Audyt E8, D3: `/v1/agents` pokazuje opis z rejestru; przy przypiętym artefakcie opis mówi
    # wprost o braku przewagi w kierunku i statusie eksperymentalnym (jak raport G8p).
    spec = next(s for s in load_registry() if s.kind == "ml")
    cfg = load_ml_config()
    if cfg.artifact_id is not None:
        assert "brak przewagi" in spec.description
        assert ("Eksperymentalny" in spec.description) == bool(cfg.experimental)
