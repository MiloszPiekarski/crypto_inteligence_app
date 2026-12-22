# Plan „prawdziwe w ≥ 75%” (S27, decyzja S47, 19.12.2026)

Prośba właściciela 19.12.2026: „poprawność wyników ma być na poziomie 75% co najmniej … jeśli coś
nie spełnia, zrób research, jak to poprawić … potem niezależny audyt, potem praca; nie pytaj o
nic”. Podstawy: weryfikacja celów (`docs/recenzje/sygnaly-e19-weryfikacja-celow.md`), research
(`docs/praca/badanie-75.md`), niezależny audyt planu (`docs/recenzje/sygnaly-e19-audyt-planu-75.md`;
ten plan jest wersją po audycie).

## 1. Definicja (decyzja S47; ADR-0011, „Zmiany”)

Każda liczba i każde twierdzenie na stronie ma kartę wyniku: baza trywialna, liczba niezależnych
obserwacji (nienakładające się okno horyzontu; dzień, nie para), dolna granica przedziału, wynik
w każdym roku, rodzina prób, wynik na żywo. Wymogi według rodzaju:

1. **Twierdzenie kategoryczne** („jutro spokojniej”, „znak stawki dodatni”): trafność poza próbą
   ≥ 78% i dolna granica (bootstrap blokowy po dniach albo dokładny dwumian H0: p ≤ 0,75, z korektą
   Holma na rodzinę prób kroku) ≥ 0,75; **każdy wariant zdania osobno**; każdy rok z n ≥ 100
   ≥ 72%; **nietrywialność**: ≥ 10 pkt proc. ponad stałą (stopę bazową) na tych samych dniach albo
   BSS ≥ 0,10; **przypisanie**: jeśli model nie bije o ≥ 2 pkt reguły z tą samą wiedzą (np. średnia
   z 30 dni + dzień tygodnia, test Diebolda–Mariano po dniach), pokazujemy regułę pod jej nazwą,
   nie „model AI”; na żywo strażnik z H1 p = 0,75.
2. **Prawdopodobieństwo i pasmo**: nazywane „szansą” albo „zakresem”, nie „pewnością”, gdy jest
   skalibrowane w każdym koszyku (±3 pkt proc.), także w ogonach i warunkowo (stan rynku, dzień
   publikacji); „pewność” dopiero po 30 dniach na żywo przy trafności ≥ obietnica − 2 pkt (S46).
3. **Rozliczenie mechaniczne** (kontrakty z datą wygaśnięcia): zysk wynika z ceny przy wejściu;
   pokazujemy liczbę kontraktów i niezależnych dat rozliczenia, zwrot na całym kapitale i ryzyka.
4. **Plan transakcji kierunkowy**: progi ADR-0011 (pewność ≥ 60%, wynik po kosztach > 0) zostają
   warunkiem minimalnym; od S47 dochodzi wymóg z pkt 1 dla trafności typu i zasada W1 (5. percentyl
   wyniku po kosztach > 0). Przy tej definicji **sygnału kierunku dziś nie będzie** (25 eksperymentów
   bez przewagi); jedyny plan z pieniędzmi to rozliczenie mechaniczne (pkt 3).
   **Zgodność z rozmową 01** (`docs/produkt/jakosc-wynikow.md`, sekcja 1, ten sam dzień): obie
   definicje mówią to samo o prawdzie na stronie (obietnica = wynik na żywo ±2 pkt, „pewność” po 30
   dniach) i o sygnałach (dolna granica ≥ 75% po niezależnych zdarzeniach, wynik po kosztach > 0,
   reguła naiwna obok). S47 przyjmuje z niej wprost warunek opłacalności planu transakcji: dolna
   granica trafności ≥ `p* = (stop + koszt) / (cel + stop)`. Różnica: S47 wymaga dodatkowo
   trafności ≥ 78% i każdego roku ≥ 72% dla twierdzeń kategorycznych.

5. Czego nie da się tak pokazać, nie pokazujemy jako prognozy: fakt historyczny z n albo „Brak
   sygnału / bez prognozy”.

## 2. Decyzje dla wyników na stronie (weryfikacja + audyt planu, tabela 2.0)

