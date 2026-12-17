# Metodologia: jak budować i walidować sygnały kierunku, żeby pewność i trafność były PRAWDZIWE poza próbą (+ architektura małej aplikacji krypto)

Notatki badawcze, stan wiedzy na 16.12.2026. Konwencja: w „Cited Findings” każda teza ma link.
Linki oznaczone „(URL z wiedzy, nieotwarty w tej sesji)” to standardowe źródła, których adresu
nie weryfikowałem w tej sesji pobraniem; treść podaję z wiedzy ogólnej. Wzory i liczby
policzone przeze mnie są w „Inferences”, nie w „Cited Findings”.

---

## 1. Walidacja krzyżowa przy nakładających się etykietach: purged k-fold + embargo, CPCV, walk-forward

### Takeaway

Przy etykietach o horyzoncie h (np. „cena za 24 h / 7 dni wyżej?” liczona co godzinę) kolejne
etykiety się nakładają, więc zwykły k-fold i losowy podział przeciekają. Minimum to
walk-forward z przerwą (purge) ≥ h i embargo; do wyboru hiperparametrów i oceny ryzyka
przeuczenia lepszy jest CPCV (rozkład wyników zamiast jednej ścieżki), ale ostateczny dowód
„na żywo” daje tylko walk-forward + papierowy handel.

### Cited Findings

