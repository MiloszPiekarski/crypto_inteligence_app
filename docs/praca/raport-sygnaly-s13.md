# Raport kroku S13 (decyzja S31): kierunek tylko z przyczyną

**Stan: wyniki z 16.12.2026, sesja lokalna asystenta.** Plan S10–S13 (decyzja S27): kierunku
ceny nie zgadujemy z samych świec (S0, S7: 28 wariantów, 4 lata bez przewagi), szukamy go tylko
tam, gdzie jest przyczyna znana z góry. Sprawdziliśmy trzy darmowe źródła przyczyn z roadmapy:
kalendarz makro (decyzje Fed, dane o inflacji w USA), odblokowania tokenów i przepływy funduszy
ETF na bitcoina. Płatnych danych on-chain nie używaliśmy (tylko po decyzji właściciela
z kwotą).

**Wynik w skrócie:** żadne z trzech źródeł nie daje kierunku spełniającego warunek właściciela
(trafność ≥ 60% i zysk po kosztach w całym teście i w każdym roku). Kalendarz makro znalazł za
to fałsz na stronie: w dni, w których w ciągu 24 h jest decyzja Fed albo publikacja CPI,
prognoza „za 24 h nie wzrośnie powyżej X” z obietnicą 90% trafiała tylko w 83,1% przypadków,
a pasmo 80% w 73,5%; w koszykach wahań także prognozy na 7 dni (do 4,5 pkt proc. za rzadko).
Strona pokazywała te prognozy także w takie dni. Od S13 API pokazuje wtedy tylko prognozy,
które w takie dni w tym samym koszyku wahań trzymały pewność (filtr makro, niżej).

Skrypt: `ml/sygnaly/przyczyny_s13.py`; wynik: `docs/praca/raport-sygnaly-s13/przyczyny-s13.json`.
Świece 1 h 20 par od 2023-01-01 do 2026-12-04 (te same co w S10a), koszt transakcji kierunkowej
2 × 0,15% (S6).

## Dane i źródła

