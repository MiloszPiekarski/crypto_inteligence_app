"""Workflow dowodu G3 (gates/G3.yaml, `evidence.workflows`): istnieją, job o nazwie z reguły
nie może przejść „na niby” (bez continue-on-error, bez wejść osłabiających sprawdzenie), sekrety
są tylko w środowiskach z właściwymi ograniczeniami. Plus sonda serwera i odczyt alertów."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import cast

import grimp
import pg_checksums
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"


def load_wf(name: str) -> dict[str, object]:
    data = yaml.safe_load((WF / name).read_text(encoding="utf-8"))
    # PyYAML czyta klucz `on` jako True.
    if True in data:
        data["on"] = data.pop(True)
    return cast(dict[str, object], data)


def evidence_rules() -> dict[str, dict[str, object]]:
    """Reguły `evidence.workflows` ze wszystkich bramek (G3, G4p, ...), klucz `G<nr>:<id>`."""
    rules: dict[str, dict[str, object]] = {}
    for path in sorted((ROOT / "gates").glob("G*.yaml")):
        gate = yaml.safe_load(path.read_text(encoding="utf-8"))
        evidence = cast(dict[str, object], gate.get("evidence") or {})
        workflows = cast(dict[str, dict[str, object]], evidence.get("workflows") or {})
        for key, rule in workflows.items():
            rules[f"{path.stem}:{key}"] = rule
    return rules


def test_evidence_rules_cover_g3_and_g4p() -> None:
    assert {
        "G3:deploy",
        "G3:restore-test",
        "G4p:data-report",
        "G10p:llm-eval",
        "G20a:stream-report",
        "G20b:lab-report",
        "G20c:brain-frozen",
        "G21a:brain-regime",
        "G21a:brain-crash",
    } <= set(evidence_rules())


MEASURED = ("brain-regime", "brain-crash")


@pytest.mark.parametrize("name", MEASURED)
def test_measurement_proves_the_code_of_its_own_commit(name: str) -> None:
    """Recenzja G21a, uwaga 2: dowód wskazuje commit, a pomiar liczy obraz z serwera."""
    job = job_by_name(load_wf(f"{name}.yml"), "report")
    runs = [str(s.get("run", "")) for s in cast(list[dict[str, object]], job["steps"])]
    check = next(i for i, r in enumerate(runs) if "scripts/ci/measured-code.sh" in r)
    (measure,) = [i for i, r in enumerate(runs) if "docker run" in r]
    assert check < measure
    assert '"tag=$TAG;"' in runs[measure]
    assert "goatcash-platform:$tag" in runs[measure]
    assert ".image-tag" not in runs[measure]  # sprawdzony i zmierzony obraz to ten sam
    assert "set -o pipefail" in runs[measure]


def test_measured_code_covers_every_module_the_measurements_use(tmp_path: Path) -> None:
    script = ROOT / "scripts/ci/measured-code.sh"
    found = re.search(r"^modules=\((.+)\)$", script.read_text(encoding="utf-8"), re.M)
    assert found is not None
    graph = grimp.build_graph("goatcash")
    used: set[str] = {"brain"}
    for module in ("regime_cli", "crash", "crash_live"):
        needed = graph.find_upstream_modules(f"goatcash.brain._impl.{module}")
        used |= {m.split(".")[1] for m in needed if "." in m}
    assert used <= set(found.group(1).split())

    who = {f"GIT_{r}_{k}": "t" for r in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, **who}
        return subprocess.run(  # noqa: S603 (stałe polecenia testu)
            args, cwd=tmp_path, env=env, capture_output=True, text=True, check=False
        )

    def commit(path: str) -> str:
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(path, encoding="utf-8")
        assert run("git", "add", "-A").returncode == 0
        assert run("git", "-c", "commit.gpgsign=false", "commit", "-qm", path).returncode == 0
        return run("git", "rev-parse", "HEAD").stdout.strip()

    def same(tag: str, sha: str) -> bool:
        return run(str(script), tag, sha).returncode == 0

    run("git", "init", "-q")
    first = commit("services/platform/src/goatcash/brain/a.py")
    docs = commit("docs/a.md")
    code = commit("services/platform/src/goatcash/bot_core/a.py")
    assert same(f"sha-{first}", first)
    assert same(f"sha-{first}", docs)
    assert not same(f"sha-{first}", code)
    libraries = commit("uv.lock")
    assert not same(f"sha-{code}", libraries)
    assert same(f"sha-{libraries}", commit("README.md"))
    for bad in ("", first, "sha-" + "0" * 40, f"sha-{first}\nTAG=x", "sha-;id"):
        assert not same(bad, first)


def job_by_name(wf: dict[str, object], name: str) -> dict[str, object]:
    jobs = cast(dict[str, dict[str, object]], wf["jobs"])
    found = [j for j in jobs.values() if j.get("name") == name]
    assert len(found) == 1, f"dokładnie jeden job o nazwie {name}"
    return found[0]


@pytest.mark.parametrize("key", sorted(evidence_rules()))
def test_evidence_workflow_cannot_pass_by_accident(key: str) -> None:
    rule = evidence_rules()[key]
    wf = load_wf(Path(str(rule["workflow"])).name)
    job = job_by_name(wf, str(rule["job"]))
    assert "continue-on-error" not in job
    steps = cast(list[dict[str, object]], job["steps"])
    assert all("continue-on-error" not in s for s in steps)
    # Każdy krok z `if` to tylko sprzątanie (always), nie pomijanie sprawdzeń.
    assert all(s.get("if") in (None, "always()") for s in steps)
    triggers = cast(dict[str, object], wf["on"])
    assert set(triggers) <= set(cast(list[str], rule["events"]))
    dispatch = triggers.get("workflow_dispatch")
    inputs = cast(dict[str, object], dispatch).get("inputs") if isinstance(dispatch, dict) else None
    assert not inputs, "bez wejść ręcznych"
    assert wf["permissions"] == {}, "uprawnienia tylko na poziomie joba"


def test_deploy_waits_for_ci_and_verifies_signature() -> None:
    wf = load_wf("deploy-staging.yml")
    job = job_by_name(wf, "deploy")
    assert job["environment"] == "staging"
    assert cast(dict[str, object], wf["concurrency"])["cancel-in-progress"] is False
    runs = "\n".join(str(s.get("run", "")) for s in cast(list[dict[str, object]], job["steps"]))
    assert "wait-for-ci.sh" in runs
    assert "cosign verify" in runs
    assert ".github/workflows/ci.yml@refs/heads/main" in runs
    assert "--certificate-oidc-issuer https://token.actions.githubusercontent.com" in runs
    assert "printf 'sha-%s\\n' \"$GITHUB_SHA\"" in runs
    assert 'deploy.sh "$tag"' in runs


def test_deploy_wait_for_ci_leaves_time_for_deploy_and_rollback() -> None:
    """Oczekiwanie na CI + 10 min na wdrożenie z rollbackiem mieści się w limicie joba; limit
    oczekiwania ≥ 70 min, bo CI na main trwało 45 min 45 s przy kolejce macOS (#233), a od
    14.12.2026 do 67 min przy limicie G1 60 min (#317), a z bramkami G19 76 min (#332)."""
    script = (ROOT / "scripts" / "ci" / "wait-for-ci.sh").read_text(encoding="utf-8")
    m = re.search(r"\$\{WAIT_MAX_SECONDS:-(\d+)\}", script)
    assert m, "brak domyślnego WAIT_MAX_SECONDS"
    wait_min = int(m.group(1)) / 60
    job = job_by_name(load_wf("deploy-staging.yml"), "deploy")
    timeout = int(cast(int, job["timeout-minutes"]))
    assert wait_min >= 110, wait_min
    assert wait_min + 10 <= timeout, (wait_min, timeout)


def test_deploy_has_no_g20a_window_after_measurement_week() -> None:
    """Tydzień pomiaru G20a skończył się 24.12.2026 16:00 UTC (dowód G20a, #516); krok okna
    restartu :10–:54 był od tej chwili pusty i został usunięty (koordynacja.md, „CI
    i wdrożenie”). Następne okna bez wdrożeń: zamrożenie scaleń i strażnik rozmowy 01."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("deploy-staging.yml"), "deploy")["steps"]
    )
    names = [str(s.get("name", "")) for s in steps]
    assert not any("G20a" in n for n in names), names
    assert "wdrożenie (migracje, test dymny, automatyczny rollback)" in names


def test_gate_next_runs_only_on_ubuntu_on_main_push() -> None:
    """Bramki w toku na `main` tylko na ubuntu (25.12.2026, koordynacja.md, „CI i wdrożenie”):
    11 jobów `gate-next` na macOS zajmowało 5 runnerów konta przed wymaganą grupą „panel”
    `gate-macos` i wdrożenie poddawało się po 120 min. Dowód bramki i tak bierze job ubuntu
    (gate_pass, verify_ci); w PR z etykietą `macos` lista systemów zostaje z `zmiany`."""
    job = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])["gate-next"]
    matrix = cast(dict[str, object], cast(dict[str, object], job["strategy"])["matrix"])
    os_expr = str(matrix["os"])
    assert "github.event_name == 'push'" in os_expr, os_expr
    assert """fromJSON('["ubuntu-latest"]')""" in os_expr, os_expr
    assert "fromJSON(needs.zmiany.outputs.systemy)" in os_expr, os_expr
    # Wymagane bramki na macOS (`gate-macos`) bez zmian: na `main` biegną zawsze.
    macos = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])["gate-macos"]
    assert macos["if"] == "contains(needs.zmiany.outputs.systemy, 'macos-15')"


def test_ci_signs_images_by_digest_on_main_only() -> None:
    job = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])["images"]
    assert cast(dict[str, str], job["permissions"])["id-token"] == "write"
    steps = cast(list[dict[str, object]], job["steps"])
    sign = [s for s in steps if "cosign sign" in str(s.get("run", ""))]
    assert len(sign) == 1
    assert sign[0]["if"] == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert "@${DIGEST}" in str(sign[0]["run"])


@pytest.mark.parametrize("name", ["restore-test.yml", "external-scan.yml"])
def test_scheduled_workflows_use_only_probe_key(name: str) -> None:
    """Harmonogram = środowisko bez recenzenta, więc bez klucza wdrożeń i bez klucza age."""
    text = (WF / name).read_text(encoding="utf-8")
    job = next(iter(cast(dict[str, dict[str, object]], load_wf(name)["jobs"]).values()))
    assert job["environment"] == "staging-readonly"
    assert "STAGING_SSH_KEY" not in text
    assert "SOPS_AGE_KEY" not in text
    assert "STAGING_PROBE_SSH_KEY" in text


def test_secrets_only_in_job_with_environment() -> None:
    for path in WF.glob("*.yml"):
        wf = load_wf(path.name)
        for job_id, job in cast(dict[str, dict[str, object]], wf["jobs"]).items():
            uses_secret = "secrets." in yaml.safe_dump(job).replace("secrets.GITHUB_TOKEN", "")
            if uses_secret and path.name != "ci.yml":
                assert "environment" in job, f"{path.name}:{job_id} sekrety bez środowiska"


def load_script(path: Path) -> ModuleType:
    loader = importlib.machinery.SourceFileLoader(path.name.replace("-", "_"), str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


PROBE = ROOT / "infra" / "ansible" / "roles" / "base" / "files" / "goatcash-probe"


def test_probe_uses_same_sql_as_pg_checksums() -> None:
    probe = load_script(PROBE)
    assert probe.TABLES == pg_checksums.TABLES
    assert probe.ROW_SUM == pg_checksums.ROW_SUM


@pytest.mark.parametrize("cmd", ["", "bash", "restore-point; id", "lynis && id", "LYNIS"])
def test_probe_rejects_other_commands(
    cmd: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    probe = load_script(PROBE)
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", cmd)

    def no_run(*_a: object, **_k: object) -> None:
        pytest.fail("uruchomiono")

    monkeypatch.setattr(probe.subprocess, "run", no_run)
    assert probe.main() == 2
    assert "niedozwolone" in capsys.readouterr().err


def test_alert_reader_counts_only_active() -> None:
    wfa = load_script(ROOT / "scripts" / "ci" / "wait-for-alerts.py")
    body = json.dumps(
        [
            {"labels": {"alertname": "A"}, "status": {"state": "active"}},
            {"labels": {"alertname": "B"}, "status": {"state": "suppressed"}},
        ]
    )
    assert wfa.active_names(body) == {"A"}


def test_container_logs_reach_collector_without_root_or_docker_secrets() -> None:
    """#139: kolektor OTel jako root montował katalog kontenerów Dockera, a w nim
    `config.v2.json` z sekretami w `Env`. Teraz każda usługa loguje sterownikiem `fluentd`
    (asynchronicznie, tylko na pętlę zwrotną serwera), kolektor przyjmuje logi odbiornikiem
    `fluentforward`, działa jako użytkownik obrazu i nie montuje nic poza swoją konfiguracją;
    sam loguje lokalnie (`json-file`), nie przez siebie."""
    raw = (ROOT / "infra/compose/staging/compose.yaml").read_text(encoding="utf-8")
    compose = yaml.safe_load(raw)
    logging = compose["x-logging"]
    assert logging["driver"] == "fluentd"
    assert logging["options"]["fluentd-address"].startswith("tcp://127.0.0.1:")
    assert logging["options"]["fluentd-async"] == "true"
    # bez `env`, `labels`, `env-regex`, `labels-regex`: te opcje dopisują zmienne środowiska
    # i etykiety kontenera (sekrety) do każdego rekordu logu (recenzja #139, F4)
    assert set(logging["options"]) == {
        "fluentd-address",
        "fluentd-async",
        "fluentd-buffer-limit",
        "fluentd-sub-second-precision",
        "tag",
    }
    # bufor ograniczony (domyślnie ponad milion zdarzeń na kontener w pamięci dockerd; F2)
    assert 0 < int(logging["options"]["fluentd-buffer-limit"]) <= 65536
    services = compose["services"]
    for name, svc in services.items():
        expected = compose["x-logging-local"] if name == "otel-collector" else logging
        assert svc.get("logging") == expected, name
    otel = services["otel-collector"]
    assert "user" not in otel  # użytkownik obrazu, nie root
    assert otel["cap_drop"] == ["ALL"]
    assert otel["read_only"] is True
    assert "no-new-privileges:true" in otel["security_opt"]
    assert otel["volumes"] == ["./otel/collector.yaml:/etc/otelcol/collector.yaml:ro"]
    (port,) = otel["ports"]
    assert port.startswith("127.0.0.1:")
    assert port.endswith(":24224")
    assert "docker/containers" not in raw.split("otel-collector:")[1].split("node-exporter:")[0]
    config = yaml.safe_load((ROOT / "infra/compose/staging/otel/collector.yaml").read_text("utf-8"))
    assert config["receivers"]["fluentforward"]["endpoint"] == "0.0.0.0:24224"
    assert not any(r.startswith("filelog") for r in config["receivers"])
    assert config["service"]["pipelines"]["logs"]["receivers"] == ["fluentforward", "otlp"]


def test_marketdata_probe_is_manual_fixed_and_leaves_nothing() -> None:
    """Sonda E4: tylko ręcznie, bez wejść, środowisko staging (main), stałe polecenie zdalne
    z jednorazowym kontenerem (`--rm`), bez klucza age i bez dostępu do bazy."""
    text = (WF / "marketdata-probe.yml").read_text(encoding="utf-8")
    wf = load_wf("marketdata-probe.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "probe")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    runs = "\n".join(str(s.get("run", "")) for s in cast(list[dict[str, object]], job["steps"]))
    assert "docker run --rm" in runs
    assert "goatcash.marketdata probe --record bybit" in runs
    assert "${{" not in runs  # żadnych wyrażeń w poleceniach (wstrzyknięcie)
    for forbidden in ("SOPS_AGE_KEY", "psql", "compose exec", "deploy.sh", "rsync"):
        assert forbidden not in text


def test_stream_record_is_manual_fixed_and_leaves_nothing() -> None:
    """Kasety WebSocket (E20a, krok M1): jak sonda E4, tylko ręcznie, bez wejść, środowisko
    staging, stałe polecenie zdalne z jednorazowym kontenerem, klucz usuwany na końcu."""
    text = (WF / "stream-record.yml").read_text(encoding="utf-8")
    wf = load_wf("stream-record.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "record")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for flag in (
        "--rm",
        "--memory 512m",
        "--cpus 1",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--read-only",
    ):
        assert flag in runs
    assert "goatcash.stream record --seconds 60 --pairs 2 --out -" in runs
    # klucz tylko przez `env` kroku, nigdy w treści polecenia
    key_steps = [s for s in steps if "STAGING_SSH_KEY" in yaml.safe_dump(s)]
    assert len(key_steps) == 1
    assert key_steps[0]["env"] == {"SSH_KEY": "${{ secrets.STAGING_SSH_KEY }}"}
    assert "secrets." not in str(key_steps[0]["run"])
    assert "${{" not in runs  # żadnych wyrażeń w poleceniach (wstrzyknięcie)
    cleanup = steps[-1]
    assert cleanup.get("if") == "always()"
    assert "rm -f ~/.ssh/id_ed25519" in str(cleanup.get("run"))
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "compose exec",
        "deploy.sh",
        "rsync",
        "upload-artifact",
    ):
        assert forbidden not in text


def test_data_report_is_manual_readonly_and_fails_on_criteria() -> None:
    """Dowód G4p: tylko ręcznie, bez wejść, raport w kontenerze ingest (sesja tylko do
    odczytu w kodzie), kod raportu przechodzi przez pipefail, bez zmian na serwerze."""
    text = (WF / "data-report.yml").read_text(encoding="utf-8")
    wf = load_wf("data-report.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    job = job_by_name(wf, "data-report")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    report = next(str(s["run"]) for s in steps if "marketdata report" in str(s.get("run", "")))
    assert "set -o pipefail" in report
    assert "docker compose exec -T ingest python -m goatcash.marketdata report" in report
    assert "${{" not in report
    for forbidden in ("SOPS_AGE_KEY", "psql", "deploy.sh", "rsync", "docker compose up", "restart"):
        assert forbidden not in text


def test_ml_report_exports_readonly_and_trains_without_secrets() -> None:
    """Dowód G8p (E8): tylko ręcznie, bez wejść; job `dane` (staging, sekrety) tylko eksportuje
    świece stałym poleceniem w jednorazowym kontenerze worker (konto goatcash_worker, sesja
    tylko do odczytu w kodzie; nie goatcash_readonly, jak raport E7), a job `ml-report`
    (trening, raport) działa bez sekretów, bez środowiska i bez uprawnień."""
    text = (WF / "ml-report.yml").read_text(encoding="utf-8")
    wf = load_wf("ml-report.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    dane = job_by_name(wf, "dane")
    assert dane["environment"] == "staging"
    assert dane["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], dane["steps"])
    export = next(str(s["run"]) for s in steps if "export-candles" in str(s.get("run", "")))
    assert "set -o pipefail" in export
    assert (
        "docker compose run --rm --no-deps -T worker python -m goatcash.ml export-candles"
        " --until today --out -" in export
    )
    assert "${{" not in export
    assert "readonly" not in export
    train = job_by_name(wf, "ml-report")
    assert train["needs"] == "dane"
    assert "environment" not in train
    assert train["permissions"] == {}
    train_text = yaml.safe_dump(train)
    assert "secrets." not in train_text
    checkout = next(
        s for s in cast(list[dict[str, object]], train["steps"]) if "checkout" in str(s.get("uses"))
    )
    assert cast(dict[str, object], checkout["with"])["persist-credentials"] is False
    runs = "\n".join(str(s.get("run", "")) for s in cast(list[dict[str, object]], train["steps"]))
    assert "python -m goatcash.ml train" in runs
    assert "--compare-e7" in runs  # raport względem agentów E7 i punktów odniesienia (G8p)
    assert "set -o pipefail" in runs
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "rsync",
        "docker compose up",
        "restart",
        "exec -T",
        "install-model",
    ):
        assert forbidden not in text


def test_agents_report_is_manual_readonly_one_off_and_fails_on_criteria() -> None:
    """Dowód G7p: tylko ręcznie, bez wejść, środowisko staging, raport w jednorazowym
    kontenerze usługi worker (konto goatcash_worker, sesja tylko do odczytu w kodzie; nie
    goatcash_readonly), kod raportu przez pipefail, bez zmian na serwerze."""
    text = (WF / "agents-report.yml").read_text(encoding="utf-8")
    wf = load_wf("agents-report.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "agents-report")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    report = next(str(s["run"]) for s in steps if "goatcash.agents report" in str(s.get("run", "")))
    assert "set -o pipefail" in report
    assert "docker compose run --rm --no-deps -T worker python -m goatcash.agents report" in report
    assert "${{" not in report
    assert "readonly" not in report
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "rsync",
        "docker compose up",
        "restart",
        "exec -T",
    ):
        assert forbidden not in text


def test_ml_horizons_is_manual_and_trains_off_server() -> None:
    """Dowód G8 (E8-1): tylko ręcznie, sekrety tylko w jobie `dane` (eksport tylko do odczytu
    w jednorazowym kontenerze), trening 4h i 7d na runnerze bez uprawnień i bez sekretów,
    horyzont z macierzy przez zmienną środowiska (bez wstawiania wyrażeń w polecenie)."""
    text = (WF / "ml-horizons.yml").read_text(encoding="utf-8")
    wf = load_wf("ml-horizons.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    dane = job_by_name(wf, "dane")
    assert dane["environment"] == "staging"
    for horizon in ("4h", "7d"):
        train = job_by_name(wf, f"ml-horizon-{horizon}")
        assert train["permissions"] == {}
        assert "environment" not in train
        assert "secrets." not in str(train)
        steps = cast(list[dict[str, object]], train["steps"])
        step = next(s for s in steps if "goatcash.ml train" in str(s.get("run", "")))
        run = str(step["run"])
        assert '--horizon "$HORIZON"' in run
        assert cast(dict[str, str], step["env"])["HORIZON"] == horizon
        assert "${{" not in run
        assert "set -o pipefail" in run
    for forbidden in ("SOPS_AGE_KEY", "psql", "deploy.sh", "docker compose up", "restart"):
        assert forbidden not in text


def test_agents_continuity_is_manual_readonly_one_off() -> None:
    """Dowód G7 (14 dni bez luk): tylko ręcznie, bez wejść, środowisko staging, raport
    w jednorazowym kontenerze usługi worker (konto goatcash_worker, sesja tylko do odczytu),
    kod raportu przez pipefail, bez zmian na serwerze."""
    text = (WF / "agents-continuity.yml").read_text(encoding="utf-8")
    wf = load_wf("agents-continuity.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "agents-continuity")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    run = next(
        str(s["run"]) for s in steps if "goatcash.agents continuity" in str(s.get("run", ""))
    )
    assert "set -o pipefail" in run
    assert "docker compose run --rm --no-deps -T worker python -m goatcash.agents continuity" in run
    assert "${{" not in run
    assert "readonly" not in run
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "rsync",
        "docker compose up",
        "restart",
        "exec -T",
    ):
        assert forbidden not in text


def test_tool_downloads_outlast_a_short_outage() -> None:
    """28.12.2026: trzy ponowienia co 3 s dwa razy nie przeczekały awarii GitHuba (przebiegi
    52274568424 i 52313578863). Stały odstęp wyłącza rosnące przerwy curl."""
    text = (ROOT / "scripts/ci/install-tools.sh").read_text(encoding="utf-8")
    assert "curl -sSfL --retry 6 --retry-all-errors -o" in text
    assert "--retry-delay " not in text


def test_staging_logs_is_manual_and_readonly() -> None:
    """Diagnoza narracji (08.12.2026): tylko ręcznie, bez wejść, środowisko staging, stałe
    polecenie zdalne `docker compose logs` z filtrem; nic nie zmienia na serwerze."""
    text = (WF / "staging-logs.yml").read_text(encoding="utf-8")
    wf = load_wf("staging-logs.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "staging-logs")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    remote = next(str(s["run"]) for s in steps if "docker compose logs" in str(s.get("run", "")))
    assert "${{" not in remote
    # compose bez tagu obrazu kończy się błędem; błąd nie może zniknąć w filtrze grep
    # (pierwszy przebieg 48066969897: zielony z pustym wynikiem)
    assert 'GOATCASH_IMAGE_TAG="$(cat .image-tag)" docker compose logs' in remote
    assert "2>&1 |" not in remote
    assert 'exit "$s"' in remote
    assert "set -o pipefail" in remote
    assert "(Error|Exception|Timeout|Canceled): " in remote  # linia wyjątku poza kontekstem -A12
    # E20a (M1): zbieranie danych; ten sam wzorzec błędu compose co dla worker i api
    assert (
        "docker compose logs --no-color --since 24h stream stream-history stream-compact" in remote
    )
    assert "compact_day" in remote
    # osobne okno na usługę: history_month po restarcie nie wypycha stream-compact
    # (przebieg 50221412981, 18.12.2026)
    assert "for u in stream stream-history stream-compact; do" in remote
    assert 'grep -E "^$u-[0-9]+ +[|] " "$g"' in remote
    assert "tail -n 160" not in remote
    # derywaty (M45) i likwidacje REST (M50) w oknie stream-history; history_month osobno
    for event in ("derivs_pass", "liq_rest_poll", "news_poll"):
        assert event in remote
    assert 'grep "history_month" | tail -n 12' in remote
    assert remote.count('exit "$s"') == 5
    # 5xx api według kodu i ścieżki oraz przyczyna 503 (beta10, 28.12.2026); tylko z pliku
    # logów worker i api, przed jego usunięciem
    five = remote.index("odpowiedzi 5xx (24 h)")
    assert remote.index('docker compose logs --no-color --since 24h worker api > "$f"') < five
    assert five < remote.index('rm -f "$f"; g=')
    assert 'baza niedostępna: " "$f" | tail -n 40' in remote
    # start procesów uvicorna: dowód liczby procesów api (`WEB_CONCURRENCY`, #572; prośba 09)
    assert "Started server process|Started parent process|Uvicorn running on" in remote
    assert remote.index("start procesów uvicorna") < remote.index('rm -f "$f"; g=')
    assert "#/{id}#g" in remote
    # Mózg AI (ADR-0014 BA-17): profil, bez którego compose nie widzi usługi
    assert "docker compose --profile brain logs --no-color --since 24h brain brain-news;" in remote
    # cykl z nową pozycją jest raz na godziny, a okno 30 cykli to pół godziny: rano 28.12.2026
    # biurko miało pełny limit pozycji i w logach nie było widać, kiedy powstały
    assert 'grep "mózg: wpis" "$b" | grep -v ", zgody 0," | tail -n 40' in remote
    # analityk newsów osobno, żeby jego linie nie wypchnęły zdarzeń mózgu
    assert 'grep -E "^brain-news" "$b" | tail -n 40' in remote
    # alert pg_up/redis_up = 0: stan kontenerów i błędy eksporterów, nadal tylko odczyt
    assert "docker compose ps --all" in remote
    assert "postgres-exporter valkey-exporter otel-collector" in remote
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "rsync",
        "docker compose up",
        "docker compose run",
        "restart",
        "exec",
        "readonly",
    ):
        assert forbidden not in text


def test_staging_admin_is_manual_fixed_and_keeps_email_out_of_logs() -> None:
    """Sprawy właściciela bez Tailscale na jego komputerze (rozmowa 02, 19.12.2026): tylko
    ręcznie, środowisko staging, wybór akcji z listy, polecenia zdalne stałe; adres konta tylko
    z sekretu środowiska i tylko przez stdin (repo publiczne), rola z listy; odczyt uprawnień
    plików bez treści i bez sieci. SQL na Postgresie: test_staging_admin_db.py."""
    text = (WF / "staging-admin.yml").read_text(encoding="utf-8")
    wf = load_wf("staging-admin.yml")
    on = cast(dict[str, dict[str, dict[str, dict[str, object]]]], wf["on"])
    assert set(on) == {"workflow_dispatch"}
    assert on["workflow_dispatch"]["inputs"] == {
        "akcja": {
            "description": "co zrobić na serwerze staging",
            "type": "choice",
            "options": [
                "uprawnienia-logow",
                "nadaj-admina",
                "odbierz-admina",
                "top-zapytan",
                "reset-statystyk-zapytan",
                "procesy-api",
                "zadania-bazy",
            ],
            "default": "uprawnienia-logow",
        }
    }
    assert wf["permissions"] == {}
    job = job_by_name(wf, "staging-admin")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    by_name = {str(s.get("name")): s for s in steps}
    # adres tylko z sekretu, tylko w env kroku roli; wejście akcji tylko przez env i `if`
    assert text.count("secrets.STAGING_ADMIN_EMAIL") == 1
    rola = by_name["rola konta właściciela"]
    assert rola["env"] == {
        "AKCJA": "${{ inputs.akcja }}",
        "EMAIL": "${{ secrets.STAGING_ADMIN_EMAIL }}",
    }
    for step in steps:
        assert "${{" not in str(step.get("run", "")), step.get("name")
    run = str(rola["run"])
    assert 'nadaj-admina) rola="admin" ;;' in run
    assert 'odbierz-admina) rola="user" ;;' in run
    assert 'printf \'%s\\n%s\\n\' "$rola" "$EMAIL"' in run  # stdin, nie argument ssh
    assert 'echo "$EMAIL' not in run
    assert "set -x" not in text
    assert 'case "$r" in admin|user) ;;' in run  # serwer też sprawdza rolę
    assert '-v rola="$r" -v email="$e" -f -' in run
    assert "lower(:'email')" in run
    assert "\\if :ok" in run
    assert "ROLLBACK;" in run
    assert 'grep -qx "zatwierdzone"' in run
    logi = str(by_name["uprawnienia plików logów kontenerów (#139)"]["run"])
    assert "docker run --rm --network none --user 0:0" in logi
    assert '! grep -q "cannot statx"' in logi
    assert "/srv/goatcash/docker/containers:/c:ro" in logi
    assert 'stat -c "%a %u:%g %n"' in logi
    for forbidden in ("cat /c", "head /c", "jq", "grep -r", "SOPS_AGE_KEY", "deploy.sh", "rsync"):
        assert forbidden not in text


def test_staging_admin_query_stats_fixed_sql_least_privilege() -> None:
    """Statystyki zapytań do powtórki beta10 (E15, decyzja rozmowy 01 z 25.12.2026): akcja tylko
    z listy, tryb przez stdin i sprawdzony na serwerze, stały SQL bez wejścia workflow; odczyt
    i reset jako rola bez logowania z `pg_read_all_stats`; tylko DML, literały zamaskowane.
    SQL na Postgresie: test_staging_admin_db.py."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("staging-admin.yml"), "staging-admin")["steps"]
    )
    step = next(s for s in steps if s.get("name") == "statystyki zapytań (pg_stat_statements)")
    assert (
        step["if"] == "inputs.akcja == 'top-zapytan' || inputs.akcja == 'reset-statystyk-zapytan'"
    )
    assert step["env"] == {"AKCJA": "${{ inputs.akcja }}"}
    run = str(step["run"])
    assert 'top-zapytan) tryb="top" ;;' in run
    assert 'reset-statystyk-zapytan) tryb="reset" ;;' in run
    assert "printf '%s\\n' \"$tryb\"" in run  # stdin, nie argument ssh
    assert 'case "$t" in top|reset) ;;' in run  # serwer też sprawdza tryb
    assert '-v tryb="$t" -f -' in run
    assert "CREATE ROLE goatcash_stats NOLOGIN;" in run
    assert "GRANT pg_read_all_stats TO goatcash_stats;" in run
    role_at = run.index("SET ROLE goatcash_stats;")
    assert role_at < run.index("FROM goatcash_stats.pg_stat_statements s")
    assert role_at < run.index("goatcash_stats.pg_stat_statements_reset()")
    assert "RESET ROLE" not in run  # po SET ROLE bez powrotu do superużytkownika (D5)
    # rozszerzenie poza `public`, bez praw PUBLIC (recenzja K1), search_path bez public (D4)
    assert "CREATE EXTENSION IF NOT EXISTS pg_stat_statements SCHEMA goatcash_stats;" in run
    assert "REVOKE ALL ON SCHEMA goatcash_stats FROM PUBLIC;" in run
    assert "SET search_path = pg_catalog;" in run
    assert "| tr '`' \"'\" |" in run  # bez ``` w Summary (D6)
    assert "LIMIT 20;" in run
    assert "(select|insert|update|delete|with)" in run
    assert "'/\\*.*?\\*/|--[^\\n]*'" in run  # komentarze usunięte (D1)
    assert r"'\m[Ee]''(?:[^''\\]|\\.|'''')*''', '''?'''" in run  # E'…' osobno (N1)
    assert r"'''(?:[^'']|'''')*''', '''?'''" in run  # '…' bez ucieczek (D2, N1)
    assert "GRANTED BY %I CASCADE" in run  # nadania od każdego nadającego (N3)
    assert "zostało członkostwo poza pg_read_all_stats" in run
    for forbidden in ("SUPERUSER;", "GRANT ALL", "pg_read_all_data", "pg_write", "secrets."):
        assert forbidden not in run


def test_staging_admin_api_processes_read_only_fixed() -> None:
    """Dowód liczby procesów api i przyczyny 503 backtestów (E15, uwaga 01 z 30.12.2026): akcja
    tylko z listy, bez wejścia w poleceniu zdalnym, tylko odczyt (`docker compose top`, logi,
    `pg_stat_activity` jako `pg_monitor` bez tekstu zapytań i adresów).
    SQL na Postgresie: test_staging_admin_db.py."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("staging-admin.yml"), "staging-admin")["steps"]
    )
    step = next(
        s for s in steps if s.get("name") == "procesy api, połączenia według roli i 503 backtestów"
    )
    assert step["if"] == "inputs.akcja == 'procesy-api'"
    assert "env" not in step  # nic z wejścia workflow
    run = str(step["run"])
    assert 'GOATCASH_IMAGE_TAG="$t" docker compose top api' in run
    assert "docker compose exec -T postgres psql -X -q -U postgres -d postgres -f -" in run
    assert "logs --no-color --timestamps --since 24h api" in run
    assert '"POST /v1/backtests[^\\"]*\\" 503 ' in run
    assert "backtest .* przekroczył limit" in run
    assert "SET ROLE pg_monitor;" in run
    assert run.index("SET ROLE pg_monitor;") < run.index("FROM pg_stat_activity")
    assert "SET search_path = pg_catalog;" in run
    assert "backend_type = 'client backend'" in run
    assert 'grep -q "== koniec procesy-api"' in run
    for forbidden in (
        "query",
        "client_addr",
        "pg_terminate",
        "pg_cancel",
        "ALTER",
        "GRANT",
        "CREATE",
        "DROP",
        "docker compose restart",
        "docker compose up",
        "docker compose stop",
        "secrets.",
        "set -x",
    ):
        assert forbidden not in run, forbidden


def test_staging_admin_db_jobs_read_only_fixed() -> None:
    """Zadania TimescaleDB i log postgresa po północy UTC (E15, soak 3 z 02.01.2027: porcje k6
    28 i 29 ponad progiem 00:07–01:08 UTC; decyzja rozmowy 01): akcja tylko z listy, bez wejścia
    w poleceniu zdalnym, tylko odczyt (`pg_monitor`, transakcja READ ONLY, `docker compose logs`),
    bez tekstu zapytań z logu i z literałami zamaskowanymi. SQL na Postgresie:
    test_staging_admin_db.py."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("staging-admin.yml"), "staging-admin")["steps"]
    )
    step = next(
        s for s in steps if s.get("name") == "zadania TimescaleDB i log postgresa po północy UTC"
    )
    assert step["if"] == "inputs.akcja == 'zadania-bazy'"
    assert "env" not in step  # nic z wejścia workflow
    run = str(step["run"])
    assert "docker compose exec -T postgres psql -X -q -U postgres -d postgres -f -" in run
    assert "logs --no-color --timestamps --since 24h postgres" in run
    assert "SET ROLE pg_monitor;" in run
    assert run.index("SET ROLE pg_monitor;") < run.index("BEGIN READ ONLY;")
    assert run.index("BEGIN READ ONLY;") < run.index("FROM timescaledb_information.jobs j")
    assert "SET search_path = pg_catalog;" in run
    assert "timescaledb_information.job_stats" in run
    # okno po północy UTC; tylko znane komunikaty (test filtra: ..._drops_passwords_...)
    assert "T(00:|01:0|01:1[0-4])" in run
    assert "znane komunikaty serwera" in run
    assert "| tr '`' \"'\" |" in run  # bez ``` w Summary
    assert 'grep -q "== koniec zadania-bazy"' in run
    for forbidden in (
        "pg_stat_activity",
        "query,",
        "client_addr",
        "pg_terminate",
        "pg_cancel",
        "alter_job",
        "run_job",
        "delete_job",
        "ALTER",
        "GRANT",
        "CREATE",
        "DROP",
        "docker compose restart",
        "docker compose up",
        "docker compose stop",
        "secrets.",
        "set -x",
    ):
        assert forbidden not in run, forbidden


