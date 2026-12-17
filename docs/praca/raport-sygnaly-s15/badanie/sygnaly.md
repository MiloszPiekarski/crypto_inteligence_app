# Sygnały z prawdziwą przewagą kierunkową poza próbą (krypto, horyzont 1–7 dni): inwentarz z oceną dowodów

Notatki badawcze, stan wiedzy na 16.12.2026. Skala oceny dowodów, której używam niżej:
**A** = kilka recenzowanych badań, wynik poza próbą, przeżywa koszty;
**B** = recenzowane, ale jedna próba / bez kosztów / przed 2021;
**C** = pojedyncze badanie, preprint albo analiza praktyków;
**D** = marketing, blogi, brak testu poza próbą.

Uwaga metodyczna: część tekstów pełnych (JF, RFS) była za paywallem, więc liczby pochodzą z wersji roboczych
(NBER, Cowles) albo ze streszczeń. Tak to oznaczam. Dwa PDF-y przeczytałem w całości: Fieberg i in. (JFQA 2025)
i Baquero (arXiv 2606.00071).

## 1. Momentum szeregów czasowych i przekrojowe, odwrócenie: horyzonty, siła efektu, zanik po 2021, trafność kierunku

### Takeaway

Ceny i wolumen to najlepiej udokumentowana rodzina sygnałów w krypto. Momentum tygodniowe (okno 1–4 tygodni,
trzymanie 1 tydzień) i agregaty techniczne (CTREND) działają przekrojowo w recenzowanych badaniach do 2022 r.,
także po kosztach i wśród dużych monet. Bezpośredni kierunek BTC/ETH na 1 dzień jest jednak przewidywalny tylko
słabo. W żadnym znalezionym rygorystycznym badaniu poza próbą trafność kierunku nie przekracza ok. 57%. Momentum
zależy od reżimu: jest silne w hossie i podatne na krachy, a po uwzględnieniu survivorship bias częściowo znika.

### Cited Findings

