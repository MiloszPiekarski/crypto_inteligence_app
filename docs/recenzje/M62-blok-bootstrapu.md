# Recenzja: Mózg AI M3, statystyka podzbioru „z ML” (decyzja M62)

Niezależny recenzent (osobny agent), 23.12.2026. Zmiana dotyczy dowodu G20c (wnioskowanie
o przewadze „z ML”, z którego miałaby pochodzić dolna granica karty A/B) i luzuje dotychczasowe
kryterium (podzbiór „z ML” zawsze był „za mało danych”), więc asystent zlecił recenzję, choć
pliki nie należą do kontroli bramek.

## Zakres

- `evidence.py`: `subset_stat`, `difference_stat`, Holm (`holm_decisions`), `MIN_N`,
  `MIN_BLOCKS`.
- `study.py`: `evaluate_episodes`, blok bootstrapu (zasada 12, 21 dni), pierwsza wersja
  poprawki (`bootstrap_block` z gęstości samego podzbioru „z ML”).
- Pytania: poprawność bloku przy skupionym wyborze, obejście zasady pewności i `--frozen`,
  przypadki brzegowe, blok w `difference_stat`.

## Ustalenia recenzenta (pierwsza wersja poprawki)

Werdykt: akceptacja z uwagami, pod warunkiem poprawki P1. Symulacja (okno 500 dni, wynik
z dryfem reżimu OU o korelacji 21 dni i zmiennością OU o korelacji 30 dni, brak przewagi,
wybór ok. 300 epizodów, 1000 przebiegów), odsetek p ≤ 0,005:

| Scenariusz                               | Blok z gęstości podzbioru | Bootstrap po dniach |
| ---------------------------------------- | ------------------------- | ------------------- |
| w = 0, wybór losowy                      | 0,2%                      | 0,3%                |
| w = 0,02, wybór losowy                   | 1,2%                      | 1,2%                |
| w = 0,02, wybór skupiony (k = 4)         | 9,8% ± 1,0                | 2,8%                |
| w = 0,05, wybór skupiony (k = 4)         | 15,0% ± 1,2               | 3,7%                |
| w = 0,05, wybór w górnych 15% zmienności | 7,1%                      | 3,3%                |

- **P1 (przed scaleniem):** blok z gęstości średniej obejmuje przy skupionym wyborze kilka dni
  zamiast 21, bootstrap tnie wspólny reżim i zaniża odchylenie; `enough` dla „z ML” przestało
  cokolwiek sprawdzać (n / blok = dni / 21 dla każdego n, także gdy cały podzbiór leży w jednym
  okresie 21 dni). Propozycja: (a) wymagać wybranych w ≥ `MIN_BLOCKS` różnych okresach 21 dni,
  (b) liczyć „z ML” z prób pełnej serii (bloki w czasie kalendarza), jak `difference_stat`.
  Do tego test szumu przy skupionym wyborze.
- **P2-a (istniejący problem, poza zmianą):** przy trwałym dryfie średniej w reżimach
  (w = 0,02–0,05) także „bez ML” i wybór losowy dają 1,2–10% zamiast 0,5%; test szumu M53
  (GARCH, bez wspólnego dryfu) tego nie modelował.
- **P2-b (istniejący problem, ważny dla G20c):** w `--frozen` okno dowodu ma ok. 182 dni,
  n / blok ≈ 8,6 < `MIN_BLOCKS` = 20 dla każdego podzbioru, więc jedyna próba na zamrożonym
  okresie zawsze kończy się „nie”. Trzeba to rozstrzygnąć jawną decyzją przed użyciem próby.
- **P3:** docstring `bootstrap_block` obiecywał „tyle samo bloków co całość” w rzeczywistym
  czasie.
- Bez uwag: Holm, poziomy i warunek „dodatnia granica ⇒ odrzucenie” nietknięte; przypadki
  brzegowe (okno < 1 dzień, n = 1, kolejność epizodów po połączeniu par) poprawne;
  `difference_stat` słusznie zostaje przy bloku całości.

## Co poprawiono (wersja przyjęta, M62)

- **P1:** `selected_stat` (`evidence.py`): średnia wybranych z tych samych prób bootstrapu
  pełnej serii co różnica (wspólna funkcja `_paired_resamples`), odchylenie nie mniejsze niż
  klasyczne s/√n; `enough` wymaga n ≥ 200 i ≥ 20 różnych okresów 21 dni z wybranymi
  (`chosen_periods` w `study.py`, `ml_periods` w raporcie JSON). Testy: średnia i parowanie
  z różnicą, skupiony wybór w 19 okresach = za mało danych, a w 20 liczony; odchylenie
  w blokach kalendarza > 1,3 × odchylenie z bloku gęstości podzbioru przy skupionym wyborze;
  pełne badanie z rozłożoną przewagą odrzucone (dawniej p = 1); mutacja warunku okresów
  wykryta.
- Symulacja wersji przyjętej (scenariusze recenzenta, 400 przebiegów): skupiony wybór 0%
  (za mało okresów albo brak odrzucenia), wybór losowy bez dryfu 0,3%; przy dryfie reżimu
  1,8–3,0% dla „z ML” i 6,2–9,1% dla „bez ML” (P2-a). Liczby: `docs/mozg-ai/brain-study-2026-12-23.md`.
- **P3:** docstring poprawiony (blok w epizodach całej serii).
- **P2-a i P2-b:** zapisane jako następny krok M63 (roadmapa, raport badania): wnioskowanie
  odporne na dryf reżimu i okno dowodu próby `--frozen`, przed pierwszym kandydatem i bez
  patrzenia na zamrożone dane.
