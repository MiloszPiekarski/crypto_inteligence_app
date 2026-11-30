"""Generator wartości referencyjnych kolorów dla `scripts/tests/test_design_tokens.py`.

Liczy niezależnie od `scripts/design_tokens.py`, dwiema bibliotekami:
colour-science (Lab, CIEDE2000, macierze Machado 2009) i colorspacious (druga implementacja
symulacji daltonizmu; asercja zgodności z colour-science do 1e-6 dla każdego koloru).
Nie jest uruchamiany w CI (biblioteki spoza zależności projektu). Uruchomienie:

    uv run --no-project --with colour-science==0.4.7 --with colorspacious==1.1.2 \
      python docs/praca/gui/narzedzia/referencje_kolorow.py \
      > scripts/tests/fixtures/design_tokens_reference.json
"""

import json
import sys
import warnings

import colour  # type: ignore[import-not-found]
import numpy as np
from colorspacious import cspace_convert  # type: ignore[import-not-found]

warnings.simplefilter("ignore")

COLORS = [
    "#1565C0", "#BF360C", "#0B6E4F", "#C0392B", "#000000", "#FFFFFF", "#777777", "#FF0000",
    "#00FF00", "#0000FF", "#D55E00", "#0072B2", "#F5F6F8", "#9B1C31", "#FFF4D6", "#123456",
    "#ABCDEF", "#808000", "#0A0503", "#08090A", "#010203",
]  # fmt: skip
KINDS = {
    "protanopia": ("Protanomaly", "protanomaly"),
    "deuteranopia": ("Deuteranomaly", "deuteranomaly"),
    "tritanopia": ("Tritanomaly", "tritanomaly"),
}
PAIRS = [
    ("#1565C0", "#BF360C"),
    ("#0B6E4F", "#C0392B"),
    ("#0072B2", "#D55E00"),
    ("#FF0000", "#00FF00"),
    ("#777777", "#808000"),
]
D65 = colour.CCS_ILLUMINANTS["CIE 1931 2 Degree Standard Observer"]["D65"]


def hx(h):
    return np.array([int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)])


def lab_lin(rgb_linear):
    xyz = colour.RGB_to_XYZ(rgb_linear, colour.RGB_COLOURSPACES["sRGB"], apply_cctf_decoding=False)
    return colour.XYZ_to_Lab(xyz, D65)


def sim(h, kind):
    return np.clip(colour.matrix_cvd_Machado2009(kind, 1.0) @ colour.models.eotf_sRGB(hx(h)), 0, 1)


def r(v):
    return [round(float(x), 10) for x in v]


def main():
    out = {
        "zrodlo": f"colour-science {colour.__version__} i colorspacious 1.1.2; generator "
        "docs/praca/gui/narzedzia/referencje_kolorow.py",
        "kolory": {},
    }
    for c in COLORS:
        entry = {"lab": r(lab_lin(colour.models.eotf_sRGB(hx(c)))), "cvd": {}}
        for k, (name_colour, name_cs) in KINDS.items():
            s = sim(c, name_colour)
            cs = cspace_convert(
                hx(c), {"name": "sRGB1+CVD", "cvd_type": name_cs, "severity": 100}, "sRGB1"
            )
            if not np.allclose(s, colour.models.eotf_sRGB(np.clip(cs, 0, 1)), atol=1e-6):
                raise SystemExit(f"colour-science i colorspacious różnią się: {c} {k}")
            entry["cvd"][k] = {"rgb_liniowe": r(s), "lab": r(lab_lin(s))}
        out["kolory"][c] = entry
    out["pary_cvd_delta_e2000"] = [
        {
            "a": a,
            "b": b,
            **{
                k: round(
                    float(
                        colour.delta_E(
                            lab_lin(sim(a, v[0])), lab_lin(sim(b, v[0])), method="CIE 2000"
                        )
                    ),
                    10,
                )
                for k, v in KINDS.items()
            },
        }
        for a, b in PAIRS
    ]
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
