"""Kontrola kompletności SBOM (scripts/sbom.py, E15-3): każda luka musi zostać wykryta."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import sbom  # noqa: E402


def _repo(tmp: Path) -> Path:
    (tmp / "apps/web").mkdir(parents=True)
    (tmp / "uv.lock").write_text(
        "version = 1\n"
        '[[package]]\nname = "FastAPI"\nversion = "0.165.0"\nsource = { registry = "x" }\n'
        '[[package]]\nname = "pydantic_core"\nversion = "2.41.0"\nsource = { registry = "x" }\n'
        '[[package]]\nname = "goatcash"\nversion = "0.1.0"\n'
        'source = { editable = "services/platform" }\n',
        encoding="utf-8",
    )
    (tmp / "apps/web/package.json").write_text(
        json.dumps(
            {
                "dependencies": {
                    "next": "16.4.6",
                    "@better-auth/passkey": "1.7.27",
                    "@goatcash/contracts": "workspace:*",
                },
                "devDependencies": {"vitest": "4.1.0"},
            }
        ),
        encoding="utf-8",
    )
    (tmp / "pnpm-lock.yaml").write_text(
        "---\nlockfileVersion: '9.0'\npackages:\n"
        "  next@16.4.6:\n    resolution: {}\n"
        "  '@better-auth/passkey@1.7.27(better-auth@1.7.27)':\n    resolution: {}\n"
        "  vitest@4.1.0:\n    resolution: {}\n"
        "  glob@7.2.3:\n    resolution: {}\n"
        "---\nlockfileVersion: '9.0'\nimporters: {}\n",
        encoding="utf-8",
    )
    return tmp


def _comp(kind: str, name: str, version: str, path: str = "/uv.lock") -> dict[str, Any]:
    return {
        "name": name,
        "version": version,
        "purl": f"pkg:{kind}/{name}@{version}",
        "properties": [{"name": "syft:location:0:path", "value": path}],
    }


def _bom(tmp: Path, comps: list[dict[str, Any]], spec: str = "1.6") -> Path:
    p = tmp / "bom.json"
    p.write_text(
        json.dumps({"bomFormat": "CycloneDX", "specVersion": spec, "components": comps}),
        encoding="utf-8",
    )
    return p


def _full() -> list[dict[str, Any]]:
    return [
        _comp("pypi", "fastapi", "0.165.0"),
        _comp("pypi", "pydantic-core", "2.41.0"),
        _comp("npm", "next", "16.4.6", "/pnpm-lock.yaml"),
        _comp("npm", "@better-auth/passkey", "1.7.27", "/pnpm-lock.yaml"),
        _comp("npm", "vitest", "4.1.0", "/pnpm-lock.yaml"),
        _comp("npm", "glob", "7.2.3", "/pnpm-lock.yaml"),  # tylko w pliku blokad (pośrednia)
    ]


def test_complete_sbom_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    assert sbom.verify_repo(_bom(tmp_path, _full()), root) == []


@pytest.mark.parametrize("drop", range(6))
def test_every_missing_package_is_detected(tmp_path: Path, drop: int) -> None:
    root = _repo(tmp_path)
    comps = _full()
    del comps[drop]
    assert sbom.verify_repo(_bom(tmp_path, comps), root)


def test_wrong_version_is_detected(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    comps = _full()
    comps[0] = _comp("pypi", "fastapi", "0.164.0")
    assert any("uv.lock" in e for e in sbom.verify_repo(_bom(tmp_path, comps), root))


@pytest.mark.parametrize(
    "path", ["/.tools/bin/trivy", "/.venv/lib/x/METADATA", "/apps/web/node_modules/a/package.json"]
)
def test_tool_directories_are_rejected(tmp_path: Path, path: str) -> None:
    root = _repo(tmp_path)
    comps = [*_full(), _comp("golang", "github.com/x/y", "1.0.0", path)]
    assert any("spoza produktu" in e for e in sbom.verify_repo(_bom(tmp_path, comps), root))


def test_unpinned_web_dependency_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "apps/web/package.json").write_text(
        json.dumps({"dependencies": {"next": "^16.4.6"}}), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="przypięty"):
        sbom.verify_repo(_bom(tmp_path, _full()), root)


@pytest.mark.parametrize(
    "header",
    [{"bomFormat": "SPDX", "specVersion": "1.6"}, {"bomFormat": "CycloneDX", "specVersion": "1.2"}],
)
def test_wrong_format_fails(tmp_path: Path, header: dict[str, str]) -> None:
    p = tmp_path / "x.json"
    p.write_text(json.dumps({**header, "components": []}), encoding="utf-8")
    with pytest.raises(SystemExit):
        sbom.load(p)


def test_image_sbom_rules(tmp_path: Path) -> None:
    ok = [_comp("deb", f"lib{i}", "1") for i in range(40)] + [
        _comp("pypi", f"p{i}", "1") for i in range(20)
    ]
    assert sbom.verify_image(_bom(tmp_path, ok)) == []
    assert sbom.verify_image(_bom(tmp_path, ok[:10]))  # za mało składników
    assert sbom.verify_image(
        _bom(tmp_path, [_comp("pypi", f"p{i}", "1") for i in range(60)])
    )  # bez systemu
    assert sbom.verify_image(
        _bom(tmp_path, [_comp("deb", f"d{i}", "1") for i in range(60)])
    )  # bez języka


def test_ci_generates_and_checks_image_sboms() -> None:
    """Job obrazów w ci.yml tworzy SBOM obu architektur, sprawdza go i zachowuje jako artefakt."""
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    for arch in ("amd64", "arm64"):
        assert f"sbom-${{{{ matrix.service }}}}-{arch}.cdx.json" in ci
    assert "scripts/sbom.py verify-image" in ci
    assert "name: sbom-${{ matrix.service }}" in ci
