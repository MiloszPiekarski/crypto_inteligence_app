# Jakość wyników: stan, definicja „poprawności ≥ 75%” i plan (19.12.2026, aktualizacja 21.12)

Prośba właściciela 19.12.2026: „poprawność wyników ma być na poziomie co najmniej 75% … każdy
wynik ma być bardzo wysoki i zgodny z prawdą … jeśli coś nie spełnia tego wymogu, zrób research,
jak to poprawić”. Dokument prowadzi rozmowa 01 (koordynacja). Liczby pochodzą z raportów
w repo (stan `main` `d61e967`, 21.12.2026); niczego nie liczymy tu od nowa. Przygotowały
go trzy niezależne analizy (stan wyników, research, weryfikacja zadań rozmowy 01) i niezależny
audyt, który poprawił część pierwszych wniosków (sekcja 6).

## 1. Definicja (decyzja asystenta, zgoda ogólna właściciela 19.12.2026)

„Poprawność ≥ 75%” znaczy w tym projekcie dwie rzeczy naraz. Samej trafności nie wystarcza
(przykład niżej: S21).

1. **Prawda na stronie.** Każda obietnica (np. „pasmo 90%”, „funding w przedziale 95%”) musi się
   zgadzać z trafnością zmierzoną na żywo z dokładnością do 2 pkt proc., a „z X% pewnością” pojawia
   się dopiero po 30 dniach decyzji na żywo (zasada S46 ścieżki sygnałów, PR #401). To dotyczy
   wszystkich liczb, także tych powyżej 75%.
2. **Sygnał „kup / sprzedaj” tylko z dowodem.** Dolna granica 95% przedziału precyzji wyemitowanych
   sygnałów ≥ 75% **i** ≥ progu opłacalności `p* = (stop + koszt) / (cel + stop)`, liczona po
   niezależnych zdarzeniach (daty, kontrakty; bootstrap blokowy albo Wilson po dniach), na danych
   nieużytych do wyboru niczego; razem z pokryciem (ile dni lub godzin ma sygnał), średnią wygraną
   i stratą, wynikiem po kosztach > 0 (W1, ADR-0012) i wynikiem **reguły naiwnej** obok. Tej liczby
   nie nazywamy „pewnością” (W1).

Uzasadnienie: trafność bez wypłaty da się podnieść za darmo asymetrycznymi barierami (cel 1σ, stop
3σ daje ok. 75% trafień przy błądzeniu losowym i stratę po kosztach), a sprzedaż put w S21
wygrywała w 74–94% tygodni i była na minusie po kosztach (`docs/praca/raport-sygnaly-s21.md`).

## 2. Stan wyników (z dowodami)

| Wynik                                                        | Liczba (źródło)                                                                                                                                                                                                                                                                                                                                                                              | Spełnia definicję?                                                                                                                                                                                                                     |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Kierunek 24 h: agenci E7, ML E8, fuzja E9                    | Brier poza próbą nie lepszy od częstości bazowej o ≥ 0,001: trend 0,25041 / 0,24995, ML 0,2514 / 0,2499 (N 21 320); zbiór zamknięty G8p 0,2497 / 0,2498 (`agents/config/*walkforward.json`, `docs/gates/G8p.md`, `G9p.md`)                                                                                                                                                                   | nie: brak przewagi; fuzja działa na regule awaryjnej, strona `/metody` pokazuje „0 z 4”                                                                                                                                                |
| Kierunek: ok. 300 wariantów (S0, S7, S13, S15, S19, S21–S23) | żaden ≥ 75% poza próbą po kosztach; najbliżej S23 R1: 68,7% dni, po kontroli „Brak sygnału” (`docs/praca/raport-sygnaly-s*.md`)                                                                                                                                                                                                                                                              | nie; H1, H2, H3 i R2 trwają w trybie cienia na żywo (nie są odrzucone)                                                                                                                                                                 |
| Carry kontraktów z datą wygaśnięcia (S12a, S24)              | zysk we wszystkich wejściach, ale S12a: próg ustalony na tych samych danych; S24: 54 niezależne daty rozliczenia; w 2026 sygnał w 1 z 508 dni (`raport-sygnaly-s12.md`, `s24.md`, #401)                                                                                                                                                                                                      | to arbitraż ze znanym wynikiem, nie prognoza; prawdziwy, ale prawie nie występuje; ryzyko giełdy i krótkiej nogi                                                                                                                       |
| Carry fundingu Bybit (S8, S11)                               | 88% z 161 na indeksie premii; na cenach Bybit 76,3% z 118; w 2026 37,5%; ostatnie 365 dni: 10 sygnałów, 40% (`raport-sygnaly-s8.md`, `s11.md`)                                                                                                                                                                                                                                               | nie dziś: wyłączony                                                                                                                                                                                                                    |
| Pasma ceny conformal 24 h / 7 d                              | w teście 90% → 89,7% / 90,5% (S8), ale bez koszyków wahań 85% / 94% (S10a), prognoza „nie wyżej niż X” z obietnicą 90% w dni FOMC/CPI 83,1% (S13); na żywo „95%” → 63 z 80, 78,8% (2 dni, pary skorelowane; audyt-3 w #401)                                                                                                                                                                  | do potwierdzenia na żywo (zasada S46); dziś tylko „w teście trafiało …”                                                                                                                                                                |
| „Wahania jutro większe niż zwykle” (S8)                      | 63,6% z 21 359 przy częstości 49%; reguła naiwna „jutro jak dziś” 65,6% BTC / 65,1% ETH (audyt 19.12, OKX 1 h 2021–2026)                                                                                                                                                                                                                                                                     | nie: nie lepsze od reguły naiwnej                                                                                                                                                                                                      |
| „Jutro spokojniej czy burzliwiej” (S27b, #408, 20.12)        | 81% w teście 2024–2026 przy wypowiedzi w 55% par-dni, każdy rok ≥ 78,6%, stopa bazowa 49–51% (`docs/praca/raport-sygnaly-s27b.md`); reguła bez modelu („średnia 30 dni + dzień tygodnia”) w okresie wyboru 76,3%, w teście 80,1% przy pokryciu 52,8% (`docs/recenzje/sygnaly-e19-audyt-planu-75.md`); test częściowo oglądany wcześniej, więc „potwierdzone” dopiero po ≥ 100 dniach na żywo | ⚠️ obietnica trafna (prognoza wahań, nie kierunku), ale w teście zasługa głównie reguły: przewaga modelu ok. 1 pkt, poniżej 2 pkt wymaganych przez `docs/praca/plan-75.md` do przypisania modelowi (przypisanie tylko z okresu wyboru) |
| Wachlarz ścieżek i szanse dotknięcia (S27c, #411, 20.12)     | pasmo 90% w teście 89,7% / 90,5% po rekalibracji w koszyku wahań (R2); w stanach rynku R2 trafia 83,1–93,6%, czyli nie trzyma ±3 pkt (`docs/praca/raport-sygnaly-s27c-pomiar.md`)                                                                                                                                                                                                            | całość dotrzymana w teście, w stanach rynku nie; na stronie „w teście trafiało …” do potwierdzenia na żywo (S46); dalsza praca: S27d (#438)                                                                                            |
| Sprzedaż put Deribit (S21)                                   | 74–94% wygranych tygodni, wynik po kosztach ujemny (`raport-sygnaly-s21.md`)                                                                                                                                                                                                                                                                                                                 | nie (przykład, że sama trafność nic nie znaczy)                                                                                                                                                                                        |
| Mózg AI (E20, E21)                                           | brak modeli: trwa M1 (dane minutowe), G20a po 24.12.2026                                                                                                                                                                                                                                                                                                                                     | jeszcze nie mierzone                                                                                                                                                                                                                   |

**Wniosek, brutalnie szczerze:** sygnału „kup / sprzedaj” z kierunku ceny, który spełnia
definicję z sekcji 1, dziś nie ma i projekt tego nie udaje („Brak sygnału”). Literatura daje
55–65% trafności kierunku na horyzoncie minut–dni, słabnącej poza próbą; własne badanie projektu
(`docs/praca/badanie-kierunek-ai.md`) mówi o nie więcej niż ok. 57% na 1–7 dniach. 75% trafności
kierunku na horyzoncie godzin–dni po kosztach to w backteście prawie zawsze zaglądanie w przyszłość
albo przeuczenie (przy jednej transakcji dziennie dawałoby Sharpe ok. 11, więcej niż carry
w próbie). Realne „≥ 75%” to: prawdziwe obietnice na stronie (pkt 1 definicji), arbitraż
w rzadkich okresach i ewentualnie rzadkie sygnały selektywne na danych minutowych, jeśli przejdą
test z sekcji 1.

## 3. Co z tym robimy (właściciele prac)

| Praca                                                                                                                                                        | Kto                                         | Stan                                                           |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------- | -------------------------------------------------------------- |
| Strona bez liczb bez pomiaru, obietnice „do potwierdzenia na żywo”, carry jako arbitraż z ryzykami (zasada S46)                                              | E19 (S26)                                   | scalony #401 (20.12)                                           |
| `/metody`: „lepszy model” dopiero przy przewadze ≥ 0,001 (dziś > 0); reguła naiwna przy każdej trafności; zmienność jako filtr mierzony wynikiem po kosztach | E19 (sugestie rozmowy 01, 19.12)            | przekazane; plan wykonawczy E19: `docs/praca/plan-75.md` (S47) |
| Rejestr na żywo wszystkiego, co strona obiecuje (SPRT, CUSUM), zgodność z obietnicą ±2 pkt                                                                   | E19 (`badanie-kierunek-ai.md`, priorytet 1) | w planie E19                                                   |
| Tryb cienia H1, H2, H3, R2: wynik na żywo, test potwierdzający R2 po 01.08.2027                                                                              | E19                                         | trwa                                                           |
| Prognozy zakresu w ±3 pkt w każdym stanie rynku (wachlarz, szanse dotknięcia)                                                                                | E19 (S27c, S27d)                            | S27c scalony #411; S27d w toku #438                            |
| Dane minutowe i laboratorium: meta-labeling z kontrolą precyzji (Learn-then-Test), CPCV, PBO i deflated Sharpe, cechy OFI tylko jako moment wejścia          | Mózg AI (M2, M3)                            | od 20.12 bez czekania na G20a (decyzja M51, #434)              |
| Pełne E7–E9 (agenci, ML, fuzja) z bramkami G7–G9                                                                                                             | rozmowa 04                                  | od 20.12 (reguła przyspieszenia, #432)                         |

## 4. Research: techniki i narzędzia (19.12.2026)

Źródła poniżej to streszczenia prac (sieć sesji nie pobiera pełnych tekstów z arxiv.org ani
springer.com); liczby oznaczone „[szacunek]” są wyliczeniem, nie wynikiem z pracy.

- **Osiągalna trafność kierunku:** 55–65% od minut do dnia (Akyildirim i in., Annals OR 2021);
  ok. 71% na ok. 2 s z arkusza zleceń, ale 9 dni danych (Jha i in., arXiv 2010.01241); modele
  głębokie na arkuszu tracą na nowych danych (LOBCAST, AI Review 2024); gotowe modele bazowe
  (Chronos, TimesFM) słabe na stopach zwrotu (Rahimikia i in., arXiv 2511.18578, 2025).
- **Carry i basis:** carry krypto > 10% rocznie, wysokie carry zapowiada krachy (BIS WP 1087);
  arbitraż perpetuali Sharpe ok. 1,8 przy kosztach detalicznych (arXiv 2212.06888).
- **Etykiety i selekcja:** triple-barrier z filtrem CUSUM (Financial Innovation 2025;
  arXiv 2411.12753), meta-labeling (López de Prado), predykcja selektywna (El-Yaniv i Pidan,
  NeurIPS 2011).
- **Walidacja:** CPCV ma najniższe PBO, walk-forward najwyższe (Arian i in., KBS 2024); deflated
  Sharpe (Bailey, López de Prado 2014); PBO metodą CSCV (Bailey i in. 2017); `skfolio` 1.17
  (CombinatorialPurgedCV).
- **Kontrola precyzji z gwarancją:** Learn-then-Test (Angelopoulos i in., arXiv 2110.01052),
  `MAPIE` 1.6 (`BinaryClassificationController`); `crepes` 0.9 (Mondrian według reżimu);
  Venn-Abers (`venn-abers` 1.5) daje dolną granicę prawdopodobieństwa do zasady „≥ 60%”.
  Ryzyko: szeregi czasowe łamią wymienialność, więc kalibracja na ostatnim oknie i adaptacja
  online (Gibbs i Candès 2021).
- **Modele na CPU:** LightGBM 4.7, CatBoost 1.2, XGBoost 3.4; modele sekwencyjne i bazowe bez
  dowodów przewagi w kierunku: nie polecamy.
- **Zmienność:** HAR jako punkt odniesienia (`arch` 9.0); trafność klasyfikacji zmienności wynika
  głównie z jej uporczywości, więc liczy się tylko przewaga nad regułą naiwną i zmiana wyniku
  po kosztach, gdy zmienność służy za filtr.
- **Mikrostruktura:** OFI, VPIN, lambda Kyle'a przewidują dynamikę rynku (zmienność, spready), nie
  kierunek (Easley i in., SSRN 4814346, 2024); użyteczne jako cechy wejścia na danych M1.
- **Newsy z LLM:** wysokie trafności tylko na wybranych wydarzeniach (arXiv 2502.14897); realnie
  filtr odmowy wokół wydarzeń (W3: budżet LLM).
- **Uczciwy pomiar** [szacunek, przedział Wilsona]: przy trafności 80% dolna granica dochodzi do 75%
  dopiero przy ok. 300 niezależnych sygnałach; przy 85% wystarcza ok. 100. Testy wycieku:
  przesunięcie etykiet o krok w przyszłość musi zniszczyć wynik, losowe etykiety muszą dać
  trafność bazową.

## 5. Czego nie robimy

- Nie ogłaszamy „75%” z klasyfikacji zmienności: reguła bez modelu „jutro jak dziś” daje
  selektywnie 76–79% (audyt 19.12), więc taki wynik byłby zasługą uporczywości zmienności,
  a nie modelu, i nie mówi nic o „kup / sprzedaj”.
- Nie powtarzamy odrzuconych rodzin (lista w raportach S0–S25 i `badanie-kierunek-ai.md`).
- Nie budujemy modeli głębokich ani gotowych modeli bazowych do kierunku na godziny–dni.

## 6. Poprawki niezależnego audytu (19.12.2026)

Pierwsze zestawienie rozmowy 01 miało błędy, które audyt wykrył i które są tu poprawione:
S12a nie jest wynikiem poza próbą (próg ustalony na tych samych danych); S24 to 54 niezależne
daty, a nie 3172 niezależne przypadki; carry Bybit w ostatnim roku to 10 sygnałów z trafnością
40%, a nie 0 sygnałów; liczby pasm z S8 zestarzały się po S10a, S13 i pomiarze na żywo; planowany
przez rozmowę 01 eksperyment z klasyfikacją zmienności (cel 75% przy pokryciu 30%) odrzucony,
bo spełnia go reguła naiwna. Eksperymenty z modelami należą do E19 i Mózgu AI, nie do rozmowy 01.
