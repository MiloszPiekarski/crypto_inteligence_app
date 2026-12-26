"""Reguły alertów Grafany (infra/terraform/observability): każde zapytanie Prometheus jest
typu instant (próg działa tylko na jednej wartości; bez tego Grafana zgłasza „only reduced
data can be alerted on”, sprawdzone na staging 24.11.2026), a nazwy alertów używane przez
alert-drill.yml istnieją."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "infra" / "terraform" / "observability" / "main.tf"


def rules() -> list[str]:
    text = MAIN.read_text(encoding="utf-8")
    return re.split(r"\n  rule \{", text)[1:]


def test_every_prometheus_query_is_instant() -> None:
    found = rules()
    assert len(found) == 7
    for rule in found:
        query = rule.split('ref_id         = "C"')[0]
        assert "instant = true" in query, rule.splitlines()[1]
        assert "range   = false" in query or "range = false" in query, rule.splitlines()[1]


def test_no_multi_argument_aggregations() -> None:
    """`min(a, b)` nie jest poprawnym PromQL (błąd parse na staging 24.11.2026)."""
    text = MAIN.read_text(encoding="utf-8")
    assert not re.search(r"\bmin\(\s*min\(", text)


def test_alert_drill_names_exist() -> None:
    drill = (ROOT / ".github" / "workflows" / "alert-drill.yml").read_text(encoding="utf-8")
    names = re.findall(r'"(Dysk zajety > 80%|Kontener bazy lub Valkey niedostepny)"', drill)
    text = MAIN.read_text(encoding="utf-8")
    assert len(set(names)) == 2
    for name in set(names):
        assert f'name           = "{name}"' in text or f'name      = "{name}"' in text


def test_retention_alert_matches_pgbackrest_config() -> None:
    """Próg alertu retencji wynika z pgbackrest.conf: 30 dni + tydzień między pełnymi kopiami
    + zapas. Zmiana retencji bez zmiany progu (albo odwrotnie) ma paść tutaj."""
    conf = (ROOT / "infra/compose/staging/postgres/pgbackrest.conf").read_text(encoding="utf-8")
    assert "repo1-retention-full-type=time\n" in conf
    match = re.search(r"^repo1-retention-full=(\d+)$", conf, re.M)
    assert match
    days = int(match.group(1))
    rule = next(r for r in rules() if '"Retencja kopii nie dziala"' in r)
    assert "min(goatcash_backup_oldest_timestamp_seconds)) / 86400" in rule
    assert f"params = [{days + 7 + 2}]" in rule
    assert 'no_data_state  = "Alerting"' in rule
    backup = (ROOT / "infra/compose/staging/backup.sh").read_text(encoding="utf-8")
    assert "goatcash_backup_oldest_timestamp_seconds {oldest}" in backup


def test_brain_alert_watches_the_metric_the_brain_writes() -> None:
    """Nazwa metryki, katalog i wolumen muszą się zgadzać w czterech miejscach, inaczej alarm
    milczy albo wyje bez powodu."""
    staging = ROOT / "infra/compose/staging"
    rule = next(r for r in rules() if '"Mozg AI nie zapisuje decyzji > 20 min"' in r)
    service = (ROOT / "services/platform/src/goatcash/brain/_impl/service.py").read_text("utf-8")
    match = re.search(r'^METRIC = "([a-z_]+)"$', service, re.M)
    assert match
    assert f"(time() - max({match.group(1)})) / 60" in rule
    assert 'no_data_state  = "Alerting"' in rule
    # wstrzymana dokładnie tak długo, jak mózg czeka na zaliczony pomiar detektora
    regime = (ROOT / "services/platform/src/goatcash/brain/_impl/regime.py").read_text("utf-8")
    measured = re.search(r'^MEASURED = "(.*)"$', regime, re.M)
    paused = re.search(r"^\s*is_paused\s*= (true|false)$", rule, re.M)
    assert measured
    assert paused
    assert (paused.group(1) == "true") == (measured.group(1) == "")
    # próg dłuższy niż najdłuższe sprawdzanie dziennika przy wdrożeniu
    up = (staging / "brain-up.sh").read_text(encoding="utf-8")
    longest = max(int(s) for s in re.findall(r'^\s*out="\$\(brain \S+ (\d+) replay', up, re.M))
    threshold = re.search(r"params = \[(\d+)\]", rule)
    assert threshold
    assert int(threshold.group(1)) * 60 >= longest + 300
    services = yaml.safe_load((staging / "compose.yaml").read_text("utf-8"))["services"]
    command = services["brain"]["command"]
    folder = command[command.index("--metrics-dir") + 1]
    assert f"brainmetrics:{folder}" in services["brain"]["volumes"]
    exporter = services["brain-exporter"]
    assert exporter["volumes"] == ["brainmetrics:/textfile:ro"]
    assert "--collector.textfile.directory=/textfile" in exporter["command"]
    # mózg pisze plik sam, więc nie może podać cudzej metryki, np. udanej kopii (recenzja BA6)
    assert not any("brainmetrics" in v for v in services["node-exporter"]["volumes"])
    collector = yaml.safe_load((staging / "otel/collector.yaml").read_text("utf-8"))
    jobs = {
        j["job_name"]: j for j in collector["receivers"]["prometheus"]["config"]["scrape_configs"]
    }
    assert jobs["brain"]["static_configs"] == [{"targets": ["brain-exporter:9100"]}]
    (only,) = jobs["brain"]["metric_relabel_configs"]
    assert (only["regex"], only["action"]) == (match.group(1), "keep")
    assert not re.fullmatch(jobs["node"]["metric_relabel_configs"][0]["regex"], match.group(1))
    docker = (ROOT / "services/platform/Dockerfile").read_text(encoding="utf-8")
    assert re.search(rf"chown goatcash:goatcash .*{folder}\b", docker)


def _queries() -> list[str]:
    """Wszystkie wyrażenia PromQL: panele pulpitów i reguły alertów."""
    out: list[str] = []
    for path in sorted((MAIN.parent / "dashboards").glob("*.json")):
        for panel in json.loads(path.read_text(encoding="utf-8"))["panels"]:
            out += [str(t["expr"]) for t in panel.get("targets", []) if "expr" in t]
    out += re.findall(r'expr\s*=\s*"((?:[^"\\]|\\.)*)"', MAIN.read_text(encoding="utf-8"))
    return out


def test_counter_functions_use_otlp_counter_names() -> None:
    """Metryki trafiają do Grafana Cloud przez OTLP, a Grafana dodaje `_total` do liczników
    (monotonic sum; „OTLP format considerations”). `rate()` albo `increase()` na nazwie bez
    `_total` nie ma danych: panel „Transakcje / s” pokazywał „No data” (04.12.2026)."""
    queries = _queries()
    assert len(queries) >= 12  # kontrola: pulpity i reguły zostały przeczytane
    used = [
        name
        for q in queries
        for name in re.findall(r"\b(?:rate|irate|increase)\(\s*([a-zA-Z_:][a-zA-Z0-9_:]*)", q)
    ]
    assert used  # kontrola: są zapytania na licznikach
    assert [n for n in used if not n.endswith("_total")] == []