- Liu i Tsyvinski (RFS 2021, t. 34(6), s. 2689–2727) opisują silny efekt momentum szeregów czasowych w BTC, ETH i XRP.
  Według nich proxy uwagi inwestorów (np. wyszukiwania Google) silnie przewidują przyszłe zwroty, a stopy
  zwrotu wyjaśniają tylko czynniki specyficzne dla krypto (momentum, uwaga), nie czynniki „produkcyjne”
  (koszt wydobycia). Próba jest sprzed 2019 r., więc wynik może się zestarzeć. Ocena B.
  — [NBER w24877 / SSRN 3226806](https://papers.ssrn.com/abstract=3226806); [RePEc RFS](https://ideas.repec.org/a/oup/rfinst/v34y2021i6p2689-2727..html)
- Liu, Tsyvinski i Wu (Journal of Finance 2022, t. 77(2), s. 1133–1177) budują trzyczynnikowy model krypto:
  rynek, rozmiar i momentum. W wersji roboczej strategia przekrojowa daje tygodniowe nadwyżkowe zwroty
  ok. 2,7% (momentum 1-tyg.), 3,3% (2-tyg.), 4,1% (3-tyg.) i 2,5% (4-tyg.). W monetach poniżej mediany
  kapitalizacji momentum daje nieistotne 0,6% tygodniowo. Liczby pochodzą z wersji roboczej, a w JF mogą się
  różnić. To portfel long-short wielu monet, nie trafność kierunku BTC. Ocena B (próba ok. 2014–2018).
  — [Cowles WP (PDF)](https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf); [RePEc JF](https://econpapers.repec.org/RePEc:bla:jfinan:v:77:y:2022:i:2:p:1133-1177)
- Fieberg, Liedtke, Poddig, Walker i Zaremba, „A Trend Factor for the Cross Section of Cryptocurrency Returns”
  (JFQA 2025, t. 60(7), s. 3116–3153, open access):
  - Próba: ponad 3000 monet (3244 unikalne), od kwietnia 2015 do maja 2022 (423 tygodnie); 28 sygnałów
    technicznych (oscylatory, średnie kroczące, wolumen, zmienność) agregowanych metodami ML.
  - Wyniki: long-short kwintyli ważonych kapitalizacją daje 3,87% tygodniowo (t = 5,19), roczny Sharpe 1,94.
    CTREND czyni momentum (CMOM) nieistotnym.
  - Po kosztach: obrót 68% tygodniowo, a zwrot netto wynosi 2,35%–2,90% tygodniowo (t = 3,16–3,89).
  - Robustness: efekt utrzymuje się w największych i najpłynniejszych monetach, przy trzymaniu do 4 tygodni
    i w bessie (3,25% tygodniowo). W drugiej połowie próby surowe zwroty są niższe (3,26% tygodniowo),
    ale alfy względem LTW prawie się nie zmieniają.
  - Ocena: B+ (recenzja, koszty, płynne monety). Próba kończy się jednak w 05.2022, a krótka strona w małych
    altach jest w praktyce trudna do zrealizowania.
    — [JFQA, Cambridge (PDF)](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/S0022109024000747)
- W Quantitative Finance (2023) zreplikowano 34 anomalie przekrojowe na ponad 3900 monetach z lat 2014–2022.
  Autokorelacja zwrotów z czynników nie jest powszechna i bierze się głównie z anomalii rozmiaru i zmienności.
  — [RePEc, Quant. Finance 23(12)](https://ideas.repec.org/a/taf/quantf/v23y2023i12p1853-1869.html)
- Bianchi, Babiak i Dickerson (Riksbank WP 413; J. Banking & Finance 2022) pokazują, że krótkoterminowe
  odwrócenie (reversal) warunkowane niskim wolumenem daje zwroty, których nie tłumaczą badane źródła ryzyka.
  — [Riksbank WP 413 (PDF)](https://www.riksbank.se/globalassets/media/rapporter/working-papers/2022/no.-413-trading-volume-and-liquidity-provision-in-cryptocurreny-markets.pdf)
- Nowsze badania, w tym poza 2021 r., dają sprzeczne wyniki:
  - Praca z 2025 r. (Financial Markets and Portfolio Management, Springer): momentum szeregów czasowych jest
    silne, przekrojowe słabe, a TSMOM koncentruje się w hossie.
  - Badanie 01.2017–08.2024: momentum nie występuje na monetach, które przetrwały (survivor coins), a zwykłe
    momentum jest zyskowne dopiero po przycięciu zbioru danych.
  - Badanie tygodniowe 2016–2023: średni zwrot 0,90% tygodniowo, nieistotny.
  - Krach momentum w grudniu 2020: po jego wyłączeniu tygodniowy zwrot rośnie do 1,51% (t = 2,63).
  - Wcześniejsze prace (Shen i in. 2020; Grobys i Sapkota 2019) raportują nieistotne lub ujemne zwroty
    z momentum przekrojowego.
  - Ocena: C. Wyniki pochodzą ze streszczeń wyszukiwarki; nie zweryfikowałem pełnych tekstów.
    — [Springer FMPM 2025](https://link.springer.com/article/10.1007/s11408-025-00474-9); [AUT, TSMOM vs CSMOM (PDF)](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf); [Uni Vaasa (PDF)](https://osuva.uwasa.fi/server/api/core/bitstreams/c9b4eafc-561e-439e-905b-1e1c1edb8adb/content); [U. Glasgow (PDF)](https://eprints.gla.ac.uk/302711/1/302711.pdf)
- Gradojevic i in. (International Journal of Forecasting 2023) prognozowali BTC lasem losowym na wskaźnikach
  technicznych, w oknie rosnącym poza próbą. Na danych godzinowych żaden model nie bije błądzenia losowego.
  Na danych dziennych las losowy istotnie je pokonuje. Predykcyjność zależy więc od częstotliwości.
  — [Baquero 2026, przegląd (arXiv 2606.00071)](https://arxiv.org/pdf/2606.00071), cytujący [Gradojevic i in., IJF 39(1), doi:10.1016/j.ijforecast.2021.08.001](https://doi.org/10.1016/j.ijforecast.2021.08.001)
- Guo, Sang, Tu i Wang (JEDC 2024, t. 163) pokazują, że opóźnione zwroty innych kryptowalut przewidują poza
  próbą zwroty danej monety (cross-crypto spillover), a portfel long-short daje sporo także po kosztach.
  Mechanizm to powolna dyfuzja informacji. Ocena B/C.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071), cytujący [Guo i in., doi:10.1016/j.jedc.2024.104863](https://doi.org/10.1016/j.jedc.2024.104863)
- Cakici, Shahzad, Będowska-Sójka i Zaremba (IRFA 2024, t. 94) badali ML w przekroju krypto. Według przeglądu
  Baquero modele ML i DL rzadko biją prostsze benchmarki poza próbą.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071), cytujący [doi:10.1016/j.irfa.2024.103244](https://doi.org/10.1016/j.irfa.2024.103244)

### Inferences

- Dla aplikacji nastawionej na kierunek BTC/ETH najsilniejszy dowód dotyczy **rankingu monet** (przekrój,
  tygodniowo, long-short), a nie bezwzględnego kierunku jednej monety. Przeniesienie tego na „kup BTC na
  7 dni” nie jest uprawnione bez własnego testu.
- Momentum i trend to darmowe dane (OHLCV z giełd i CoinGecko), więc to najtańszy kandydat. Trzeba się jednak
  liczyć z krachami momentum (np. 12.2020) i z tym, że efekt działa głównie w hossie.
- Brak publikacji po 05.2022 z CTREND na nowych danych oznacza, że „przeżycie po publikacji” nie jest
  potwierdzone.

### Gaps

- Nie znalazłem badania z bezpośrednią, rygorystyczną trafnością kierunku dla tygodniowego TSMOM BTC/ETH po
  2021 r. Rzetelnych liczb typu „X% trafności” dla samego momentum nie ma.
- Nie zweryfikowałem pełnych tekstów prac FMPM 2025 i Vaasa (próby, koszty).

## 2. Carry, funding, basis i pozycjonowanie na perpetualach (OI, long/short, likwidacje)

### Takeaway

Wysokie carry (basis i funding) jest udokumentowane jako predyktor **ryzyka krachu**, czyli ogona rozkładu,
a nie średniego kierunku. Dla kierunku 1–7 dni na podstawie fundingu, OI, wskaźników long/short i likwidacji
nie znalazłem recenzowanych dowodów poza próbą. Funding jako sygnał kontrariański to wiedza praktyków (ocena D).

### Cited Findings

- Schmeling, Schrimpf i Todorov, „Crypto carry” (BIS WP 1087, 04.2023, rewizja 10.2025; CEPR DP 20719):
  - Basis futures, czyli „carry”, wynosi średnio ponad 10% rocznie, a w szczytach powyżej 40–60% rocznie.
    Wersje pracy podają różne górne liczby.
  - Wysokie carry przewiduje przyszłe krachy cen. Wzrost carry zbiega się ze wzrostem ceny ubezpieczenia od
    krachu.
  - Zmienność carry wynika z convenience yield (popyt drobnych inwestorów goniących trend z dźwignią)
    i z ograniczonego kapitału arbitrażowego. Różnice stóp procentowych wyjaśniają niewiele.
    — [BIS WP 1087](https://bis.org/publ/work1087.htm); [PDF](https://www.bis.org/publ/work1087.pdf); [CEPR DP 20719](https://ideas.repec.org/p/cpr/ceprdp/20719.html)
- He, Manela, Ross i von Wachter, „Fundamentals of Perpetual Futures” (arXiv 2212.06888) wyprowadzają ceny
  bez arbitrażu dla perpetuali. Empirycznie strategia arbitrażowa (random-maturity) daje nadwyżkowe zwroty,
  rozkładane na zbieżność cen i płatności fundingu. To zwrot z arbitrażu, nie prognoza kierunku.
  — [arXiv 2212.06888](https://arxiv.org/pdf/2212.06888)
- Nimmagadda i Ammanamanchi (arXiv 1912.03270, 2019) modelują funding na BitMEX (GARCH, Granger) i dyskutują
  funding jako wskaźnik trendu. Preprint nie podaje trafności ani zwrotów. Ocena C/D.
  — [arXiv 1912.03270](https://www.arxiv.org/abs/1912.03270)
- Funding jako sygnał kontrariański opiera się tylko na backtestach praktyków bez recenzji (Medium,
  Jarvis Labs). Ocena D.
  — [Medium, „The Signal in Bitcoin’s Funding Rate”](https://medium.com/crypto-alpha-drip/the-signal-in-bitcoins-funding-rate-e19abee4842e)

### Inferences

- Funding i basis lepiej nadają się na **filtr ryzyka**, czyli rezygnację z sygnału „kup” przy skrajnie
  wysokim carry, niż na samodzielny predyktor kierunku. To spójne z BIS.
- Dane fundingu, basis i OI są darmowe z publicznych API Binance, Bybit i OKX (historia fundingu co 8 h).
  Historia OI i long/short w darmowych API jest jednak zwykle krótka. To wiem z własnej wiedzy, a nie
  ze źródła znalezionego w tym badaniu.

### Gaps

- Nie znalazłem recenzowanych badań poza próbą, które mierzą przewagę kierunkową 1–7 dni dla fundingu, OI,
  wskaźnika long/short albo kaskad likwidacji. Wyniki Christina i in. (2022), Alexandra i in. (2020) oraz
  Wanga i Zhanga (2025), cytowane w arXiv 2506.08573, nie zostały sprawdzone.
  — [arXiv 2506.08573](https://arxiv.org/pdf/2506.08573)
- Brak liczb dla tego, czy predyktor krachu z pracy BIS daje przewagę po kosztach w krótkim horyzoncie.

## 3. Sygnały on-chain (przepływy na giełdy, rezerwy, MVRV, SOPR, stablecoiny, wieloryby)

### Takeaway

Rygorystyczne dowody poza próbą dla kierunku 1–7 dni są skąpe. Najlepsza praca (Chi, Chu, Hao) dotyczy
horyzontów **śróddziennych (1–6 h)**: napływy USDT na giełdy dodatnio przewidują zwroty BTC i ETH, a napływy
BTC na giełdy w większości nie mają mocy predykcyjnej. Wskaźniki wyceny (MVRV, NUPL) działają co najwyżej na
poziomie cykli (miesiące, lata), a nie dni. Klasyczne predyktory działające w próbie zawodzą poza nią.

### Cited Findings

- Chi, Chu i Hao, „Return and Volatility Forecasting Using On-Chain Flows in Cryptocurrency Markets”
  (arXiv 2411.06327, v2 09.2025), dane 2017–2023, horyzonty 1–6 h:
  - Napływy netto USDT na giełdy dodatnio przewidują zwroty BTC i ETH w wielu interwałach.
  - Napływy BTC na giełdy w większości nie przewidują zwrotów BTC (wyjątek: 4 h), ale wiążą się ze zmiennością.
  - Napływy ETH przewidują zwroty i zmienność ETH. Streszczenie podaje znak niespójnie.
  - Streszczenie nie podaje liczb poza próbą. Ocena C.
    — [arXiv 2411.06327](https://arxiv.org/abs/2411.06327)
- Grobys, Näsman i Sandretto testowali proste reguły on-chain w trzech cyklach rynku. Najlepiej wypadł
  MVRV Z-score: pobił benchmark i NUPL, a w symulacji Monte Carlo pobił losowe wejścia. To ewaluacja na
  poziomie cykli, a nie formalna prognoza 1–7 dni. Ocena C.
  — [Uni Vaasa (PDF)](https://osuva.uwasa.fi/server/api/core/bitstreams/724d46d8-aebf-46ca-89e0-150aec337506/content)
- Praca w JRFM (2024, t. 17(10), 443) pokazuje, że model stock-to-flow i prawo Metcalfe'a wyjaśniają zwroty
  w próbie, ale mają ograniczoną lub zerową moc poza próbą. Miary sentymentu i analizy technicznej też
  wypadają słabo poza próbą. Łączenie prognoz z modeli jednowymiarowych dało skuteczny market timing.
  — [RePEc JRFM](https://ideas.repec.org/a/gam/jjrfmx/v17y2024i10p443-d1490211.html)
- Yae i Tian (Physica A 2022, t. 598) testowali na BTC, ETH i XRP, dziennie, w latach 2017–2020: uwagę
  inwestorów, wolumen i metryki sieci. Dobrze znane predyktory z próby zawodzą poza nią. Tylko stochastyczna
  korelacja z rynkiem akcji daje skromne R² poza próbą (do 2,7% dla BTC). Ocena B.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071), cytujący [doi:10.1016/j.physa.2022.127379](https://doi.org/10.1016/j.physa.2022.127379)
- Według preprintu Baquero i Tinoco (2026) dobór sygnałów on-chain zależy od reżimu rynku. Ocena C, preprint.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071)

### Inferences

- Napływy stablecoinów na giełdy są najbardziej obiecującym sygnałem on-chain, ale dowód dotyczy
  horyzontu godzinowego. Przeniesienie na 1–7 dni wymaga własnego testu.
- MVRV i SOPR jako sygnał dzienny mają głównie dowody marketingowe (blogi, ocena D). Nie powinny dawać
  „pewności ≥ 60%” bez własnej walidacji.
- Ryzyko look-ahead: metryki giełdowe (exchange reserves, inflows) zależą od klastrowania adresów, które
  dostawcy (Glassnode, CryptoQuant) z czasem poprawiają. Dane historyczne z dzisiejszego API mogą więc
  zawierać wiedzę niedostępną w danym dniu. To wiem z własnej wiedzy, bez źródła z tego badania (patrz Gaps).

### Gaps

- Nie znalazłem źródła, które opisuje rewizje historycznych etykiet podmiotów u Glassnode, CryptoQuant albo
  Coin Metrics i ich wpływ na backtesty. To warto sprawdzić osobno w dokumentacji dostawców (point-in-time).
- Brak rygorystycznych badań dla przepływów wielorybów i mintowania stablecoinów w horyzoncie 1–7 dni.
- Nie odczytałem liczb poza próbą z pełnego PDF Chi i in.

## 4. Sygnały przepływów: ETF-y spot BTC, Coinbase premium, stablecoiny, Fear & Greed

### Takeaway

Przepływy ETF-ów są głównie **współbieżne albo reaktywne**: inwestorzy reagują na ruch ceny. Korelacja
z ruchem następnego dnia jest bliska zera (ok. 0,03–0,09). Indeks Fear & Greed ma jeden recenzowany wynik
z predykcyjnością poza próbą w horyzoncie od 1 dnia do 1 tygodnia (Finance Research Letters 2023), bez
informacji o kosztach. Dla Coinbase premium nie znalazłem rygorystycznych dowodów.

### Cited Findings

- FalconX zrobił analizę typu Granger: wczorajsze napływy do ETF-ów dodatnio wpływają na dzisiejszą zmianę
  ceny (współczynnik 0,027). Autor zastrzega, że to nie przyczynowość. Ocena C/D, analiza firmowa.
  — [FalconX](https://falconx.io/newsroom/what-can-spot-etf-flows-tell-us-about-the-trajectory-of-bitcoin-prices-a-preliminary-statistical-investigation)
- Według DWF Labs korelacja przepływów ETF z ruchem następnego dnia spada do 0,09, a z ruchem tygodniowym do
  0,03. Dla IBIT wynosi 0,08 (1 dzień) i 0,04 (5 dni). Wniosek: inwestorzy reagują na ruchy BTC, zamiast je
  napędzać. DWF to market maker, więc ma własny interes. Ocena C.
  — [ForkLog o DWF Labs](https://forklog.com/en/dwf-labs-questions-whether-etf-flows-predict-bitcoins-future-price-moves/)
- Praca w Ledger (2025) bada kointegrację aktywów ETF-ów z ceną BTC, czyli długi okres, a nie test na dzień
  naprzód.
  — [Ledger, „From Flows to Value”](https://ledger.pitt.edu/ojs/ledger/article/view/393)
- He i in. (Finance Research Letters 2023, t. 58) raportują istotną predykcyjność indeksu Fear & Greed
  w próbie i poza nią, w horyzontach od 1 dnia do 1 tygodnia. Indeks składa się ze zmienności, analizy
  mediów społecznościowych (Twitter), ankiet, dominacji BTC i trendów wyszukiwań. Ocena B/C: jedno badanie,
  koszty niesprawdzone.
  — [RePEc FRL 2023](https://ideas.repec.org/a/eee/finlet/v58y2023ipas154461232300778x.html)

### Inferences

- Przepływy ETF (darmowe dane dzienne publikowane po sesji w USA) mogą być użyteczne co najwyżej jako cecha
  kontekstowa. Nie dają sygnału kierunkowego na dzień naprzód.
- Fear & Greed (darmowe API alternative.me) to tani kandydat, ale wymaga własnej walidacji walk-forward
  z kosztami. Indeks zawiera momentum i zmienność, więc może tylko dublować sygnał cenowy.

### Gaps

- Nie znalazłem recenzowanego badania o Coinbase premium (różnica cen Coinbase i Binance) jako predyktorze
  kierunku 1–7 dni.
- Nie znalazłem rygorystycznego, recenzowanego testu przepływów ETF na dzień naprzód (np. z HAC i poza próbą).

## 5. Order flow i mikrostruktura (nierównowaga arkusza, nierównowaga przepływu transakcji, VPIN)

### Takeaway

Nierównowaga zleceń przewiduje zwroty w horyzontach **sekund do minut, najwyżej godzin**. Główną barierą są
opłaty takera. W żadnym znalezionym badaniu nic z mikrostruktury nie przeżywa w horyzoncie 1–7 dni.
Przegląd Baquero (2026) wprost klasyfikuje najsilniejszy pozytywny wynik w literaturze, czyli
krótkoterminową przewidywalność mikrostrukturalną, jako specyficzny dla częstotliwości i być może
nieodporny na koszty.

### Cited Findings

- Bieganowski i Ślepaczuk, „Explainable Patterns in Cryptocurrency Microstructure” (arXiv 2602.00776, 01.2026),
  na danych Binance Futures z rozdzielczością 1 s, 2022–10.2025: nierównowaga order flow ma w większości
  monotoniczny wpływ na zwroty, z wklęsłością w skrajnościach. Wzorce są spójne dla 5 kryptowalut.
  Horyzonty są bardzo krótkie.
  — [arXiv 2602.00776](https://arxiv.org/html/2602.00776)
- Badanie BTC perp na Binance (arXiv 2502.18625): strategie podążające za nierównowagą dają dodatnie zwroty
  krótkoterminowe, a główną przeszkodą są opłaty takera.
  — [arXiv 2502.18625](https://arxiv.org/html/2502.18625v1)
- „The Quarter-Hour Effect” (arXiv 2607.09426) bada nierównowagę zleceń na granicach kwadransów
  a przyszłe zwroty futures krypto, w horyzontach śróddziennych.
  — [arXiv 2607.09426](https://arxiv.org/pdf/2607.09426)
- Według Gradojevica i in. (IJF 2023) dane godzinowe nie dają przewagi nad błądzeniem losowym.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071)

### Inferences

- Przy koszcie ok. 0,1% takera plus poślizg na stronę (ok. 0,2–0,3% w obie strony) sygnały mikrostrukturalne
  nie nadają się do planu transakcji 1–7 dni. Agregaty dzienne (np. dzienny delta wolumenu taker buy/sell)
  nie mają w znalezionych źródłach dowodów przewagi na tym horyzoncie.

### Gaps

- Nie znalazłem badań VPIN dla krypto z horyzontem dziennym ani tygodniowym.

## 6. Sentyment z wiadomości i mediów społecznościowych (X/Twitter, Reddit, newsy, sentyment z LLM)

### Takeaway

Istnieją wyniki dodatnie: sentyment z Twittera i Reddita przewiduje dzienne zwroty, wolumen tweetów
przewiduje kierunek lepiej niż ich sentyment, a NLP zero-shot (BART) poprawia Sharpe w walidacji rolling.
Próby są jednak krótkie, benchmarkiem bywa buy-and-hold zamiast naiwnej prognozy, a ryzyko wycieku informacji
jest duże. LLM zna przyszłe ceny z danych treningowych, a znaczniki czasu newsów bywają niedokładne.
Ocena B/C.

### Cited Findings

- Gurgul, Lessmann i Härdle (IJF 2025, t. 41, s. 1666–1695) użyli klasyfikacji zero-shot BART na newsach
  i mediach społecznościowych (byczy albo niedźwiedzi). Na danych dziennych dało to spójną poprawę zysku
  i Sharpe w foldach rolling-window CV (BTC od 08.2011, ETH od 08.2015, do 03.2023). Przegląd Baquero zastrzega:
  baseline to buy-and-hold, a nie naiwna prognoza, i brak rozbicia na reżimy. Ocena B.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071)
- Indeks „Happiness” z Twittera istotnie przewiduje zwroty BTC i innych głównych kryptowalut, ale tylko
  w dwóch skrajnych stanach rynku. Indeks FEARS (z Google) przewiduje słabiej, głównie krótkoterminowo
  (Int. Review of Economics & Finance 2021, t. 73).
  — [RePEc IREF 2021](https://econpapers.repec.org/RePEc:eee:reveco:v:73:y:2021:i:c:p:496-514)
- Kraaijeveld i De Smedt (2020): sentyment z Twittera ma moc predykcyjną dla zwrotów kryptowalut. Według innego
  badania wolumen tweetów lepiej przewiduje kierunek niż ich sentyment. Ocena C, wynik ze streszczeń.
  — [arXiv 2204.05781](https://arxiv.org/pdf/2204.05781v3.pdf); [PMC, altcoiny i social media](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6279012/)
- Klasyfikatory sentymentu oparte na BERT (Ider i Lessmann) podnoszą trafność prognoz zwrotów krypto. Ocena C,
  preprint.
  — [arXiv 2204.05781](https://arxiv.org/pdf/2204.05781v1)
- W tezie z 2021 r. opóźniony sentyment z Reddita istotnie wpływa na dzienne zwroty trzech kryptowalut,
  a sentyment z Twittera tylko na BTC. Ocena D: teza, krótka próba.
  — [EUR thesis](https://thesis.eur.nl/pub/61895/Hurjui-R-466956.pdf)

### Inferences

- Wyciek przy sentymencie z LLM: model wytrenowany na danych z późniejszych dat może „wiedzieć”, co stało się
  z ceną. Backtest sentymentu ocenianego przez LLM na okresie sprzed daty odcięcia wiedzy modelu jest
  podejrzany. To wniosek metodologiczny, bez konkretnego źródła z tego badania.
- Darmowy sentyment jest trudny: API X jest płatne, a dane z Reddita mają ograniczenia. Najtańsze są nagłówki
  newsów z RSS i CryptoPanic.

### Gaps

- Nie znalazłem badania z 2024–2026, które mierzy trafność kierunku sentymentu z LLM poza datą odcięcia wiedzy
  modelu, na krypto, z kosztami.

## 7. Sygnały z opcji (IV z Deribit, skośność, put/call, DVOL, struktura terminowa)

### Takeaway

Dowody są skąpe. Uśmiech zmienności BTC bywa symetryczny albo rosnący, czyli inny niż w akcjach. Jedyna
znaleziona praca bezpośrednio testująca risk-reversal jako predyktor zwrotów BTC to rozprawa SMU
(dane dzienne z Deribit, 04.2021–12.2025, 1723 obserwacje). Jej wyników nie zweryfikowałem. Ocena C.

### Cited Findings

- Rozprawa SMU bada, czy spread risk-reversal opcji BTC przewiduje przyszłe zwroty BTC (Deribit, dziennie,
  04.2021–12.2025, 1723 obserwacje). Streszczenie mówi o rozszerzeniu predykcyjności z opcji na krypto, ale
  nie podaje kierunku ani siły efektu.
  — [SMU ETD 887](https://ink.library.smu.edu.sg/etd_coll/887)
- Według pracy „Risk Premia in the Bitcoin Market” (arXiv 2410.15195, 2024, dane z Deribit) ujemne zwroty
  odpowiadają tylko za 33% premii za ryzyko BTC, wobec 70% dla S&P 500.
  — [arXiv 2410.15195](https://arxiv.org/html/2410.15195v2)
- Alexander i in. badają net buying pressure w opcjach BTC na Deribit na poziomie ticków. Wyniki wspierają
  limits-to-arbitrage po stronie market makera. To praca o kształcie uśmiechu, nie o prognozie zwrotów.
  — [arXiv 2109.02776](https://arxiv.org/abs/2109.02776)
- W literaturze udokumentowano symetryczny lub rosnący uśmiech IV dla BTC.
  — [arXiv 2010.07402](https://arxiv.org/pdf/2010.07402)

### Inferences

- Dane Deribit (IV, DVOL, skośność) są dostępne darmowo przez publiczne API. To realny, tani kandydat na cechę,
  ale bez potwierdzonej przewagi kierunkowej. Bardziej obiecujące jest użycie opcji do prognozy zmienności
  i rozkładu, czyli szerokości „wykresu przyszłości”, niż kierunku.

### Gaps

- Brak recenzowanych wyników dla put/call ratio, DVOL i struktury terminowej jako predyktorów kierunku
  BTC lub ETH w horyzoncie 1–7 dni.

## 8. Makro (FOMC, CPI, DXY, korelacja z akcjami i Nasdaq)

### Takeaway

Makro wpływa głównie na **zmienność i ogony** wokół wydarzeń. Rygorystycznych dowodów na kierunek
przewidywalny z wyprzedzeniem jest mało. Arain i Snudden (2025) pokazali, że z 12 indeksów makro i rynkowych
tylko DXY i indeks Szanghaju dały istotne zyski jako sygnały dla BTC, i to tylko w okresach dużych wahań.
Nie znalazłem rygorystycznego badania pre-FOMC drift dla BTC.

### Cited Findings

- Arain i Snudden, „When are statistical forecast gains economically relevant? Evidence from Bitcoin returns”
  (Journal of Forecasting 2025, doi:10.1002/for.70077):
  - Metoda: prognozy poza próbą w czasie rzeczywistym z dziennych dwuwymiarowych VAR, 10.2021–02.2024.
  - Większość predyktorów nie daje zysków z handlu nawet przy istotności statystycznej.
  - Tylko 2 z 12 indeksów (indeks dolara USD i SSE Composite) dają istotne nadwyżkowe zyski, i to tylko przy
    dużych wahaniach cen.
  - Trafność kierunku poza próbą jest „w niskich i średnich 50%”: najlepszy predyktor osiąga szczyt ok. 57%,
    większość jest bliska 50%.
    — [Baquero 2026, przegląd](https://arxiv.org/pdf/2606.00071), cytujący [doi:10.1002/for.70077](https://doi.org/10.1002/for.70077)
- Yae i Tian (2022): stochastyczna korelacja z rynkiem akcji daje R² poza próbą do 2,7% dla BTC.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071)
- Lucca i Moench (NY Fed SR 512) opisali pre-FOMC drift na akcjach USA: nadwyżkowe zwroty w ciągu 24 h przed
  ogłoszeniem FOMC. Brak go dla obligacji, a inne ogłoszenia makro nie dają takiego efektu. Dowody dla krypto
  nie są z tej pracy.
  — [NY Fed SR 512](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf)
- Według praktyków BTC w 2025 r. spadał po FOMC: wzrost w ciągu 48 h tylko po 1 z 8 posiedzeń. Zwroty 7-dniowe
  po posiedzeniach wahały się od +6,9% do −8%. To mała próba, ocena D.
  — [CoinGecko](https://www.coingecko.com/learn/fomc-meetings-impact-on-crypto); [Cointelegraph](https://cointelegraph.com/markets/short-the-dip-and-buy-the-rip-what-fomc-outcomes-reveal-about-bitcoin-price-action)

### Inferences

- Kalendarz FOMC i CPI uzasadnia **filtr**, czyli wstrzymanie sygnału albo poszerzenie przedziału wokół
  wydarzenia, a nie predyktor kierunku. To spójne z obecnym podejściem projektu (S13: kalendarz jako filtr).
- DXY i Nasdaq (darmowe dane dzienne, np. z FRED) to tani kandydat na cechy kontekstowe, ale dowody są słabe
  i zależne od reżimu.

### Gaps

- Nie znalazłem recenzowanego badania pre-FOMC drift ani efektu CPI dla BTC z testem poza próbą. Wyników
  event study z Uni Vaasa nie odczytałem.
  — [Uni Vaasa (PDF)](https://osuva.uwasa.fi/bitstreams/50105245-0992-4f34-b16a-b9e7888d49d7/download)

## 9. Realistyczna trafność kierunku: 50–57% w rzetelnych badaniach wobec deklaracji powyżej 60%

### Takeaway

Rzetelne badania poza próbą raportują trafność kierunku BTC na 1 dzień w przedziale **ok. 50–57%**.
Deklaracje rzędu 60–80% wynikają z wycieku informacji (podział niechronologiczny, preprocessing na całym
zbiorze), pojedynczego podziału train/test, wyboru najlepszego z wielu modeli i metryk na poziomie ceny
(MAPE) zamiast zwrotu. Przegląd Baquero (2026) stwierdza, że **żadne recenzowane badanie nie wykazało
odpornej przewagi nad naiwną prognozą w wielu reżimach** w horyzontach krótkich i średnich. Przewidywalność
dzienna istnieje, ale może nie przeżyć kosztów.

### Cited Findings

- Baquero, „Bitcoin Price Prediction: Peer-Reviewed Evidence and Social Media Discourse” (arXiv 2606.00071,
  06.2026, INESC TEC i Uniwersytet w Porto):
  - Żadne recenzowane badanie nie wykazało odpornej przewagi nad naiwną prognozą „dzisiejsza cena” w wielu
    reżimach rynku.
  - Przewidywalność dzienna jest realna, ale nie rozciąga się na horyzont godzinowy ani miesięczny i może nie
    przeżyć kosztów transakcyjnych.
  - Większość prac używa pojedynczego chronologicznego podziału, metryk w próbie albo pomija naiwny baseline.
  - Model stock-to-flow nie przeszedł testu poza próbą, a wyceny według prawa Metcalfe'a podważono jako
    pozorne.
  - Autor proponuje standardy: walidację walk-forward, okna testowe z wielu reżimów, porównanie z naiwną
    prognozą, zero w siatce hiperparametrów i test Diebolda-Mariano (albo Model Confidence Set).
    — [arXiv 2606.00071](https://arxiv.org/pdf/2606.00071)
- Ten sam przegląd o McNally i in. (2018), jednej z najczęściej cytowanych prac: LSTM na jednym podziale daje
  52% trafności kierunku, co mieści się w szumie dla wyniku binarnego. U Arain i Snudden (2025) trafność
  kierunku poza próbą to „niskie i średnie 50%”, ze szczytem ok. 57%.
  — [arXiv 2606.00071](https://arxiv.org/pdf/2606.00071)
- W przeglądzie Baquero Kim i in. (Journal of Futures Markets 2025) mają CNN-LSTM do kierunku dziennego BTC
  z indeksami akcji i surowcami. Przegląd zalicza go do Tier 2: pojedynczy podział, brak porównania
  z naiwną prognozą.
  — [arXiv 2606.00071](https://arxiv.org/pdf/2606.00071)
- Przykład wysokiej deklaracji: Omole i Enke (Financial Innovation, 08.2024) raportują 82,44% trafności
  kierunku BTC dla CNN-LSTM z doborem cech metodą Boruta, z bardzo dużymi zwrotami w backteście. Brak
  dowodu, że ewaluacja jest wolna od wycieku, więc wynik traktuję jako podejrzany.
  — [DOAJ, Financial Innovation 2024](https://doaj.org/article/18fe66989e3d4b208a0e0d9f0584b3ec)
- Przegląd deep learningu w krypto (EAI 2026) wskazuje, że raportowane zyski często zależą od reżimu i od
  wyborów podatnych na wyciek: podziału niechronologicznego i preprocessingu z użyciem danych z przyszłości.
  — [EUDL / EAI](https://eudl.eu/pdf/10.4108/eai.22-5-2026.2365165)
- Magner i Hardy (Mathematics 2022) dają więcej dowodów na zagadkę Meese-Rogoffa w krypto: trudno pobić
  błądzenie losowe.
  — [Baquero 2026](https://arxiv.org/pdf/2606.00071)

### Inferences

- Wobec warunku właściciela (sygnał tylko przy skalibrowanej pewności ≥ 60%) literatura sugeruje, że
  **bezwarunkowo, codziennie, dla BTC i ETH 60% trafności nie jest osiągalne w uczciwej ewaluacji**. Realny
  może być co najwyżej podzbiór dni o wysokiej pewności (selektywna predykcja), z małym pokryciem. Tę
  kalibrację trzeba sprawdzać walk-forward w wielu reżimach, z naiwnym baseline'em i kosztami.
  W znalezionych źródłach nie ma dowodu, że taki podzbiór istnieje stabilnie.
- Najczęstsze źródła zawyżeń do sprawdzenia we własnym kodzie:
  1. nakładające się etykiety (zwrot 7-dniowy liczony codziennie) bez purge i embargo;
  2. losowy albo niechronologiczny podział;
  3. skalowanie i selekcja cech na całym zbiorze;
  4. wybór najlepszego modelu lub progu na zbiorze testowym (backtest overfitting, Bailey i in. 2014,
     cytowani u Baquero);
  5. survivorship bias w zbiorze monet;
  6. metryki na poziomie ceny (MAPE) zamiast zwrotu i kierunku.
- Ranking rodzin sygnałów według siły dowodów dla horyzontu 1–7 dni (moja synteza):
  1. trend i momentum (przekrój, tygodniowo; CTREND, LTW) oraz cross-crypto spillover: B/B+, darmowe dane;
  2. sentyment z NLP: B/C;
  3. Fear & Greed: B/C, jedno badanie;
  4. napływy stablecoinów: C, horyzont godzinowy;
  5. carry i funding jako filtr krachu: B dla ryzyka, brak dowodu dla kierunku;
  6. makro (DXY): C, zależne od reżimu;
  7. opcje: C;
  8. przepływy ETF: C/D, raczej współbieżne;
  9. MVRV i SOPR w ujęciu dziennym oraz mikrostruktura w horyzoncie 1–7 dni: D lub brak dowodów.

### Gaps

- Nie znalazłem systematycznego przeglądu z metaanalizą trafności kierunku (np. rozkład raportowanych
  trafności w zależności od jakości ewaluacji). Przegląd Baquero jest najbliższy, ale jest preprintem.
- Brak badań z lat 2025–2026 nad selektywną predykcją kierunku krypto (accuracy–coverage) z kalibracją
  poza próbą.
