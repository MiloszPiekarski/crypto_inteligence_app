"""Lokalny skan OWASP ZAP API na danych testowych (E15): odtworzenie alertu bez stagingu.

Uruchamia `services/platform/tests/api/serwer_testowy.py` na 127.0.0.1, pobiera jego
specyfikację OpenAPI i skanuje ją `zap-api-scan.py` w Dockerze. Specyfikacja ma w `servers`
adres stagingu (`https://api.goatcash.app`), a ZAP bierze go stamtąd zamiast z adresu, pod
którym pobrał plik: tak 25.12.2026 lokalny skan wysłał żądania na staging
(`docs/recenzje/E15-pr4.md`, `docs/lekcje.md`). Trzy warstwy blokady:

1. `local_spec`: `servers` podmienione na adres lokalny, a każdy inny host w specyfikacji
   (`servers` na każdym poziomie) to odmowa przed startem ZAP; ZAP dostaje plik, nie URL;
2. `-O http://127.0.0.1:<port>` i `--add-host` domen GoatCash na 127.0.0.1;
3. `check_report`: jedyna witryna w raporcie jest lokalna, inaczej błąd.

    uv run python scripts/zap_lokalnie.py --out reports/zap-lokalnie [--bez-limitow]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
ZAP_IMAGE = (
    "zaproxy/zap-stable:2.17.1"
    "@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c"
)
DOMAINS = ("api.goatcash.app", "app.goatcash.app", "goatcash.app")
LOCAL_HOSTS = frozenset({"127.0.0.1"})


class RefusedError(Exception):
    """Skan mógłby wyjść poza 127.0.0.1: odmowa."""


def _server_urls(node: object) -> list[str]:
    """Adresy z każdego `servers` w specyfikacji (poziom główny, ścieżki, operacje)."""
    out: list[str] = []
    if isinstance(node, dict):
        d = cast(dict[str, Any], node)
        for key, value in d.items():
            if key == "servers" and isinstance(value, list):
                out += [
                    str(cast(dict[str, Any], s).get("url", ""))
                    for s in cast(list[object], value)
                    if isinstance(s, dict)
                ]
            else:
                out += _server_urls(value)
    elif isinstance(node, list):
        for item in cast(list[object], node):
            out += _server_urls(item)
    return out


def local_spec(spec: dict[str, Any], port: int) -> dict[str, Any]:
    """Specyfikacja z jedynym serwerem `http://127.0.0.1:<port>`; host spoza 127.0.0.1
    w zagnieżdżonych `servers` to odmowa (ZAP użyłby go dla tych ścieżek)."""
    out = dict(spec)
    out["servers"] = [{"url": f"http://127.0.0.1:{port}"}]
    for url in _server_urls(out):
        if urlsplit(url).hostname not in LOCAL_HOSTS:
            raise RefusedError(f"specyfikacja ma serwer spoza 127.0.0.1: {url!r}")
    return out


def check_report(report: dict[str, Any]) -> list[str]:
    names = [str(s.get("@name", "")) for s in report.get("site", [])]
    bad = [n for n in names if urlsplit(n).hostname not in LOCAL_HOSTS]
    if not names or bad:
        raise RefusedError(f"raport ZAP z witryną spoza 127.0.0.1 albo pusty: {names}")
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "zap-lokalnie")
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument(
        "--bez-limitow",
        action="store_true",
        help="Valkey niedostępny: backtest bez limitu liczby na godzinę (fail-open)",
    )
    args = parser.parse_args(argv)
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    out.chmod(0o777)  # ZAP w kontenerze pisze jako inny użytkownik
    env = dict(os.environ)
    env.pop("GOATCASH_VALKEY_URL", None)
    if args.bez_limitow:
        env["GOATCASH_VALKEY_URL"] = "redis://127.0.0.1:1/0"
    server = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            str(ROOT / "services/platform/tests/api/serwer_testowy.py"),
            "--port",
            str(args.port),
            "--tokens",
            str(out / "tokens.json"),
        ],
        env=env,
    )
    base = f"http://127.0.0.1:{args.port}"
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"{base}/openapi.json", timeout=2) as r:  # noqa: S310
                    spec = cast(dict[str, Any], json.load(r))
                break
            except OSError:
                time.sleep(1)
        else:
            print("FAIL: API nie wystartowało")
            return 1
        (out / "openapi.json").write_text(json.dumps(local_spec(spec, args.port)), "utf-8")
        hosts = [a for d in DOMAINS for a in ("--add-host", f"{d}:127.0.0.1")]
        cmd = [
            "docker", "run", "--rm", "--network", "host", *hosts,
            "-v", f"{out}:/zap/wrk:rw", ZAP_IMAGE,
            "zap-api-scan.py", "-t", "/zap/wrk/openapi.json", "-f", "openapi",
            "-O", base, "-J", "zap.json", "-r", "zap.html", "-I",
        ]  # fmt: skip
        with (out / "zap.log").open("w", encoding="utf-8") as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=False)  # noqa: S603
        names = check_report(json.loads((out / "zap.json").read_text(encoding="utf-8")))
        print(f"witryny w raporcie: {names}; raport i log w {out}")
    except RefusedError as e:
        print(f"ODMOWA: {e}")
        return 1
    finally:
        server.terminate()
        server.wait(timeout=30)
    return 0


if __name__ == "__main__":
    sys.exit(main())
