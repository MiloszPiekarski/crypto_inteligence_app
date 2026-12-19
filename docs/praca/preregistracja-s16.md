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

## Erratum 2: uruchomienie H2 (16.12.2026, przed pierwszą decyzją H2)

Zapisane w kroku S18, zanim worker podjął jakąkolwiek decyzję H2 na żywo. Wersja H2:
`cien-2026-12-16c` (własna wersja hipotezy; H1 bez zmian, nadal `cien-2026-12-16b`).
Decyzja asystenta, zgoda ogólna właściciela 13.12.2026; reguły danych z decyzji S35.

1. **Chwila decyzji i wejście.** Decyzja o 06:00 UTC liczona wyłącznie z danych zamkniętych
   do 06:00 (świece 1 h Binance i Coinbase do świecy 05:00 włącznie). Świeca 05:00 trafia
   do bazy kilka minut po 06:00 (cykl ingest), więc wejścia po otwarciu świecy 06:00 (jak
   w eksperymencie S15) nie da się wykonać na żywo. Dlatego: zapis decyzji między 06:00
   a 06:50, **wejście po otwarciu świecy 07:00, wyjście po zamknięciu świecy 06:00 dnia
   następnego** (24 h). Ta sama etykieta w treningu (model uczy się dokładnie tego wejścia).
   Wariant surowszy od eksperymentu: decyzja zawsze przed wejściem.
2. **Dane dzienne.** Trening na bieżących wartościach `ext_daily.value` (jak eksperyment S15,
   który pobrał dane już poprawione). Decyzja na żywo tylko z wartości zobaczonych przed
   06:00 (`ext_daily_values.seen_at` < chwila decyzji). Do decyzji potrzebne są: strach
   i chciwość z dnia decyzji, podaż stablecoinów z dnia poprzedniego, on-chain BTC i ETH
   z dnia poprzedniego. Gdy którejś brakuje 40 min po decyzji, tego dnia decyzji nie ma.
   Pominięcie zapada przed wynikiem, więc od niego nie zależy.
3. **Pełne okna świec.** Para dostaje decyzję tylko przy pełnych 744 świecach 1 h przed
   decyzją (31 dni, bez luk). Przypadek treningowy wymaga też pełnych 24 świec okna wyniku.
   Pary bez pełnych świec 40 min po decyzji są zapisane w decyzji (`excluded`). Luk nikt nie
   uzupełnia później (decyzja S35).
4. **Model.** Raz na miesiąc kalendarzowy: przypadki od 01.07.2019, których wynik był znany
   przed początkiem miesiąca (purging), rosnąco po czasie. LightGBM z parametrami S15 na
   pierwszych 80%, kalibracja izotoniczna na ostatnich 20%. Model zapisany raz w bazie
   (`shadow_models`, skrót SHA-256 treści), a każda decyzja wskazuje model swojego miesiąca.
5. **Decyzja i wynik.** Short każdej pary z pewnością ≥ 0,55. Wynik dnia = −średni zwrot nóg
   − 0,30% (koszt całej pozycji, wejście i wyjście, 2 × 0,15% jak w S15). Trafienie dnia:
   wynik > 0. Dzień bez pary ≥ 0,55 nie jest obserwacją. Brak pełnych świec którejkolwiek
   nogi dobę po terminie = `void`, liczony jak pudło. Test SPRT jak wyżej (α = 0,025).
6. **Zgodność z eksperymentem.** Cechy liczy moduł `goatcash.signals._impl.h2` tym samym
   przepisem co `ml/sygnaly/kierunek_s15.py`. Przebieg kontrolny `ml/sygnaly/h2_s18.py
   --zgodnosc` na danych S15: 1 855 964 porównane wartości, 0 różnic. 4 904 przypadki S15
   nie mają pełnych 744 świec (pkt 3).