def _postgres_log_filter() -> str:
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("staging-admin.yml"), "staging-admin")["steps"]
    )
    run = next(
        str(s["run"])
        for s in steps
        if s.get("name") == "zadania TimescaleDB i log postgresa po północy UTC"
    )
    start = run.index('grep -E "^[^|]*[|] [0-9]{4}')
    end = run.index('rm -f "$w";', start) + len('rm -f "$w";')
    return run[start:end]


SEKRET = "Tajne-Haslo-123"
LOG_WEJSCIE = [
    # linie bezpieczne z białej listy
    "LOG:  checkpoint complete: wrote 1234 buffers (7.5%)",
    'LOG:  automatic vacuum of table "postgres.public.candles_1m": index scans: 1',
    "ERROR:  canceling statement due to statement timeout",
    'LOG:  background worker "Compression Policy [1000]" (PID 77) exited with exit code 1',
    # hasła i tekst zapytań (uwaga rozmowy 01 z 02.01.2027): nic z tego nie może wyjść
    f"LOG:  statement: ALTER ROLE goatcash_api PASSWORD '{SEKRET}'",
    f"LOG:  statement: CREATE USER x WITH ENCRYPTED PASSWORD '{SEKRET}'",
    f'ERROR:  syntax error at or near "{SEKRET}" at character 30',
    f"STATEMENT:  ALTER ROLE x PASSWORD '{SEKRET}'",
    f"DETAIL:  Key (email)=({SEKRET}) already exists.",
    f"LOG:  duration: 12.3 ms  statement: SELECT '{SEKRET}'",
    # literał E'…\'…' (ucieczka z prostego wzorca apostrofów) w linii z białej listy
    f"LOG:  checkpoint starting: time E'ab\\'{SEKRET}'",
    f'LOG:  automatic analyze of table "t" $q${SEKRET}$q$',  # literał w dolarach
    f"LOG:  checkpoint complete: '{SEKRET}",  # literał bez zamknięcia (ucięta linia)
    f'FATAL:  password authentication failed for user "{SEKRET}"',
    f"LOG:  execute <unnamed>: SELECT {SEKRET}",
    f"    PASSWORD '{SEKRET}'",  # kontynuacja wielolinijkowego zapytania
    # linia z białej listy z hasłem bez apostrofów (np. komunikat rozszerzenia)
    f'LOG:  background worker "x" (PID 1) exited: password={SEKRET}',
]