| Źródło                      | Skąd (darmowe, bez klucza)                                                                                                           | Zakres                             | Uwagi                                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Decyzje Fed (FOMC)          | [federalreserve.gov](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)                                                | 2023–2027                          | komunikat 14:00 czasu Nowego Jorku, drugi dzień posiedzenia; głosowanie bez posiedzenia (22.08.2025) pominięte                                                                             |
| Dane o inflacji w USA (CPI) | [bls.gov, archiwum](https://www.bls.gov/bls/news-release/cpi.htm) i [harmonogram](https://www.bls.gov/schedule/news_release/cpi.htm) | 2023 – 10.12.2027                  | 8:30 czasu Nowego Jorku; październik 2025 nie opublikowany (przerwa w finansowaniu rządu)                                                                                                  |
| Odblokowania tokenów        | zbiór DefiLlama `defillama-datasets.llama.fi/emissions/<projekt>` (API `api.llama.fi/emissions` jest płatne: 402)                    | APT, AVAX (LINK odrzucony)         | z 20 par tylko APT, AVAX i LINK mają jednorazowe odblokowania od 2023 r.; LINK ma rodzaj `continuous` (przelewy widziane po fakcie, data nieznana z góry), więc to zaglądanie w przyszłość |
| Przepływy ETF BTC           | [Farside](https://farside.co.uk/bitcoin-etf-flow-all-data/), tabela dzienna (US$ mln), odczytana w przeglądarce                      | 11.01.2024 – 15.12.2026, 735 sesji | serwer nie pobierze jej sam (odmowa 403 dla programów); SoSoValue, CoinGlass i Glassnode wymagają klucza albo konta; surowe dane nie są w repo (tylko wynik)                               |

Kalendarz FOMC i CPI jest w pakiecie: `services/platform/src/goatcash/signals/config/macro_calendar.json`
(czasy UTC, ważny do 01.12.2027; ten sam plik czyta skrypt i API). Test pilnuje godzin
w czasie Nowego Jorku (zima i lato), liczby publikacji w każdym roku i przerw między CPI.

## 1. Kalendarz makro: kierunek

99 publikacji w kalendarzu, w teście 20 par. Wejście na zamknięciu pierwszej pełnej godziny po
publikacji (reakcja już znana), wyjście po 24 h; reguła wybrana tylko na 2023 r. (najwyższy
średni wynik), ocena od 2024 r.

| Reguła                                                    | 2023 (wybór)  | Test od 2024 r.         | 2024  | 2025  | 2026  |
| --------------------------------------------------------- | ------------- | ----------------------- | ----- | ----- | ----- |
| za reakcją w godzinie publikacji                          | 42,2%, −0,50% | 1139, 51,9%, +0,52%     | 49,8% | 55,3% | 50,7% |
| przeciw reakcji                                           | 46,0%, −0,10% | 1139, 41,3%, −1,12%     | 45,2% | 36,8% | 41,5% |
| przeciw ruchowi z 3 dni przed                             | 51,7%, +0,08% | 1139, 52,8%, +0,26%     | 50,7% | 53,0% | 55,0% |
| **long od godziny przed publikacją przez 27 h** (wybrana) | 60,2%, +1,12% | **1140, 55,1%, +0,57%** | 54,0% | 61,1% | 50,0% |

Wybrana reguła nie spełnia warunku: trafność 55% (dolna granica Wilsona 52%), w 2026 r. 50%
i wynik +0,04%. Średni wynik jest dodatni, bo w dni publikacji wzrosty bywały większe niż
spadki (patrz pasma niżej), ale trafność nie dochodzi do 60%. **Kierunek z kalendarza makro:
brak.**

## 2. Kalendarz makro: filtr zmienności dla pasm z S10a

Te same przypadki i kwantyle walk-forward co `pasma_conformal.py` (koszyki wahań, decyzje co
6 h), pokrycie osobno dla przypadków z publikacją w horyzoncie [t, t + H) i bez niej
(pokrycie / najgorszy rok / dolna granica przedziału z bootstrapu bloków 3 miesięcy, w %;
wszystkie koszyki razem):

**24 godziny** (publikacja w 5,3% przypadków; 4500 przypadków z publikacją, 34 miesiące)

| Prognoza               | z publikacją           | bez publikacji     | osobna kalibracja dni z publikacją |
| ---------------------- | ---------------------- | ------------------ | ---------------------------------- |
| pasmo 80%              | **73,5 / 69,7 / 70,3** | 79,7 / 79,2 / 79,1 | 79,1 / 72,9 / 74,0                 |
| pasmo 90%              | **87,1 / 85,0 / 84,1** | 89,8 / 89,6 / 89,5 | 90,0 / 85,3 / 86,2                 |
| pasmo 95%              | 94,6 / 93,7 / 92,7     | 95,0 / 94,9 / 94,7 | 94,9 / 91,5 / 92,3                 |
| za H nie niżej niż 90% | 90,4 / 86,6 / 87,1     | 89,1 / 88,7 / 88,1 | 88,7 / 85,6 / 84,0                 |
| za H nie niżej niż 95% | 96,0 / 94,8 / 93,8 ✓   | 94,5 / 94,2 / 93,7 | 94,3 / 93,1 / 91,1                 |
| za H nie wyżej niż 90% | **83,1 / 80,7 / 78,8** | 90,5 / 89,7 / 89,4 | 90,5 / 84,3 / 87,1                 |
| za H nie wyżej niż 95% | **91,1 / 89,6 / 88,0** | 95,3 / 95,0 / 94,4 | 95,8 / 91,9 / 93,6                 |
| ani razu poniżej 90%   | 91,5 / 88,3 / 88,9 ✓   | 89,9 / 89,7 / 88,6 | 90,8 / 87,4 / 88,1                 |
| ani razu poniżej 95%   | 97,1 / 95,9 / 95,5 ✓   | 95,0 / 94,7 / 94,0 | 94,9 / 93,6 / 92,8                 |
| ani razu powyżej 90%   | **84,6 / 83,9 / 80,5** | 90,7 / 89,6 / 89,5 | 91,7 / 89,6 / 89,3                 |
| ani razu powyżej 95%   | **92,6 / 92,3 / 90,4** | 95,4 / 94,5 / 94,5 | 95,9 / 94,3 / 94,2                 |

✓ = spełnia regułę pokazywania S27 w dni z publikacją (wszystkie koszyki razem). W każdym
roku 2024–2026 prognozy wzrostu w dni publikacji obiecywały za dużo (cena częściej wychodziła
ponad górną granicę), a prognozy spadku łącznie były ostrożniejsze, niż obiecują. W całym teście
(5% przypadków) tego nie widać, dlatego reguła S27 w koszyku wahań tego nie złapała.

**Pomiar w koszyku wahań (po niezależnej recenzji, B1).** Strona ocenia prognozę w bieżącym
koszyku wahań, więc filtr też: suma koszyków ukrywała, że np. w koszyku „niskie” „ani razu
poniżej” 90% w dni z publikacją trafiało w 88,4%, a w najgorszym roku w 79,8% (848 przypadków).
Liczba prognoz spełniających regułę S27 w koszyku (wszystkie dni) i w dni z publikacją w tym
samym koszyku:

| Koszyk wahań (24 h) | przypadki z publikacją | wszystkie dni | dni z publikacją | które zostają w dni z publikacją                    |
| ------------------- | ---------------------- | ------------- | ---------------- | --------------------------------------------------- |
| bardzo niskie       | 463                    | 8             | 2                | nie niżej 95%, ani razu poniżej 95%                 |
| niskie              | 848                    | 11            | 0                | —                                                   |
| zwykłe              | 1633                   | 11            | 3                | nie niżej 95%, ani razu poniżej 90 i 95%            |
| wysokie             | 917                    | 7             | 4                | pasmo 90 i 95%, nie wyżej 95%, ani razu powyżej 95% |
| bardzo wysokie      | 639                    | 4             | 1                | pasmo 95%                                           |

**7 dni** (publikacja w 36% przypadków): łącznie różnica wynosi najwyżej 1,8 pkt proc., ale
w koszykach sięga 4,5 pkt proc. (np. „wysokie”, „nie wyżej niż” 90%: 89,3 / 82,4 / 81,7
z publikacją wobec 93,8 / 92,2 / 90,1 bez niej), więc filtr obejmuje także 7 dni (recenzja, W3):

| Koszyk wahań (7 dni) | przypadki z publikacją | wszystkie dni | dni z publikacją | które zostają                   |
| -------------------- | ---------------------- | ------------- | ---------------- | ------------------------------- |
| bardzo niskie        | 5912                   | 8             | 2                | pasmo 95%, ani razu powyżej 95% |
| niskie               | 6110                   | 6             | 0                | —                               |
| zwykłe               | 9078                   | 7             | 0                | —                               |
| wysokie              | 5558                   | 4             | 0                | —                               |
| bardzo wysokie       | 4182                   | 0             | 0                | —                               |

30 dni: publikacja jest w każdym horyzoncie, więc pomiar koszyka już ją zawiera.

Przypadki z publikacją w koszyku są nieliczne i zależne (te same publikacje dla 20 par), więc
dolna granica przedziału jest szeroka i reguła odrzuca dużo; to zamierzone (w razie
wątpliwości nie pokazujemy). Osobna kalibracja dni z publikacją (kwantyle tylko z przypadków
z publikacją) naprawia łącznie średnie pokrycie, ale nie najgorszy rok i przedział (mniej
przypadków: 2914, bo w koszyku musi być ≥ 500 przypadków kalibracji). Wybieramy prostsze
i pewniejsze: w takie dni pokazywać tylko prognozy, które trzymały pewność.

**Mechanizm w produkcji (decyzja S31):** `conformal.json` dostaje dla 24 h i 7 dni pole
`macro.by_bucket.<koszyk>.walk_forward` (pokrycie walk-forward przypadków z publikacją w tym
koszyku, z kwantylami produkcji; dopisywane przez skrypt `--config`). API
(`goatcash.signals.api.confident`) w chwili prognozy szuka pierwszej publikacji w
[teraz, teraz + H); gdy jest albo horyzont wychodzi poza znany kalendarz (fail-closed),
prognoza jest pokazana tylko, gdy spełnia regułę S27 w swoim koszyku **i** w pomiarze dni
z publikacją w tym koszyku, a pokrycie i najgorszy rok na stronie pochodzą z tego pomiaru
(recenzja, W2). Brak pomiaru = brak prognozy. Odpowiedź API podaje publikację (`macro_event`:
FOMC albo CPI i chwila), `macro_unknown` (tylko dla horyzontu z filtrem) i liczbę pominiętych
z jej powodu (`macro_omitted`); strona mówi to wprost („W ciągu 24 godzin: decyzja Fed
w sprawie stóp procentowych (FOMC), …; N prognoz pomijamy z powodu publikacji …”). Flaga
publikacji w API i w eksperymencie jest ta sama (test na granicach ±1 h każdej publikacji
i 3000 losowych chwilach).

## 3. Odblokowania tokenów

63 jednorazowe odblokowania ≥ 0,1% podaży (APT 47, AVAX 16; od 2023 r., z oknem 7 dni przed
i po w danych). Short pary od t − k do t („przed”) albo od t do t + k („po”), k = 1, 3, 7 dni,
bezwzględnie i względem BTC (short pary, long BTC). Okno wybrane tylko na 2023 r. (16 zdarzeń).
Warunek przejścia: reguła właściciela i dolna granica Wilsona trafności **powyżej częstości
bazowej**, czyli trafności tego samego shortu w każdym oknie tej samej długości (start co dobę)
tych samych par w teście, bez względu na odblokowania.

| Wariant (test od 2024 r., 47 zdarzeń) | Trafność | Dolna granica Wilsona | Średni wynik | Częstość bazowa | 2024 / 2025 / 2026  |
| ------------------------------------- | -------- | --------------------- | ------------ | --------------- | ------------------- |
| bezwzględnie, 7 dni przed (wybrany)   | 59,6%    | 45,3%                 | +1,56%       | 54,6%           | 56,2 / 50,0 / 73,3% |
| względem BTC, 7 dni przed (wybrany)   | 61,7%    | 47,4%                 | +2,07%       | 58,6%           | 62,5 / 50,0 / 73,3% |
| względem BTC, 3 dni przed             | 66,0%    | 51,7%                 | +2,11%       | 52,9%           | 56,2 / 56,2 / 86,7% |
| względem BTC, 7 dni po                | 70,2%    | 56,0%                 | +2,24%       | 58,6%           | 62,5 / 81,2 / 66,7% |

Żaden wariant nie bije częstości bazowej z ustaloną przewagą: APT i AVAX traciły do BTC przez
większość testu, więc short każdego tygodnia (bez odblokowania) trafiał w 55–59%. Pierwsza
wersja badania (z LINK) pokazała „przechodzi” (58 zdarzeń, 64%); po odrzuceniu dat LINK
(znanych dopiero po fakcie) i porównaniu z częstością bazową wynik zniknął. **Kierunek z odblokowań:
brak** (za mało zdarzeń, by odróżnić od trendu pary).

## 4. Przepływy ETF BTC

735 sesji. Decyzja dzień po sesji o 14:00 UTC (wynik sesji opublikowany), BTC 24 h albo 72 h.
Reguły: za znakiem przepływu, za dużym przepływem (|przepływ| ≥ 90. percentyl z 60 poprzednich
sesji), przeciw dużemu. Wybór na 2024 r., test od 2025 r.

| Reguła                       | 2024 (wybór)  | Test od 2025 r.       |
| ---------------------------- | ------------- | --------------------- |
| za znakiem, 24 h             | 47,9%, −0,10% | 482, 40,9%, −0,20%    |
| za znakiem, 72 h             | 51,2%, −0,07% | 480, 45,4%, −0,14%    |
| za dużym, 24 h               | 55,6%, +0,22% | 54, 38,9%, −0,05%     |
| **za dużym, 72 h** (wybrana) | 55,6%, +0,68% | **54, 46,3%, −0,00%** |
| przeciw dużemu, 24 h         | 27,8%, −0,82% | 54, 37,0%, −0,55%     |
| przeciw dużemu, 72 h         | 38,9%, −1,28% | 54, 40,7%, −0,60%     |

Przepływ jest znany po fakcie i cena reaguje na te same wiadomości w trakcie sesji; dzień później
nie zostaje nic do zarobienia. **Kierunek z przepływów ETF: brak.** Gdyby był, i tak wymagałby
płatnego albo zarejestrowanego źródła (konto właściciela), bo serwer nie pobierze tabeli
Farside.

## Wnioski i decyzja

1. Kierunku ceny spełniającego warunek właściciela nie daje żadne z trzech darmowych źródeł
   przyczyn. Strona nadal nie pokazuje „kup / sprzedaj” z kierunku ceny; sygnały pochodzą
   z typów z mechaniczną przewagą (carry, kontrakty kwartalne), gdy ją mają.
2. Kalendarz makro wchodzi do produkcji jako filtr prognoz na 24 h i 7 dni: gdy w horyzoncie
   jest decyzja Fed albo dane CPI, strona pokazuje tylko prognozy, które w takie dni w tym
   samym koszyku wahań trzymały pewność (24 h: 0–4 z 11, 7 dni: 0–2), z liczbami z tego
   pomiaru. To usuwa fałsz z istniejących liczb, nie dodaje nowych.
3. Płatne dane on-chain i płatne źródła ETF: tylko po decyzji właściciela z kwotą; wynik ETF
   z darmowej tabeli nie daje powodu, by za nie płacić.
4. Kalendarz trzeba odnowić przed 01.12.2027 (Fed publikuje terminy na kolejny rok w połowie
   roku, BLS harmonogram CPI pod koniec roku). Po tej dacie API traktuje każdy horyzont jak
   z publikacją, więc liczba prognoz na 24 h i 7 dni spada, ale żadna nie jest fałszywa.

## Ograniczenia

- Odblokowania: dane DefiLlama to dzisiejszy stan harmonogramu; daty zaplanowanych odblokowań
  APT i AVAX były publiczne z góry, ale wielkości mogły być później poprawiane. 47 zdarzeń
  w teście to za mało, by rozstrzygnąć różnicę rzędu 5 pkt proc.
- ETF: dzień sesji z tabeli Farside (czas Nowego Jorku); decyzja o 14:00 UTC następnego dnia
  zakłada, że tabela jest wtedy pełna (bywa uzupełniana rano czasu brytyjskiego).
- Filtr makro dotyczy tylko zaplanowanych publikacji; nadzwyczajnych decyzji i innych danych
  (np. raport o zatrudnieniu) nie sprawdzaliśmy.
