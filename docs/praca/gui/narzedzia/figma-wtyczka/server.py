"""Lokalny odbiornik eksportu wtyczki Figmy (polecenie „6. Ustawienia eksportu”).

Wtyczka eksportuje ramki eksporterem Figmy (`exportAsync`) i wysyła bajty POST-em na
`http://localhost:8765/<ścieżka>`; serwer zapisuje je w ~/Downloads/goatcash-eksport.
Słucha tylko na 127.0.0.1 i przyjmuje wyłącznie ścieżki eksportu z README (lofi/, hifi/,
design-system.pdf).
"""

import http.server
from pathlib import Path

OUT = Path.home() / "Downloads" / "goatcash-eksport"


def allowed(rel: str) -> bool:
    return ".." not in rel and (rel == "design-system.pdf" or rel.startswith(("lofi/", "hifi/")))


class Handler(http.server.BaseHTTPRequestHandler):
    def _reply(self, code: int, body: bytes = b"") -> None:
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._reply(204)

    def do_POST(self) -> None:
        rel = self.path.lstrip("/")
        if not allowed(rel):
            self._reply(400)
            return
        data = self.rfile.read(int(self.headers["Content-Length"]))
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print("zapisano", rel, len(data), flush=True)
        self._reply(200, b"ok")


if __name__ == "__main__":
    http.server.HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