def test_staging_admin_postgres_log_filter_drops_passwords_and_query_text(tmp_path: Path) -> None:
    """Log postgresa może nieść hasła (`PASSWORD '…'`, `ENCRYPTED PASSWORD`, cytaty w błędach
    składni; uwaga rozmowy 01 z 02.01.2027). Ten sam potok, który dostaje serwer, na liniach
    wejściowych z sekretem: przechodzą tylko znane komunikaty z okna 00:00–01:15 UTC, a sekret
    nie pojawia się w wyniku w żadnej postaci."""
    lines = [
        f"postgres-1  | 2027-01-02T00:{10 + i:02d}:00.0Z 2027-01-02 00:{10 + i:02d}:00 UTC "
        f"[{i}]: {msg}"
        for i, msg in enumerate(LOG_WEJSCIE)
    ]
    lines.append(
        "postgres-1  | 2027-01-02T02:00:00.0Z 2027-01-02 02:00:00 UTC [99]: "
        "LOG:  checkpoint complete: poza oknem"
    )
    log = tmp_path / "pg.log"
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    script = f'l="{log}"; w="$(mktemp)"; ' + _postgres_log_filter()
    out = subprocess.run(  # noqa: S603 (stała lista argumentów)
        ["bash", "-c", script],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for part in (SEKRET, "Tajne", "Haslo"):
        assert part not in out, out
    assert "checkpoint complete: wrote 1234 buffers" in out
    assert "automatic vacuum of table" in out
    assert "canceling statement due to statement timeout" in out
    assert "Compression Policy [1000]" in out
    assert "poza oknem" not in out
    # liczby według poziomu z całego okna (bez treści linii)
    assert re.search(r"^\s*[1-9]\d* ERROR: $", out, re.M), out
    assert re.search(r"^\s*[1-9]\d* LOG: $", out, re.M), out


def _staging_admin_role_run() -> str:
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("staging-admin.yml"), "staging-admin")["steps"]
    )
    return next(str(s["run"]) for s in steps if s.get("name") == "rola konta właściciela")


@pytest.mark.parametrize(
    ("email", "ok"),
    [
        ("wlasciciel@example.test", True),
        ("Jan.Kowalski+gc@sub.example.pl", True),
        # recenzja R1: druga linia trafiłaby do psql jako metapolecenie (\\! = powłoka)
        ("wlasciciel@example.test\n\\! echo WYKONANE", False),
        ("wlasciciel@example.test\r", False),
        ("\\! echo x@example.test", False),
        ("x'@example.test", False),
        ("x`id`@example.test", False),
        ("x$(id)@example.test", False),
        ("", False),
    ],
)
def test_staging_admin_rejects_address_that_could_reach_psql(
    tmp_path: Path, email: str, ok: bool
) -> None:
    """Walidacja adresu na runnerze i na serwerze wykonana naprawdę (bash), nie tylko tekstowo:
    ssh i docker to atrapy zapisujące, co dostały."""
    bash = shutil.which("bash")
    assert bash
    run = _staging_admin_role_run()
    remote = re.search(r"ssh goatcash-staging \\\n\s*'([^']*)'", run)
    assert remote
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ssh").write_text(
        '#!/bin/sh\ncat > "$RUNNER_TEMP/stdin"\n'
        'echo "zmienione=1 audyt=1 rola=admin"\necho zatwierdzone\n',
        encoding="utf-8",
    )
    (bin_dir / "ssh").chmod(0o755)
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "RUNNER_TEMP": str(tmp_path),
        "AKCJA": "nadaj-admina",
        "EMAIL": email,
    }
    runner = subprocess.run([bash, "-c", run], env=env, capture_output=True, text=True, check=False)  # noqa: S603
    sent = (tmp_path / "stdin").exists()
    assert (runner.returncode == 0) is ok, runner.stderr
    assert sent is ok
    if ok:
        lines = (tmp_path / "stdin").read_text(encoding="utf-8").split("\n")
        assert lines[:2] == ["admin", email]
    # serwer: ten sam adres na stdin polecenia zdalnego; docker to atrapa
    (bin_dir / "docker").write_text("#!/bin/sh\necho DOCKER\n", encoding="utf-8")
    (bin_dir / "docker").chmod(0o755)
    srv = tmp_path / "srv"
    srv.mkdir()
    (srv / ".image-tag").write_text("t", encoding="utf-8")
    cmd = remote.group(1).replace("cd /srv/goatcash/compose", f"cd {srv}")
    server = subprocess.run(  # noqa: S603
        [bash, "-c", cmd],
        input=f"admin\n{email}\nSELECT 1;\n",
        env={"PATH": env["PATH"]},
        capture_output=True,
        text=True,
        check=False,
    )
    # adres z \n serwer czyta tylko do końca linii: pierwsza linia jest poprawna, więc serwer
    # sam tego nie wykryje; dlatego runner musi odrzucić cały adres (wyżej)
    first_line_ok = ok or email.startswith("wlasciciel@example.test\n")
    assert ("DOCKER" in server.stdout) is first_line_ok, server.stderr


def test_ml_model_installs_only_pinned_verified_artifact() -> None:
    """E8 (lista „Po G7p”, punkt 6; recenzja G8p): tylko ręcznie, bez wejść. Python,
    zależności i artefakt przebiegu tylko w jobie bez sekretów; job ze środowiskiem staging
    bez checkoutu, uv i Pythona, tylko tar sprawdzony skrótem z joba weryfikacji; stałe
    polecenie zdalne (pełny SHA-256 manifestu na stdin), bez bazy, sops i innych zmian
    na serwerze; grupa współbieżności wspólna z deploy-staging.yml."""
    text = (WF / "ml-model.yml").read_text(encoding="utf-8")
    wf = load_wf("ml-model.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    check = job_by_name(wf, "weryfikacja")
    assert "environment" not in check
    assert check["permissions"] == {"contents": "read", "actions": "read"}
    assert "secrets." not in yaml.safe_dump(check)
    runs = [str(s.get("run", "")) for s in cast(list[dict[str, object]], check["steps"])]
    pick = next(r for r in runs if "load_ml_config" in r)
    assert "manifest_sha256" in pick
    assert "^[0-9a-f]{64}$" in pick
    assert "ml-check --dir" in pick
    assert '--id "$SHA"' in pick
    assert "ml-report.yml/runs?branch=main&status=success&event=workflow_dispatch" in pick
    assert "direction.txt manifest.json q05.txt" in pick  # tar tylko oczekiwanych plików

    job = job_by_name(wf, "model")
    assert job["environment"] == "staging"
    assert job["needs"] == "weryfikacja"
    assert job["permissions"] == {"id-token": "write"}
    assert cast(dict[str, object], job["concurrency"])["group"] == "staging-server"
    deploy = load_wf("deploy-staging.yml")
    assert cast(dict[str, object], deploy["concurrency"])["group"] == "staging-server"
    steps = cast(list[dict[str, object]], job["steps"])
    uses = [str(s.get("uses", "")) for s in steps]
    assert not any(u.startswith(("actions/checkout", "astral-sh/setup-uv")) for u in uses)
    runs = [str(s.get("run", "")) for s in steps]
    assert not any("uv " in r or "python" in r for r in runs)
    verify = next(i for i, r in enumerate(runs) if "sha256sum -c" in r)
    key = next(i for i, r in enumerate(runs) if "id_ed25519" in r and "printf" in r)
    install = next(i for i, r in enumerate(runs) if "install-model.sh" in r)
    assert verify < key < install
    assert "^[0-9a-f]{64}$" in runs[verify]
    assert "ssh goatcash-staging /srv/goatcash/compose/install-model.sh\n" in runs[install] + "\n"
    assert "${{" not in runs[install]
    for forbidden in ("SOPS_AGE_KEY", "psql", "deploy.sh", "rsync", "docker compose", "sudo"):
        assert forbidden not in text
    # Audyt E8 (D5, M40, M42): sprawdzenie skrótu tar bez wyjątków (`|| true` itd.) i klucz
    # hosta przyjmowany tylko przy pierwszym połączeniu (accept-new; tożsamość serwera daje
    # Tailscale, decyzja w docs/gates/G8p.md), nigdy wyłączona weryfikacja.
    assert (
        runs[verify]
        .rstrip()
        .endswith('echo "$TAR_SHA  $RUNNER_TEMP/wysylka/model.tar" | sha256sum -c -')
    )
    lines = runs[verify].strip().splitlines()
    assert lines[0] == "set -euo pipefail"
    assert [ln for ln in lines if "sha256sum" in ln] == [lines[-1]]
    for ln in lines[1:-1]:  # pozostałe linie: tylko walidacja formatu z wyjściem 1
        assert ln.endswith("exit 1; }")
    assert "StrictHostKeyChecking accept-new" in runs[key]
    for unsafe in ("StrictHostKeyChecking no", "UserKnownHostsFile /dev/null"):
        assert unsafe not in text


def test_ml_report_training_job_has_no_token() -> None:
    """Audyt E8 (D5, M41): job trenujący (zależności z PyPI, dane ze staging) nie dostaje
    tokena GitHuba ani sekretów w żadnej postaci; artefakt przebiegu wysyła akcja."""
    train = yaml.safe_dump(job_by_name(load_wf("ml-report.yml"), "ml-report"))
    for forbidden in ("github.token", "GITHUB_TOKEN", "GH_TOKEN", "secrets."):
        assert forbidden not in train


def test_fusion_report_job_has_no_secrets_token_or_permissions() -> None:
    """Dowód G9p (E9, decyzja P4): job `fusion-report` liczy fuzję na migawce świec z joba
    `dane` bez sekretów, tokena, środowiska i uprawnień (jak job trenujący `ml-report`)."""
    wf = load_wf("ml-report.yml")
    job = job_by_name(wf, "fusion-report")
    assert job["needs"] == "dane"
    assert "environment" not in job
    assert job["permissions"] == {}
    text = yaml.safe_dump(job)
    for forbidden in ("github.token", "GITHUB_TOKEN", "GH_TOKEN", "secrets.", "ssh", "id-token"):
        assert forbidden not in text
    steps = cast(list[dict[str, object]], job["steps"])
    checkout = next(s for s in steps if "checkout" in str(s.get("uses")))
    assert cast(dict[str, object], checkout["with"])["persist-credentials"] is False
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    assert "python -m goatcash.fusion report" in runs
    assert "--until auto" in runs
    assert "set -o pipefail" in runs
    assert "continue-on-error" not in text


@pytest.mark.parametrize("job_name", ["ml-report", "fusion-report"])
def test_report_jobs_pin_uv_version(job_name: str) -> None:
    """Audyt E9 (D6): joby dowodów G8p i G9p używają przypiętej wersji uv (bez przypięcia
    setup-uv bierze najnowsze wydanie, więc dowód zależałby od dnia uruchomienia). Drugi audyt
    E9 (D7): ta sama wersja co w obrazie (`services/platform/Dockerfile`); aktualizacja uv
    w obrazie (np. Dependabot) bez zmiany workflow da czerwony test."""
    job = job_by_name(load_wf("ml-report.yml"), job_name)
    steps = cast(list[dict[str, object]], job["steps"])
    uv = next(s for s in steps if "setup-uv" in str(s.get("uses")))
    version = str(cast(dict[str, object], uv["with"])["version"])
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), version
    dockerfile = (ROOT / "services/platform/Dockerfile").read_text(encoding="utf-8")
    image = re.search(r"^FROM ghcr\.io/astral-sh/uv:([0-9.]+)@", dockerfile, re.M)
    assert image is not None
    assert version == image.group(1)


def _uv_images() -> dict[str, tuple[str, str]]:
    """Wersja i skrót obrazu uv w każdym `Dockerfile` usług
    (`FROM ghcr.io/astral-sh/uv:…@sha256:…`)."""
    images: dict[str, tuple[str, str]] = {}
    for dockerfile in sorted((ROOT / "services").glob("*/Dockerfile")):
        text = dockerfile.read_text(encoding="utf-8")
        found = re.findall(
            r"^FROM ghcr\.io/astral-sh/uv:([0-9]+\.[0-9]+\.[0-9]+)@(sha256:[0-9a-f]{64})\b",
            text,
            re.M,
        )
        if found:
            assert len(found) == 1, (dockerfile, found)
            images[str(dockerfile.relative_to(ROOT))] = found[0]
    return images


