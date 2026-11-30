"""Buduje code.js wtyczki Figmy z plików repo (makiety lo-fi SVG i tokeny kolorów).

Uruchomienie z katalogu repo: uv run python docs/praca/gui/narzedzia/figma-wtyczka/build.py
Wynik: code.js obok manifest.json (poza repo, .gitignore). Import w aplikacji Figma:
Plugins → Development → Import plugin from manifest…
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GUI = ROOT / "docs/praca/gui"
VIEWS = ["przeglad", "aktywo", "laboratorium", "metody"]
PARTS = ["lib", "components", "steps", "views", "main"]


def main() -> None:
    lofi = {v: (GUI / "lofi" / f"{v}.svg").read_text("utf-8") for v in VIEWS}
    tokens = json.loads((ROOT / "apps/web/design/tokens.json").read_text("utf-8"))
    colors = {k: v["$value"] for k, v in tokens["color"].items() if not k.startswith("$")}
    data = (
        f"const LOFI = {json.dumps(lofi, ensure_ascii=False)};\n"
        f"const COLORS = {json.dumps(colors)};\n"
    )
    code = data + "".join((HERE / "src" / f"{p}.js").read_text("utf-8") for p in PARTS)
    (HERE / "code.js").write_text(code, "utf-8")
    print(f"code.js: {len(code)} znaków, {len(colors)} kolorów, {len(lofi)} makiety lo-fi")


if __name__ == "__main__":
    main()