- Purged k-fold (López de Prado, _Advances in Financial Machine Learning_, 2018, rozdz. 7) usuwa
  z treningu obserwacje, których okno etykiety nachodzi na okno testu, a embargo usuwa dodatkowo
  obserwacje tuż po teście (korelacja seryjna cech) — opis i implementacja: [fynance docs, combinatorial_purged_cv](https://fynance.readthedocs.io/en/latest/generated/fynance.data.combinatorial_purged_cv.html); [Towards AI, CPCV](https://towardsai.net/p/l/the-combinatorial-purged-cross-validation-method).
- CPCV dzieli dane na N grup, testuje na każdej kombinacji k grup i składa z nich wiele
  rozłącznych ścieżek out-of-sample; „zamienia jeden backtest w rozkład Sharpe’ów OOS” —
  [fynance docs](https://fynance.readthedocs.io/en/latest/generated/fynance.data.combinatorial_purged_cv.html).
- Arian, Norouzi Mobarekeh i Seco (Knowledge-Based Systems, 2024), syntetyczne środowisko
  kontrolowane: CPCV miał niższe PBO i wyższą statystykę DSR niż K-Fold, Purged K-Fold
  i walk-forward; walk-forward „ma istotne słabości w zapobieganiu fałszywym odkryciom”
  (większa zmienność w czasie); na danych S&P 500 Purged K-Fold i K-Fold wypadły podobnie —
  [SSRN 4778909 (kopia Scribd)](https://www.scribd.com/document/725401650/SSRN-id4778909); cytowane też w [arXiv 2512.12924](https://arxiv.org/pdf/2512.12924).
- Walk-forward pozostaje standardem praktycznym dla realistycznego handlu, mimo że CPCV lepiej
  ogranicza przeuczenie — [arXiv 2512.12924](https://arxiv.org/pdf/2512.12924).
- CPCV jest dostępny w gotowej bibliotece (skfolio), używanej w publikacjach — [arXiv 2407.17645](https://arxiv.org/pdf/2407.17645).
- Przegląd literatury o prognozach BTC (2026) zaleca jako standard: walk-forward, holdout
  obejmujący kilka reżimów rynku, porównanie z naiwną bazą, „zero” w siatce hiperparametrów
  i test Diebolda-Mariano — [Baquero, arXiv 2606.00071](https://arxiv.org/abs/2606.00071).

### Inferences

- Liczba podziałów CPCV = C(N, k), liczba ścieżek = k/N · C(N, k) (AFML, rozdz. 12 — wzór
  z książki, z wiedzy). Np. N=6, k=2 → 15 podziałów, 5 pełnych ścieżek OOS; N=10, k=2 → 45 i 9.
- Reguła wyboru dla małej aplikacji:
  - **walk-forward (rozszerzane okno, retrening np. co tydzień)** — jedyna metoda, która
    dokładnie odwzorowuje produkcję; to ją raportujemy jako „wynik”;
  - **purged k-fold / CPCV** — wewnątrz zbioru treningowego do strojenia hiperparametrów
    i do policzenia PBO/DSR; nie jako liczba pokazywana użytkownikowi;
  - **purge = horyzont etykiety h** (24 h → usuń 24 godzinne obserwacje przed testem),
    **embargo ≈ 1–2 % długości zbioru lub ≥ h** (heurystyka AFML; z wiedzy).
- Krypto ma silne zmiany reżimu (2017, 2021, 2022, 2024): ostateczny holdout powinien
  obejmować co najmniej jeden okres wzrostów i jeden spadków (wniosek z zaleceń Baquero).
- Losowy podział (`train_test_split(shuffle=True)`) na danych czasowych jest dyskwalifikujący
  (patrz sekcja 6: 72,4 % → 50,5 %).

### Gaps

- Nie znalazłem niezależnego porównania CPCV vs walk-forward na danych krypto; wyniki Arian i in.
  są syntetyczne + S&P 500.
- Nie otworzyłem pełnego tekstu AFML; wzory na liczbę ścieżek i heurystyka embargo podane z wiedzy.

---

## 2. Testy wielokrotne i kontrola przeuczenia: DSR, PBO/CSCV, Reality Check, SPA, Bonferroni/Holm/BH, t > 3

### Takeaway

Każda próbowana wersja modelu/progu/cech to „próba”; najlepszy wynik z N prób jest
systematycznie zawyżony. Trzeba (a) zapisywać liczbę prób, (b) deflować wynik (DSR, próg
t ≥ 3, Holm/BH), (c) mierzyć PBO przez CSCV, (d) dla trafności przy nakładających się
transakcjach liczyć efektywną liczność albo bootstrap blokowy.

### Cited Findings

- DSR (Bailey, López de Prado, JPM 2014) koryguje dwa źródła zawyżenia: selekcję przy wielu
  próbach i nienormalność zwrotów; oczekiwane maksimum Sharpe’a z N prób jest wyższe niż
  Sharpe losowej próby — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [Wikipedia: Deflated Sharpe ratio](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio).
- DSR to Probabilistic Sharpe Ratio z progiem ustawionym na oczekiwane maksimum Sharpe’a
  przy N próbach; próby rzadko są niezależne — López de Prado (2018) proponuje klasteryzację
  podobnych strategii do oszacowania efektywnego N — [Wikipedia: Deflated Sharpe ratio](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio).
- Wzory (z pracy; PDF pobrany, ale nie dało się wyciągnąć tekstu — wzory z wiedzy):
  PSR(SR*) = Φ( (ŜR − SR*)·√(T−1) / √(1 − γ₃·ŜR + (γ₄−1)/4·ŜR²) ),
  SR₀ = √Var[ŜRₙ] · ( (1−γ)·Φ⁻¹(1 − 1/N) + γ·Φ⁻¹(1 − 1/(N·e)) ), γ ≈ 0,5772 (Euler-Mascheroni),
  DSR = PSR(SR₀); typowo wymaga się DSR ≥ 0,95 — [PDF pracy](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf).
- PBO (Bailey, Borwein, López de Prado, Zhu; J. Computational Finance 2017): ogólne ramy
  szacowania prawdopodobieństwa przeuczenia backtestu, implementacja nieparametryczna CSCV;
  klasyczny hold-out jest w backtestach „zawodny i niedokładny” — [SSRN 2326253](https://papers.ssrn.com/abstract=2326253); [PDF eScholarship](https://escholarship.org/content/qt4w1110bb/qt4w1110bb.pdf).
- Ta sama grupa: Minimum Backtest Length (MinBTL) — im więcej prób, tym dłuższy backtest
  potrzebny, żeby najlepszy Sharpe nie był przypadkiem — [raport studencki UW o PBO/MinBTL](https://sites.math.washington.edu/~morrow/336_18/papers17/akshay.pdf).
- Harvey, Liu, Zhu (RFS 2016): przy setkach testowanych czynników próg t > 2,0 nie ma sensu;
  nowy czynnik powinien mieć t > 3,0; „większość odkryć w finansach empirycznych jest
  prawdopodobnie fałszywa”; metoda uwzględnia korelację testów — [NBER w20592](https://nber.org/papers/w20592); [SSRN 2513152](https://papers.ssrn.com/abstract=2513152).
- White’s Reality Check (2000) testuje, czy najlepsza reguła z całego „uniwersum” bije
  benchmark; Sullivan, Timmermann, White (1999) pokazali nim, że reguły analizy technicznej
  straciły moc predykcyjną dla indeksów USA po połowie lat 80. — [Sullivan, Timmermann, White (PDF)](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf); [Hsu & Kuan, RC i SPA](https://c.mql5.com/forextsd/forum/211/Re-Examining%20the%20Profitability%20of%20Technical%20Analysis%20with%20Whitets%20Reality%20Check%20and%20Hansen9s%20SPA%20Tes.pdf).
- Hansen SPA (2005): moc Reality Check spada (nawet do zera), gdy do zbioru dodamy wiele słabych
  reguł; SPA jest mocniejszy i mniej wrażliwy na nieistotne alternatywy — [Hsu & Kuan (PDF)](https://c.mql5.com/forextsd/forum/211/Re-Examining%20the%20Profitability%20of%20Technical%20Analysis%20with%20Whitets%20Reality%20Check%20and%20Hansen9s%20SPA%20Tes.pdf); [Springer 2023, 6406 reguł w 41 rynkach](https://link.springer.com/content/pdf/10.1007/s11408-023-00433-2.pdf).
- Lo (2002): korelacja seryjna zwrotów może zawyżyć roczny Sharpe nawet o 65 %; skalowanie
  √12 jest poprawne tylko w szczególnych przypadkach — [Lo, The Statistics of Sharpe Ratios](https://traders.studentorg.berkeley.edu/papers/The-Statistics-of-Sharpe-Ratios.pdf); [CFA Institute](https://rpc.cfainstitute.org/research/financial-analysts-journal/2002/the-statistics-of-sharpe-ratios).
- Bootstrap stacjonarny (Politis & Romano 1994): bloki o losowej (geometrycznej) długości
  ze średnią 1/p zachowują lokalną zależność; automatyczny dobór długości bloku: Politis & White
  (2004); test różnicy Sharpe’ów z bootstrapem szeregów czasowych: Ledoit & Wolf (2008) —
  [Ledoit & Wolf 2008 (PDF UZH)](https://uzh.ch/cmsssl/econ/dam/jcr:ffffffff-935a-b0d6-0000-00007214c2bc/jef_2008pdf.pdf).
- Gotowy notebook o testach wielokrotnych i DSR w kontekście ML4T — [Stefan Jansen, ML for Trading, 08/01_multiple_testing](https://www.github.com/stefan-jansen/machine-learning-for-trading/blob/main/08_ml4t_workflow/01_multiple_testing).

### Inferences

- **Efektywna liczność przy nakładających się etykietach.** Sygnał liczony co godzinę
  z horyzontem 24 h daje ~24 silnie skorelowane etykiety na dobę; efektywnie n_eff ≈ n/h
  (dla 7 dni: n/168). Najprościej: oceniać tylko **nienakładające się** transakcje (jeden sygnał
  na okno h) albo liczyć przedział trafności bootstrapem blokowym z długością bloku ≥ h.
- **Ile transakcji, żeby trafność 60 % była istotna?** Test dwumianowy H0: p = 0,5,
  jednostronny α = 0,05: odchylenie 0,10 wymaga 1,645·0,5/√n ≤ 0,10 → n ≥ ~68 niezależnych
  transakcji; dla 55 %: n ≥ ~271; dla 53 %: n ≥ ~752. Przy M próbach (Bonferroni α/M, np. M=20
  → z ≈ 2,81, czyli „t ≈ 3” jak u HLZ): 60 % → n ≥ ~198; 55 % → n ≥ ~790.
  Dla horyzontu 7 dni ~200 niezależnych transakcji to ~4 lata danych na jedną parę.
- **Pokazywana pewność** powinna być dolną granicą przedziału (Wilson / Clopper-Pearson albo
  percentyl z bootstrapu blokowego), nie punktową trafnością.
- **Holm** (FWER) zamiast Bonferroniego (zawsze nie gorszy); **BH-FDR**, gdy chcemy listy wielu
  „kandydatów” do papierowego handlu, a nie jednego zwycięzcy (z wiedzy ogólnej).
- Rejestr prób: każda konfiguracja (cechy, model, próg, horyzont) zapisywana w tabeli
  `experiments`; N do DSR/Bonferroniego = liczba wierszy (albo liczba klastrów).
- RC/SPA ma sens, gdy porównujemy wiele reguł z benchmarkiem (np. „zawsze long”, momentum);
  benchmark dla hit-rate to **odsetek dni wzrostowych w okresie testu**, nie 50 %.

### Gaps

- Nie wyciągnąłem tekstu z PDF DSR (brak narzędzia), więc wzory są z wiedzy; warto
  zweryfikować z pracą przed implementacją.
- Nie znalazłem pracy, która formalnie stosuje DSR do trafności (hit rate) zamiast Sharpe’a;
  zastosowanie do hit-rate to moja adaptacja (test dwumianowy + korekta na N).

---

## 3. Kalibracja prawdopodobieństw: Platt, izotoniczna, Venn-Abers, konformalna (Mondrian, ACI), dryf kalibracji

### Takeaway

„Pewność 62 %” ma sens tylko, jeśli wśród sygnałów z pewnością ~62 % trafia ~62 % poza próbą.
Dla małych zbiorów: Platt (sigmoida) albo Venn-Abers (gwarancja ważności, przedział [p₀, p₁]);
izotoniczna dopiero przy ~1000+ przykładach kalibracyjnych. Przy dryfie: kalibracja na
najnowszym oknie OOS + adaptacja online (ACI) + monitorowanie Brier/ECE.

### Cited Findings

- Konformalna predykcja daje zbiory z gwarantowanym pokryciem (np. 90 %) dla dowolnego
  wytrenowanego modelu, bez założeń o rozkładzie, przy skończonej próbie; tutorial zawiera też
  kontrolę dowolnego ryzyka (FDR itp.) i procedurę „Learn then Test” — [Angelopoulos & Bates, arXiv 2107.07511](https://arxiv.org/abs/2107.07511); [blog autora](https://people.eecs.berkeley.edu/~angelopoulos/blog/posts/gentle-intro).
- ACI (Gibbs & Candès, NeurIPS 2021): jeden parametr śledzący poziom błędu pokrycia
  aktualizowany online; gwarancja długookresowego pokrycia niezależna od procesu generującego
  dane; działa przy wyraźnych przesunięciach rozkładu — [arXiv 2106.00170](https://arxiv.org/abs/2106.00170v3); [NeurIPS](https://proceedings.neurips.cc/paper/2021/hash/0d441de75945e5acbc865406fc9a2559-Abstract.html).
- Następca (DtACI, JMLR 2024): krok uczenia dobierany w czasie, bez znajomości tempa zmian —
  [arXiv 2208.08401](https://arxiv.org/abs/2208.08401?context=cs).
- Venn-Abers to kalibracja Venna z binowaniem Mondriana; uogólnienie na dowolne straty
  i predykcję konformalną — [van der Laan & Alaa, arXiv 2502.05676](https://arxiv.org/abs/2502.05676v3).
- Mondrian conformal jako „słaby klasyfikator selektywny” + predyktor Venna dają dobrze
  skalibrowany klasyfikator selektywny przy przesunięciu rozkładu — [Schmaltz & Rasooly, arXiv 2205.14310](https://arxiv.org/abs/2205.14310v3).
- Kalibracja ma znaczenie dla meta-labelingu: poprawia stałe metody wielkości pozycji —
  [Meyer, Barziy, Joubert, JFDS 2023 (opis w Wikipedii)](https://en.wikipedia.org/wiki/Meta-Labeling).
- Platt vs izotoniczna: izotoniczna jest mocniejsza, ale przeucza się na małych zbiorach;
  sigmoida lepsza przy małej liczbie przykładów — [scikit-learn: Probability calibration](https://scikit-learn.org/stable/modules/calibration.html) (URL z wiedzy, nieotwarty w tej sesji); [Niculescu-Mizil & Caruana, ICML 2005](https://www.cs.cornell.edu/~alexn/papers/calibration.icml05.crc.rev3.pdf) (URL z wiedzy, nieotwarty).
- Biblioteki Python: `crepes` (konformalne predyktory, Mondrian, Venn-Abers) — [crepes docs](https://crepes.readthedocs.io) (URL z wiedzy, nieotwarty; wyszukiwarka nie potwierdziła API); `venn-abers` (pakiet PyPI); MAPIE (konformalne, kalibracja) — [MAPIE docs](https://mapie.readthedocs.io) (URL z wiedzy, nieotwarty).

### Inferences

- **Reguła ACI** (z pracy, z wiedzy): α_{t+1} = α_t + γ·(α − err_t), gdzie err_t = 1, gdy prawda
  wypadła poza zbiorem; średni błąd pokrycia odbiega od α najwyżej o (max(α₁, 1−α₁)+γ)/(γ·T).
  Dla klasyfikacji kierunku: zbiór {góra}, {dół}, {góra, dół}; **sygnał tylko gdy zbiór jest
  jednoelementowy** — to naturalna, ważna statystycznie abstencja.
- **Rekomendacja dla aplikacji:** model bazowy → kalibrator dopasowany **wyłącznie na
  danych OOS z walk-forwardu** (nigdy na danych treningowych modelu) → Venn-Abers (daje
  [p₀, p₁]; do bramki brać p₀ dla „kup”, czyli konserwatywny koniec) albo Platt przy < ~500
  próbkach; izotoniczna tylko przy ≥ ~1000.
- **Mondrian** = osobna kalibracja w kategoriach (para, horyzont, reżim zmienności). Ostrożnie:
  każda kategoria musi mieć wystarczająco dużo przykładów (≥ kilkaset), inaczej rozrzut.
- **Monitorowanie dryfu kalibracji:** Brier score i ECE na kroczącym oknie N ostatnich
  rozliczonych sygnałów; wykres niezawodności (reliability) w panelu; alarm, gdy średnia
  przewidziana pewność − zrealizowana trafność > 2 błędy standardowe (z n_eff); test
  Spiegelhaltera jako formalny test (z wiedzy ogólnej).

### Gaps

- Nie zweryfikowałem bieżącego API `crepes` i MAPIE (wyszukiwanie nie zwróciło ich dokumentacji).
- Brak znalezionych badań porównujących Platt/izotoniczną/Venn-Abers konkretnie na sygnałach
  kierunku krypto.

---

## 4. Predykcja selektywna, abstencja, meta-labeling: krzywe ryzyko-pokrycie i wybór progu

### Takeaway

Podnoszenie trafności przez odpowiadanie tylko w części przypadków jest dobrze ugruntowane
(risk-coverage, SGR, Learn then Test), ale próg musi być wybrany na osobnym zbiorze
z gwarancją statystyczną (górna granica błędu z korektą na liczbę sprawdzanych progów),
inaczej sam wybór progu jest przeuczeniem. W finansach odpowiednikiem jest meta-labeling.

### Cited Findings

- Geifman & El-Yaniv (NeurIPS 2017): klasyfikator selektywny na gotowej sieci, próg na
  maksymalnym wyjściu softmax; próg dobrany tak, by z wysokim prawdopodobieństwem zagwarantować
  zadane ryzyko (np. 2 % błędu top-5 ImageNet z pr. 99,9 % przy ~60 % pokrycia); całość
  charakteryzuje krzywa ryzyko-pokrycie — [arXiv 1705.08500](https://arxiv.org/abs/1705.08500); [ar5iv](https://ar5iv.arxiv.org/html/1705.08500).
- SelectiveNet (ICML 2019): trenowanie klasyfikacji i odrzucania łącznie; stałe pokrycie,
  minimalizacja ryzyka — [arXiv 1901.09192](https://arxiv.org/pdf/1901.09192).
- Learn then Test / kontrola ryzyka bez założeń o rozkładzie z algorytmami FWER — [Angelopoulos & Bates, arXiv 2107.07511](https://arxiv.org/html/2107.07511v6).
- Meta-labeling: model główny daje stronę (long/short), model wtórny decyduje, czy wejść
  i jak dużą pozycją; większa pewność → większa pozycja, mała → zero — [Joubert, JFDS 2022; Meyer i in., JFDS 2023 (Wikipedia)](https://en.wikipedia.org/wiki/Meta-Labeling).
- Opinia przeciwna (forum, nierecenzowana): model meta może nie znaleźć więcej informacji niż
  model główny — [QuantConnect forum](https://www.quantconnect.com/forum/discussion/14706/why-meta-labeling-is-not-a-silver-bullet/).
- Praca z 2026 o „próbkowaniu po odrzuceniu” (mierzenie wyników odrzuconych decyzji
  w handlu na DEX) — [arXiv 2606.08228](https://arxiv.org/pdf/2606.08228) (tylko tytuł/abstrakt z wyszukiwania).

### Inferences

- **Procedura wyboru progu (SGR/LTT dla bramki „pewność ≥ 0,6”):**
  1. zbiór kalibracyjny = najnowsze OOS z walk-forwardu, rozłączny z treningiem modelu
     i z oknem raportowym;
  2. siatka progów τ ∈ {0,55; 0,60; …; 0,80} (K progów);
  3. dla każdego τ: liczba sygnałów n_τ (nienakładających się), trafienia k_τ, górna granica
     Clopper-Pearsona błędu przy poziomie δ/K;
  4. wybierz najmniejszy τ, dla którego dolna granica trafności ≥ 0,60 i n_τ ≥ minimum
     (np. 100); jeśli żaden — „Brak sygnału” dla tej pary/horyzontu.
     To bezpośrednio realizuje warunek właściciela (ADR-0011): „60 %” to wtedy dolna granica,
     a nie punkt.
- Raportować **krzywą ryzyko-pokrycie** w panelu (oś X: odsetek godzin z sygnałem, oś Y:
  trafność OOS z przedziałem); to uczciwie pokazuje, że wyższa pewność = rzadsze sygnały.
- Abstencja przesuwa rozkład: im wyższy próg, tym mniej przykładów i szersze przedziały;
  przy horyzoncie 7 dni wysoki próg może zostawić kilkanaście sygnałów na rok — wtedy
  statystycznie nie da się potwierdzić 60 % (patrz sekcja 2).
- Bramka EV > 0 po kosztach: EV = p·E[zysk | trafienie] − (1−p)·E[strata | pudło] − koszty
  (prowizja ×2 + spread + poślizg + finansowanie); p brać jako dolną granicę, nie punkt.

### Gaps

- Nie znalazłem recenzowanych badań z liczbami „ile trafności zyskuje abstencja” konkretnie
  na kierunku krypto; dowody finansowe ograniczają się do meta-labelingu (JFDS) i forów.

---

## 5. Wykrywanie reżimów (HMM, reżimy zmienności, change-point) a kierunek poza próbą

### Takeaway

Reżimy wyraźnie pomagają w prognozie **zmienności i ryzyka** oraz w alokacji, ale dowody na
poprawę **trafności kierunku** poza próbą są słabe i niespójne. Praktycznie: reżim jako filtr
i jako kategoria kalibracji (Mondrian), nie jako źródło kierunku. Uwaga na przeciek:
wygładzone prawdopodobieństwa HMM używają przyszłości.

### Cited Findings

- HMM bił GARCH z progiem i rozkładem t w próbie i poza nią (rozkłady zwrotów akcji) —
  [De Angelis & Paas 2013, Erasmus ERS-2013-016](https://repub.eur.nl/pub/41558/ERS-2013-016-F&A.pdf).
- Erasmus: metody regułowe nadają się do identyfikacji stanów w próbie, modele przełączania
  reżimów lepsze do prognoz poza próbą — [ERS-2013-016](https://repub.eur.nl/pub/41558/ERS-2013-016-F&A.pdf).
- Alokacja z przełączaniem Markowa na dziennych zwrotach USA/Japonia/Niemcy: zyskowna poza
  próbą po kosztach — [MPRA 21154](https://mpra.ub.uni-muenchen.de/21154/1/MPRA_paper_21154.pdf).
- Trier (2020): prognozy zwrotów z modeli reżimowych **nie** biją statystycznie standardowych
  benchmarków, natomiast prognozy samych reżimów — tak; łatwiej przewidzieć szerszy trend niż
  zwroty — [Uni Trier RP 2020-01](https://www.uni-trier.de/fileadmin/fb4/prof/VWL/EWF/Research_Papers/2020-01.pdf).
- Dwustanowy model Markowa na danych o wyższej częstotliwości przełącza się zbyt często —
  [Toronto WP tecipa-369](https://www.economics.utoronto.ca/public/workingPapers/tecipa-369.pdf).
- Teza dysertacji: dodanie przełączania reżimów może poprawić prognozy nadwyżkowych zwrotów —
  [Erasmus thesis](https://thesis.eur.nl/pub/47303/Can.pdf).
- CUSUM (Page) jest sekwencyjnym odpowiednikiem testu ilorazu wiarygodności dla wykrywania
  zmiany; minimaksowo optymalny przy zadanym tempie fałszywych alarmów (Lorden, Moustakides) —
  [TU Berlin, CUSUM and Change Detection](https://platform.commit.tu-berlin.de/en/book/fsi/chapter/ch04/section/s02).

### Inferences

- **Przeciek w HMM:** `hmmlearn` domyślnie zwraca `predict_proba` z algorytmu
  forward-backward (wygładzanie — używa całej sekwencji, także przyszłości); w produkcji
  i w backteście trzeba używać **filtrowanych** prawdopodobieństw (tylko forward) i
  dopasowywać model wyłącznie na danych do chwili t (z wiedzy ogólnej o HMM).
- Tani i odporny reżim: kwantyl zrealizowanej zmienności (np. 30-dniowej) liczony na danych
  do t → 3 koszyki (niska/średnia/wysoka); używać do (a) kalibracji Mondriana, (b) wyłączania
  sygnałów w koszykach bez przewagi, (c) skalowania progu TP/SL.
- Reżim zwiększa liczbę prób (więcej kombinacji) → wliczać do N w DSR/Bonferronim.

### Gaps

- Nie znalazłem badania mierzącego wprost trafność kierunku (up/down) z i bez warunkowania
  na reżim dla krypto; wnioski przenoszone z akcji i z prognoz zmienności.

---

## 6. Realistyczna trafność kierunku (krypto, akcje, dzień/tydzień) i przypadki przecieku dającego > 60 %

### Takeaway

Uczciwie mierzona trafność dziennego kierunku BTC to praktycznie ~50–53 %; wyniki ≥ 60 %
w literaturze i na GitHubie niemal zawsze mają przeciek (losowy podział, cechy z tego samego
dnia, normalizacja na całym zbiorze, nakładające się etykiety). Udokumentowana predykowalność
w krypto to głównie momentum szeregu czasowego i uwaga inwestorów, a nie wysoka trafność.

### Cited Findings

- Jawne porównanie na BTC: cechy z tego samego dnia + losowy podział → **72,4 %**;
  uczciwie (dane z wczoraj, podział chronologiczny) → **50,5 %**; baza „zawsze w górę” →
  **50,9 %**; wszystkie modele w walk-forward (naiwny, ARIMA, liniowe, gradient boosting,
  LSTM) → **49,0–51,2 %**; R² 0,998 na poziomach cen jest równie dobre jak „jutro = dziś” —
  [btc-forecast-eval (GitHub)](https://github.com/Volers321/btc-forecast-eval).
- Inny projekt z walk-forward (rozszerzane okno): LSTM ~50,0 % ± 0,2 % przy 49,9 % dni
  wzrostowych; RF z TimeSeriesSplit 50,0 %, ROC-AUC < 0,5 — [wyniki wyszukiwania: btc-direction-predictor](https://github.com/fmpoliveira05-jpg/btc-direction-predictor) (z opisu w wyszukiwarce; repo nieotwarte).
- Przegląd recenzowanej literatury o cenie BTC (2026): żadne recenzowane badanie nie
  wykazało odpornej przewagi nad naiwną bazą w wielu reżimach; dzienna predykowalność
  istnieje, ale może nie przetrwać kosztów transakcyjnych — [Baquero, arXiv 2606.00071](https://arxiv.org/abs/2606.00071).
- Przegląd systematyczny (XII 2025): modele ML BTC „tylko nieznacznie lepsze od losowego
  zgadywania” — [ScienceDirect S2772941925000274](https://www.sciencedirect.com/science/article/pii/S2772941925000274).
- Przegląd 2026 (18 prac): potrzeba walk-forward, zarządzania przeciekiem i oceny ekonomicznej
  po kosztach zamiast samego RMSE/MAE — [Zenodo 20610140](https://zenodo.org/records/20610140).
- Badania raportujące 55–58 % (np. LSTM ~58 %, RF ~55,5 %) używają podziałów 5:5 / 8:2 bez
  jasnego walk-forwardu — [MDPI JRFM 16(1):51](https://www.mdpi.com/1911-8074/16/1/51) (opis z wyszukiwarki).
- Liu & Tsyvinski (RFS 2021): silne momentum szeregu czasowego (dzienne i tygodniowe) dla
  BTC/ETH/XRP; wzrost tygodniowego zwrotu BTC o 1 odchylenie std. wiąże się z +3,16 %
  zwrotu w kolejnym tygodniu; proxy uwagi inwestorów prognozują zwroty — [NBER w24877](https://nber.org/papers/w24877); [CEPR/VoxEU](https://cepr.org/article/risks-and-returns-cryptocurrencies).
- Model trzyczynnikowy krypto (rynek, rozmiar, momentum) wyjaśnia zyski strategii
  long-short — [Liu, Tsyvinski, Wu (Cowles)](https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf).
- Akcje: reguły analizy technicznej straciły moc po połowie lat 80. (po korekcie Reality
  Check) — [Sullivan, Timmermann, White](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf).
- Przeciek ogólnie: Kapoor & Narayanan (Patterns 2023) znaleźli przeciek w ≥ 294 pracach
  z 17 dziedzin; po poprawieniu błędów złożone modele nie biją wyraźnie prostych baz;
  proponują „model info sheets” — [PMC10499856](https://pmc.ncbi.nlm.nih.gov/articles/PMC10499856); [reproducible.cs.princeton.edu](https://reproducible.cs.princeton.edu/); [Nature news (PDF)](https://media.nature.com/original/magazine-assets/d41586-022-02035-w/d41586-022-02035-w.pdf).

### Inferences

- **Lista kontrolna przecieku dla tej aplikacji** (z Kapoor & Narayanan + przykładów BTC):
  1. podział chronologiczny, nigdy losowy;
  2. skalowanie/normalizacja/selekcja cech dopasowane tylko na treningu (Pipeline w każdym
     foldzie);
  3. cechy znane w chwili decyzji (`available_at ≤ t`), uwzględnić opóźnienie publikacji
     (np. świeca zamknięta, dane on-chain/funding z opóźnieniem, kalendarz makro z datą
     ogłoszenia);
  4. purge ≥ horyzont etykiety;
  5. brak survivorship: lista monet „z wtedy”, nie dzisiejsze top-20;
  6. bazy porównawcze: „zawsze w górę”, odsetek wzrostów w teście, momentum, „jutro = dziś”;
  7. test sanity: przesunięcie etykiet o +1 okres w przyszłość powinno **zwiększać**
     trafność tylko przy przecieku; losowe permutacje etykiet → ~50 %.
- Realistyczny cel: 52–56 % trafności na **całości** godzin, z możliwą wyższą trafnością
  (≥ 60 % dolnej granicy) dopiero na małym, selektywnym podzbiorze — i to trzeba udowodnić
  testem z sekcji 2 i 4. Jeśli się nie da: „Brak sygnału” jest wynikiem uczciwym.

### Gaps

- Nie znalazłem recenzowanego badania z liczbami trafności kierunku na horyzoncie tygodniowym
  dla krypto z poprawnym walk-forwardem.
- Pełnego tekstu Baquero (2026) nie dało się odczytać (PDF skompresowany); użyty abstrakt.

---

## 7. Monitorowanie na żywo: paper trading, champion/challenger, kill-switch (SPRT, CUSUM)

### Takeaway

Każdy sygnał trafia do niezmiennego dziennika (ledger) przed rozliczeniem; po rozliczeniu
działa sekwencyjny test (SPRT do decyzji „potwierdzony / brak przewagi”, CUSUM do wykrywania
pogorszenia). Wielokrotne sprawdzanie stałego progu na rosnących danych zawyża fałszywe alarmy —
dlatego testy sekwencyjne, nie „sprawdzam co tydzień, czy trafność < 55 %”.

### Cited Findings

- Wielokrotne sprawdzanie stałego progu na narastających danych zawyża fałszywe alarmy;
  SPRT Walda do decyzji jednorazowych, odbijający CUSUM Page’a do ciągłego monitoringu win-rate —
  [MQL5: SPRT/CUSUM dla win rate](https://www.mql5.com/en/articles/24470) (praktyk, nierecenzowane).
- Próg CUSUM można wyznaczyć bootstrapem z maksimów ścieżek z okresu bazowego, tak by
  prawdopodobieństwo fałszywego alarmu ≈ α przy modelu bazowym; wyniki transakcji nie są
  normalne — [MQL5: bootstrap CUSUM](https://www.mql5.com/en/articles/25055) (praktyk).
- CUSUM do monitorowania zarządzających: wykrywa wyniki „płaskie względem benchmarku” po
  ~40 miesiącach; odporny na rozkład zwrotów — [Baron & Yashchin, IBM Research](https://researcher.ibm.com/publications/using-statistical-process-control-to-monitor-active-managers).
- Decyzja „zanik alfy czy szum” ma koszty w obie strony (zbyt wczesne wyłączenie vs trzymanie
  zepsutej strategii) — [Morgan Stanley, When Good Managers Stumble](https://www.morganstanley.com/im/en-us/capital-seeker/about-us/news-and-insights/articles/when-good-managers-stumble.html).
- Heurystyka praktyków: monitor krótkiego i długiego okna; alarm tylko w krótkim = chwilowa
  zmiana, w obu = zanik — [MQL5 forum](https://www.mql5.com/en/forum/508335/page2) (nierecenzowane).
- CUSUM optymalny minimaksowo dla zadanego ARL fałszywego alarmu — [TU Berlin](https://platform.commit.tu-berlin.de/en/book/fsi/chapter/ch04/section/s02).

### Inferences

- **SPRT dla trafności** (Bernoulli, H0: p = 0,5 lub = baza „zawsze w górę”, H1: p = 0,6,
  α = β = 0,05): log-iloraz LLR += ln(0,6/0,5) = +0,182 za trafienie, += ln(0,4/0,5) = −0,223
  za pudło; granice ±ln(19) = ±2,944. LLR ≤ −2,944 → „brak przewagi” → **auto-wyłączenie**;
  LLR ≥ +2,944 → „potwierdzony”. Oczekiwana liczba transakcji do decyzji przy p = 0,6:
  E[N] ≈ ((1−β)·2,944 − β·2,944)/(0,6·0,182 − 0,4·0,223) = 2,65/0,0202 ≈ ~130 nienakładających
  się transakcji (obliczenie własne, przybliżenie Walda, bez korekty na przeskok granicy);
  przy p = 0,5 podobnego rzędu. Przy horyzoncie 7 dni to lata — dla 7 dni SPRT będzie
  głównie bezpiecznikiem, nie szybkim potwierdzeniem.
- **CUSUM pogorszenia** (gdy sygnał już działa): S_t = max(0, S_{t−1} + (k − x_t)),
  x_t = 1 przy trafieniu; k ≈ (p_good + p_bad)/2, np. (0,60 + 0,50)/2 = 0,55; alarm przy
  S_t > h (h z bootstrapu albo z tablic ARL; np. h ≈ 4–5 daje rzadkie fałszywe alarmy przy
  kilkuset transakcjach — do skalibrowania symulacją).
- **Niezależność:** SPRT/CUSUM zakładają niezależne próby — w ledgerze liczyć tylko
  nienakładające się transakcje na (para, horyzont).
- **Champion/challenger:** nowy model (challenger) działa tylko w trybie cienia (zapis
  prognoz bez pokazywania) przez ≥ okres minimalny; awans, gdy na tych samych godzinach
  ma wyższą dolną granicę trafności / niższy Brier (test sparowany, np. McNemar albo
  Diebold-Mariano na stracie Briera) — i wliczony do N prób.
- **Kill-switch dodatkowy, niezależny od statystyki:** brak świeżych danych > X h, dryf cech
  (PSI > 0,25 — heurystyka branżowa, z wiedzy), błąd kalibracji > próg, drawdown papierowego
  portfela > próg.

### Gaps

- Brak recenzowanych prac o SPRT/CUSUM konkretnie dla zaniku strategii handlowych (poza
  Baron & Yashchin dla zarządzających); materiał praktyczny z MQL5.

---

## 8. Rekomendowana architektura dla małej aplikacji (1 serwer arm64, darmowe dane, Python, PostgreSQL/Timescale, worker co godzinę) i kolejność wdrożenia

### Takeaway

Najważniejsze nie są modele, tylko: dane point-in-time, rejestr prób, walk-forward z purge,
kalibracja na OOS, bramka z dolną granicą pewności, niezmienny ledger i automatyczne
wyłączanie. Wszystko mieści się w jednym Postgresie + jednym workerze.

### Cited Findings

- Bez wyraźnych dowodów odpornej przewagi nad naiwną bazą (patrz 6), więc architektura
  musi umieć uczciwie powiedzieć „brak sygnału” — [Baquero, arXiv 2606.00071](https://arxiv.org/abs/2606.00071).
- Hold-out pojedynczy jest zawodny w backtestach; potrzebne PBO/CSCV — [Bailey i in., SSRN 2326253](https://papers.ssrn.com/abstract=2326253).
- Liczba prób musi być znana, żeby deflować wynik — [DSR, SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [HLZ, NBER w20592](https://nber.org/papers/w20592).
- Kalibracja adaptacyjna przy dryfie — [Gibbs & Candès, arXiv 2106.00170](https://arxiv.org/abs/2106.00170v3).
- Model info sheets jako lista kontrolna przecieku — [reproducible.cs.princeton.edu](https://reproducible.cs.princeton.edu/).

### Inferences (projekt, nie cytat)

**Warstwy i tabele (PostgreSQL + Timescale):**

1. **Dane surowe, bitemporalne:** `ohlcv(symbol, ts_open, ts_close, …, source, ingested_at)`,
   `features_raw(…, event_time, available_at, ingested_at)`. Każde zapytanie treningowe
   i produkcyjne filtruje `available_at <= decision_time`. Nigdy UPDATE historii — korekty
   jako nowe wiersze z nowszym `ingested_at` (as-of join).
2. **Feature store (offline = online):** jedna funkcja Pythona `build_features(as_of)` używana
   i w backteście, i w workerze; wynik materializowany do hypertable `features(symbol,
   decision_time, feature_set_version, …)`. Test właściwości: `build_features(t)` nie zmienia
   się po dopisaniu danych z przyszłości (test „brak zaglądania w przyszłość”).
3. **Etykiety:** `labels(symbol, decision_time, horizon, y, resolved_at)`; `resolved_at =
   decision_time + horizon`; purge w CV oparty na tych kolumnach.
4. **Rejestr eksperymentów:** `experiments(id, config_hash, feature_set, model, horizon,
   params, cv_scheme, n_trials_so_far, metrics_json, pbo, dsr, created_at)` — każda próba,
   także nieudana; N do korekt = liczba (klastrów) wierszy.
5. **Rejestr modeli:** `models(id, experiment_id, artifact_path, sha256, train_end,
   calibrator_kind, calibrator_params, threshold_tau, status ∈ {shadow, champion, disabled},
   gate_report_json)`; artefakty na dysku (joblib), skrót w bazie.
6. **Prognozy (wszystkie, także bez sygnału):** `predictions(model_id, symbol,
   decision_time, horizon, p_raw, p_cal, p_low, p_high, ev_after_costs, signal ∈
   {buy, sell, none}, reason)` — append-only.
7. **Ledger:** `ledger(prediction_id, entry_price, entry_time (+1 h jak w S11), tp, sl,
   exit_rule, exit_price, exit_time, pnl_after_costs, hit)` — rozliczany przez worker po
   `resolved_at`; nienakładający się (jeden otwarty sygnał na symbol × horyzont).
8. **Monitoring:** `monitor_state(model_id, sprt_llr, cusum_s, brier_roll, ece_roll,
   n_eff, last_check, action)`.

**Worker co godzinę (kolejność kroków):** pobierz dane → zapisz z `ingested_at` → sprawdź
świeżość (brak → „Brak sygnału: dane nieświeże”) → `build_features(now)` → predykcja
championa i shadow → kalibracja → bramka → zapis `predictions` → otwarcie/rozliczenie
w `ledger` → aktualizacja SPRT/CUSUM/Brier → ewentualne `status=disabled`.

**Bramka sygnału (deterministyczna, w kodzie):**
`signal = buy/sell` tylko gdy: `p_low ≥ 0,60` (dolny koniec Venn-Abers albo Wilson
z historii kalibracji danego koszyka) **i** `EV_po_kosztach(p_low) > 0` **i** model
`status=champion` **i** SPRT nie przekroczył dolnej granicy **i** dane świeże **i** reżim
nie jest na liście wyłączonych. Inaczej `none` z powodem.

**Trening (cotygodniowy, walk-forward, rozszerzane okno):**
purged k-fold/CPCV w obrębie treningu do hiperparametrów → model na całym treningu →
predykcje OOS na następnym oknie → kalibrator na najnowszym oknie OOS (rozłącznym) → wybór
progu τ procedurą SGR/LTT (sekcja 4) → raport bramki: trafność z przedziałem (bootstrap
blokowy), Brier, krzywa ryzyko-pokrycie, PBO, DSR / t ≥ 3 z korektą na N → tylko wtedy
`shadow`; awans do `champion` po okresie cienia.

**Kolejność wdrożenia (od najtańszej do najdroższej weryfikacji):**

1. Point-in-time: `available_at`/`ingested_at`, as-of join, test „brak przyszłości”
   dla `build_features`.
2. Etykiety z `resolved_at` + bazy porównawcze (zawsze w górę, momentum, losowa) i
   testy sanity (permutacja etykiet → ~50 %, przesunięte etykiety).
3. Rejestr eksperymentów (licznik prób od pierwszego dnia).
4. Walk-forward z purge/embargo + CPCV; raport z przedziałami bootstrapu blokowego.
5. Kalibracja na OOS (Platt / Venn-Abers) + wykres niezawodności + Brier/ECE.
6. Wybór progu z gwarancją (SGR/LTT) i bramka „p_low ≥ 0,6 ∧ EV > 0”; „Brak sygnału”
   jako stan pierwszej klasy w UI.
7. PBO/DSR/Holm w raporcie bramki; odrzucenie, gdy PBO > ~0,5 albo DSR < 0,95.
8. Ledger append-only + rozliczanie po kosztach + papierowy portfel.
9. SPRT (auto-wyłączenie) + CUSUM (alarm) + kill-switch świeżości/dryfu.
10. Tryb cienia i champion/challenger; ACI/Mondrian po reżimie zmienności jako
    ulepszenie kalibracji, gdy danych w koszykach wystarczy.
11. Dopiero potem: nowe cechy/modele (każdy wliczony do N prób).

### Gaps

- Nie weryfikowałem limitów darmowych źródeł danych ani wydajności Timescale na Oracle A1;
  architektura to rekomendacja projektowa, nie wynik badań.
- Progi PBO > 0,5 i PSI > 0,25 to konwencje praktyczne, nie wartości z cytowanych prac
  (PBO = 0,5 odpowiada wyborowi „nie lepszemu niż mediana”, z definicji w Bailey i in.).