def test_uv_pins_agree_everywhere() -> None:
    """Każde przypięcie uv w repo ma tę samą wersję (luka z drugiego audytu E9, D7: test
    wyżej sprawdzał tylko `ml-report.yml`, a uv 0.13.13 stał też w `llm-eval.yml`,
    `marketdata-contract.yml` i `ml-horizons.yml`). Obrazy uv w obu `Dockerfile` mają tę samą
    wersję i ten sam skrót, a każdy krok `setup-uv` z `with.version` w workflow ma tę wersję.
    Aktualizacja uv w jednym miejscu (np. PR Dependabota dla jednego katalogu) daje czerwony
    test; uv podbija się jednym PR-em we wszystkich miejscach."""
    images = _uv_images()
    assert set(images) == {"services/executor/Dockerfile", "services/platform/Dockerfile"}, images
    assert len(set(images.values())) == 1, images
    (version, _digest) = next(iter(images.values()))
    pinned: dict[str, str] = {}
    for path in sorted(WF.glob("*.yml")):
        wf = load_wf(path.name)
        for job_id, job in cast(dict[str, dict[str, object]], wf.get("jobs", {})).items():
            for i, step in enumerate(cast(list[dict[str, object]], job.get("steps", []))):
                if "astral-sh/setup-uv@" not in str(step.get("uses", "")):
                    continue
                with_ = cast(dict[str, object], step.get("with") or {})
                if "version" in with_:
                    pinned[f"{path.name}:{job_id}:{i}"] = str(with_["version"])
    files = {key.split(":", 1)[0] for key in pinned}
    # test nie może stać się pusty po zmianie nazw: te workflow przypinają uv celowo
    assert {"ml-report.yml", "llm-eval.yml", "marketdata-contract.yml", "ml-horizons.yml"} <= files
    wrong = {key: v for key, v in pinned.items() if v != version}
    assert not wrong, f"uv {version} w obrazach, a w workflow: {wrong}"


def test_worker_mounts_models_read_only() -> None:
    """Audyt E8 (D5, M38): worker czyta artefakty modelu ML tylko do odczytu; zapisuje je
    wyłącznie install-model.sh (po weryfikacji), nie proces workera."""
    compose = yaml.safe_load(
        (ROOT / "infra/compose/staging/compose.yaml").read_text(encoding="utf-8")
    )
    services = cast(dict[str, dict[str, object]], compose["services"])
    mounts = [
        str(v) for v in cast(list[object], services["worker"]["volumes"]) if "models" in str(v)
    ]
    assert mounts == [
        "${GOATCASH_MODELS_DIR:-../models}/ml_forecaster:/models/ml_forecaster:ro",
        "${GOATCASH_MODELS_DIR:-../models}/signals:/models/signals:ro",  # E19 (ADR-0011)
    ]
    for name, service in services.items():
        if name != "worker":
            assert not any(
                "models" in str(v) for v in cast(list[object], service.get("volumes", []))
            )


# --- E12b: proces web (panel wyników) -----------------------------------------------------

WEB_DOCKERFILE = ROOT / "apps/web/Dockerfile"
COMPOSE = ROOT / "infra/compose/staging/compose.yaml"


def _services() -> dict[str, dict[str, object]]:
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return cast(dict[str, dict[str, object]], compose["services"])


def test_stream_report_is_manual_readonly_offline_and_leaves_nothing() -> None:
    """Raport G20a (E20a, krok M1): jak stream-record, plus wolumen tylko do odczytu i brak
    sieci w kontenerze; klucz tylko przez `env` i usuwany na końcu."""
    text = (WF / "stream-report.yml").read_text(encoding="utf-8")
    wf = load_wf("stream-report.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "report")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for flag in (
        "--rm",
        "--memory 768m",
        "--cpus 1",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--read-only",
        "--network none",
        "-v goatcash_streamdata:/data/stream:ro",
        "--name goatcash-stream-report",
        "--pids-limit 64",
        "--pull never",
    ):
        assert flag in runs
    # jedyne montaże to dwa wolumeny tylko do odczytu: archiwum i tabele dzienne (recenzja
    # M1 c, decyzja M38)
    assert runs.count(" -v ") == 2
    assert runs.count(":ro ") == 2
    assert "--mount" not in runs
    assert (
        "timeout 8400 python -m goatcash.stream report --root /data/stream --days 7 "
        "--parquet-root /data/parquet --require-pass'" in runs
    )  # dowód G20a: job pada przy niezaliczonym raporcie (gates/G20a.yaml, blok evidence)
    assert "-v goatcash_streamparquet:/data/parquet:ro" in runs
    key_steps = [s for s in steps if "STAGING_SSH_KEY" in yaml.safe_dump(s)]
    assert len(key_steps) == 1
    assert key_steps[0]["env"] == {"SSH_KEY": "${{ secrets.STAGING_SSH_KEY }}"}
    assert "secrets." not in str(key_steps[0]["run"])
    assert "${{" not in runs
    cleanup = steps[-1]
    assert cleanup.get("if") == "always()"
    assert "rm -f ~/.ssh/id_ed25519" in str(cleanup.get("run"))
    for forbidden in ("SOPS_AGE_KEY", "psql", "compose exec", "deploy.sh", "rsync", ":rw"):
        assert forbidden not in text


def test_stream_service_is_isolated_and_hardened() -> None:
    """E20a (decyzja M30): proces stream tylko z wyjściem do internetu (bez backend i bez bazy),
    bez sekretów, system plików tylko do odczytu, archiwum na wolumenie, wstrzymanie w CI."""
    compose = yaml.safe_load((ROOT / "infra/compose/staging/compose.yaml").read_text("utf-8"))
    svc = cast(dict[str, object], compose["services"]["stream"])
    assert svc["networks"] == ["stream-egress"]
    assert "env_file" not in svc
    assert svc["read_only"] is True
    assert svc["cap_drop"] == ["ALL"]
    assert svc["security_opt"] == ["no-new-privileges:true"]
    assert svc["volumes"] == ["streamdata:/data/stream", "streamstatus:/data/status"]
    assert svc["command"] == [
        "python",
        "-m",
        "goatcash.stream",
        "run",
        "--out",
        "/data/stream",
        "--status-dir",
        "/data/status",
    ]
    assert svc["pids_limit"] == 64
    assert svc["stop_grace_period"] == "30s"
    assert svc["tmpfs"] == ["/tmp:size=16m"]  # noqa: S108  (tmpfs w kontenerze)
    env = cast(dict[str, str], svc["environment"])
    assert (
        env["GOATCASH_STREAM_PAUSED"] == "${GOATCASH_STREAM_PAUSED:-${GOATCASH_INGEST_PAUSED:-0}}"
    )
    assert "streamdata" in compose["volumes"]
    assert "internal" not in (compose["networks"]["stream-egress"] or {})


def test_stream_history_service_is_isolated_and_hardened() -> None:
    """E20a (decyzja M32): historia 1 min jak proces stream: tylko wyjście do internetu,
    bez sekretów, tylko do odczytu poza wolumenem, wstrzymanie w CI."""
    compose = yaml.safe_load((ROOT / "infra/compose/staging/compose.yaml").read_text("utf-8"))
    svc = cast(dict[str, object], compose["services"]["stream-history"])
    stream = cast(dict[str, object], compose["services"]["stream"])
    for key in ("networks", "read_only", "cap_drop", "security_opt", "volumes", "environment"):
        assert svc[key] == stream[key], key
    assert "env_file" not in svc
    assert svc["command"] == [
        "python",
        "-m",
        "goatcash.stream",
        "history",
        "--out",
        "/data/stream/history",
        "--news-root",
        "/data/stream",
        "--status-dir",
        "/data/status",
    ]
    assert svc["pids_limit"] == 64


def test_stream_compact_service_is_offline_and_hardened() -> None:
    """E20a (decyzja M38): kompaktacja archiwum do Parquet bez żadnej sieci z wyjściem i bez
    innych usług w swojej sieci, bez sekretów, tylko do odczytu poza wolumenem."""
    compose = yaml.safe_load((ROOT / "infra/compose/staging/compose.yaml").read_text("utf-8"))
    svc = cast(dict[str, object], compose["services"]["stream-compact"])
    stream = cast(dict[str, object], compose["services"]["stream"])
    for key in ("read_only", "cap_drop", "security_opt", "environment", "tmpfs"):
        assert svc[key] == stream[key], key
    # tabele na osobnym wolumenie (recenzja M38); archiwum surowe z zapisem tylko dla
    # retencji 30 dni (decyzja M42, „tak” właściciela 18.12.2026)
    assert svc["volumes"] == ["streamdata:/data/stream", "streamparquet:/data/parquet"]
    assert "streamparquet" in compose["volumes"]
    assert "env_file" not in svc
    assert svc["networks"] == ["stream-offline"]
    assert compose["networks"]["stream-offline"] == {"internal": True}
    for name, other in compose["services"].items():
        if name != "stream-compact":
            assert "stream-offline" not in cast(list[str], other["networks"]), name
    assert svc["command"] == [
        "python",
        "-m",
        "goatcash.stream",
        "compact",
        "--root",
        "/data/stream",
        "--out",
        "/data/parquet",
        "--raw-keep-days",
        "30",
    ]
    assert svc["pids_limit"] == 64
    # jeden rdzeń: kompaktacja nie zabiera procesora zbieraniu (CPU serwera p95 w G20a)
    assert svc["cpus"] == 1.0
    health = " ".join(cast(dict[str, list[str]], svc["healthcheck"])["test"])
    assert "/tmp/goatcash-compact.heartbeat" in health  # noqa: S108  (tmpfs w kontenerze)


def test_brain_is_optional_paper_only_and_hardened() -> None:
    """Mózg AI (E21a, ADR-0014 BA-17): profil `brain`, więc główne `up` go nie startuje; bez
    sekretów poza hasłem własnego konta bazy; pisze tylko na wolumen metryki."""
    compose = yaml.safe_load(COMPOSE.read_text("utf-8"))
    services = cast(dict[str, dict[str, object]], compose["services"])
    brain = services["brain"]
    assert brain["read_only"] is True
    assert brain["cap_drop"] == ["ALL"]
    assert brain["security_opt"] == ["no-new-privileges:true"]
    assert brain["pids_limit"] == 64
    assert brain["cpus"] == 1.0
    assert "mem_limit" in brain
    assert "ports" not in brain
    # jedyny zapis poza bazą: chwila ostatniego cyklu dla brain-exportera
    # i odczyt minut z procesu `stream` dla agentów (BA6)
    assert brain["volumes"] == ["brainmetrics:/data/metrics", "streamstatus:/data/status:ro"]
    command = cast(list[str], brain["command"])
    assert command[command.index("--stream-status-dir") + 1] == "/data/status"
    assert {n for n, svc in services.items() if svc.get("profiles") == ["brain"]} == {
        "brain",
        "brain-news",
    }
    assert cast(int, brain["cpu_shares"]) < 1024  # aplikacja ma domyślne 1024
    assert brain["env_file"] == ["./env/brain-db.env"]
    assert brain["environment"] == {
        "GOATCASH_DATABASE_URL": "postgresql://goatcash_brain@postgres:5432/postgres"
    }
    assert brain["networks"] == ["backend", "brain-egress"]
    for name, other in services.items():
        nets = set(cast(list[str], other["networks"]))
        assert ("brain-egress" in nets) == (name == "brain"), name


def test_news_analyst_is_apart_from_the_brain_and_hardened() -> None:
    """E21b (BA6): czyta obcy tekst i ma klucz modelu, więc nie dzieli z mózgiem konta ani sieci."""
    compose = yaml.safe_load(COMPOSE.read_text("utf-8"))
    services = cast(dict[str, dict[str, object]], compose["services"])
    news = services["brain-news"]
    assert news["read_only"] is True
    assert news["cap_drop"] == ["ALL"]
    assert news["security_opt"] == ["no-new-privileges:true"]
    assert news["pids_limit"] == 64
    assert news["stop_grace_period"] == "60s"
    assert "mem_limit" in news
    assert "ports" not in news
    assert news["volumes"] == ["streamstatus:/data/status:ro"]
    assert news["env_file"] == [
        {"path": "./env/news-db.env"},
        {"path": "./env/llm.env", "required": False},
    ]
    assert news["environment"] == {
        "GOATCASH_DATABASE_URL": "postgresql://goatcash_news@postgres:5432/postgres",
        "GOATCASH_VALKEY_URL": "redis://valkey:6379/0",
    }
    assert news["networks"] == ["backend", "news-egress"]
    for name, other in services.items():
        nets = set(cast(list[str], other["networks"]))
        assert ("news-egress" in nets) == (name == "brain-news"), name
    assert "llm.env" not in str(services["brain"])
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    assert "\ndb_secret env/news-db.env news\n" in deploy


def test_deploy_keeps_brain_state_files() -> None:
    """rsync --delete usunąłby pliki stanu mózgu: następna wersja ruszyłaby bez sprawdzenia
    dziennika przez starą."""
    text = (WF / "deploy-staging.yml").read_text(encoding="utf-8")
    assert "--exclude '.brain-*' " in text
    assert not list((ROOT / "infra/compose/staging").glob(".brain-*"))


def test_brain_starts_after_the_app_and_cannot_fail_the_deploy() -> None:
    """ADR-0014 BA-17: mózg jest ostatnim krokiem, z własnym limitem; jego błąd to ostrzeżenie."""
    wf = load_wf("deploy-staging.yml")
    job = cast(dict[str, dict[str, object]], wf["jobs"])["deploy"]
    steps = cast(list[dict[str, object]], job["steps"])
    runs = [str(s.get("run", "")) for s in steps]
    at = [i for i, run in enumerate(runs) if "brain-up.sh" in run]
    assert at == [len(steps) - 1]
    step = steps[at[0]]
    assert "continue-on-error" not in step  # job jest dowodem G3
    run = "\n".join(ln for ln in runs[at[0]].splitlines() if not ln.strip().startswith("#"))
    assert run.startswith("if ! ")
    assert run.rstrip().endswith("fi")
    assert "::warning" in run
    limit = re.search(r"\| timeout (\d+) ssh ", run)
    assert limit
    # limity brain-up.sh: 2 × wersja silnika, detektor, replay, start i zatrzymanie (30 s),
    # a dla analityka newsów: zatrzymanie, pytanie obrazu i start
    worst = 3 * 60 + 840 + 300 + 30 + 60 + 120 + 180
    assert worst < int(limit[1])
    wait = re.search(
        r"\$\{WAIT_MAX_SECONDS:-(\d+)\}",
        (ROOT / "scripts/ci/wait-for-ci.sh").read_text(encoding="utf-8"),
    )
    assert wait
    assert cast(int, job["timeout-minutes"]) >= int(wait[1]) / 60 + 15 + 15 + int(limit[1]) / 60
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    code = [line for line in deploy.splitlines() if not line.lstrip().startswith("#")]
    assert not [line for line in code if "brain-up.sh" in line]
    assert "db_secret env/brain-db.env brain" in code


def test_brain_switch_is_manual_and_touches_only_the_brain() -> None:
    """Trwały wyłącznik mózgu i odczyt obciążenia (ADR-0014 BA-17, W4)."""
    text = (WF / "brain-switch.yml").read_text(encoding="utf-8")
    wf = load_wf("brain-switch.yml")
    on = cast(dict[str, dict[str, dict[str, dict[str, object]]]], wf["on"])
    assert set(on) == {"workflow_dispatch"}
    akcja = on["workflow_dispatch"]["inputs"]["akcja"]
    assert akcja["options"] == [
        "obciazenie",
        "raport",
        "newsy",
        "zdarzenia",
        "zgodnosc",
        "zatrzymaj",
        "wlacz",
    ]
    assert akcja["default"] == "obciazenie"  # pomyłkowe kliknięcie niczego nie zmienia
    assert wf["permissions"] == {}
    job = job_by_name(wf, "brain-switch")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    assert all("${{" not in str(s.get("run", "")) for s in steps)
    remote = {str(s["if"]): str(s["run"]) for s in steps if "goatcash-staging" in str(s.get("run"))}
    assert set(remote) == {f"inputs.akcja == '{a}'" for a in cast(list[str], akcja["options"])}
    for run in remote.values():  # błąd ssh, compose albo skryptu = czerwony przebieg
        commands = [ln for ln in run.splitlines() if not ln.lstrip().startswith("#")]
        assert not re.search(r"\|\||;|2>&1 \|", "\n".join(commands))
    for name in ("obciazenie", "newsy", "zdarzenia"):  # odczyty archiwum: bez zapisu i kluczy
        read = remote[f"inputs.akcja == '{name}'"]
        # tylko katalog zdarzeń pobiera coś z sieci: publiczne ceny
        assert ("--network none" in read) == (name != "zdarzenia")
        assert "--network" not in read.replace("--network none", "")
        for flag in ("--read-only", "--cap-drop ALL", "--pull never", "--rm"):
            assert flag in read
        assert read.count(" -v ") == 1
        assert "-v goatcash_streamdata:/data/stream:ro " in read
        assert "env" not in read
    week = remote["inputs.akcja == 'raport'"]  # osobny kontener: nie zabiera pamięci procesowi api
    assert week.count("docker compose run --rm --no-deps -T api timeout 300 ") == 2
    assert week.count("python -m goatcash.brain week") == week.count("python") == 2
    same = remote["inputs.akcja == 'zgodnosc'"]  # drugi kontener: działający mózg liczy dalej
    assert "--profile brain run --rm --no-deps -T brain timeout 1500 nice -n 10 python " in same
    assert same.count("python -m goatcash.brain compare --days 6") == same.count("python") == 1
    stop = remote["inputs.akcja == 'zatrzymaj'"]
    assert stop.index(": > .brain-off") < stop.index("--profile brain stop brain brain-news")
    assert (
        "flock -w 1920 .brain-lock docker compose --profile brain stop brain brain-news && echo"
        in stop
    )
    group = str(cast(dict[str, object], wf["concurrency"])["group"])
    assert group == "brain-switch-${{ inputs.akcja }}"  # stop nie czeka na pomiar ani start
    start = remote["inputs.akcja == 'wlacz'"]
    assert "rm -f .brain-off && timeout 1860 ./brain-up.sh" in start
    assert steps[-1].get("if") == "always()"
    assert "rm -f ~/.ssh/id_ed25519" in str(steps[-1].get("run"))
    for forbidden in ("SOPS_AGE_KEY", "psql", " exec ", "deploy.sh", "rsync", " rm brain", "down"):
        assert forbidden not in text