**Przebieg kontrolny protokołu (informacja, bez wpływu na parametry).** Zasady z punktów
1–5 były w kodzie przed tym przebiegiem i żadnej nie zmieniono po jego wyniku. Walk-forward
kodu produkcyjnego na danych S15 (`ml/sygnaly/h2_s18.py`, model na każdy miesiąc od 01.2023,
próg 0,55, wejście godzinę po decyzji):

| Okres                | Dni z sygnałem | Dni trafione | Średni wynik dnia | Sygnały par |
| -------------------- | -------------- | ------------ | ----------------- | ----------- |
| wybór 2023–2024      | 23             | 7 (30,4%)    | −1,60%            | 253         |
| test 01.2025–12.2026 | 46             | 26 (56,5%)   | +0,71%            | 361         |

Częstość bazowa trafień shortu w teście: 47,2%. Na dniach testu SPRT pozostaje w obserwacji
(LLR 0,277 po 46 dniach). Tych liczb nie da się wziąć za dowód przewagi: rozstrzygnie
dopiero dziennik na żywo.

**Doprecyzowania po niezależnej recenzji S18 (16.12.2026, przed pierwszą decyzją H2;
`docs/recenzje/sygnaly-e19-recenzja-s18.md`).**

- Punkt 2: on-chain z dnia poprzedniego jest kompletny, gdy ma każdą metrykę, którą aktywo
  miało dzień wcześniej (Coin Metrics publikuje przepływy giełdowe później niż resztę;
  wiersz bez nich dawałby cechy, których w treningu nie ma). Ingest pobiera Coin Metrics
  w każdym cyklu między 00:00 a 06:00 UTC.
- Punkt 3: para bez obrotu w oknie 24 h albo 30 dni nie dostaje cech (logarytm wolumenu
  nie istnieje; w danych S15 takiego okna nie było).
- Kolejność: zasady erratum 2, przebieg kontrolny i kod trafiły do repozytorium jednym
  commitem, więc historia git nie dowodzi, że zasady były przed przebiegiem. Zapisujemy to
  wprost: dowodem chwili jest tylko ten opis. H2 w wersji `cien-2026-12-16b` (wejście
  06:00) nie podjęła ani jednej decyzji, więc wycofanie jej na rzecz wersji `c` nie dodaje
  hipotezy: rodzina zostaje 2.
- Liczba z modelu (np. 0,55) to ocena modelu, a nie pewność. W przebiegu kontrolnym pary
  z oceną ≥ 0,55 trafiały w 2023–2024 r. w 44,7% (253 sygnały), w 2025–2026 r. w 56,5%;
  strona i API nie nazywają jej szansą ani pewnością.

## Erratum 3: α całej rodziny (17.12.2026, przed pierwszą decyzją którejkolwiek hipotezy)

Niezależna recenzja S20 (B1, `docs/recenzje/sygnaly-e19-recenzja-s20.md`): po dopisaniu H3
rodzina ma 3 hipotezy, a α = 0,025 na hipotezę dawało łączny błąd do 7,5%. Bonferroni dla
łącznego 0,05: α = 0,05 / 3 ≈ 0,0167 dla H1, H2 i H3. Granice SPRT to ≈ 4,043 (potwierdzenie:
23 trafienia z rzędu) i ≈ −2,979 (odrzucenie: 14 pudeł z rzędu). Kroki ±0,182 / −0,223 bez
zmian. W `config/cien.json` zapisane jest łączne α (`alpha_family`), a kod dzieli je przez
liczbę hipotez. Żadna hipoteza nie miała jeszcze decyzji na żywo (S16 i S18 niewdrożone),
więc zmiana zapada przed danymi; wersje hipotez bez zmian. Czas testu (symulacja, 20 000
przebiegów) przy jednej decyzji na tydzień:

- przy trafności 60%: mediana 158 tygodni do potwierdzenia, czyli ok. 3 lata;
- przy 50%: mediana 112 tygodni do odrzucenia;
- przy 55%: potwierdzenie w 42% przebiegów.

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026.
