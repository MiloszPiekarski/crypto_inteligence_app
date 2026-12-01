"""Lokalny odbiornik eksportu wtyczki Figmy (polecenie „6. Ustawienia eksportu”).

Wtyczka eksportuje ramki eksporterem Figmy (`exportAsync`) i wysyła bajty POST-em na
`http://localhost:8765/<ścieżka>`; serwer zapisuje je w ~/Downloads/goatcash-eksport.

Ograniczenia (audyt E12a, 01.12.2026):
- słucha tylko na 127.0.0.1;
- przyjmuje wyłącznie 18 ścieżek eksportu wynikających z `docs/praca/gui/widoki.yaml`
  (`check_gui.expected_exports`), bez prefiksu `eksport/`;
- przyjmuje tylko żądania z `Origin: null` (iframe wtyczki Figmy); strona WWW otwarta
  w przeglądarce ma własny origin i dostaje 403;
- odrzuca treść większą niż `MAX_BYTES` (413).

Uruchomienie z katalogu repo: `uv run python docs/praca/gui/narzedzia/figma-wtyczka/server.py`.
"""

from __future__ import annotations

import http.server
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "scripts"))

import check_gui  # noqa: E402 (ścieżka do scripts/ ustawiona wyżej)

OUT = Path.home() / "Downloads" / "goatcash-eksport"
PORT = 8765
MAX_BYTES = 20 * 1024 * 1024
ORIGIN = "null"


def allowed_paths() -> frozenset[str]:
    """Ścieżki eksportu względem katalogu eksportu, np. `lofi/przeglad.png`."""
    names = check_gui.expected_exports(check_gui.load_manifest(check_gui.GUI))
    return frozenset(n.removeprefix("eksport/") for n in names)


ALLOWED = allowed_paths()


class Handler(http.server.BaseHTTPRequestHandler):
    out: Path = OUT

    def _reply(self, code: int, body: bytes = b"") -> None:
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _origin_ok(self) -> bool:
        return self.headers.get("Origin") == ORIGIN

    def do_OPTIONS(self) -> None:
        self._reply(204 if self._origin_ok() else 403)

    def do_POST(self) -> None:
        if not self._origin_ok():
            self._reply(403, b"origin")
            return
        rel = self.path.lstrip("/")
        if rel not in ALLOWED:
            self._reply(400, b"sciezka")
            return
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0 or size > MAX_BYTES:
            self._reply(413, b"rozmiar")
            return
        data = self.rfile.read(size)
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print("zapisano", rel, len(data), flush=True)
        self._reply(200, b"ok")

    def log_message(self, format: str, *args: object) -> None:
        return


def serve(port: int = PORT, out: Path = OUT) -> http.server.HTTPServer:
    Handler.out = out
    return http.server.HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    serve().serve_forever()
