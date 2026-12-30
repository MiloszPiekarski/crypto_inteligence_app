"""Odbiornik eksportu wtyczki Figmy (`docs/praca/gui/narzedzia/figma-wtyczka/server.py`).

Audyt E12a (01.12.2026): tylko 18 ścieżek z `widoki.yaml`, tylko `Origin: null` (iframe
wtyczki), limit rozmiaru, zapis wyłącznie w katalogu eksportu.
"""

from __future__ import annotations

import http.client
import threading
from collections.abc import Iterator
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

import check_gui as cg
import pytest

SERVER = cg.ROOT / "docs" / "praca" / "gui" / "narzedzia" / "figma-wtyczka" / "server.py"


def _load() -> ModuleType:
    spec = spec_from_file_location("figma_eksport_server", SERVER)
    assert spec is not None
    assert spec.loader is not None
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


srv = _load()


@pytest.fixture
def server(tmp_path: Path) -> Iterator[tuple[int, Path]]:
    httpd = srv.serve(port=0, out=tmp_path)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield httpd.server_address[1], tmp_path
    finally:
        httpd.shutdown()
        httpd.server_close()


def _post(
    port: int, path: str, body: bytes = b"x", origin: str | None = "null"
) -> tuple[int, dict[str, str]]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/octet-stream"}
    if origin is not None:
        headers["Origin"] = origin
    conn.request("POST", path, body=body, headers=headers)
    r = conn.getresponse()
    r.read()
    hdrs = {k.lower(): v for k, v in r.getheaders()}
    conn.close()
    return r.status, hdrs


def test_allowed_paths_are_exactly_the_18_exports() -> None:
    expected = {p.removeprefix("eksport/") for p in cg.expected_exports(cg.load_manifest(cg.GUI))}
    assert expected == srv.ALLOWED
    assert len(srv.ALLOWED) == 18
    assert "design-system.pdf" in srv.ALLOWED


def test_saves_allowed_path(server: tuple[int, Path]) -> None:
    port, out = server
    status, hdrs = _post(port, "/hifi/przeglad-dane.png", b"\x89PNG")
    assert status == 200
    assert (out / "hifi" / "przeglad-dane.png").read_bytes() == b"\x89PNG"
    assert hdrs["access-control-allow-origin"] == "null"


@pytest.mark.parametrize(
    "path",
    [
        "/lofi/x.command",
        "/hifi/przeglad-dane.png.command",
        "/lofi/../../etc/x.png",
        "/lofi/%2e%2e/x.png",
        "/eksport/lofi/przeglad.png",
        "/README.md",
    ],
)
def test_rejects_path_outside_list(server: tuple[int, Path], path: str) -> None:
    port, out = server
    status, _ = _post(port, path)
    assert status == 400
    assert not any(out.rglob("*"))


@pytest.mark.parametrize("origin", ["https://example.com", "http://localhost:3000", None])
def test_rejects_other_origin(server: tuple[int, Path], origin: str | None) -> None:
    port, out = server
    status, hdrs = _post(port, "/lofi/przeglad.png", origin=origin)
    assert status == 403
    assert hdrs.get("access-control-allow-origin") != "*"
    assert not any(out.rglob("*"))


def test_rejects_too_large(server: tuple[int, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    port, out = server
    monkeypatch.setattr(srv, "MAX_BYTES", 10)
    status, _ = _post(port, "/lofi/przeglad.png", b"x" * 11)
    assert status == 413
    assert not any(out.rglob("*"))


def test_listens_only_on_loopback() -> None:
    httpd = srv.serve(port=0, out=Path("/nonexistent"))
    try:
        assert httpd.server_address[0] == "127.0.0.1"
    finally:
        httpd.server_close()