def test_api_reads_only_collection_status_read_only() -> None:
    """Mózg AI (M39): api (wystawione do internetu) dostaje tylko wolumen plików stanu
    zbierania i tylko do odczytu; archiwum surowego i tabel Parquet nie montuje żadna usługa
    z siecią front."""
    compose = yaml.safe_load((ROOT / "infra/compose/staging/compose.yaml").read_text("utf-8"))
    services = cast(dict[str, dict[str, object]], compose["services"])
    api = services["api"]
    assert api["volumes"] == ["streamstatus:/data/status:ro"]
    assert cast(dict[str, str], api["environment"])["GOATCASH_STREAM_STATUS_DIR"] == "/data/status"
    assert "streamstatus" in compose["volumes"]
    writers = {
        name
        for name, svc in services.items()
        for v in cast(list[str], svc.get("volumes", []))
        if v.startswith("streamstatus:") and not v.endswith(":ro")
    }
    assert writers == {"stream", "stream-history"}
    for name, svc in services.items():
        if "front" in cast(list[str], svc["networks"]):
            for v in cast(list[str], svc.get("volumes", [])):
                assert not v.startswith(("streamdata:", "streamparquet:")), name


def test_web_service_is_isolated_and_hardened() -> None:
    """Panel jest wystawiony do internetu: tylko wewnętrzna sieć front (bez bazy, Valkey
    i wyjścia do internetu), bez sekretów i wolumenów, system plików tylko do odczytu, bez
    uprawnień (recenzja wdrożenia web, E12b)."""
    web = _services()["web"]
    assert web["networks"] == ["front"]
    assert web["mem_limit"] == "512m"
    assert web["pids_limit"] == 256
    assert web["tmpfs"] == ["/tmp"]  # noqa: S108  (tmpfs w kontenerze)
    for key in ("user", "privileged", "cap_add", "pid", "network_mode", "devices"):
        assert key not in web, key
    health = " ".join(cast(dict[str, list[str]], web["healthcheck"])["test"])
    assert "http://127.0.0.1:3000/zdrowie-panelu" in health
    assert "r.status===200?0:1" in health
    assert web["environment"] == {"API_BASE_URL": "http://api:8000"}
    assert "env_file" not in web
    assert "volumes" not in web
    assert "ports" not in web
    assert web["read_only"] is True
    assert web["cap_drop"] == ["ALL"]
    assert web["security_opt"] == ["no-new-privileges:true"]
    assert str(web["image"]).startswith(
        "ghcr.io/miloszpiekarski/goatcash-web:${GOATCASH_IMAGE_TAG:?"
    )
    assert "healthcheck" in web
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert compose["networks"]["front"] == {"internal": True}
    assert compose["networks"]["backend"] == {"internal": True}
    # Sieć z wyjściem do internetu (edge) ma tylko Caddy; front nie daje dostępu do bazy.
    for name, service in _services().items():
        networks = cast(list[str], service["networks"])
        assert ("edge" in networks) == (name == "caddy"), name
        if name in ("postgres", "valkey"):
            assert "front" not in networks
    assert _services()["api"]["networks"] == ["front", "backend"]
    assert _services()["caddy"]["networks"] == ["edge", "front"]


def _overlay(name: str) -> dict[str, dict[str, object]]:
    data = yaml.safe_load((COMPOSE.parent / name).read_text(encoding="utf-8"))
    assert set(data) == {"services"}, name  # nakładka nie dodaje sieci, wolumenów ani usług
    return cast(dict[str, dict[str, object]], data["services"])


def test_login_overlay_is_minimal() -> None:
    """Logowanie (G6p2): poszerzenie tylko w nakładce dołączanej przy sekretach Google; panel
    łączy się kontem goatcash_panel (hasło z pliku, nie w adresie), API weryfikuje JWT kluczem
    z panelu (sieć front) i czyta dane kont kontem goatcash_users."""
    o = _overlay("compose.login.yaml")
    assert set(o) == {"web", "api"}
    web, api = o["web"], o["api"]
    assert set(web) == {"env_file", "environment", "depends_on", "networks"}
    assert web["env_file"] == ["./env/google.env", "./env/web-auth.env", "./env/panel-db.env"]
    assert web["environment"] == {
        "BETTER_AUTH_URL": "https://app.goatcash.app",
        "AUTH_DATABASE_URL": "postgresql://goatcash_panel@postgres:5432/postgres",
    }
    # recenzja wdrożenia logowania, R4: authdb (tylko Postgres) i własne wyjście, nie backend
    # (Valkey, eksportery, kolektor) ani wspólny egress
    assert web["networks"] == ["front", "authdb", "web-egress"]
    assert set(api) == {"env_file", "environment"}  # api bez nowych sieci
    assert api["env_file"] == ["./env/api-users.env", "./env/api-desk.env"]
    assert api["environment"] == {
        "GOATCASH_AUTH_JWKS_URL": "http://web:3000/api/auth/jwks",
        "GOATCASH_AUTH_ISSUER": "https://app.goatcash.app",
        "GOATCASH_USERS_DATABASE_URL": "postgresql://goatcash_users@postgres:5432/postgres",
        "GOATCASH_DESK_DATABASE_URL": "postgresql://goatcash_desk@postgres:5432/postgres",
    }
    for service in o.values():
        for url in cast(dict[str, str], service["environment"]).values():
            if url.startswith("postgresql://"):  # bez hasła w adresie
                assert ":" not in url.split("@")[0].removeprefix("postgresql://"), url


def test_ai_overlay_is_minimal() -> None:
    o = _overlay("compose.ai.yaml")
    assert o == {  # recenzja wdrożenia logowania, R5: własna sieć wyjścia, nie wspólny egress
        "api": {"env_file": ["./env/llm.env"], "networks": ["front", "backend", "ai-egress"]},
        "worker": {"env_file": ["./env/llm.env"], "networks": ["backend", "ai-egress"]},
    }
    # bez nakładki api i worker nie mają wyjścia do internetu
    for name in ("api", "worker"):
        nets = cast(list[str], _services()[name]["networks"])
        assert not {"egress", "ai-egress", "web-egress"} & set(nets), name
    # nowe sieci: authdb bez wyjścia, tylko Postgres w compose.yaml; sieci wyjścia bez usług
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert compose["networks"]["authdb"] == {"internal": True}
    assert compose["networks"]["web-egress"] == {}
    assert compose["networks"]["ai-egress"] == {}
    for name, service in _services().items():
        nets = set(cast(list[str], service["networks"]))
        assert ("authdb" in nets) == (name == "postgres"), name
        assert not {"web-egress", "ai-egress"} & nets, name
    api_env = cast(dict[str, str], _services()["api"]["environment"])
    assert api_env["GOATCASH_REQUIRE_CLIENT_IP"] == "1"  # recenzja logowania panelu, F7


def test_telegram_overlay_is_minimal() -> None:
    """Powiadomienia o sygnałach (E19c, ADR-0011): token tylko dla workera, własna sieć wyjścia
    zdefiniowana w compose.yaml bez żadnej usługi (jak ai-egress)."""
    assert _overlay("compose.telegram.yaml") == {
        "worker": {"env_file": ["./env/telegram.env"], "networks": ["backend", "telegram-egress"]}
    }
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert compose["networks"]["telegram-egress"] == {}
    for name, service in _services().items():
        assert "telegram-egress" not in cast(list[str], service["networks"]), name


def test_solana_overlay_is_minimal() -> None:
    """Skaner Solana (E18): adres RPC z kluczem tylko dla api, własna sieć wyjścia zdefiniowana
    w compose.yaml bez żadnej usługi (jak ai-egress); bez procesu strumienia premier."""
    assert _overlay("compose.solana.yaml") == {
        "api": {"env_file": ["./env/solana.env"], "networks": ["front", "backend", "solana-egress"]}
    }
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert compose["networks"]["solana-egress"] == {}
    for name, service in _services().items():
        assert "solana-egress" not in cast(list[str], service["networks"]), name
        env_files = cast(list[str], service.get("env_file", []))
        assert "./env/solana.env" not in env_files, name


def _solana_rpc_regex() -> str:
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    m = re.search(r"has_format env/solana\.env GOATCASH_SOLANA_RPC_URL '([^']+)'", deploy)
    assert m, "brak warunku skanera Solana w deploy.sh"
    return m.group(1)


@pytest.mark.parametrize(
    ("url", "accepted"),
    [
        ("https://mainnet.helius-rpc.com/?api-key=atrapa-helius", True),
        ("https://x.solana-mainnet.quiknode.pro/abc123/", True),
        ("https://solana-mainnet.g.alchemy.com/v2/abcDEF_123", True),
        ("http://mainnet.helius-rpc.com/?api-key=x", False),
        ("https://mainnet.helius-rpc.com", False),
        ("https://a.com/?k=$HOME", False),
        ("https://a.com/${X}", False),
        ("https://a.com/ x", False),
        ("https://a.com/#x", False),
        ("https://a.com/'x'", False),
        ('https://a.com/"x"', False),
        ("https://user@a.com/", False),
        ("https://a.com:8899/", False),
        ("https://A.com/", False),
        ("https://127.0.0.1/", False),
        ("https://a.com/\nX=1", False),
        ("https://a.com/x;id", False),
        ("https://a.com/`id`", False),
    ],
)
def test_deploy_solana_rpc_regex(url: str, accepted: bool) -> None:
    """Wyrażenie z deploy.sh w bashu (tak jak w has_format): tylko https, nazwa hosta bez portu
    i użytkownika, znaki adresu bez `$`, spacji, cudzysłowów i `#`, więc wartość nie zostanie
    podstawiona jako zmienna w env_file Compose (recenzja E18 PR 4, D3)."""
    bash = shutil.which("bash")
    assert bash
    test = 'v="$1" re="$2"; [[ "$v" =~ $re ]]'
    done = subprocess.run(  # noqa: S603 - stała lista argumentów
        [bash, "-c", test, "_", url, _solana_rpc_regex()], check=False
    )
    assert (done.returncode == 0) is accepted, url


def test_mail_overlay_is_minimal() -> None:
    """„Moje konto” (08.12.2026): klucz Resend tylko dla web, bez nowych sieci (wysyłka przez
    web-egress z compose.login.yaml)."""
    assert _overlay("compose.mail.yaml") == {"web": {"env_file": ["./env/mail.env"]}}


def test_alerts_overlays_are_minimal() -> None:
    """Alerty E13: worker z kontem goatcash_alerts i własną siecią wyjścia (zdefiniowaną
    w compose.yaml bez żadnej usługi), api tylko z sekretem wypisania i kluczem VAPID; e-mail
    alertów osobną nakładką z kluczem Resend tylko dla workera."""
    assert _overlay("compose.alerts.yaml") == {
        "worker": {
            "env_file": ["./env/alerts.env", "./env/worker-alerts.env"],
            "networks": ["backend", "alerts-egress"],
        },
        "api": {"env_file": ["./env/alerts.env"]},
    }
    assert _overlay("compose.alerts-mail.yaml") == {"worker": {"env_file": ["./env/mail.env"]}}
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert compose["networks"]["alerts-egress"] == {}
    for name, service in _services().items():
        assert "alerts-egress" not in cast(list[str], service["networks"]), name


def test_deploy_enables_alerts_only_with_login_flag_and_secret() -> None:
    """Bez sekcji `alerts` w SOPS wdrożenie niczego nie zmienia: ani nakładki, ani konta
    goatcash_alerts i jego hasła (tydzień pomiaru G20a); e-mail alertów tylko z pocztą konta."""
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    code = "\n".join(ln for ln in deploy.splitlines() if not ln.strip().startswith("#"))
    block = code[code.index("ALERTS_ON=0") : code.index("compose.override.yaml")]
    assert (
        'if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \\\n'
        "  && has_format env/alerts.env GOATCASH_ALERTS_ENABLED '^1$' \\\n"
        "  && has_format env/alerts.env GOATCASH_ALERTS_UNSUBSCRIBE_SECRET "
        "'^[A-Za-z0-9_-]{32,}$'; then\n"
        "  ALERTS_ON=1\n"
        "  FILES+=(-f compose.alerts.yaml)\n"
        "  db_secret env/alerts-db.env alerts\n"
    ) in block
    assert block.index("FILES+=(-f compose.alerts-mail.yaml)") > block.index(
        '*" compose.mail.yaml "*'
    )
    assert code.index("ALERTS_ON=0") > code.index("FILES+=(-f compose.mail.yaml)")
    assert "db_secret env/alerts-db.env" not in code.replace(block, "")
    assert '[ "$ALERTS_ON" != 1 ] || ./ensure-writer-role.sh alerts "$TAG"' in code
    assert code.index('./ensure-writer-role.sh alerts "$TAG"') > code.index(
        'compose "$TAG" run --rm --no-deps -T migrate'
    )
    # hasło konta w adresie bazy tylko w pliku prywatnym (tryb 600), zmienna usunięta
    assert "private_env env/worker-alerts.env" in block
    assert "unset ALERTS_PASS" in block


def test_deploy_enables_overlays_only_with_complete_secrets() -> None:
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    code = "\n".join(ln for ln in deploy.splitlines() if not ln.strip().startswith("#"))
    assert "FILES=(-f compose.yaml)" in code
    # recenzja wdrożenia logowania, R7: zmienne w formacie dostawcy, nie tylko niepuste
    assert (
        "if has_format env/google.env GOOGLE_CLIENT_ID "
        "'^[0-9]+-[a-z0-9]+\\.apps\\.googleusercontent\\.com$' \\\n"
        "  && has_format env/google.env GOOGLE_CLIENT_SECRET '^GOCSPX-[A-Za-z0-9_-]+$'; then\n"
        "  FILES+=(-f compose.login.yaml)"
    ) in code
    # poczta konta tylko razem z logowaniem (baza kont i web-egress są w compose.login.yaml)
    assert (
        'if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \\\n'
        "  && has_format env/mail.env RESEND_API_KEY '^re_[A-Za-z0-9_]+$' \\\n"
        "  && has_format env/mail.env GOATCASH_MAIL_FROM "
    ) in code
    assert code.index("FILES+=(-f compose.mail.yaml)") > code.index(
        "FILES+=(-f compose.login.yaml)"
    )
    assert (
        "if has_format env/llm.env ANTHROPIC_API_KEY '^sk-ant-[A-Za-z0-9_-]+$'; then\n"
        "  FILES+=(-f compose.ai.yaml)"
    ) in code
    # R1: plik lokalny dołączany jawnie (przy -f Compose sam go nie czyta), na końcu
    assert "[ ! -f compose.override.yaml ] || FILES+=(-f compose.override.yaml)" in code
    assert (
        "if has_format env/telegram.env GOATCASH_TELEGRAM_BOT_TOKEN "
        "'^[0-9]{5,}:[A-Za-z0-9_-]{30,}$' \\\n"
        "  && has_format env/telegram.env GOATCASH_TELEGRAM_CHAT_ID '^-?[0-9]{1,20}$'; then\n"
        "  FILES+=(-f compose.telegram.yaml)"
    ) in code
    # skaner Solana tylko przy logowaniu (skan wyłącznie dla zalogowanych; recenzja E18 PR 4, D2)
    assert (
        'if [[ " ${FILES[*]} " == *" compose.login.yaml "* ]] \\\n'
        "  && has_format env/solana.env GOATCASH_SOLANA_RPC_URL "
        "'^https://[a-z0-9.-]+\\.[a-z]{2,}/[A-Za-z0-9._~/?=&-]*$'; then\n"
        "  FILES+=(-f compose.solana.yaml)"
    ) in code
    assert code.index("FILES+=(-f compose.solana.yaml)") > code.index(
        "FILES+=(-f compose.login.yaml)"
    )
    assert code.count("FILES+=") == 8
    assert code.index("compose.override.yaml") > code.index("FILES+=(-f compose.ai.yaml)")
    assert 'docker compose "${FILES[@]}"' in code
    # R8: COMPOSE_FILE w .env zapisany zaraz po ustaleniu listy, przed pierwszym `compose`
    assert "printf 'COMPOSE_FILE=%s\\n' \"$list\" > .env.tmp && mv .env.tmp .env" in code
    first_call = code.index("\ncompose_file_env\n")
    assert first_call < code.index('compose "$TAG"')
    assert first_call < code.index("./ensure-writer-role.sh")
    workflow = (ROOT / ".github/workflows/deploy-staging.yml").read_text(encoding="utf-8")
    assert "--exclude .env" in workflow  # rsync --delete nie usuwa .env serwera
    # konta users, panel, learning (E11a) i desk (E21b) zawsze (także bez logowania), po migracjach
    for kind in ("users", "panel", "learning", "desk"):
        assert f"db_secret env/{kind}-db.env {kind}" in code
        assert code.index(f'./ensure-writer-role.sh {kind} "$TAG"') > code.index("migrate")
    # sekret Better Auth tworzony tylko przy braku albo złym formacie, nigdy wypisywany
    assert "openssl rand -hex 32" in code
    assert 'echo "$AUTH_SECRET' not in code
    assert "echo $AUTH_SECRET" not in code
    # pliki z SOPS czytane bez wykonywania (sed), nie przez `.` ani `source`
    assert not re.search(r"(^\s*|[;&|]\s*)(\.|source)\s+\.?/?env/", code, re.MULTILINE)