| Wynik                                                                              | Stan                                                                                        | Decyzja                                                                                                                                                                                                | Gdzie                                  |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------- |
| szanse kierunku agentów, „pewność” stanu rynku, Narrator                           | bez przewagi                                                                                | usunięte                                                                                                                                                                                               | S26 (#401)                             |
| „lepiej niż częstość”                                                              | bez testu istotności                                                                        | usunięte: „nie wykazano” z liczbami                                                                                                                                                                    | S27a                                   |
| prognoza „wahania większe/mniejsze niż mediana”                                    | 64–66%                                                                                      | ukryta poniżej 78%                                                                                                                                                                                     | S27a                                   |
| znak fundingu                                                                      | 68% (ETH), baza „jak ostatnio” ~86%                                                         | ukryty poniżej 78% i 72% w roku                                                                                                                                                                        | S27a                                   |
| zakres 90% agentów (Ryzyko, ML, Historyczny)                                       | 82–90%                                                                                      | „9 na 10” tylko przy pokryciu 87–93%, inaczej z tym, co obejmował                                                                                                                                      | S27a                                   |
| „zwykle” 30 i 200 dni                                                              | sprzeczne                                                                                   | okres wprost                                                                                                                                                                                           | S27a                                   |
| ingest Deribit (HTTP 429)                                                          | gubił kontrakty                                                                             | tempo 500 ms, ponowienie                                                                                                                                                                               | S27a                                   |
| wachlarz „9 na 10 symulacji”                                                       | 87% / 85%, ogony ×2–3,4                                                                     | mapa PIT w koszyku wahań (R2): w teście 89,7% / 90,5%, koszyki 87,1–91,7%                                                                                                                              | S27c ✅ kod                            |
| kalkulator stopu w ogonach                                                         | błąd do 3,1 / 5,8 pkt                                                                       | mapa szans dotknięcia w koszyku wahań (T1b): w teście średnio 0,9 / 1,1 pkt, koszyki ≤ 3,5 pkt; w stanach rynku przy 7 dniach do 9,7 pkt (pomiar na etykietach z walk-forward)                         | S27c ✅ kod                            |
| panel „Co może się stać” („8 na 10” 86%, szanse ruchu > 5% zawyżone o 4,5–6,2 pkt) | niezgodne                                                                                   | gęste kwantyle z w koszyku wahań (K3) + mapa izotoniczna, liczba tylko w potwierdzonym zakresie (3–12,5%), bez zakresu i szans w dni FOMC/CPI: zakres 79,7% (koszyki 78,9–80,2), szanse błąd ≤ 1,6 pkt | S27d ✅ kod (`raport-sygnaly-s27d.md`) |
| wachlarz i szanse dotknięcia w stanach rynku (etykiety z walk-forward)             | trend wzrostowy 83,7% / +7,3 pkt; wysoka zmienność do 16,8 pkt; skrajne wahania 7 dni 95,5% | mapa koszyk × stan nie przenosi się poza próbę; liczby tylko w stanach potwierdzonych, w pozostałych pokrycie zmierzone w stanie i bez szans dotknięcia                                                | S27e ✅ kod (`raport-sygnaly-s27e.md`) |
| zakres 90% agenta Ryzyko w stanie „trend wzrostowy” (86,3%)                        | −3,7 pkt na etykietach produkcji                                                            | na etykietach z walk-forward 88,5%, w ±3 pkt (wysoka zmienność 93,6%, za ostrożnie): mnożniki w stanie (K2) zbędne                                                                                     | S27e ✅ kod (`raport-sygnaly-s27e.md`) |
| zakresy w stanie „skrajne wahania”                                                 | 77–79%                                                                                      | conformal per stan albo ukrycie                                                                                                                                                                        | S27c                                   |
| strażnik pasm na żywo                                                              | 83/100 przy 95%                                                                             | H1 = obietnica − 3 pkt, warunkowo                                                                                                                                                                      | S27c                                   |
| ocena łączna „8 na 10”, „szansa spadku > 5%”, VaR „1 na 20”                        | niezmierzone                                                                                | pomiar (pokrycie, Kupiec/Christoffersen) albo ukrycie                                                                                                                                                  | S27c                                   |
| etykieta stanu rynku, poziom ryzyka                                                | niezmierzone                                                                                | fakt (percentyl zmienności, zmiana 30 dni) albo walidacja                                                                                                                                              | S27c                                   |
| carry Bybit „85%”                                                                  | n = 54, wyłączony                                                                           | fakt historyczny z n                                                                                                                                                                                   | bez zmian (już fakt)                   |
| kontrakty z datą                                                                   | arbitraż, ~54 daty                                                                          | klasa „rozliczenie mechaniczne”                                                                                                                                                                        | S26 (#401)                             |
| czat, generator, Laboratorium                                                      | niezmierzone                                                                                | liczby tylko z kart wyniku; generator: „najlepszy z N”                                                                                                                                                 | później                                |

## 3. Nowy wynik: Q1 „jutro spokojniej czy burzliwiej” (S27b)

Preregistracja z kryteriami z pkt 1 przed kodem (`docs/praca/preregistracja-zasady.md`): cel
log(max high / min low) dnia UTC z 24 świec 1 h; HAR na logarytmie zakresu + dzień tygodnia jutra,
jeden model dla 20 par, ponowne dopasowanie co 30 dni; próg abstencji z siatki 0,05–0,60 wybrany na
2021–2023; test 2024–12.2026 **już częściowo oglądany** (research i audyt liczyły podobne warianty),
dlatego „potwierdzone” dopiero po ≥ 100 dniach decyzji na żywo (zapis ≤ 00:15 UTC). Bez FOMC/CPI.
Na stronie: trafność tej pary, wielkość efektu, wynik na żywo, „reguła powrotu wahań do średniej,
nie kierunek ceny”, przy abstencji „dziś bez prognozy wahań”. Odrzucone z audytu: Q2 (za mało
wypowiedzi), Q3 jako fakt statystyczny zamiast prognozy, Q4 odłożone (n < 100).

## 4. Dalej

S26b: dziennik i alerty kontraktów kwartalnych; testnet Deribit przed pierwszym wejściem. Właściciel:
komendy auto-scalenia, sekret `telegram` (SOPS).
