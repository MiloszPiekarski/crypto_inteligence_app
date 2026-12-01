# Wtyczka Figmy „GoatCash GUI (E12a)”

Wtyczka deweloperska, która zbudowała plik „GoatCash GUI” w Figma Free i jego eksport
(E12a, 01.12.2026). Opis wykonania i odstępstw od `figma.md`: [`../../README.md`](../../README.md),
sekcja „Wykonanie makiet w Figmie”.

## Budowa i import

```bash
uv run python docs/praca/gui/narzedzia/figma-wtyczka/build.py
```

`build.py` składa `code.js` (poza repo) z `src/*.js`, makiet `docs/praca/gui/lofi/*.svg`
i kolorów z `apps/web/design/tokens.json`. Import: aplikacja Figma (desktop) → Plugins →
Development → Import plugin from manifest… → `manifest.json` z tego katalogu.

## Polecenia (Plugins → Development → GoatCash GUI (E12a))

| Polecenie                     | Krok `figma.md` | Co robi                                                                  |
| ----------------------------- | --------------- | ------------------------------------------------------------------------ |
| 1. Strony                     | 1               | strony `Design system`, `Lo-fi`, `Hi-fi` (plan Starter: maks. 3)         |
| 2. Zmienne i style tekstu     | 2               | kolekcja „GoatCash” (jeden tryb), 22 zmienne kolorów, 7 stylów tekstu    |
| 3. Lo-fi                      | 3               | 4 ramki `lofi/<widok>` z SVG                                             |
| 4. Komponenty (design-system) | 4               | ramka `design-system`: paleta, typografia, siatka, 19 komponentów        |
| 5a. Hi-fi: przeglad-dane      | 5 (STOP 5a)     | pierwsza ramka hi-fi do przeglądu stylu                                  |
| 5b. Hi-fi: reszta             | 5               | wszystkie 13 ramek `hifi/<widok>-<stan>`                                 |
| 6. Ustawienia eksportu        | 6               | ustawienia eksportu ramek i eksport do `server.py` (PNG 1x, PDF)         |
| Sprawdź                       | STOP 1–6        | zmienne vs tokeny, style, komponenty, ramki, kolory bez zmiennej, banery |

Krok 2.4 (cyfry o stałej szerokości w stylach) robi się ręcznie w panelu Type details:
API wtyczek nie pozwala go ustawić. Eksport: przed poleceniem 6 uruchom
`python3 docs/praca/gui/narzedzia/figma-wtyczka/server.py` (zapis do
`~/Downloads/goatcash-eksport`, tylko `127.0.0.1:8765`, ścieżki `lofi/`, `hifi/`
i `design-system.pdf`).
