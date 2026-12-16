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