def test_learning_service_is_isolated() -> None:
    """E11a (rozmowa 06): proces uczenia kontem goatcash_learning, tylko sieć backend,
    utwardzony kontener, heartbeat w healthchecku."""
    svc = _services()["learning"]
    assert svc["command"] == ["python", "-m", "goatcash.learning"]
    assert svc["env_file"] == ["./env/learning-db.env"]
    env = cast(dict[str, str], svc["environment"])
    assert env == {"GOATCASH_DATABASE_URL": "postgresql://goatcash_learning@postgres:5432/postgres"}
    assert svc["networks"] == ["backend"]
    assert svc["read_only"] is True
    assert svc["cap_drop"] == ["ALL"]
    assert svc["security_opt"] == ["no-new-privileges:true"]
    assert "ports" not in svc
    assert "goatcash-learning.heartbeat" in str(svc["healthcheck"])


def test_caddy_proxies_panel_and_waits_for_it() -> None:
    caddy = _services()["caddy"]
    depends = cast(dict[str, dict[str, str]], caddy["depends_on"])
    assert depends["web"] == {"condition": "service_healthy"}
    caddyfile = (ROOT / "infra/compose/staging/caddy/Caddyfile").read_text(encoding="utf-8")
    app = caddyfile.split("app.goatcash.app:443 {", 1)[1]
    assert app.count("reverse_proxy") == 1
    assert "reverse_proxy web:3000" in app
    # G6p2: adres klienta do limitów per IP zawsze nadpisany z CF-Connecting-IP, dla API
    # i dla panelu (panel przekazuje go do API), bez dopisywania (`+`) i bez usuwania
    api = caddyfile.split("api.goatcash.app:443 {", 1)[1].split("\n}", 1)[0]
    ip = "header_up X-GoatCash-Client-IP {http.request.header.CF-Connecting-IP}"
    for host in (api, app):
        assert host.count("X-GoatCash-Client-IP") == 1
        assert ip in host
    assert "respond" not in app
    assert "max_size 1MB" in app
    assert 'X-Content-Type-Options "nosniff"' in app
    # drugi audyt E12b, U7: izolacja od innych źródeł także dla plików statycznych
    assert 'Cross-Origin-Opener-Policy "same-origin"' in app
    assert 'Cross-Origin-Resource-Policy "same-origin"' in app
    # drugi audyt E12b, U1: Cloudflare nie wstrzykuje skryptów do HTML panelu
    assert '>Cache-Control "^(.+)$" "$1, no-transform"' in app
    assert '?Cache-Control "no-transform"' in app
    assert "trusted_proxies" not in caddyfile
    # audyt 19.12.2026 (decyzja S46): staging z sygnałami bez indeksowania, API i panel
    for host in (api, app):
        assert 'X-Robots-Tag "noindex, nofollow"' in host
    # Zmiana Caddyfile musi odtworzyć kontener: etykieta ze skrótem pliku z deploy.sh.
    assert cast(dict[str, str], caddy["labels"]) == {
        "goatcash.caddyfile-sha256": "${GOATCASH_CADDYFILE_SHA:-brak}"
    }
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    assert 'CADDYFILE_SHA="$(openssl dgst -sha256 -r caddy/Caddyfile | cut -c1-64)"' in deploy
    assert 'GOATCASH_CADDYFILE_SHA="$CADDYFILE_SHA" GOATCASH_OTEL_SHA="$OTEL_SHA"' in deploy
    # To samo dla kolektora OTel (PR #359 nie wszedł: kontener ze starym plikiem po wdrożeniu).
    assert 'OTEL_SHA="$(openssl dgst -sha256 -r otel/collector.yaml | cut -c1-64)"' in deploy
    otel = _services()["otel-collector"]
    assert cast(dict[str, str], otel["labels"]) == {
        "goatcash.otel-config-sha256": "${GOATCASH_OTEL_SHA:-brak}"
    }
    assert 'Strict-Transport-Security "max-age=31536000; includeSubDomains"' in app
    assert "-Server" in app


def test_web_dockerfile_is_pinned_and_unprivileged() -> None:
    text = WEB_DOCKERFILE.read_text(encoding="utf-8")
    bases = re.findall(r"^FROM (\S+) AS (\w+)$", text, re.M)
    assert [b[1] for b in bases] == ["build", "runtime"]
    assert bases[0][0] == bases[1][0]
    assert re.fullmatch(r"node:24\.\d+\.\d+-trixie-slim@sha256:[0-9a-f]{64}", bases[0][0])
    manager = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["packageManager"]
    assert f"npm install --global {manager}\n" in text
    assert "pnpm install --frozen-lockfile" in text
    runtime = text.split(" AS runtime", 1)[1]
    assert re.findall(r"^USER (\S+)$", runtime, re.M) == ["goatcash"]
    assert "/usr/local/bin/npm" in runtime
    assert re.findall(r"^COPY --from=build --chown=goatcash:goatcash (\S+)", runtime, re.M) == [
        "/repo/apps/web/.next/standalone",
        "/repo/apps/web/.next/static",
        "/repo/apps/web/public",
    ]
    assert len(re.findall(r"^COPY ", runtime, re.M)) == 3
    assert runtime.rstrip().endswith('CMD ["node", "apps/web/server.js"]')
    assert "pnpm" not in runtime.replace("bez pnpm", "")
    ignore = (ROOT / "apps/web/Dockerfile.dockerignore").read_text(encoding="utf-8")
    rules = [ln for ln in ignore.splitlines() if ln and not ln.startswith("#")]
    assert rules[0] == "*"
    assert [r for r in rules if r.startswith("!")] == [
        "!package.json",
        "!pnpm-lock.yaml",
        "!pnpm-workspace.yaml",
        "!apps/web",
        "!packages/contracts",
    ]
    for rule in ("**/node_modules", "**/.env*", "apps/web/e2e", "apps/web/test"):
        assert rule in rules, rule


def test_ci_builds_scans_and_signs_web_image() -> None:
    job = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])["images"]
    strategy = cast(dict[str, dict[str, list[dict[str, str]]]], job["strategy"])
    matrix = strategy["matrix"]["include"]
    # drugi audyt E12b, U7: obraz panelu (wystawiony do internetu) także bez HIGH
    assert {
        "service": "web",
        "dockerfile": "apps/web/Dockerfile",
        "severity": "HIGH,CRITICAL",
    } in matrix
    assert {m["service"] for m in matrix} == {"platform", "executor", "web"}
    assert all("CRITICAL" in m["severity"] for m in matrix)
    steps = cast(list[dict[str, object]], job["steps"])
    files = [
        cast(dict[str, str], s["with"])["file"] for s in steps if "build-push" in str(s.get("uses"))
    ]
    assert files == ["${{ matrix.dockerfile }}"] * 3
    trivy = [s for s in steps if "trivy-action" in str(s.get("uses"))]
    assert len(trivy) == 2
    for step in trivy:
        assert "if" not in step
        assert cast(dict[str, str], step["with"])["exit-code"] == "1"
        assert cast(dict[str, str], step["with"])["severity"] == "${{ matrix.severity }}"
        # inne drogi wyłączenia skanu sekretów (scanners, skip-*, własna konfiguracja) zamknięte
        assert set(cast(dict[str, str], step["with"])) == {
            "image-ref",
            "severity",
            "ignore-unfixed",
            "exit-code",
            "format",
            "trivyignores",
        }
        assert cast(dict[str, str], step["with"])["trivyignores"] == ".github/trivyignore.yaml"
        assert "env" not in step
    # Trivy domyślnie wczytuje te pliki z katalogu roboczego (recenzja Trivy, R6)
    for name in ("trivy.yaml", ".trivyignore", ".trivyignore.yaml", "trivy-secret.yaml"):
        assert not (ROOT / name).exists(), name


# Pliki SDK Anthropic, w których Trivy zgłosił `gcp-service-account` (docstring
# `{"type": "service_account"}`; CI PR #229, commit 8cdd37e).
_SDK = "/app/.venv/lib/python3.12/site-packages/anthropic/"
_FALSE_POSITIVES = [
    _SDK + "resources/beta/agents/__pycache__/agents.cpython-312.pyc",
    _SDK + "resources/beta/agents/agents.py",
    _SDK + "types/beta/agent_create_params.py",
    _SDK + "types/beta/agent_update_params.py",
    _SDK + "types/beta/beta_managed_agents_agent.py",
    _SDK + "types/beta/beta_managed_agents_session_agent.py",
    _SDK + "types/beta/beta_managed_agents_session_thread_agent.py",
]


def test_trivy_ignore_is_narrow() -> None:
    """Wyjątek tylko dla reguły GCP i dokładnie 7 plików (recenzja Trivy, R1 i R4)."""
    cfg = yaml.safe_load((ROOT / ".github" / "trivyignore.yaml").read_text(encoding="utf-8"))
    assert set(cfg) == {"secrets"}  # bez wyjątków podatności, błędnej konfiguracji i licencji
    entries = cast(list[dict[str, object]], cfg["secrets"])
    assert len(entries) == 1
    assert set(entries[0]) == {"id", "paths", "statement"}
    assert entries[0]["id"] == "gcp-service-account"
    paths = cast(list[str], entries[0]["paths"])
    assert paths == _FALSE_POSITIVES  # dokładne ścieżki: bez wzorców i katalogów
    assert all("*" not in p and "?" not in p and not p.endswith("/") for p in paths)


def test_deploy_verifies_web_signature_and_smokes_panel() -> None:
    job = job_by_name(load_wf("deploy-staging.yml"), "deploy")
    runs = "\n".join(str(s.get("run", "")) for s in cast(list[dict[str, object]], job["steps"]))
    steps = cast(list[dict[str, object]], job["steps"])
    assert runs
    verify = next(str(s["run"]) for s in steps if "cosign verify" in str(s.get("run", "")))
    assert "for service in platform web; do" in verify
    assert "goatcash-${service}:sha-${GITHUB_SHA}" in verify
    assert "||" not in verify
    panel = next(str(s["run"]) for s in steps if "app.goatcash.app" in str(s.get("run", "")))
    code = "\n".join(ln for ln in panel.splitlines() if not ln.strip().startswith("#"))
    assert "curl -fsS --max-time 15 https://app.goatcash.app/ 2>/dev/null || true" in code
    assert "grep -q 'To nie jest porada inwestycyjna' <<<\"$body\"" in code
    assert code.rstrip().endswith("exit 1")
    assert code.count("exit 0") == 1
    for step in steps:
        assert "continue-on-error" not in step
    deploy = (ROOT / "infra/compose/staging/deploy.sh").read_text(encoding="utf-8")
    assert "smoke() { smoke_api && smoke_web; }" in deploy
    web_smoke = deploy.split("smoke_web() {", 1)[1].split("\n}\n", 1)[0]
    # Adres z deploy-hosts.env (E16, ADR-0015; test_production.py).
    assert "https://${WEB_HOST}:${PORT}/" in web_smoke
    assert "grep -q 'To nie jest porada inwestycyjna' <<<\"$body\"" in web_smoke
    assert web_smoke.rstrip().endswith("return 1")
    assert web_smoke.count("return 0") == 1
    assert 'if compose "$TAG" up -d --wait --remove-orphans && smoke; then' in deploy


