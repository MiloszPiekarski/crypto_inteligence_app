"""Produkcja (E16, ADR-0015): nakładka na pliki stagingu i ręczne wdrożenie z zatwierdzeniem.

Sprawdza bez sieci i bez sekretów:
- render.py buduje katalog produkcji z `infra/compose/staging/` tylko ścisłymi podmianami,
  pomija sekrety i odmawia, gdy w wyniku zostałby adres albo zasób stagingu;
- deploy.sh bierze adresy testu dymnego z deploy-hosts.env (staging i produkcja mają własne)
  i odrzuca wartości spoza jednopoziomowych nazw w goatcash.app;
- deploy-production.yml: tylko ręcznie z main, bez wejść, w środowisku `production`, bez
  sekretów stagingu, z blokadą przed sekretami, dopóki produkcja nie istnieje.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PYTHON = shutil.which("python3") or "python3"
BASH = shutil.which("bash") or "bash"
STAGING = ROOT / "infra" / "compose" / "staging"
PRODUCTION = ROOT / "infra" / "compose" / "production"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-production.yml"


def load_render() -> ModuleType:
    spec = spec_from_file_location("render_production", PRODUCTION / "render.py")
    assert spec is not None
    assert spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


render_mod = load_render()


def hosts(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            out[key] = value
    return out


def changed_files(out: Path) -> set[str]:
    changed: set[str] = set()
    for path in out.rglob("*"):
        if path.is_file():
            rel = path.relative_to(out)
            src = STAGING / rel
            if not src.is_file() or src.read_bytes() != path.read_bytes():
                changed.add(str(rel))
    return changed


def test_render_changes_only_expected_files(tmp_path: Path) -> None:
    out = tmp_path / "compose"
    render_mod.render(STAGING, out)
    assert changed_files(out) == {
        "caddy/Caddyfile",
        "postgres/pgbackrest.conf",
        "otel/collector.yaml",
        "compose.login.yaml",
        "deploy-hosts.env",
    }
    caddy = (out / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    assert "\nbeta-api.goatcash.app:443 {\n" in caddy
    assert "\nbeta.goatcash.app:443 {\n" in caddy
    pgb = (out / "postgres" / "pgbackrest.conf").read_text(encoding="utf-8")
    assert "repo1-s3-bucket=goatcash-production-backups\n" in pgb
    assert "repo1-path=/production\n" in pgb
    assert "value: production" in (out / "otel" / "collector.yaml").read_text(encoding="utf-8")
    login = (out / "compose.login.yaml").read_text(encoding="utf-8")
    assert login.count("https://beta.goatcash.app") == 2


def test_render_skips_secrets_and_server_state(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    shutil.copytree(STAGING, staging)
    (staging / "env").mkdir(exist_ok=True)
    (staging / "env" / "api.env").write_text("PGPASSWORD=x\n", encoding="utf-8")
    (staging / "staging.enc.yaml").write_text("sops: {}\n", encoding="utf-8")
    (staging / ".image-tag").write_text("sha-abc\n", encoding="utf-8")
    (staging / ".env").write_text("COMPOSE_FILE=compose.yaml\n", encoding="utf-8")
    (staging / "local.enc.yaml").write_text("sops: {}\n", encoding="utf-8")
    (staging / "caddy" / "origin.key").write_text("PEM\n", encoding="utf-8")
    out = tmp_path / "out"
    render_mod.render(staging, out)
    for name in (
        "env",
        "staging.enc.yaml",
        "local.enc.yaml",
        "caddy/origin.key",
        ".image-tag",
        ".env",
        "env.example",
    ):
        assert not (out / name).exists(), name


def test_render_hosts_match_deploy_hosts_files() -> None:
    prod = hosts(PRODUCTION / "deploy-hosts.env")
    assert prod == {"API_HOST": render_mod.API_HOST, "WEB_HOST": render_mod.WEB_HOST}
    assert hosts(STAGING / "deploy-hosts.env") == {
        "API_HOST": "api.goatcash.app",
        "WEB_HOST": "app.goatcash.app",
    }


@pytest.mark.parametrize(
    ("rel", "extra"),
    [
        # Nowy blok stagingu w Caddyfile: podmiana ma ścisłą liczbę wystąpień.
        ("caddy/Caddyfile", "\napi.goatcash.app:443 {\n}\n"),
        # Nowy adres stagingu w pliku bez reguły podmiany: kontrola końcowa.
        ("compose.mail.yaml", "\n# komentarz można\nx-adres: https://app.goatcash.app\n"),
        ("compose.yaml", "\nx-kopie: goatcash-staging-backups\n"),
        # Recenzja, ustalenie 7: `#` w cudzysłowie to nie komentarz; DNS bez wielkości liter.
        ("compose.yaml", '\nx-y: "z #q https://app.goatcash.app"\n'),
        ("compose.yaml", "\nx-y: https://APP.goatcash.app\n"),
    ],
)
def test_render_refuses_leftover_staging_reference(tmp_path: Path, rel: str, extra: str) -> None:
    staging = tmp_path / "staging"
    shutil.copytree(STAGING, staging)
    path = staging / rel
    path.write_text(path.read_text(encoding="utf-8") + extra, encoding="utf-8")
    with pytest.raises(render_mod.RenderError):
        render_mod.render(staging, tmp_path / "out")


def test_render_refuses_symlink_and_binary(tmp_path: Path) -> None:
    """Recenzja, ustalenia 6 i 7: dowiązanie do katalogu sekretów i plik nietekstowy."""
    staging = tmp_path / "staging"
    shutil.copytree(STAGING, staging)
    (staging / "sekrety").symlink_to(ROOT / "infra" / "secrets")
    with pytest.raises(render_mod.RenderError, match="dowiązanie"):
        render_mod.render(staging, tmp_path / "out1")
    (staging / "sekrety").unlink()
    (staging / "blob.bin").write_bytes(b"\xff\xfe\x00app.goatcash.app")
    with pytest.raises(render_mod.RenderError, match="UTF-8"):
        render_mod.render(staging, tmp_path / "out2")


def test_render_refuses_missing_pattern(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    shutil.copytree(STAGING, staging)
    pgb = staging / "postgres" / "pgbackrest.conf"
    pgb.write_text(
        pgb.read_text(encoding="utf-8").replace("repo1-path=/staging", "repo1-path=/inny"),
        encoding="utf-8",
    )
    with pytest.raises(render_mod.RenderError, match="0 razy"):
        render_mod.render(staging, tmp_path / "out")


def test_render_refuses_non_empty_output(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "stary").write_text("x", encoding="utf-8")
    with pytest.raises(render_mod.RenderError, match="nie jest pusty"):
        render_mod.render(STAGING, out)


def run_render(*args: str) -> subprocess.CompletedProcess[str]:
    cmd = [PYTHON, str(PRODUCTION / "render.py"), *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603


def test_render_cli_exit_codes(tmp_path: Path) -> None:
    ok = run_render(str(STAGING), str(tmp_path / "a"))
    assert ok.returncode == 0, ok.stderr
    assert "render produkcji: OK" in ok.stdout
    assert run_render(str(STAGING), str(tmp_path / "a")).returncode == 1
    assert run_render().returncode == 2


def host_from(tmp_path: Path, content: str | None, key: str) -> subprocess.CompletedProcess[str]:
    """Funkcja host_from z prawdziwego deploy.sh, uruchomiona w katalogu z danym plikiem."""
    deploy = (STAGING / "deploy.sh").read_text(encoding="utf-8")
    start = deploy.index("host_from() {")
    end = deploy.index("\n}\n", start) + 3
    if content is not None:
        (tmp_path / "deploy-hosts.env").write_text(content, encoding="utf-8")
    return subprocess.run(  # noqa: S603  # funkcja z deploy.sh w repo
        [BASH, "-c", deploy[start:end] + f'host_from "{key}"'],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "value",
    ["api.goatcash.app", "beta-api.goatcash.app", "beta.goatcash.app", "a1.goatcash.app"],
)
def test_deploy_host_accepts_single_level_goatcash_names(tmp_path: Path, value: str) -> None:
    r = host_from(tmp_path, f"# x\nAPI_HOST=stary.goatcash.app\nAPI_HOST={value}\n", "API_HOST")
    assert r.returncode == 0, r.stdout
    assert r.stdout == value


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "API_HOST=\n",
        "API_HOST=api.staging.goatcash.app\n",
        "API_HOST=goatcash.app.evil.example\n",
        "API_HOST=-x.goatcash.app\n",
        "API_HOST=API.goatcash.app\n",
        "API_HOST=api.goatcash.app $(id)\n",
        "API_HOST=api.goatcash.app\nAPI_HOST=zly host\n",
        "WEB_HOST=app.goatcash.app\n",
    ],
)
def test_deploy_host_rejects_bad_values(tmp_path: Path, content: str | None) -> None:
    r = host_from(tmp_path, content, "API_HOST")
    assert r.returncode == 1
    assert "deploy-hosts.env" in r.stdout


def test_deploy_smoke_uses_hosts_from_file() -> None:
    deploy = (STAGING / "deploy.sh").read_text(encoding="utf-8")
    code = "\n".join(line for line in deploy.splitlines() if not line.lstrip().startswith("#"))
    assert "api.goatcash.app" not in code
    assert "app.goatcash.app" not in code
    assert '--resolve "${API_HOST}:${PORT}:127.0.0.1"' in code
    assert '--resolve "${WEB_HOST}:${PORT}:127.0.0.1"' in code
    assert 'API_HOST="$(host_from API_HOST)" || exit 2' in code
    assert 'WEB_HOST="$(host_from WEB_HOST)" || exit 2' in code


def load_workflow() -> dict[str, object]:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    if True in data:
        data["on"] = data.pop(True)
    return cast(dict[str, object], data)


def deploy_job() -> dict[str, object]:
    jobs = cast(dict[str, dict[str, object]], load_workflow()["jobs"])
    assert list(jobs) == ["deploy"]
    return jobs["deploy"]


def steps() -> list[dict[str, object]]:
    return cast(list[dict[str, object]], deploy_job()["steps"])


def step_index(fragment: str) -> int:
    found = [i for i, s in enumerate(steps()) if fragment in yaml.safe_dump(s, allow_unicode=True)]
    assert len(found) >= 1, fragment
    return found[0]


def test_workflow_manual_only_without_inputs() -> None:
    wf = load_workflow()
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    concurrency = cast(dict[str, object], wf["concurrency"])
    assert concurrency == {"group": "production-server", "cancel-in-progress": False}


def test_workflow_job_in_production_environment() -> None:
    job = deploy_job()
    assert job["name"] == "deploy"
    assert job["environment"] == "production"
    assert job["permissions"] == {"contents": "read", "actions": "read", "id-token": "write"}
    assert "continue-on-error" not in job
    assert all("continue-on-error" not in s and "if" not in s for s in steps())


def test_workflow_uses_only_production_secrets() -> None:
    text = "\n".join(
        line
        for line in WORKFLOW.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    assert "STAGING_" not in text
    assert "SOPS_AGE_KEY" not in text
    assert "GOATCASH_AGE_KEY" not in text
    assert "staging.enc.yaml" not in text
    assert "goatcash-staging" not in text
    assert "secrets.PRODUCTION_SSH_KEY" in text
    assert "tag:goatcash-ci-production" in text
    assert "ping: goatcash-production" in text


def test_workflow_checks_branch_and_existence_before_any_secret() -> None:
    first_secret = min(
        i for i, s in enumerate(steps()) if "secrets." in yaml.safe_dump(s, allow_unicode=True)
    )
    assert step_index("refs/heads/main") < first_secret
    assert step_index("infra/ansible/inventory/production.yml") < first_secret
    assert step_index("wait-for-ci.sh") < first_secret
    assert step_index("deploy-staging.yml/runs?head_sha=$GITHUB_SHA&status=success") < first_secret
    assert step_index("cosign verify") < first_secret
    assert step_index("render.py") < first_secret


def test_workflow_deploys_verified_image_of_this_commit() -> None:
    runs = "\n".join(str(s.get("run", "")) for s in steps())
    assert './scripts/ci/wait-for-ci.sh "$GITHUB_SHA"' in runs
    assert ".github/workflows/ci.yml@refs/heads/main" in runs
    assert "--certificate-oidc-issuer https://token.actions.githubusercontent.com" in runs
    assert "for service in platform web" in runs
    assert "printf 'sha-%s\\n' \"$GITHUB_SHA\"" in runs
    assert 'deploy.sh "$tag"' in runs
    assert 'render.py infra/compose/staging "$RUNNER_TEMP/compose"' in runs
    # Na serwer idzie katalog z render.py, nie surowy staging.
    assert '"$RUNNER_TEMP/compose/" goatcash-production:/srv/goatcash/compose/' in runs
    assert "infra/compose/staging/ goatcash-" not in runs


def test_workflow_internet_smoke_validates_hosts_and_rejects_foreign_script() -> None:
    runs = "\n".join(str(s.get("run", "")) for s in steps())
    assert '"$RUNNER_TEMP/compose/deploy-hosts.env" | tail -n 1' in runs
    assert "\\.goatcash\\.app$" in runs
    assert "cloudflareinsights" in runs
    assert "To nie jest porada inwestycyjna" in runs


def test_workflow_timeout_leaves_time_after_ci_wait() -> None:
    """Limit czekania na CI czytany ze skryptu (zmienia się na main, np. #538: 210 min)."""
    script = (ROOT / "scripts" / "ci" / "wait-for-ci.sh").read_text(encoding="utf-8")
    m = re.search(r"\$\{WAIT_MAX_SECONDS:-(\d+)\}", script)
    assert m, "brak domyślnego WAIT_MAX_SECONDS"
    wait_min = int(m.group(1)) / 60
    assert int(cast(int, deploy_job()["timeout-minutes"])) >= wait_min + 15


def test_sops_rule_for_production_has_own_key() -> None:
    rules = yaml.safe_load((ROOT / "infra" / "secrets" / ".sops.yaml").read_text(encoding="utf-8"))
    keys = {r["path_regex"]: r["age"] for r in rules["creation_rules"]}
    prod = keys[r"(^|/)production\.enc\.yaml$"]
    assert prod.startswith("age1")
    assert prod not in {v for k, v in keys.items() if "production" not in k}
