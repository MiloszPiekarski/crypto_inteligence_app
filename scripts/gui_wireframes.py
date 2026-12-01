"""Makiety niskiej wierności GUI GoatCash jako SVG (E12a, bramka G12p, F-38).

Każdy widok z `docs/praca/gui/widoki.yaml` ma tu układ zgodny z `docs/praca/gui/ekrany.md`
(ramka 1440 px, 12 kolumn z `apps/web/design/tokens.json`). Pliki `docs/praca/gui/lofi/<id>.svg`
importuje się do Figmy (przeciągnięcie pliku na płótno); tam powstają makiety wysokiej
wierności. Wynik jest deterministyczny; `--check` sprawdza, że pliki w repo są aktualne.

Uruchomienie: `uv run python scripts/gui_wireframes.py [--check]`.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "praca" / "gui" / "lofi"

WIDTH = 1440
MARGIN = 32
GUTTER = 24
COLS = 12
COL_W = (WIDTH - 2 * MARGIN - (COLS - 1) * GUTTER) / COLS
DISCLAIMER = (
    "To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie informacyjnej; "
    "decyzje inwestycyjne należą do Ciebie."
)
INK = "#333333"
NBSP = "\N{NO-BREAK SPACE}"


def keep_spaces(s: str) -> str:
    """Ciągi spacji (2+) i spacje wiodące jako twarde spacje.

    Import SVG w Figmie zwija zwykłe spacje (E12a, audyt 01.12.2026: „[   ]” w formularzu
    lo-fi stracił odstęp i nawias); twardych spacji nie zwija.
    """
    return re.sub(r"(?:^ +)| {2,}", lambda m: NBSP * len(m.group()), s)


MUTED = "#777777"
LINE = "#999999"
FILL = "#F0F0F0"
FILL_DARK = "#DDDDDD"


def col(start: int, span: int) -> tuple[float, float]:
    """Pozycja x i szerokość dla kolumn start..start+span-1 (numeracja od 1)."""
    x = MARGIN + (start - 1) * (COL_W + GUTTER)
    return x, span * COL_W + (span - 1) * GUTTER


class Svg:
    def __init__(self, title: str) -> None:
        self.title = title
        self.parts: list[str] = []

    def rect(  # noqa: PLR0913, PLR0917 (geometria + styl, jak w SVG)
        self, x: float, y: float, w: float, h: float, fill: str = FILL, dash: bool = False
    ) -> None:
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" '
            f'fill="{fill}" stroke="{LINE}"{d}/>'
        )

    def text(  # noqa: PLR0913, PLR0917 (pozycja, treść i styl tekstu SVG)
        self, x: float, y: float, s: str, size: int = 14, weight: int = 400, color: str = INK
    ) -> None:
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}" xml:space="preserve">'
            f"{escape(keep_spaces(s))}</text>"
        )

    def line(self, pts: list[tuple[float, float]], color: str = LINE, dash: bool = False) -> None:
        d = ' stroke-dasharray="6 4"' if dash else ""
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.parts.append(
            f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="2"{d}/>'
        )

    def box(  # noqa: PLR0913, PLR0917 (kolumny siatki, pozycja, podpisy)
        self, start: int, span: int, y: float, h: float, label: str, note: str = ""
    ) -> None:
        x, w = col(start, span)
        self.rect(x, y, w, h)
        self.text(x + 12, y + 22, label, 14, 600)
        if note:
            self.text(x + 12, y + 42, note, 12, 400, MUTED)

    def render(self, height: float) -> str:
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height:.0f}" '
            f'viewBox="0 0 {WIDTH} {height:.0f}" font-family="Inter, system-ui, sans-serif">\n'
            f"<title>{escape(self.title)}</title>\n"
            f'<rect x="0" y="0" width="{WIDTH}" height="{height:.0f}" fill="#FFFFFF"/>\n'
        )
        return head + "\n".join(self.parts) + "\n</svg>\n"


def chrome(s: Svg, active: str) -> float:
    """Nagłówek i baner porady (na każdym widoku); zwraca y początku treści."""
    s.rect(0, 0, WIDTH, 64, FILL_DARK)
    s.text(MARGIN, 40, "GoatCash", 20, 600)
    x = 220.0
    for name in ("Przegląd rynku", "Laboratorium", "Metody i wiarygodność"):
        s.text(x, 40, name, 14, 600 if name == active else 400)
        if name == active:
            s.line([(x, 50), (x + 8.2 * len(name), 50)], INK)
        x += 8.2 * len(name) + 40
    s.rect(980, 16, 260, 32)
    s.text(992, 37, "Szukaj aktywa (symbol, nazwa)", 12, 400, MUTED)
    s.text(1260, 37, "Dane: 14:00 UTC", 12, 400, MUTED)
    s.rect(0, 64, WIDTH, 40, "#E8E8E8")
    s.text(MARGIN, 89, "ⓘ " + DISCLAIMER, 13, 600)
    s.text(1250, 89, "Jak liczymy oceny →", 13, 400)
    return 128.0


def footer(s: Svg, y: float) -> float:
    s.rect(0, y, WIDTH, 56, FILL)
    s.text(
        MARGIN,
        y + 33,
        "Źródła: OKX, Bybit (cena referencyjna, świece 1 h od 01.01.2023) · "
        "Metody i wiarygodność · "
        "To nie jest porada inwestycyjna.",
        12,
        400,
        MUTED,
    )
    return y + 56


def table(s: Svg, y: float, cols: list[str], rows: list[list[str]], note_last: str = "") -> float:
    x0, w = col(1, 12)
    s.rect(x0, y, w, 40 + 36 * (len(rows) + (1 if note_last else 0)), "#FFFFFF")
    step = w / len(cols)
    for i, c in enumerate(cols):
        s.text(x0 + 12 + i * step, y + 26, c, 13, 600)
    for r, row in enumerate(rows):
        yy = y + 40 + 36 * r
        s.line([(x0, yy), (x0 + w, yy)])
        for i, cell in enumerate(row):
            s.text(x0 + 12 + i * step, yy + 24, cell, 13)
    if note_last:
        yy = y + 40 + 36 * len(rows)
        s.line([(x0, yy), (x0 + w, yy)])
        s.text(x0 + 12, yy + 24, note_last, 13, 400, MUTED)
    return y + 40 + 36 * (len(rows) + (1 if note_last else 0))


def przeglad() -> str:
    s = Svg("Przegląd rynku (lo-fi)")
    y = chrome(s, "Przegląd rynku")
    s.text(MARGIN, y + 28, "Przegląd rynku", 32, 600)
    s.text(
        MARGIN, y + 60, "W ostatnich 24 h rośnie 12 z 20 par; 3 pary mają podwyższone ryzyko.", 18
    )
    s.text(
        MARGIN,
        y + 84,
        "Stan na 30.11.2026, 14:00 UTC (ostatnia zamknięta świeca 1 h)",
        13,
        400,
        MUTED,
    )
    y += 104
    cards = [
        ("Reżim rynku (BTC)", "trend wzrostowy · E7"),
        ("Ryzyko", "14 niskie · 3 podwyższone · 3 wysokie · E9"),
        ("Rosnące i spadające", "▲ 12   ▼ 7   ■ 1"),
        ("Jakość danych", "20/20 par z aktualnymi danymi"),
    ]
    for i, (label, note) in enumerate(cards):
        s.box(1 + 3 * i, 3, y, 72, label, note)
    y += 96
    s.rect(MARGIN, y, 300, 32)
    s.text(MARGIN + 12, y + 21, "Filtruj pary…", 12, 400, MUTED)
    y += 48
    cols = [
        "Aktywo",
        "Cena (USDT)",
        "Zmiana 24 h",
        "Wolumen 24 h",
        "Szansa wzrostu 24 h",
        "Ryzyko",
        "Reżim",
        "Dane",
    ]
    rows = [
        [
            "BTC Bitcoin",
            "96 412,10",
            "▲ +2,14%",
            "1,8 mld",
            "58% (E9)",
            "niskie",
            "trend wzrostowy",
            "aktualne",
        ],
        [
            "ETH Ethereum",
            "3 280,15",
            "▼ −0,82%",
            "920 mln",
            "47% blisko rzutu monetą",
            "podwyższone",
            "konsolidacja",
            "aktualne",
        ],
        [
            "SOL Solana",
            "182,40",
            "▲ +4,90%",
            "410 mln",
            "61%",
            "wysokie",
            "wysoka zmienność",
            "aktualne",
        ],
        [
            "XRP XRP",
            "2,31",
            "■ ±0,00%",
            "300 mln",
            "50% blisko rzutu monetą",
            "niskie",
            "konsolidacja",
            "aktualne",
        ],
        [
            "DOGE Dogecoin",
            "0,412",
            "brak danych ⓘ",
            "120 mln",
            "55%",
            "podwyższone",
            "trend spadkowy",
            "nieaktualne",
        ],
    ]
    y = table(
        s,
        y,
        cols,
        rows,
        "… 15 kolejnych par; sortowanie po każdej kolumnie, cały wiersz → strona aktywa",
    )
    return s.render(footer(s, y + 32))


def aktywo() -> str:  # noqa: PLR0915 (cały układ widoku w jednym miejscu)
    s = Svg("Strona aktywa (lo-fi)")
    y = chrome(s, "")
    s.text(MARGIN, y + 16, "Przegląd rynku / ETH", 13, 400, MUTED)
    s.text(MARGIN, y + 52, "ETH · Ethereum   3 280,15 USDT   ▼ −0,82% (24 h)", 28, 600)
    s.text(MARGIN, y + 78, "Dane aktualne · ostatnia świeca 30.11.2026, 14:00 UTC", 13, 400, MUTED)
    y += 100
    x, w = col(1, 8)
    s.rect(x, y, w, 420, "#FFFFFF")
    s.text(
        x + 12,
        y + 24,
        "Wykres ceny   [1h] [4h] [1d]    wskaźniki: [EMA 20] [EMA 50] [Bollinger] [RSI]",
        13,
        600,
    )
    pts = [
        (x + 20 + i * (w - 40) / 30, y + 200 + 60 * ((i * 7) % 5 - 2) / 2 - i * 2)
        for i in range(31)
    ]
    s.line(pts, INK)
    s.rect(x + 12, y + 320, w - 24, 88)
    s.text(x + 24, y + 344, "RSI (14)", 12, 600)
    rx, rw = col(9, 4)
    s.rect(rx, y, rw, 120)
    s.text(rx + 12, y + 24, "Ocena łączna (E9)", 13, 600)
    s.text(rx + 12, y + 56, "Szansa wzrostu w 24 h: 47%", 18, 600)
    s.text(rx + 12, y + 80, "blisko rzutu monetą · 5 z 5 agentów", 12, 400, MUTED)
    s.text(rx + 12, y + 100, "reżim: konsolidacja · ocena 14:00 UTC", 12, 400, MUTED)
    s.rect(rx, y + 136, rw, 150)
    s.text(rx + 12, y + 160, "Ryzyko: podwyższone", 16, 600)
    s.rect(rx + 12, y + 172, (rw - 24) / 3, 16, "#E8E8E8")
    s.rect(rx + 12 + (rw - 24) / 3, y + 172, (rw - 24) / 3, 16, "#BBBBBB")
    s.rect(rx + 12 + 2 * (rw - 24) / 3, y + 172, (rw - 24) / 3, 16, "#E8E8E8")
    s.text(rx + 12, y + 204, "niskie · [podwyższone] · wysokie", 12, 400, MUTED)
    s.text(rx + 12, y + 228, "• VaR 95% powyżej 6%", 12)
    s.text(rx + 12, y + 248, "• niezgoda agentów wysoka", 12)
    s.rect(rx, y + 302, rw, 118)
    s.text(rx + 12, y + 326, "⚠ Komunikaty", 13, 600)
    s.text(rx + 12, y + 350, "Zmienność wyższa niż w 90% dni od 2023 r.", 12)
    s.text(rx + 12, y + 372, "ⓘ Agenci różnią się w ocenie kierunku.", 12)
    y += 444
    x, w = col(1, 12)
    s.rect(x, y, w, 240, "#FFFFFF")
    s.text(x + 12, y + 24, "Scenariusze na 24 h (stożek q05–q95, q25–q75, mediana)", 13, 600)
    mid = x + w * 0.7
    s.line(
        [(x + 20 + i * (mid - x - 20) / 10, y + 130 + ((i * 3) % 4 - 2) * 6) for i in range(11)],
        INK,
    )
    s.parts.append(
        f'<polygon points="{mid:.1f},{y + 130:.1f} '
        f'{x + w - 140:.1f},{y + 50:.1f} {x + w - 140:.1f},{y + 210:.1f}" '
        f'fill="{FILL_DARK}" stroke="{LINE}" stroke-dasharray="6 4"/>'
    )
    s.parts.append(
        f'<polygon points="{mid:.1f},{y + 130:.1f} '
        f'{x + w - 140:.1f},{y + 88:.1f} {x + w - 140:.1f},{y + 160:.1f}" '
        f'fill="#BBBBBB" stroke="{LINE}"/>'
    )
    s.line([(mid, y + 130), (x + w - 140, y + 120)], INK)
    for dy, label in (
        (50, "q95: 3 412"),
        (88, "q75: 3 330"),
        (120, "mediana: 3 280"),
        (160, "q25: 3 226"),
        (210, "q05: 3 104"),
    ):
        s.text(x + w - 130, y + dy + 4, label, 12)
    s.text(
        x + 12,
        y + 232,
        "Za 24 h cena w 9 na 10 przypadków między 3 104 a 3 412 USDT (model, nie pewność).",
        12,
        400,
        MUTED,
    )
    y += 264
    s.text(MARGIN, y + 20, "Co mówią agenci", 20, 600)
    y += 36
    agents = [
        ("Trend (EMA, ADX)", "szansa wzrostu 44%"),
        ("Ryzyko i zmienność", "q05–q95: −5,4% … +4,0%"),
        ("Reżim (HMM)", "konsolidacja"),
        ("Historyczny (kNN)", "52% z 40 analogii"),
    ]
    # Trafność każdego agenta jak w tabeli widoku Metody (audyt E12a: wcześniej wszędzie 0,231).
    skill = [
        "Brier 0,231 (odniesienie 0,250)",
        "pokrycie q05–q95: 88% (cel 90%)",
        "Brier 0,248 (odniesienie 0,250)",
        "Brier 0,252 (odniesienie 0,250) · eksperym.",
    ]
    for i, (name, val) in enumerate(agents):
        bx, bw = col(1 + 3 * i, 3)
        s.rect(bx, y, bw, 170)
        s.text(bx + 12, y + 24, name, 14, 600)
        s.text(bx + 12, y + 50, val, 14)
        s.text(bx + 12, y + 74, skill[i], 12, 400, MUTED)
        s.text(bx + 12, y + 150, "[Dlaczego?]", 12, 600)
    y += 186
    x, w = col(1, 12)
    s.rect(x, y, w, 150)
    s.text(x + 12, y + 24, "Model ML (LightGBM, E8) · rozwinięte „Dlaczego?”", 14, 600)
    s.text(
        x + 12,
        y + 50,
        "Fakty: zwrot 24 h −0,8% · zmienność 30 d 3,1% · RSI 14 = 44 · ADX 14 = 17",
        12,
    )
    s.text(x + 12, y + 74, "Warunek unieważnienia: zamknięcie 1 h powyżej 3 420 USDT", 12)
    s.text(
        x + 12,
        y + 98,
        "as_of 30.11.2026 14:00 UTC · data_cutoff 14:00 UTC · wersja ml_forecaster 1.0.0",
        12,
        400,
        MUTED,
    )
    return s.render(footer(s, y + 182))


def laboratorium() -> str:
    s = Svg("Laboratorium (lo-fi)")
    y = chrome(s, "Laboratorium")
    s.text(MARGIN, y + 28, "Laboratorium: test strategii na historii", 32, 600)
    s.text(
        MARGIN,
        y + 60,
        "Sprawdź, jak prosta strategia zachowywałaby się w przeszłości. "
        "Wynik historyczny nie przesądza o przyszłych wynikach.",
        16,
    )
    y += 88
    x, w = col(1, 4)
    s.rect(x, y, w, 560)
    fields = [
        "Aktywo: [BTC ▾]",
        "Okres: [01.12.2024] – [30.11.2026]",
        "Strategia: (•) przecięcie EMA  ( ) kup i trzymaj",
        "               ( ) sygnał oceny łącznej",
        "EMA szybka: [20]   EMA wolna: [50]",
        "Stop-loss %: [   ]   Take-profit %: [   ]",
        "Prowizja taker: [0,10%]   Poślizg: [0,05%]",
    ]
    for i, f in enumerate(fields):
        s.text(x + 16, y + 36 + i * 56, f, 13)
    s.rect(x + 16, y + 480, w - 32, 44, "#BBBBBB")
    s.text(x + 32, y + 508, "Uruchom test na historii", 14, 600)
    metrics = [
        "Zwrot całkowity +38,2%", "CAGR +17,6%", "Sharpe 0,94", "Sortino 1,31",
        "Maks. obsunięcie −24,8%", "Trafność 41%", "Profit factor 1,42", "Transakcje 23",
    ]  # fmt: skip
    for i, m in enumerate(metrics):
        bx, bw = col(5 + 2 * (i % 4), 2)
        by = y + (i // 4) * 88
        s.rect(bx, by, bw, 76)
        s.text(bx + 10, by + 28, m, 13, 600)
        s.text(bx + 10, by + 54, "kup i trzymaj: …", 12, 400, MUTED)
    x, w = col(5, 8)
    cy = y + 184
    s.rect(x, cy, w, 220, "#FFFFFF")
    s.text(
        x + 12,
        cy + 24,
        "Krzywa kapitału: strategia (ciągła) i kup i trzymaj (przerywana); obsunięcia pod spodem",
        13,
        600,
    )
    s.line(
        [(x + 20 + i * (w - 40) / 20, cy + 170 - i * 5 - ((i * 5) % 3) * 8) for i in range(21)], INK
    )
    s.line(
        [(x + 20 + i * (w - 40) / 20, cy + 175 - i * 6 + ((i * 7) % 4) * 9) for i in range(21)],
        INK,
        dash=True,
    )
    ty = cy + 236
    s.rect(x, ty, w, 140, "#FFFFFF")
    s.text(
        x + 12,
        ty + 24,
        "Transakcje: wejście · wyjście · wynik · powód wyjścia (sygnał / SL / TP)",
        13,
        600,
    )
    for i in range(3):
        s.text(
            x + 12,
            ty + 52 + i * 26,
            f"0{i + 3}.02.2025 14:00 · 1{i}.03.2025 09:00 · +{3 + i},2% · sygnał",
            12,
        )
    wy = ty + 156
    s.rect(x, wy, w, 52, "#E8E8E8")
    s.text(
        x + 12,
        wy + 31,
        "⚠ Uwzględniono prowizję i stały poślizg; "
        "bez finansowania (funding) i poślizgu zależnego od wolumenu.",
        12,
    )
    return s.render(footer(s, max(y + 560, wy + 52) + 32))


def metody() -> str:
    s = Svg("Metody i wiarygodność (lo-fi)")
    y = chrome(s, "Metody i wiarygodność")
    s.text(MARGIN, y + 28, "Metody i wiarygodność", 32, 600)
    s.text(
        MARGIN,
        y + 60,
        "3 z 5 agentów ma lepszy wynik Briera niż prosty punkt odniesienia "
        "(90 dni, horyzont 24 h).",
        18,
    )
    y += 88
    cols = [
        "Agent",
        "Metoda",
        "Brier",
        "Log-loss",
        "ECE",
        "Pokrycie q05–q95",
        "vs baseline_50",
        "Status",
    ]
    rows = [
        [
            "Trend",
            "EMA, ADX, regresja log.",
            "0,231",
            "0,655",
            "0,031",
            "–",
            "lepiej o 8%",
            "aktywny",
        ],
        ["Ryzyko i zmienność", "GARCH(1,1), EWMA", "–", "–", "–", "88%", "–", "aktywny"],
        ["Reżim", "HMM 4–5 stanów", "0,248", "0,690", "0,042", "–", "lepiej o 1%", "aktywny"],
        [
            "Historyczny",
            "kNN na cechach fs-1p",
            "0,252",
            "0,698",
            "0,061",
            "86%",
            "gorzej o 1%",
            "eksperymentalny",
        ],
        [
            "Model ML",
            "LightGBM + izotoniczna",
            "0,240",
            "0,672",
            "0,028",
            "90%",
            "lepiej o 4%",
            "aktywny",
        ],
    ]
    y = table(s, y, cols, rows)
    y += 24
    for start, label in (
        (1, "Kalibracja: [Trend ▾] [wszystkie reżimy ▾]"),
        (7, "Brier w czasie (30 dni kroczące) vs punkty odniesienia"),
    ):
        x, w = col(start, 6)
        s.rect(x, y, w, 300, "#FFFFFF")
        s.text(x + 12, y + 24, label, 13, 600)
        if start == 1:
            s.line([(x + 40, y + 270), (x + w - 40, y + 50)], LINE, dash=True)
            s.line(
                [
                    (x + 40 + i * (w - 80) / 9, y + 270 - i * 22 - ((i * 3) % 4) * 6)
                    for i in range(10)
                ],
                INK,
            )
            s.text(
                x + 12,
                y + 292,
                "przewidywane prawdopodobieństwo → (przekątna = idealna kalibracja), ECE 0,031",
                11,
                400,
                MUTED,
            )
        else:
            s.line(
                [(x + 40 + i * (w - 80) / 14, y + 140 + ((i * 5) % 4) * 10) for i in range(15)], INK
            )
            s.line([(x + 40, y + 170), (x + w - 40, y + 170)], LINE, dash=True)
            s.text(
                x + 12, y + 292, "niżej = lepiej; przerywana: baseline_50 (0,250)", 11, 400, MUTED
            )
    y += 324
    x, w = col(1, 12)
    s.rect(x, y, w, 150)
    s.text(x + 12, y + 24, "Jak działają metody (prostym językiem)", 14, 600)
    for i, t in enumerate(
        [
            "Każda ocena korzysta tylko z danych dostępnych w chwili oceny (point-in-time).",
            "Każda prognoza jest zapisywana przed faktem i rozliczana po 24 h w Forecast Ledgerze.",
            "Wyniki pokazujemy uczciwie, także gdy agent nie jest lepszy "
            "od prostego punktu odniesienia.",
        ]
    ):
        s.text(x + 12, y + 56 + i * 26, "• " + t, 13)
    return s.render(footer(s, y + 182))


VIEWS: dict[str, Callable[[], str]] = {
    "przeglad": przeglad,
    "aktywo": aktywo,
    "laboratorium": laboratorium,
    "metody": metody,
}


def main(argv: list[str]) -> int:
    check = "--check" in argv[1:]
    stale: list[str] = []
    OUT.mkdir(parents=True, exist_ok=True)
    for view, build in VIEWS.items():
        path = OUT / f"{view}.svg"
        svg = build()
        if check:
            if not path.is_file() or path.read_text("utf-8") != svg:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.write_text(svg, "utf-8")
            print(f"zapisano {path.relative_to(ROOT)}")
    if stale:
        print(
            "Nieaktualne makiety (uruchom: uv run python scripts/gui_wireframes.py): "
            + ", ".join(stale)
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