def test_deploy_smoke_rejects_cloudflare_script_in_panel_html() -> None:
    """Drugi audyt E12b, U1: skrypt Cloudflare Web Analytics był w HTML panelu tylko przy
    przeglądarkowych nagłówkach, więc zwykły `curl` go nie widział. Test dymny wdrożenia
    pobiera HTML jak przeglądarka i pada, gdy skrypt wraca (np. po zmianie w konsoli)."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("deploy-staging.yml"), "deploy")["steps"]
    )
    step = next(s for s in steps if "cloudflareinsights" in str(s.get("run", "")))
    code = "\n".join(ln for ln in str(step["run"]).splitlines() if not ln.strip().startswith("#"))
    assert "curl -fsS --max-time 15 https://app.goatcash.app/" in code
    assert "-H 'Accept: text/html" in code
    assert "-H 'User-Agent: Mozilla/5.0" in code
    # bez wyciszania: błąd pobrania i brak treści strony też zatrzymują krok
    assert "||" not in code
    assert "grep -q 'To nie jest porada inwestycyjna' <<<\"$html\"" in code
    assert "if grep -q 'cloudflareinsights' <<<\"$html\"; then" in code
    assert code.split("cloudflareinsights' <<<", 1)[1].split("fi", 1)[0].rstrip().endswith("exit 1")
    assert "if" not in step
    assert "continue-on-error" not in step
    # po teście dymnym panelu (strona już odpowiada), przed końcem joba
    names = [str(s.get("run", "")) for s in steps]
    smoke = next(i for i, r in enumerate(names) if "test dymny panelu z internetu" in r)
    assert names.index(str(step["run"])) == smoke + 1


def test_gate_timeout_has_margin_for_g1() -> None:
    """Drugi audyt E12b, U12: G1 na macOS trwał do 23 min przy limicie 30 (zapas 23%), więc
    temu jobowi 45 min. 08.12.2026 G1 na ubuntu: na main do 29 min, na #251 przerwany po
    30 min, więc też 45 min. 14.12.2026 (#317) G1 na macOS 40–41 min i przerwany po 45 min,
    więc 60 min. 02.01.2027 G6 na ubuntu 17–27 min na main i przerwany po 30 min na #628
    (po OWASP ZAP 737 s), więc 45 min. Pozostałe bramki zostają przy 30 min. Od 16.12.2026
    job `gate` biegnie tylko na Linuksie (G1 do 31 min), a macOS ma własne limity
    w `gate-macos` (test niżej)."""
    jobs = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])
    gate = jobs["gate"]
    expr = "${{ matrix.gate == '1' && 60 || matrix.gate == '6' && 45 || 30 }}"
    assert gate["timeout-minutes"] == expr
    matrix = cast(dict[str, object], cast(dict[str, object], gate["strategy"])["matrix"])
    assert {"1", "6"} <= set(cast(list[str], matrix["gate"]))


def _playwright_targets() -> set[str]:
    """Cele Makefile, które uruchamiają Playwright (`$(PLAYWRIGHT)` w przepisie celu)."""
    targets: set[str] = set()
    current = ""
    for line in (ROOT / "Makefile").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"^([A-Za-z0-9_-]+):", line):
            current = m.group(1)
        elif line.startswith("\t") and "$(PLAYWRIGHT)" in line and current:
            targets.add(current)
    return targets


def _gates_needing_browser() -> set[str]:
    targets = _playwright_targets()
    needing: set[str] = set()
    for path in (ROOT / "gates").glob("G*.yaml"):
        gate = cast(dict[str, object], yaml.safe_load(path.read_text(encoding="utf-8")))
        checks = cast(list[dict[str, object]], gate.get("checks") or [])
        runs = " ".join(str(c.get("run", "")) for c in checks)
        if any(re.search(rf"\bmake -s {re.escape(t)}\b", runs) for t in targets):
            needing.add(path.stem.removeprefix("G"))
    return needing


@pytest.mark.parametrize("job_id", ["gate", "gate-next"])
def test_gate_jobs_install_chromium_for_every_playwright_gate(job_id: str) -> None:
    """Bramka z testami Playwright w macierzy joba musi mieć krok instalacji Chromium; po
    przeniesieniu G12p2 i G6p2 z `gate-next` do `gate` warunek kroku został przy `12p`
    i G12p2 padła na `main` (PR #234, lekcja rozszerzenia 07.12.2026). Joba `gate-next`
    nie ma, gdy żadna bramka nie jest w toku (po G10p, 08.12.2026); wraca z nowym etapem."""
    needing = _gates_needing_browser()
    assert {"12p", "12p2", "12p3", "6p2"} <= needing, needing  # samokontrola wykrywania
    jobs = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])
    assert "gate" in jobs, "job `gate` (zaliczone bramki w ci-ok) musi istnieć"
    if job_id not in jobs:
        return
    job = jobs[job_id]
    matrix = cast(dict[str, object], cast(dict[str, object], job["strategy"])["matrix"])
    gates = {str(g) for g in cast(list[object], matrix["gate"])}
    steps = cast(list[dict[str, object]], job["steps"])
    conditions = " ".join(
        str(s.get("if", "")) for s in steps if "playwright install" in str(s.get("run", ""))
    )
    missing = sorted(g for g in gates & needing if f"matrix.gate == '{g}'" not in conditions)
    assert not missing, f"{job_id}: bramki z Playwright bez instalacji Chromium: {missing}"


def _gate_macos() -> dict[str, object]:
    jobs = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])
    return jobs["gate-macos"]


def _macos_groups() -> list[dict[str, object]]:
    strategy = cast(dict[str, dict[str, object]], _gate_macos()["strategy"])
    return cast(list[dict[str, object]], strategy["matrix"]["include"])


def test_gate_macos_runs_every_gate_of_gate_job_exactly_once() -> None:
    """16.12.2026 (ADR-0013, koordynacja): 19 jobów macOS na przebieg przy 5 równoległych
    runnerach macOS konta czekało w kolejce do 207 min, więc na macOS bramki biegną w 4 grupach.
    Każda bramka z joba `gate` (Linux, dowód) musi być na macOS dokładnie raz: nowa bramka
    dodana tylko do `gate` cicho straciłaby sprawdzenie przenośności."""
    jobs = cast(dict[str, dict[str, object]], load_wf("ci.yml")["jobs"])
    matrix = cast(dict[str, object], cast(dict[str, object], jobs["gate"]["strategy"])["matrix"])
    linux = [str(g) for g in cast(list[object], matrix["gate"])]
    macos = [str(g) for grp in _macos_groups() for g in cast(list[object], grp["bramki"])]
    assert sorted(macos) == sorted(linux), (sorted(macos), sorted(linux))
    assert len(macos) == len(set(macos))
    assert all(grp["bramki"] for grp in _macos_groups()), "pusta grupa bramek"
    assert _gate_macos()["env"] == {"BRAMKI": "${{ join(matrix.bramki, ' ') }}"}
    names = [str(grp["grupa"]) for grp in _macos_groups()]
    assert len(names) == len(set(names))
    # Mniej grup niż limit równoległych runnerów macOS konta (plan Free: 5).
    assert len(names) <= 4


def test_gate_macos_uses_system_tools_and_timeout() -> None:
    job = _gate_macos()
    assert job["runs-on"] == "macos-15"
    assert job["timeout-minutes"] == "${{ matrix.limit }}"
    # Zapas wobec sumy dawnych jobów (komentarz w ci.yml): panel do 40 min, reszta do 39 min.
    limits = {str(grp["grupa"]): grp["limit"] for grp in _macos_groups()}
    assert limits == {"g1": 60, "panel": 85, "dane": 60, "modele": 60}, limits
    strategy = cast(dict[str, object], job["strategy"])
    assert strategy["fail-fast"] is False
    # Czerwona bramka na macOS musi dać czerwone `ci-ok` (wynik joba w `needs`).
    assert "continue-on-error" not in job
    steps = cast(list[dict[str, object]], job["steps"])
    assert all("continue-on-error" not in s for s in steps)
    assert any("brew install libomp" in str(s.get("run", "")) for s in steps)
    # Grupa z G1 (najdłuższa bramka) jest osobno, bez innych bramek.
    g1 = next(grp for grp in _macos_groups() if "1" in cast(list[object], grp["bramki"]))
    assert g1["bramki"] == ["1"]


def test_gate_macos_installs_chromium_for_playwright_groups() -> None:
    needing = _gates_needing_browser()
    assert {"12p", "12p2", "12p3", "6p2"} <= needing, needing  # samokontrola wykrywania
    for grp in _macos_groups():
        gates = {str(g) for g in cast(list[object], grp["bramki"])}
        assert grp["przegladarka"] is bool(gates & needing), grp
    steps = cast(list[dict[str, object]], _gate_macos()["steps"])
    install = [s for s in steps if "playwright install" in str(s.get("run", ""))]
    assert len(install) == 1
    assert install[0]["if"] == "matrix.przegladarka"


def _run_macos_gate_step(
    tmp_path: Path, fail: set[str], bramki: str = "1 8p 9p"
) -> tuple[int, list[str], str]:
    """Krok joba `gate-macos` z atrapą `make` (zapisuje wywołania, pada dla `fail`)."""
    tmp_path.mkdir()
    steps = cast(list[dict[str, object]], _gate_macos()["steps"])
    script = next(str(s["run"]) for s in steps if "make gate G=" in str(s.get("run", "")))
    calls = tmp_path / "calls.txt"
    paths = tmp_path / "path.txt"
    failing = " ".join(f"G={g}" for g in sorted(fail))
    # Atrapa jako funkcja eksportowana do bash: ma pierwszeństwo przed PATH, więc krok może
    # ustawić PATH jak na macOS (`/bin:/usr/bin` na początku), a test widzi każde wywołanie.
    fake_make = (
        "() { "
        'if [ "$1" = "--version" ]; then echo "GNU Make 3.81"; return 0; fi; '
        f'echo "$2" >> "{calls}"; echo "$PATH" >> "{paths}"; '
        f'for f in {failing or "brak"}; do [ "$2" = "$f" ] && return 2; done; '
        "return 0; }"
    )
    env = {**os.environ, "BRAMKI": bramki, "BASH_FUNC_make%%": fake_make}
    bash = shutil.which("bash") or "bash"
    # Jak `shell: bash` w GitHub Actions: bash --noprofile --norc -eo pipefail {0}.
    res = subprocess.run(  # noqa: S603  # skrypt z ci.yml w repo, atrapa make
        [bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    done = calls.read_text().split() if calls.exists() else []
    seen = paths.read_text().split() if paths.exists() else []
    assert all(p.startswith("/bin:/usr/bin:") for p in seen), seen
    return res.returncode, done, res.stdout


def test_gate_macos_step_runs_all_gates_and_fails_on_any(tmp_path: Path) -> None:
    """Błąd jednej bramki nie zatrzymuje kolejnych (pełny obraz w jednym przebiegu), a krok
    kończy się błędem z listą niezaliczonych (`bash -e`, jak `shell: bash` w Actions)."""
    code, done, _ = _run_macos_gate_step(tmp_path / "ok", set())
    assert code == 0
    assert done == ["G=1", "G=8p", "G=9p"]
    code, done, out = _run_macos_gate_step(tmp_path / "blad", {"8p"})
    assert code != 0
    assert done == ["G=1", "G=8p", "G=9p"]
    assert "niezaliczone na macOS: G8p" in out
    # Pusta lista bramek (np. pusta grupa) nie może dać zielonego kroku.
    code, done, _ = _run_macos_gate_step(tmp_path / "pusta", set(), bramki="")
    assert code != 0
    assert done == []


def test_otel_collector_respects_grafana_burst_limit() -> None:
    """Alert „Kontener bazy lub Valkey niedostępny” od 10.12.2026: Grafana Cloud (Free)
    odrzucała paczki 42 808 próbek przy limicie 15 000 (staging-logs 17.12.2026)."""
    config = yaml.safe_load((ROOT / "infra/compose/staging/otel/collector.yaml").read_text("utf-8"))
    batch = config["processors"]["batch"]
    assert 0 < batch["send_batch_max_size"] <= 5000
    assert batch["send_batch_size"] <= batch["send_batch_max_size"]


def test_otel_collector_keeps_every_metric_of_dashboards_and_alerts_and_nothing_more() -> None:
    """Plan Free Grafany Cloud: pełny zestaw metryk eksporterów przekraczał limit aktywnych serii
    i 1500 próbek/s (HTTP 429, staging-logs 18.12.2026), więc część danych, także pg_up
    i redis_up, przepadała. Każdy job wysyła tylko metryki z listy `keep`, a lista obejmuje
    każdą metrykę użytą w pulpitach i alertach (infra/terraform/observability)."""
    config = yaml.safe_load((ROOT / "infra/compose/staging/otel/collector.yaml").read_text("utf-8"))
    jobs = {
        job["job_name"]: job
        for job in config["receivers"]["prometheus"]["config"]["scrape_configs"]
    }
    assert set(jobs) == {"node", "brain", "postgres", "valkey"}
    keep: dict[str, re.Pattern[str]] = {}
    for name, job in jobs.items():
        (rule,) = job["metric_relabel_configs"]
        assert rule["action"] == "keep"
        assert rule["source_labels"] == ["__name__"]
        assert ".*" not in rule["regex"]  # bez przepuszczania wszystkiego
        keep[name] = re.compile(rule["regex"])  # Prometheus dopasowuje całą nazwę
    observability = ROOT / "infra/terraform/observability"
    sources = [observability / "main.tf", *sorted((observability / "dashboards").glob("*.json"))]
    used: set[str] = set()
    for path in sources:
        used |= set(re.findall(r"\b(?:node|pg|redis)_[A-Za-z0-9_]+", path.read_text("utf-8")))
        used |= set(
            re.findall(r"\bgoatcash_[a-z0-9_]+_(?:seconds|bytes|total)\b", path.read_text("utf-8"))
        )
    assert {"pg_up", "redis_up", "node_cpu_seconds_total"} <= used
    assert "goatcash_backup_last_success_timestamp_seconds" in used
    job_of = {"node": "node", "pg": "postgres", "redis": "valkey", "goatcash": "node"}
    for metric in sorted(used):
        job = "brain" if metric.startswith("goatcash_brain_") else job_of[metric.split("_", 1)[0]]
        assert keep[job].fullmatch(metric), f"{metric} odrzucana przez filtr jobu {job}"
    # filtr naprawdę zawęża: typowe metryki spoza pulpitów nie przechodzą
    for job, metric in (
        ("node", "node_scrape_collector_duration_seconds"),
        # mózg sam pisze swój plik: nie może podać cudzej metryki ani swojej cudzym kanałem
        ("brain", "goatcash_backup_last_success_timestamp_seconds"),
        ("node", "goatcash_brain_last_cycle_timestamp_seconds"),
        ("postgres", "pg_settings_max_connections"),
        ("valkey", "redis_commands_duration_seconds_total"),
    ):
        assert not keep[job].fullmatch(metric)


def test_api_websocket_frames_are_small() -> None:
    """WebSocket /v1/stream jest jednokierunkowy: uvicorn api przyjmuje od klienta ramki
    najwyżej 4 KiB i kolejkę 1 (domyślne 16 MiB × 200 połączeń to ok. 3 GB; recenzja W3)."""
    compose = yaml.safe_load((ROOT / "infra/compose/staging/compose.yaml").read_text("utf-8"))
    command = compose["services"]["api"]["command"]
    assert command[command.index("--ws-max-size") + 1] == "4096"
    assert command[command.index("--ws-max-queue") + 1] == "1"
    assert "--workers" not in command  # limity połączeń strumienia w pamięci jednego procesu


def test_lab_report_is_manual_offline_and_writes_only_registry() -> None:
    """Laboratorium M2 (decyzja M48): jak stream-report, ale z jednym wolumenem do zapisu
    (rejestr prób labdata); historia tylko do odczytu, bez sieci, niska waga CPU, stała
    konfiguracja bez wejść ręcznych (dowód G20b)."""
    text = (WF / "lab-report.yml").read_text(encoding="utf-8")
    wf = load_wf("lab-report.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "report")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for flag in (
        "--rm",
        "--cpus 1",
        "--cpu-shares 128",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--read-only",
        "--network none",
        "-v goatcash_streamdata:/data/stream:ro",
        "-v goatcash_labdata:/data/lab ",
        "--name goatcash-lab",
        "--pids-limit 64",
        "--pull never",
    ):
        assert flag in runs
    assert runs.count(" -v ") == 2
    assert "for exchange in okx bybit; do" in runs
    assert "set -o pipefail" in runs  # błąd ssh nie znika za `tee` (recenzja G20b, uwaga 1)
    assert "--market perp" in runs
    assert "${{" not in runs
    key_steps = [s for s in steps if "STAGING_SSH_KEY" in yaml.safe_dump(s)]
    assert len(key_steps) == 1
    cleanup = steps[-1]
    assert cleanup.get("if") == "always()"
    assert "rm -f ~/.ssh/id_ed25519" in str(cleanup.get("run"))
    for forbidden in ("SOPS_AGE_KEY", "psql", "compose exec", "deploy.sh", "rsync"):
        assert forbidden not in text
    dockerfile = (ROOT / "services" / "platform" / "Dockerfile").read_text(encoding="utf-8")
    assert "/data/lab" in dockerfile  # nowy wolumen dziedziczy właściciela goatcash z obrazu


@pytest.mark.parametrize(
    "name",
    ["brain-study.yml", "brain-study-limit.yml", "brain-frozen.yml"],
)
def test_brain_study_is_offline_readonly_and_fails_loudly(name: str) -> None:
    """Badanie M3 (krok M3 c) i jedna próba na zamrożonym okresie (dowód G20c): ten sam
    kontener co lab-report, polecenie brain study, pipefail (błąd ssh nie znika za `tee`)."""
    text = (WF / name).read_text(encoding="utf-8")
    wf = load_wf(name)
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "report")
    assert job["environment"] == "staging"
    steps = cast(list[dict[str, object]], job["steps"])
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for flag in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "-v goatcash_streamdata:/data/stream:ro",
        "-v goatcash_labdata:/data/lab ",
        "set -o pipefail",
        "python -m goatcash.brain study",
    ):
        assert flag in runs
    assert runs.count(" -v ") == 2
    assert "${{" not in runs
    assert steps[-1].get("if") == "always()"
    assert ("--frozen" in runs) == (name == "brain-frozen.yml")
    assert ("--entry limit" in runs) == (name == "brain-study-limit.yml")  # M61
    assert "--exits" not in runs  # BA-18: raty tylko po wygranym porównaniu `plans`
    for forbidden in ("SOPS_AGE_KEY", "psql", "compose exec", "deploy.sh", "rsync"):
        assert forbidden not in text


@pytest.mark.parametrize("command", ["regime", "critic", "plans", "crash"])
def test_brain_reports_only_read_history(command: str) -> None:
    """Pomiar detektora (BA2), krytyk (BA5), porównanie planów (BA-18) i krachy (BA3): bez sieci,
    historia tylko do odczytu, zapis tylko do rejestru prób."""
    text = (WF / f"brain-{command}.yml").read_text(encoding="utf-8")
    wf = load_wf(f"brain-{command}.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    assert cast(dict[str, object], wf["concurrency"])["group"] == "labdata"
    job = job_by_name(wf, "report")
    assert job["environment"] == "staging"
    # dowody G21a porównują kod z obrazem na serwerze, więc pobierają repozytorium (tylko odczyt)
    evidence = f"brain-{command}" in MEASURED
    assert job["permissions"] == {"id-token": "write"} | ({"contents": "read"} if evidence else {})
    steps = cast(list[dict[str, object]], job["steps"])
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    for flag in (
        "--rm",
        "--cpus 1",
        "--cpu-shares 128",
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--pull never",
        "-v goatcash_streamdata:/data/stream:ro",
        "set -o pipefail",
        f"python -m goatcash.brain {command}",
    ):
        assert flag in runs
    assert runs.count("docker run") == 1
    assert ("python -m goatcash.brain crash-live " in runs) == (command == "crash")
    assert runs.count("python -m goatcash.brain ") == (2 if command == "crash" else 1)
    assert runs.count(" -v ") == (1 if command in {"regime", "crash"} else 2)
    assert ("-v goatcash_labdata:/data/lab " in runs) == (command in {"critic", "plans"})
    assert runs.count("-v goatcash_streamdata:/data/stream:ro") == runs.count("docker run")
    assert "${{" not in runs
    assert steps[-1].get("if") == "always()"
    assert "rm -f ~/.ssh/id_ed25519" in str(steps[-1].get("run"))
    upload = [s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
    assert [s.get("if") for s in upload] == ["always()"]
    for forbidden in ("SOPS_AGE_KEY", "psql", "compose exec", "deploy.sh", "rsync"):
        assert forbidden not in text


@pytest.mark.parametrize(
    "name",
    [
        "lab-report.yml",
        "brain-study.yml",
        "brain-study-limit.yml",
        "brain-frozen.yml",
    ],
)
def test_labdata_workflows_share_concurrency_and_keep_report(name: str) -> None:
    """Recenzja G20c (Ś10, P1): jeden przebieg naraz pisze do rejestru prób (wspólna grupa,
    plus `flock` w rejestrze), a raport trafia do artefaktu także przy błędzie."""
    wf = load_wf(name)
    assert cast(dict[str, object], wf["concurrency"])["group"] == "labdata"
    steps = cast(list[dict[str, object]], job_by_name(wf, "report")["steps"])
    upload = [s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
    assert len(upload) == 1
    assert upload[0].get("if") == "always()"


def test_load_test_staging_is_manual_main_only_and_bounded() -> None:
    """E15-5 i E15-2 (rozmowa 09, recenzja docs/recenzje/E15-pr3.md): k6 na serwerze w sieci
    `goatcash_front` z limitami, ZAP z runnera z ograniczonym tempem; tylko ręcznie i tylko
    z main, przed startem sprawdzenie, że nie trwa wdrożenie; polecenia zdalne stałe, dane tylko
    przez plik env; sprzątanie po anulowaniu."""
    text = (WF / "load-test-staging.yml").read_text(encoding="utf-8")
    wf = load_wf("load-test-staging.yml")
    assert wf["permissions"] == {}
    assert set(cast(dict[str, object], wf["on"])) == {"workflow_dispatch"}
    assert wf["concurrency"] == {"group": "load-test-staging", "cancel-in-progress": False}
    k6 = job_by_name(wf, "k6-staging")
    zap = job_by_name(wf, "zap-full-staging")
    for job in (k6, zap):
        assert str(job["if"]).startswith("github.ref == 'refs/heads/main' && ")
        assert "timeout-minutes" in job
        # wspólna grupa z deploy-staging anulowałaby czekające wdrożenie (recenzja R4)
        assert "concurrency" not in job
    assert k6["environment"] == "staging"
    assert k6["permissions"] == {"id-token": "write", "actions": "read"}
    # ZAP bez sekretów i bez środowiska (skan z zewnątrz, jak internet)
    assert "environment" not in zap
    assert "secrets." not in yaml.safe_dump(zap)
    assert zap["permissions"] == {"actions": "read", "contents": "read"}
    steps = cast(list[dict[str, object]], k6["steps"])
    assert cast(dict[str, object], steps[0]["with"])["persist-credentials"] is False
    # żaden blok run nie rozwija wyrażeń GitHuba (wejścia tylko przez env)
    for job in (k6, zap):
        for step in cast(list[dict[str, object]], job["steps"]):
            assert "${{" not in str(step.get("run", ""))
    remote = [str(s["run"]) for s in steps if "ssh goatcash-staging" in str(s.get("run", ""))]
    assert len(remote) == 5  # beta10/smoke, soak-start, soak-wynik, soak-stop, sprzątanie
    for run in remote:
        if "| tee" in run:
            assert "set -o pipefail" in run  # kod ssh, nie tee (recenzja R2)
    cleanup = next(s for s in steps if "sprzątanie po przerwanym k6" in str(s.get("name", "")))
    assert str(cleanup["if"]).startswith("(cancelled() || failure())")
    assert "docker rm -f goatcash-k6-run" in str(cleanup["run"])
    runs = [r for r in remote if "docker run" in r]
    assert len(runs) == 2
    for run in runs:
        for flag in (
            "--cpus 0.5",
            "--memory 768m",
            "--memory-swap 768m",
            "--pids-limit 256",
            "--user 10001:10001",
            "--read-only",
            "--cap-drop ALL",
            "--security-opt no-new-privileges",
            '--env-file "$d/env"',
        ):
            assert flag in run
        assert run.count("--network ") == 1
        assert "--network goatcash_front" in run
        for forbidden in ("--privileged", "--pid ", "--pid=", "--ipc", "--cap-add", "docker.sock"):
            assert forbidden not in run
        # każde montowanie tylko z katalogu testu, wszystko poza wynikami tylko do odczytu
        mounts = re.findall(r' -v "?([^ ]+)', run)
        soak = "docker run -d --name goatcash-k6-soak" in run
        assert len(mounts) == (4 if soak else 3)
        assert all(m.startswith("$d/") for m in mounts), mounts
        assert all(m.endswith(':ro"') for m in mounts if "/out:" not in m), mounts
    # smoke i beta10 nie startują w trakcie soak (recenzja R9); pułapka sprząta po zerwaniu
    beta = next(r for r in remote if "goatcash-k6-run" in r and "mktemp" in r)
    assert 'docker container inspect goatcash-k6-soak >/dev/null 2>&1; then echo "FAIL' in beta
    assert 'trap "exit 129" HUP PIPE TERM' in beta
    assert '> "$d/k6.log" 2>&1' in beta
    # identyfikator aktywa: dokładnie jeden i cały w postaci UUID (recenzja R3), przed stałymi
    assert "if length == 1 then .[0]" in text
    assert (
        '[[ "$asset" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]' in text
    )
    assert "printf 'ASSET_ID=%s\\nPROFILE=%s" in text
    assert "sha256sum -c -" in text
    assert "5ca3433e8201da72a284aaa241a1bb5fb47f4abb4e384d39410ddd8062f49b90" in text
    # przed ciężkim startem: nie trwa deploy-staging (k6 i ZAP); soak: lista wdrożeń
    assert text.count("actions/workflows/deploy-staging.yml/runs?per_page=20") == 2
    assert "deploy-staging.yml/runs?per_page=50&created=>=$od" in text
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "docker compose up",
        "docker compose run",
        "docker compose restart",
        "AllowTcpForwarding yes",
        "ssh -L",
        "ssh -W",
    ):
        assert forbidden not in text


def test_load_test_staging_soak_runs_in_bounded_portions() -> None:
    """Soak 24 h jako 48 porcji k6 po 30 min (rozmowa 09, 30.12.2026): jeden przebieg 24 h
    przekracza limit pamięci kontenera 768 MiB, bo k6 trzyma wszystkie próbki metryk Trend."""
    text = (WF / "load-test-staging.yml").read_text(encoding="utf-8")
    assert (
        '--entrypoint /bin/sh "ghcr.io/miloszpiekarski/goatcash-platform:$tag" /k6/soak.sh' in text
    )
    assert '-v "$d/soak.sh:/k6/soak.sh:ro"' in text
    assert "k6 beta10.js soak.sh env" in text
    soak_sh = (ROOT / "tests" / "k6" / "soak.sh").read_text(encoding="utf-8")
    assert 'n="${SOAK_PORCJE:-48}"' in soak_sh
    assert '-e "SOAK_PORCJA=$i"' in soak_sh
    assert 'exit "$zly"' in soak_sh
    # soak-wynik: porcje po kolei 1..48, bez dowiązań z katalogu kontenera (recenzja U5, U6),
    # podsumowanie JSON każdej porcji w logu (R6, U1), kod kontenera na krok
    assert 'i=1; while [ "$i" -le 48 ]; do f="$d/out/porcja-$i.log"' in text
    assert '[ ! -L "$f" ]' in text
    assert '[ ! -L "$j" ]' in text
    assert 'cat "$j"' in text
    assert "GOMEMLIMIT=600MiB" in text
    assert "26 hours ago" in text  # 48 porcji × ok. 31 min > 24 h (U4)
    beta = (ROOT / "tests" / "k6" / "beta10.js").read_text(encoding="utf-8")
    assert 'duration: "30m"' in beta
    assert 'n="${SOAK_PORCJE:-48}"' in soak_sh  # 48 × 30 min = 24 h
    assert 'PROFILE === "soak"' in beta  # bez podmetryk per endpoint w soak (pamięć k6)


def test_load_test_staging_soak_stop_keeps_threshold_names() -> None:
    """soak-stop (soak 31.12.2026): przerwanie najpierw zatrzymuje kontener i pokazuje porcje
    z progami (te same pliki co soak-wynik po końcu, bez dowiązań), dopiero potem sprząta;
    inaczej nazwa przekroczonego progu przepada razem z katalogiem wyników."""
    wf = load_wf("load-test-staging.yml")
    steps = cast(list[dict[str, object]], job_by_name(wf, "k6-staging")["steps"])
    stop = next(str(s["run"]) for s in steps if s.get("if") == "inputs.akcja == 'soak-stop'")
    assert "set -o pipefail" in stop
    i_stop = stop.index("docker stop -t 30 goatcash-k6-soak")
    i_show = stop.index('sed -n "/THRESHOLDS/,/TOTAL RESULTS/p" "$f"')
    i_json = stop.index('cat "$j"')
    i_rm = stop.index("docker rm -f goatcash-k6-soak")
    i_clean = stop.index('rm -rf "$d"')
    assert i_stop < i_show < i_json < i_rm < i_clean
    assert '[ -L "$d/out/kody" ] || cat "$d/out/kody"' in stop
    assert '[ ! -L "$f" ]' in stop
    assert '[ ! -L "$j" ]' in stop


def test_load_test_staging_zap_is_throttled_and_proves_reach() -> None:
    """Pełny ZAP (E15-2): tempo w limicie odczytu 300/min per IP, dowód, że skan widział
    aplikację (blokada Cloudflare nie daje pustego PASS; recenzja E15-pr3, R5),
    0 alertów wysokich."""
    text = (WF / "load-test-staging.yml").read_text(encoding="utf-8")
    # ZAP: tempo w limicie odczytu, dowód zasięgu (recenzja R5) i 0 alertów wysokich
    assert "scanner.threadPerHost=1" in text
    assert "scanner.delayInMs=300" in text
    assert "jq -e '(.paths | length) >= 20'" in text
    zap = job_by_name(yaml.safe_load(text), "zap-full-staging")
    steps = cast(list[dict[str, object]], zap["steps"])
    names = [str(s.get("uses", s.get("name", ""))) for s in steps]
    checkout = next(i for i, n in enumerate(names) if n.startswith("actions/checkout@"))
    assert steps[checkout]["with"] == {"persist-credentials": False}
    scan = next(s for s in steps if "zap-api-scan.py" in str(s.get("run", "")))
    assert checkout < steps.index(scan)
    run = str(scan["run"])
    # ocena w skrypcie z testami (scripts/tests/test_zap_ocena.py), po obu skanach
    assert (
        "python3 -I scripts/zap_ocena.py --fp tests/zap/falszywe-alarmy.json \\\n"
        "  zap/zap-api.log:20:zap/zap-api.json zap/zap-app.log:5:zap/zap-app.json"
    ) in run
    assert run.rstrip().endswith("zap/zap-app.log:5:zap/zap-app.json")
    assert "|| true" not in run.split("zap_ocena.py")[1]
    # porażka oceny kończy job porażką (recenzja E15-pr4, R8)
    assert run.startswith("set -euo pipefail\n")
    assert all("continue-on-error" not in s for s in steps)
    assert "continue-on-error" not in zap


def test_features_bench_is_manual_readonly_one_off_and_leaves_nothing() -> None:
    """Pomiar cyklu cech na A1 (E5): tylko ręcznie, bez wejść, środowisko staging, jednorazowy
    kontener usługi worker (sesja tylko do odczytu w kodzie `bench`), kod przez pipefail, bez
    zmian na serwerze."""
    text = (WF / "features-bench.yml").read_text(encoding="utf-8")
    wf = load_wf("features-bench.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    job = job_by_name(wf, "features-bench")
    assert job["environment"] == "staging"
    assert job["permissions"] == {"id-token": "write"}
    steps = cast(list[dict[str, object]], job["steps"])
    bench = next(str(s["run"]) for s in steps if "goatcash.features bench" in str(s.get("run", "")))
    assert "set -o pipefail" in bench
    assert "docker compose run --rm --no-deps -T worker python -m goatcash.features bench" in bench
    assert "df -h /srv/goatcash" in bench  # zapas miejsca przed ciężkim zapisem (#573)
    assert "${{" not in bench
    for forbidden in (
        "SOPS_AGE_KEY",
        "psql",
        "deploy.sh",
        "rsync",
        "docker compose up",
        "restart",
        "exec -T",
        "recompute",
        "readonly",
    ):
        assert forbidden not in text


def test_llm_eval_blocks_second_paid_run_in_month() -> None:
    """Budżet W3 (decyzja właściciela 29.12.2026, 5 USD/mies., z tego 1,5 USD na ewaluacje):
    przed płatnym krokiem `llm-eval` sprawdza, czy w miesiącu była już ewaluacja; limit
    przebiegu 1,5 USD; tylko odczyt Actions (bez zapisu i bez innych uprawnień)."""
    wf = load_wf("llm-eval.yml")
    assert wf["permissions"] == {}
    job = job_by_name(wf, "llm-eval")
    assert job["permissions"] == {"actions": "read"}
    steps = cast(list[dict[str, object]], job["steps"])
    names = [str(s.get("name", "")) for s in steps]
    guard = next(i for i, n in enumerate(names) if n.startswith("limit W3"))
    paid = next(i for i, n in enumerate(names) if n.startswith("ewaluacja na prawdziwym modelu"))
    assert guard < paid
    script = str(steps[guard]["run"])
    assert "ewaluacja na prawdziwym modelu" in script  # ta sama nazwa kroku co płatny
    assert "exit 1" in script
    assert "ANTHROPIC_API_KEY" not in str(steps[guard])  # klucz tylko w płatnym kroku
    assert "--cap-usd 1.5" in str(steps[paid]["run"])


NOW_MONTH = datetime.now(UTC).strftime("%Y-%m")


def _w3_step(  # noqa: PLR0913
    tmp_path: Path,
    paid: dict[str, str],
    attempt: str = "1",
    *,
    created: str = NOW_MONTH + "-01",
    started: str | None = NOW_MONTH + "-01T00:00:05Z",
    rerun: bool = False,
) -> int:
    """Krok „limit W3” z `news-eval.yml` z podstawionym `gh`, który jak GitHub filtruje po `created`
    i pokazuje tylko ostatnią próbę, gdy nie ma `filter=all`. `paid`: plik workflow → wynik płatnego
    kroku; `rerun`: po nim przebieg ponowiono i ostatnia próba nic nie zapłaciła."""
    steps = cast(
        list[dict[str, object]], job_by_name(load_wf("news-eval.yml"), "news-eval")["steps"]
    )
    script = str(steps[0]["run"])
    if shutil.which("jq") is None:  # pragma: no cover
        pytest.skip("brak jq")
    fake = tmp_path / "gh"
    data = tmp_path / "data"
    data.mkdir()
    for n, (wf, result) in enumerate(paid.items(), start=1):
        runs = [{"id": n, "created_at": created}, {"id": 99, "created_at": created}]
        (data / f"{wf}.json").write_text(json.dumps({"workflow_runs": runs}))
        step = {
            "name": "ewaluacja na prawdziwym modelu (x)",
            "conclusion": result or None,
            "started_at": started,
        }
        jobs = [{"steps": [step]}]
        if rerun:
            jobs.append({"steps": [{**step, "conclusion": "skipped"}]})
        (data / f"{n}.json").write_text(json.dumps({"jobs": jobs}))
    fake.write_text(
        "#!/usr/bin/env bash\n"
        'name="$(echo "$2" | sed -E "s#.*(workflows|actions/runs)/([^/]+)/.*#\\2#")"\n'
        'case "$2" in\n'
        '*workflows*) from="$(echo "$2" | sed -nE "s#.*created=%3E%3D([0-9-]+).*#\\1#p")"\n'
        '  pre=".workflow_runs |= map(select(.created_at >= \\"${from:-9}\\"))" ;;\n'
        "*filter=all*) pre=. ;;\n"
        '*) pre=".jobs |= [last]" ;;\n'
        "esac\n"
        f'exec jq -r "$pre | $4" "{data}/$name.json"\n'
    )
    fake.chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "REPO": "o/r", "RUN_ID": "99"}
    return subprocess.run(  # noqa: S603 (skrypt z workflow)
        ["/bin/bash", "-e", "-c", script],
        env={**env, "ATTEMPT": attempt},
        capture_output=True,
        check=False,
    ).returncode


@pytest.mark.parametrize(
    ("llm", "news", "code"),
    [
        ("skipped", "skipped", 0),
        ("success", "skipped", 1),
        ("skipped", "failure", 1),
        ("skipped", "cancelled", 1),
        ("", "skipped", 1),  # jeszcze trwa
    ],
)
def test_news_eval_pays_at_most_once_a_month(
    tmp_path: Path, llm: str, news: str, code: int
) -> None:
    assert _w3_step(tmp_path, {"llm-eval.yml": llm, "news-eval.yml": news}) == code


def test_news_eval_counts_the_month_of_paying(tmp_path: Path) -> None:
    paid = {"llm-eval.yml": "success", "news-eval.yml": "skipped"}
    now = datetime.now(UTC)
    old = (now - timedelta(days=32)).strftime("%Y-%m-%d")
    cases: list[tuple[dict[str, object], int]] = [
        ({"rerun": True}, 1),  # zapłacony, potem ponowiony bez płacenia
        ({"created": old}, 1),  # stary przebieg ponowiony i zapłacony w tym miesiącu
        ({"created": old, "started": old + "T10:00:00Z"}, 0),  # zapłacony w zeszłym miesiącu
        ({"started": None}, 1),  # brak daty: raczej nie płacić
    ]
    for n, (how, code) in enumerate(cases):
        folder = tmp_path / str(n)
        folder.mkdir()
        assert _w3_step(folder, paid, **how) == code, how  # pyright: ignore[reportArgumentType]


def test_news_eval_does_not_pay_when_github_is_silent_or_run_is_repeated(tmp_path: Path) -> None:
    free = {"llm-eval.yml": "skipped", "news-eval.yml": "skipped"}
    (tmp_path / "a").mkdir()
    assert _w3_step(tmp_path / "a", free, attempt="2") == 1
    (tmp_path / "b").mkdir()
    assert _w3_step(tmp_path / "b", {"llm-eval.yml": "skipped"}) != 0  # brak odpowiedzi API


def test_news_eval_is_manual_and_shows_the_key_only_to_the_paid_step() -> None:
    wf = load_wf("news-eval.yml")
    assert wf["on"] == {"workflow_dispatch": None}
    assert wf["permissions"] == {}
    assert wf["concurrency"] == {"group": "llm-eval", "cancel-in-progress": False}
    job = job_by_name(wf, "news-eval")
    assert job["permissions"] == {"actions": "read"}
    assert job["environment"] == "staging"
    assert "env" not in job
    steps = cast(list[dict[str, object]], job["steps"])
    (paid,) = [i for i, s in enumerate(steps) if "ANTHROPIC_API_KEY" in str(s)]
    assert str(steps[paid]["name"]).startswith("ewaluacja na prawdziwym modelu")
    assert str(steps[0]["name"]).startswith("limit W3")
    assert paid > 0
    assert all(
        "continue-on-error" not in s and ("if" not in s or i > paid) for i, s in enumerate(steps)
    )
    assert "--cap-usd 0.5 " in str(steps[paid]["run"])
