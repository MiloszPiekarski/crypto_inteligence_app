# Recenzja: Mózg AI M3, wnioskowanie odporne na zależność w czasie (decyzja M63)

Niezależny recenzent (osobny agent), 24.12.2026, dwie rundy. Zmiana dotyczy dowodu G20c
(z którego pochodzi dolna granica karty A/B, zasada W1) i zasady 12 w `testy.md` (warunek
20 bloków w próbie zamrożonej), więc asystent zlecił recenzję, choć pliki nie należą do
kontroli bramek.

## Zakres

- `services/platform/src/goatcash/brain/_impl/study.py`: pomiar zależności (pierwsza wersja:
  korelacja wewnątrz okresów 63/91/126 dni; po recenzji: jądro kowariancji par dni),
  `dependence_floors`, `evaluate_episodes`, `StudyConfig.min_blocks`.
- `evidence.py`: `SubsetStat.df` (rozkład t), `with_dependence`, warunki rozłożenia w czasie
  w `selected_stat` i `difference_stat`.
- `cli.py`: `min_blocks = 0` w próbie `--frozen`, tabela zależności w raporcie.
- Symulacje recenzenta (kod z repo, modele: AR(1) 21 i 60 dni, mieszanka 21 + 180 dni,
  reżimy przełączane średnio co 90 i 180 dni, wyniki skośne, różna gęstość, wybór ML
  zależny od reżimu zmienności): trening 1420 / dowód 473 dni przy α = 0,005 i trening 1775 /
  dowód 182 dni przy α = 0,05.

## Runda 1 (commit b5c22fa5): ustalenia i co z nimi zrobiono

Werdykt rundy 1: kierunek dobry, wzory i implementacja zgodne (estymator zgodny ze wzorem na
pary, liczności okna dowodu, bez zaglądania w dowód), ale bez akceptacji jako dowodu
α = 0,005 ani zabezpieczenia próby zamrożonej.

| Uwaga | Treść                                                                                                                                                                                                            | Poprawka (commit 8327d32c)                                                                                                                                                                                                    |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1-a  | Przy pamięci dłuższej niż 21 dni rozmiar „bez ML” 1,6–5,65% (walk-forward, α = 0,005) i 7–11% (zamrożony, α = 0,05); bloki pomijają kowariancję między blokami, średnia treningu zaniża ρ (0,69–0,87 prawdziwej) | jądro γ(h) par epizodów odległych o h ≤ 182 dni z treningu i kalibracji, poprawka obciążenia średniej (V = (nσ² + Σ γ)/n², trzy przybliżenia), maksimum po obcięciach 21/63/126/182 dni; warunek najgorszego roku (zasada 12) |
| P1-b  | Wybór ML zależny od reżimu: „z ML” 12,5%, różnica 10,8% (zamrożony)                                                                                                                                              | jądra w tercylach reżimu zmienności z treningu; dla „z ML” i różnicy maksimum z jąder reżimów z ≥ 10% wybranych                                                                                                               |
| P1-c  | `min_blocks = 0` w zamrożonym: wybór skupiony w 1–2 okresach 8–14%                                                                                                                                               | wybrane w ≥ 70% okresów 21 dni okna; jądro obejmuje opóźnienia 0–21 dni                                                                                                                                                       |
| P1-d  | Różnica bez warunku rozłożenia w czasie (1,8–3,15%)                                                                                                                                                              | `difference_stat(periods=…, min_periods=…)`, ten sam warunek co „z ML”                                                                                                                                                        |
| P2-a  | Stopnie swobody t zawyżone (CV ρ̂ 0,53–0,73, efektywnie 4–7 zamiast 11–14)                                                                                                                                        | jackknife po 10 blokach okna estymacji, Satterthwaite 2·deff² / var, przedział 2–30                                                                                                                                           |
| P2-b  | Cornish-Fisher przy t i dodatniej skośności łagodzi próg                                                                                                                                                         | skośność × (sd_boot / sd)³ i nie dodatnia przy df > 0                                                                                                                                                                         |
| P3    | `stat_from_dict` z domyślnym df = 0; niepełny ostatni okres                                                                                                                                                      | `df` wymagane; okresy zastąpione jądrem                                                                                                                                                                                       |

Po przepisaniu wyszła jeszcze jedna rzecz, znaleziona testem asystenta: przy jądrze 182 dni
ujemny szum kowariancji przy dużych opóźnieniach potrafił zbić efekt schematu do 1 przy silnej
zależności (pojedyncze losowanie, w = 0,05). Dlatego efekt to maksimum po obcięciach jądra.

## Wynik symulacji recenzenta na kodzie po poprawkach (600 przebiegów na scenariusz)

Fałszywe „tak” bez przewagi; warunek najgorszego roku nieliczony.

