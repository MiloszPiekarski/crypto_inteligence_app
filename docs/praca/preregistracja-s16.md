# Preregistracja hipotez kierunkowych w trybie cienia (krok S16, decyzja S34)

Zapisane 16.12.2026, **przed** jakimkolwiek testem tych dokładnych hipotez na naszych danych.
Commit z tym plikiem i z `services/platform/src/goatcash/signals/config/cien.json` jest
dowodem chwili zapisu (hash commitu w historii `main`). Parametrów nie zmieniamy po
zobaczeniu wyników; każda zmiana = nowa hipoteza z nową datą i rodzina rośnie o 1.

Podstawa (badanie S15, `docs/praca/badanie-kierunek-ai.md`): przy dziesiątkach testowanych
wariantów sygnał o trafności 60% wymaga setek niezależnych obserwacji; preregistracja jednej
hipotezy (rodzina = liczba hipotez z tego pliku) i dziennik na żywo to jedyne uczciwe
dźwignie. Hipotezy działają w **trybie cienia**: worker zapisuje decyzje przed faktem
i rozlicza je, strona nie pokazuje ich jako sygnałów „kup / sprzedaj”, tylko jako wynik
obserwacji („w trybie cienia od …: X z Y”).

## H1: ranking momentum, tydzień (z literatury)

Źródło parametrów: Liu, Tsyvinski i Wu, „Common Risk Factors in Cryptocurrency” (JF 2022):
momentum przekrojowe z okresów 1–4 tygodni, trzymanie przez tydzień; CTREND (Fieberg i in.,
JFQA 2025) jako potwierdzenie sygnału trendu.

- Uniwersum: 20 par z `marketdata` (USDT), które mają pełne 21 dni świec 1 h przed decyzją.
- Decyzja: poniedziałek 00:00 UTC (koniec świecy niedziela 23:00).
- Wynik: zwrot z 21 dni (zamknięcie świecy decyzji / zamknięcie 504 h wcześniej − 1).
- Portfel: kup 4 pary z najwyższym wynikiem, sprzedaj (short) 4 z najniższym, równe wagi,
  wejście po otwarciu świecy 00:00, wyjście po zamknięciu świecy niedziela 23:00 (168 h).
- Koszt: 0,30% na każdą nogę (prowizja i poślizg za wejście i wyjście), czyli wynik portfela
  = średni zwrot nóg long − średni zwrot nóg short − 0,30%.
- Trafienie tygodnia: wynik portfela po kosztach > 0.
- Strażnik i ocena: test sekwencyjny SPRT, H0: p = 0,5, H1: p = 0,6, α = 0,025 (0,05
  podzielone na 2 hipotezy, Bonferroni), β = 0,05: górna granica ln(0,95/0,025) ≈ 3,638
  (potwierdzenie), dolna ln(0,05/0,975) ≈ −2,970 (odrzucenie, koniec obserwacji);
  trafienie +ln(0,6/0,5) ≈ +0,182, pudło ln(0,4/0,5) ≈ −0,223. Potwierdzenie (przekroczenie
  górnej granicy) jest warunkiem koniecznym, żeby kiedykolwiek pokazać H1 jako sygnał; samo
  potwierdzenie nie wystarcza: wtedy decyzja właściciela i niezależna recenzja.

## H2: short na 24 h z modelu S15 (kandydat z eksperymentu)

Kandydat z `docs/praca/raport-sygnaly-s15.md` (LightGBM, wszystkie cechy, próg 0,55), który
przeszedł regułę po parach, a nie po dniach. Wymaga w produkcji danych, których platforma
jeszcze nie zbiera (Coin Metrics, DefiLlama, strach i chciwość, Coinbase): zapisany tu, żeby
rodzina była znana, uruchomiony dopiero z ingestem tych źródeł (krok S17). Parametry jak
w `ml/sygnaly/kierunek_s15.py` (decyzja 06:00 UTC, etykieta `kierunek`, 24 h, short, próg
0,55, model trenowany walk-forward co miesiąc). Trafienie dnia: średni wynik sygnałów
tego dnia po kosztach > 0 (obserwacja = dzień, nie para). Ocena jak H1.

## Rodzina

2 hipotezy, α = 0,025 na każdą (Bonferroni dla łącznego 0,05); granice SPRT wyżej już to
uwzględniają.

## Erratum i doprecyzowania (16.12.2026, przed pierwszą decyzją)

Zapisane po niezależnej recenzji kodu (`docs/recenzje/sygnaly-e19-recenzja-s16.md`), zanim
worker podjął pierwszą decyzję H1 (najwcześniej poniedziałek 21.12.2026, 00:00 UTC); nikt
nie widział żadnego wyniku tych hipotez. Wersja konfiguracji: `cien-2026-12-16b`. Decyzja
asystenta, zgoda ogólna właściciela 13.12.2026.

1. **Koszt (W4).** Zapis „0,30% na każdą nogę” był sprzeczny ze wzorem „− 0,30%”: przy
   wyniku liczonym jako średni zwrot nóg long − średni zwrot nóg short każda strona portfela
   ma pełny kapitał, więc koszt to 0,30% za stronę long i 0,30% za stronę short.
   Obowiązuje wariant surowszy dla hipotezy: **wynik = średnia long − średnia short −
   2 · 0,30%** (trafienie: wynik > 0). Pole `cost_per_leg` = 0,003 to koszt jednej strony.
2. **Brak danych (D5, W2).** Decyzja bez pełnych świec 1 h którejkolwiek nogi w całym oknie
   168 h dobę po terminie to `void`, liczony w teście jak pudło; tak samo decyzja, której
   nikt nie rozliczył dobę po terminie. Pełne świece (a nie tylko otwarcie pierwszej
   i zamknięcie ostatniej) to kontrola jakości danych.
3. **Uniwersum (D5, W3).** Para wchodzi do rankingu, gdy ma 505 kolejnych świec 1 h przed
   decyzją (504 h i świecę odniesienia). Gdy którejś parze brakuje świecy niedziela 23:00,
   worker czeka do 40 min po decyzji; potem decyduje bez niej i zapisuje ją w decyzji
   (`excluded`). Bez decyzji, gdy pełne świece ma mniej niż 8 par (tydzień pominięty przed
   wynikiem, więc pominięcie nie zależy od wyniku).
4. **Remisy (D5).** Równe wyniki rankingu rozstrzyga symbol pary (porządek alfabetyczny);
   nogi long i short wybierane z jednej kolejności, więc zawsze rozłączne.
5. **Po granicy SPRT (D5).** Pierwsze przekroczenie granicy jest ostateczne. Po odrzuceniu
   worker nie zapisuje nowych decyzji; po potwierdzeniu zapisuje dalej (dane dla
   właściciela), a stan testu się nie zmienia. Test liczy tylko decyzje tej wersji
   konfiguracji (inna wersja = inna hipoteza).
6. **Chwila zapisu (D6).** Baza przyjmuje zapis decyzji w godzinie decyzji (do 00:59:59),
   czyli najwyżej 59 min po wejściu po otwarciu świecy 00:00. Ranking liczy się wyłącznie ze
   świec zamkniętych przed 00:00, a pierwsza świeca okna zamyka się o 01:00, więc zapis nie
   ma do czego zajrzeć; to ograniczenie gwarancji bazy, nie przewaga.
7. **Czas obserwacji.** Przy jednej decyzji na tydzień test potrwa zwykle 2–3 lata
   (symulacja recenzenta, 20 000 przebiegów: mediana 141 tygodni przy trafności 60%, 112
   tygodni do odrzucenia przy 50%; przy 55% potwierdzenie w 45% przebiegów).