| Scenariusz                          | Walk-forward „bez ML” | Zamrożony „bez ML” | „z ML” / różnica (oba okna) |
| ----------------------------------- | --------------------- | ------------------ | --------------------------- |
| AR(1) 21 dni, w = 0,02              | 0,33%                 | 4,8%               | —                           |
| AR(1) 21 dni, w = 0,05              | 0,33%                 | 3,7%               | —                           |
| AR(1) 60 dni                        | 0,67%                 | 4,0%               | —                           |
| mieszanka 21 + 180 dni              | 1,0%                  | 4,3%               | —                           |
| reżimy co 90 dni                    | 0,17%                 | 4,7%               | —                           |
| reżimy co 180 dni                   | 1,83%                 | 5,2%               | —                           |
| wyniki skośne                       | 1,0%                  | 4,2%               | —                           |
| gęstość treningu ¼ dowodu           | 0,17%                 | 4,7%               | —                           |
| wybór ML zależny od reżimu (4 typy) | 0,17–0,5%             | 3,2–5,3%           | 0–3,0% / 0–0,5%             |

Poziom: 0,5% (walk-forward) i 5% (zamrożony). Przed poprawkami: do 5,65%, 11,4%, 12,5%
i 10,8%. Dotychczasowy bootstrap blokami 21 dni (bez M63): 4–22% i 17–33%.

## Runda 2

Werdykt: **akceptacja z uwagami.** Poprawki poprawne, bez nowego błędu (sprawdzone:
`lag_products` pętlą, wzory `kernel_gamma`, zbieżność poprawki średniej, błąd ok. 0,7% po
trzech krokach; zgodność etykiet reżimu; warunek 70% = 7 z 9 okresów; skośność ≤ 0 daje
zgodność „dolna granica > 0 ⇔ p ≤ poziom”).

- **Efekt schematu po poprawce względem prawdziwego** (mediana, 150 przebiegów, w = 0,02):
  AR(1) 21 dni 1,07, 60 dni 0,85, reżimy co 180 dni 0,57 (jądro obcięte na 182 dniach).
- **Jackknife:** stopnie swobody zgodne z rzeczywistym rozrzutem przy pamięci 21–60 dni
  (13 wobec 14, 10 wobec 8,5), zawyżone przy reżimach 180 dni (8 wobec 5,2). To i obcięcie
  jądra tłumaczą resztę nadwyżki.
- **Jądra reżimów przy małej liczbie epizodów:** szum, ale maksimum efektu i minimum stopni
  swobody działają ostrożnie (koszt mocy, nie rozmiaru). Reżim „brak” (NaN w `rv_240`)
  używa jądra całości.
- **Koszt mocy:** warunek 70% w zamrożonym obniża „dość danych” dla „z ML” w scenariuszach
  wyboru do 3,5–5%; `MIN_ESTIMATION_DAYS` wyklucza pary z krótką historią.

Łączne ryzyko karty (jedna ścieżka reżimu dla walk-forward 1420/473/473 dni i próby zamrożonej
1775/592/182 dni, 2000 przebiegów, „bez ML” w obu jako najgorszy przypadek):

| Model                     | WF, α = 0,005 | Zamrożony, α = 0,005 | Zamrożony, α = 0,05 | Łącznie (WF 0,005, zamr. 0,05) |
| ------------------------- | ------------- | -------------------- | ------------------- | ------------------------------ |
| reżimy co 180 dni, w 0,02 | 1,50%         | 0,85%                | 5,95%               | 0,25%                          |
| reżimy co 180 dni, w 0,04 | 1,30%         | 0,95%                | 5,9%                | 0,30%                          |
| AR(1) 21 + 180 dni        | 1,10%         | 0,60%                | 5,75%               | 0,25%                          |
| AR(1) 60 dni              | 0,90%         | 0,35%                | 4,95%               | 0,10%                          |

Przy α = 0,005 w obu próbach łącznie 0–0,05% (0–1 trafienie na 2000).

Uwaga recenzenta do argumentu asystenta („obie próby przy α = 0,005, więc iloczyn”): testy nie
są niezależne (reżim przechodzi z dowodu walk-forward w zamrożony okres, kalibracja próby
zamrożonej pokrywa się z dowodem walk-forward), łączne ryzyko to 3–4 × iloczyn; G20c na
zamrożonym okresie sprawdza różnicę „z ML − bez ML”, nie ten sam test. **Poprawione** w
roadmapie (M63, „Ograniczenie”) i w raporcie `brain-study-2026-12-23-noc.md`: łączne ryzyko
≤ 0,3% podane z zależnością między testami, nie z iloczynu.

Opcja na później (nie wdrożona; zmiana mocy wymagałaby nowej symulacji): jackknife z 5 blokami
(≥ 2 × szerokość jądra) albo górna granica stopni swobody 10, żeby zmniejszyć resztę nadwyżki
przy reżimach 180 dni.
