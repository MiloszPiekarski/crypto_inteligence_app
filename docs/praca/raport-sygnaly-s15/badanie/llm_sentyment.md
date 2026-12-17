# LLM w decyzjach handlowych (krypto i akcje) oraz sygnały sentymentu z wiadomości: wyniki w uczciwych testach poza próbą, 2023–2026

Notatki badawcze, stan na 16.12.2026. Oznaczenia: **[recenz./niezależne]** = recenzowane albo niezależna weryfikacja; **[autorzy]** = deklaracje autorów metody (preprint/konferencja, bez niezależnej replikacji); **[media/marketing]** = relacje prasowe, blogi.

## 1. Agenci handlowi LLM (CryptoTrade, FinMem, FinAgent, TradingAgents i in.): deklarowane wyniki vs. weryfikacja, w tym handel na żywo (Alpha Arena)

### Takeaway

Deklarowane przewagi agentów LLM opierają się na krótkich oknach (3–6 miesięcy), kilku wybranych aktywach, bez kosztów transakcji lub z nieopisanymi kosztami; jedyna duża niezależna weryfikacja (FINSABER, 2004–2024, KDD 2026) pokazuje, że FinMem i FinAgent nie dają istotnego alfa i statystycznie przegrywają z kup-i-trzymaj. Handel na żywo w Alpha Arena (S1 krypto: 4 z 6 modeli straciło 42–59%) to głównie szum i ryzyko dźwigni, nie dowód umiejętności.

### Cited Findings

**CryptoTrade (EMNLP 2024) [autorzy, recenzowane na konferencji, bez niezależnej replikacji]**

- Okresy testu (wszystkie w 2023): bessa 12.04–16.06.2023, rynek boczny ok. 17.06–31.08.2023, hossa 01.10–01.12.2023; aktywa BTC, ETH, SOL; strategia dzienna — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- Wyniki (zwrot całkowity, %): BTC hossa: kup-i-trzymaj 39,66 vs CryptoTrade GPT-4 26,35 (prosta SLMA 38,53); SOL hossa: kup-i-trzymaj 176,72 vs CryptoTrade 99,84 (SLMA 169,98); SOL bessa: kup-i-trzymaj −36,08, CryptoTrade −19,55, ale prosta SMA +1,04; ETH hossa: CryptoTrade 25,72 vs kup-i-trzymaj 22,59 (jedyna wyraźna wygrana z B&H w hossie) — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- W 8 z 9 kombinacji aktywo/reżim najlepsza prosta strategia techniczna (SMA, SLMA, Bollinger, LSTM) dorównuje lub przewyższa CryptoTrade — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- Ablacja (ETH hossa): pełny prompt 28,47%, bez wiadomości 19,69%, bez refleksji 17,14%, sam prompt bazowy 8,40%; Sharpe raportowane rzędu 0,03–0,23 — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- Niespójności w artykule: tekst mówi o GPT-4 i GPT-4o, tabele o GPT-4 i GPT-3.5-turbo; wynik ablacji 28,47% pokrywa się z wpisem BTC/GPT-3.5 a nie ETH; stawka prowizji nie jest podana; jako „po odcięciu wiedzy” wskazano tylko odcięcie GPT-3.5 (wrzesień 2021) — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- Źródło wiadomości: GNews API (Google News), filtrowane do Bloomberg, Yahoo Finance, crypto.news — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)
- GPT-4o ma odcięcie wiedzy w październiku 2023 (wg Lopez-Lira, Tang, Zhu) — czyli okresy bessy i rynku bocznego CryptoTrade (kwiecień–sierpień 2023) leżą PRZED odcięciem GPT-4o — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)

**TradingAgents (Xiao i in., 2024/2025) [autorzy]**

- Test: 01.01–29.03.2024 (ok. 3 miesiące), 3 akcje (AAPL, GOOGL, AMZN); modele gpt-4o-mini, gpt-4o, o1-preview — [arXiv 2412.20138](https://arxiv.org/html/2412.20138v4)
- Wyniki: AAPL zwrot skumulowany 26,62%, Sharpe 8,21 (kup-i-trzymaj −5,23%); GOOGL 24,36%, Sharpe 6,39; AMZN 23,21%, Sharpe 5,60 (kup-i-trzymaj 17,1%) — [arXiv 2412.20138](https://arxiv.org/html/2412.20138v4)
- Autorzy sami przyznają, że Sharpe 8,21 „przekracza oczekiwany zakres empiryczny”; okres testu krótki z powodu kosztu wywołań (ok. 11 wywołań LLM i 20+ narzędzi na jedną decyzję); kosztów transakcji nie opisano; brak liczby transakcji — [arXiv 2412.20138](https://arxiv.org/html/2412.20138v4)
- Okres testu (I kw. 2024) leży po odcięciu wiedzy GPT-4o (październik 2023), więc bezpośrednie zapamiętanie cen mało prawdopodobne, ale próba (3 akcje × 3 miesiące) jest statystycznie znikoma — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2); [arXiv 2412.20138](https://arxiv.org/html/2412.20138v4)

**FINSABER — niezależna weryfikacja FinMem i FinAgent (Li, Kim, Cucuringu, Ma; KDD 2026) [recenz./niezależne]**

- Oryginalne okna FinMem/FinAgent: ok. 6 miesięcy, 5–6 symboli — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- W oryginalnym oknie (X.2022–IV.2023) TSLA: FinMem zgłaszał Sharpe 2,679 i +61,8%; ponowne uruchomienie na GPT-4o-mini dało 0,927 i +19,9%, na GPT-4o 0,404 i +5,3% — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- Długi okres 2004–2024: NFLX kup-i-trzymaj Sharpe 0,622 vs FinMem 0,293 vs FinAgent −0,419; AMZN 0,551 vs 0,188 vs 0,364; MSFT 0,461 vs 0,203 vs 0,285; tylko TSLA (wybrana ex post) daje przewagę LLM — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- Ustawienie z ograniczeniem błędów (historyczny skład S&P 500 z wycofanymi spółkami, 63–91 symboli): np. losowe 5: kup-i-trzymaj Sharpe 0,315 / 6,7% rocznie, FinMem −0,253 / −0,1%, FinAgent 0,094 / 4,5% — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- Test t: kup-i-trzymaj istotnie lepsze od FinMem we wszystkich 3 ustawieniach (p = 3e-6, 4e-5, 4e-6) i od FinAgent (p = 7,7e-4, 0,0117, 5,9e-4); żaden agent nie ma istotnego alfa (wszystkie p > 0,34) — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- Reżimy: agenci LLM zbyt ostrożni w hossie, zbyt agresywni w bessie (FinMem Sharpe −0,97 w latach bessy) — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- Autorzy przyznają, że wycieku z danych pretreningowych LLM nie da się w pełni usunąć; zalecają wliczać koszt API do oceny i skupić się na zarządzaniu ryzykiem zamiast na złożoności agentów — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)

**Alpha Arena (nof1.ai), handel na żywo prawdziwymi pieniędzmi [media/marketing; brak recenzji, dane z relacji prasowych]**

- Sezon 1 (krypto, perpetuals), 18.10–03.11.2025, 10 000 USD na model: Qwen3 Max 12 231 USD (+22,3%), DeepSeek 10 489 USD (+4,9%), Claude Sonnet 4.5 5 799 USD (−42%), Gemini 2.5 Pro 5 445 USD (−45,5%), Grok 4 208 USD (−57,9%), GPT-5 4 126 USD (−58,7%) — [ForkLog](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/)
- Liczby GPT-5 różnią się między źródłami (−58,7% vs −62,66% vs ok. 3 733 USD) — [ForkLog](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/); [GNcrypto](https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/); [iWeaver](https://iweaver.ai/blog/alpha-arena-ai-trading-season-1-results)
- Organizator (Jay Zhang) mówił, że modele „nie radzą sobie dobrze z numerycznymi szeregami czasowymi”, a nof1 przyznał, że wczesne wyniki „mogą być wynikiem szczęścia”; ograniczenia S1: krótkie okno kontekstu, brak pamięci poprzednich działań — [ForkLog](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/); [GNcrypto](https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/)
- Sezon 1.5 (akcje USA: TSLA, NVDA, MSFT, AMZN, NDX), od 19.11.2025, 4 warianty (m.in. Monk Mode, Situational Awareness, Max Leverage): wygrał „Mystery Model” (Grok 4.20) +12,11% w 14 dni; Qwen3 Max (zwycięzca S1) stracił we wszystkich 4 wariantach (−6,79% do −82,06%) — [GNcrypto](https://www.gncrypto.news/news/mystery-model-alpha-arena-season-1-5-winner/); [ForkLog](https://forklog.com/en/ai-model-grok-4-2-triumphs-in-trading-tournament/)
- Zestawienie zbiorcze S1.5 sprzeczne między źródłami (np. „2 z 21 pobiły S&P 500 +5,31%” vs „6 z 32 kont na plusie”) — nie da się uzgodnić bez danych nof1 — [Thor Trade Copier (blog)](https://thortradecopier.com/blog/can-chatgpt-trade-for-you); [KuCoin News](https://www.kucoin.com/news/flash/ai-trading-models-struggle-in-live-market-tests-majority-of-systems-report-losses)
- Założyciel nof1 (cytat w relacji): „It's not yet feasible to directly hand over money to an LLM and let it trade on its own.” — [ForkLog](https://forklog.com/en/ai-model-grok-4-2-triumphs-in-trading-tournament/)

### Inferences

- Odwrócenie rankingu między S1 i S1.5 (Qwen z 1. miejsca na straty we wszystkich wariantach) jest zgodne z hipotezą, że wyniki to losowość + dźwignia, a nie trwała umiejętność; 17 dni i 6 modeli to próba bez mocy statystycznej.
- Wzorzec z literatury: każda niezależna weryfikacja (FINSABER) albo dłuższy okres skraca przewagę agentów LLM do zera lub poniżej kup-i-trzymaj. CryptoTrade nawet we własnych tabelach przegrywa z prostymi średnimi kroczącymi.
- Sharpe 5–8 na 3 miesiącach (TradingAgents) należy traktować jako sygnał nadmiernego dopasowania lub zbyt małej próby, nie jako realny wynik.
- Dla aplikacji z wymogiem „pewność ≥ 60% i wynik po kosztach > 0” (ADR-0011): żaden z opisanych agentów nie ma udokumentowanej, niezależnie zweryfikowanej skuteczności, która by to spełniała.

### Gaps

- Nie zweryfikowano (brak wywołań w tej sesji): FinGPT (forecaster), FinRobot, Alpha-GPT, AlphaAgent — brak tu liczb i krytyki tych prac.
- Brak pierwotnych danych nof1 (liczba transakcji, prowizje, dźwignia na Hyperliquid) — tylko relacje prasowe; nie potwierdzono platformy w źródle.
- Nie znaleziono niezależnej replikacji CryptoTrade ani TradingAgents.

## 2. Błąd zaglądania w przyszłość (look-ahead) i wyciek wiedzy w testach LLM

### Takeaway

LLM pamiętają ceny, kursy indeksów i daty wiadomości sprzed odcięcia wiedzy z wysoką dokładnością, a polecenie „zignoruj przyszłość” nie działa; jedyny wiarygodny test to dane wyłącznie po odcięciu wiedzy modelu (albo modele „point-in-time” trenowane tylko do danej daty, np. ChronoGPT). Nawet anonimizacja nazw firm nie wystarcza (GPT-4o rozpoznaje spółkę z anonimowej konferencji wynikowej w >85% przypadków).

### Cited Findings

- Lopez-Lira, Tang, Zhu „The Memorization Problem”: GPT-4o (odcięcie X.2023) odtwarza dzienne poziomy S&P 500 sprzed odcięcia z błędem 0,61% (MAPE), kierunek indeksów trafnie w 69,4–80,7%; rok nagłówka WSJ w 98,5%. Po odcięciu: trafność kierunku 44,0–49,3% (czyli poziom losowy), błąd poziomu 13,0–20,5% — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)
- Instrukcja „udawaj, że wiedza kończy się w 2010” nie działa: trafność dla PKB „po fałszywym odcięciu” 98,0% vs ok. 40% faktycznie po odcięciu — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)
- Anonimizacja zawodzi: GPT-4o rozpoznał firmę w 100% konferencji Apple, Meta, Microsoft i w >85% dla całej „Magnificent 7”; dla Apple kwartał i rok w 93,2% — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)
- Zalecenia tej pracy: zadania „oceny” (sentyment, ryzyko) NIE są niezmiennicze w czasie, więc ich użycie przed odcięciem jest nieważne; główna analiza na danych po odcięciu; małe próby po odcięciu są niedoszacowane statystycznie; preferować modele chronologicznie spójne; nie polegać na ograniczeniach w prompcie ani na dostrajaniu „czarnej skrzynki” — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)
- Glasserman i Lin (2023): sentyment GPT-3.5 nagłówków; próba w 2015–IX.2021, poza próbą X.2021–XII.2022; anonimizowane nagłówki lepsze w próbie (efekt „rozproszenia” > zysk z look-ahead), różnica traci istotność poza próbą — autorzy wnioskują, że większość efektu w próbie wynika z wiedzy o przyszłości; najsilniej dla dużych spółek — [arXiv 2309.17322](https://arxiv.org/abs/2309.17322)
- Gao, Jiang, Yan (CUHK): test statystyczny oparty na proxy „membership inference”; zapamiętanie istotnie zawyża pozorną zdolność predykcyjną prognoz z nagłówków (Llama-3.3, zwroty następnego dnia) — [arXiv 2512.23847](https://arxiv.org/html/2512.23847v1)
- He, Lv, Manela, Wu „Chronologically Consistent LLMs”: ChronoBERT i ChronoGPT — para modeli na każdy rok od 1999, trenowanych tylko na tekstach opublikowanych do danej daty; wynik portfelowy zbliżony do Llama 3.1; następca ChronoGPT-Instruct nie przewiduje przyszłych prezydentów ani wydarzeń (brak wycieku); modele na Hugging Face (manelalab) — [arXiv 2502.21206](https://arxiv.org/html/2502.21206v3); [arXiv 2510.11677](https://arxiv.org/html/2510.11677v1)
- Look-Ahead-Bench (I.2026) porównuje modele point-in-time (Time Machine GPT, ChronoGPT, DatedGPT, PiT-Inference) ze standardowymi LLM — [arXiv 2601.13770](https://arxiv.org/pdf/2601.13770)
- Przegląd XII.2026 „Look-Ahead Bias and Point-in-Time Modeling in LLM-Based Financial Forecasting” zbiera tę literaturę; według wyników wyszukiwania anonimizacja może powodować utratę informacji większą niż sam błąd look-ahead, a korekta FinCAD w czasie wnioskowania obniża zawyżone zwroty w próbie o do 67,1% (nie zweryfikowano w tekście źródłowym) — [arXiv 2612.13003](https://arxiv.org/pdf/2612.13003)
- FINSABER: nawet przy wyrównaniu danych w czasie wyciek z pretreningu pozostaje nieusuwalny — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)

### Inferences

- Każdy backtest sentymentu LLM w aplikacji musi zaczynać się po dacie odcięcia wiedzy używanego modelu; dla nowoczesnych modeli (odcięcia 2024–2025) daje to krótkie okno testowe, więc moc statystyczna dla dziennych sygnałów BTC/ETH będzie mała (kilkaset obserwacji).
- Alternatywa, która pozwala na długi backtest: lokalny model point-in-time (ChronoBERT/ChronoGPT) lub mały klasyfikator (np. DistilBart-MNLI, FinBERT) — ich pretrening jest stary lub kontrolowany, a koszt zerowy.
- Krypto jest szczególnie narażone: wielkie wydarzenia (ETF BTC I.2024, FTX XI.2022) są szeroko opisane w danych treningowych; model „wie”, co działo się z ceną po nagłówku.

### Gaps

- Nie pobrano pracy Sarkar & Vafa „Lookahead bias in pretrained language models” — brak liczb.
- Szczegóły Look-Ahead-Bench i FinCAD tylko z wyników wyszukiwania, nie zweryfikowane w pełnym tekście.
- Brak badań pamięci cen kryptowalut (analog „Memorization Problem” dla BTC/ETH) — nie znaleziono.

## 3. Sentyment wiadomości/tweetów z LLM dla akcji i krypto: wielkość efektu w horyzoncie dziennym, zanik, koszty

### Takeaway

Najlepszy udokumentowany wynik (Lopez-Lira i Tang, GPT-4, dane po odcięciu X.2021–V.2024): reakcja początkowa (nie do zagrania) trafiona w 93%, ale zagrywalny dryf następnego dnia to tylko 58% trafień i 34 pb/dzień przed kosztami, przy Sharpe spadającym z 6,54 (2021Q4) do 1,22 (2024) i strategii nierentownej przy 20 pb kosztu w obie strony. Dla krypto nie znaleziono porównywalnie rygorystycznego badania po odcięciu wiedzy.

### Cited Findings

- Lopez-Lira i Tang (v6, X.2025): próba po odcięciu GPT-4: X.2021–V.2024; reakcja początkowa hit rate 93,3% (niedostępna dla inwestora); dryf następnego dnia: 58% trafień, 34 pb/dzień, Sharpe 2,97 przed kosztami — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Asymetria: noga krótka (złe wiadomości) 26 pb/dzień, Sharpe 2,01; noga długa 8 pb/dzień, Sharpe 0,78; efekt silniejszy dla małych spółek (interakcja 0,404, t = 4,75) — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Zanik w czasie (Sharpe roczny): 6,54 (2021Q4) → 3,68 (2022) → 2,33 (2023) → 1,22 (I–V 2024); autorzy łączą spadek z rosnącym użyciem LLM przez rynek — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6); [arXiv abs v6](https://arxiv.org/abs/2304.07619v6)
- Koszty transakcji (w obie strony): 5 pb → zwrot skumulowany >300%; 10 pb → >100%; 20 pb → strategia nierentowna; obrót ok. 190% dziennie — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Wiadomości w ciągu sesji: zwrot w 1–15 minut nieistotny, istotny od 15. minuty do zamknięcia (t = 5,12) — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Porównanie modeli (Sharpe dryfu): GPT-4 2,97; GPT-3.5 1,66; DistilBart-MNLI (mały, darmowy, lokalny) 1,26; BART-large 1,05; Llama2-70b 0,97; FinBERT −0,33 (FinBERT daje kierunek tylko dla ok. 25% wiadomości); osadzenia OpenAI 2,53, MiniLM 1,42 — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Sprzeczność do odnotowania: streszczenie wyszukiwarki przypisuje pracy kontynuacyjnej tezę, że przewidywalność „utrzymuje się w równowadze”, podczas gdy v6 raportuje spadek zwrotów wraz z adopcją LLM — nie zweryfikowano pracy kontynuacyjnej — [Wharton/Jacobs Levy (slajdy Lopez-Lira)](https://jacobslevycenter.wharton.upenn.edu/wp-content/uploads/2024/09/Lopez-Lira.pdf); [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- Krypto: arXiv 2502.14897 (2025) dostraja CryptoBERT/FinBERT do etykiet „rynkowych”, raportuje do 11% poprawy trafności krótkoterminowego trendu i 89,6% trafności na wyselekcjonowanym zbiorze 227 „istotnych” wiadomości o BTC; backtest 3 lata BTC — trafność na ręcznie wybranych zdarzeniach nie jest testem poza próbą [autorzy] — [arXiv 2502.14897](https://arxiv.org/html/2502.14897v2)
- Roumeliotis i in. (2024, Big Data and Cognitive Computing): dostrojony GPT-4 vs BERT/FinBERT na sentymencie wiadomości krypto (klasyfikacja, nie test handlowy) — [MDPI BDCC 8(6):63](https://mdpi.com/2504-2289/8/6/63)
- CryptoTrade: usunięcie wiadomości z promptu obniżyło zwrot w ETH-hossie z 28,47% do 19,69% — to jedyna ilościowa miara wkładu wiadomości w agencie krypto, na jednym okresie 2-miesięcznym — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)

### Inferences

- Zagrywalna część sygnału sentymentu to dryf po pierwszej reakcji; w krypto (rynek 24/7, szybka reakcja, brak „otwarcia”) okno jest prawdopodobnie jeszcze krótsze niż w akcjach — dzienny sygnał z wiadomości dla BTC/ETH (najpłynniejsze aktywa, odpowiednik „dużych spółek”, gdzie efekt jest najsłabszy) powinien mieć oczekiwanie bliskie zera.
- Mały lokalny model (DistilBart-MNLI, MiniLM) uchwycił ok. 40–50% Sharpe GPT-4 w najlepszym badaniu — przy budżecie ~10 USD to rozsądniejszy ekstraktor cech niż płatny LLM.
- Zanik Sharpe o ok. 80% w 2,5 roku oznacza, że historyczne wyniki sentymentu LLM zawyżają przyszłe.

### Gaps

- Nie znaleziono recenzowanego badania LLM-sentymentu dla BTC/ETH, testowanego wyłącznie po odcięciu wiedzy, z kosztami transakcji — to luka w literaturze, nie tylko w tej sesji.
- Brak danych o sentymencie z tweetów/X z LLM po 2023 (API X płatne) — nie badano.
- Koszt w USD na 1 000 nagłówków dla konkretnych modeli nie został zweryfikowany w cenniku w tej sesji.

## 4. Darmowe/tanie źródła wiadomości z historią dla krypto i wiarygodność znaczników czasu

### Takeaway

CryptoPanic ma darmowe API z bieżącymi wpisami (limit 5 zapytań/s), ale nie potwierdzono dostępu do archiwum w darmowym planie; GDELT DOC 2.0 jest darmowy i ma osie czasu tonu od 2017, ale tryby inne niż oś czasu obejmują tylko ostatnie 3 miesiące. Wiarygodności znaczników czasu żadnego z tych źródeł nie udało się potwierdzić w dokumentacji — dla testu bez zaglądania w przyszłość najbezpieczniej samemu zbierać wiadomości od teraz z własnym znacznikiem „widziane o”.

### Cited Findings

- CryptoPanic: darmowe i płatne plany JSON API „ostatnich wpisów i wskaźników”; darmowy plan: limit 5 zapytań/s, bez metadanych (zdjęcie, opis); wymagana atrybucja „Powered by CryptoPanic” — [CryptoPanic API about](https://cryptopanic.com/developers/api/about)
- GDELT DOC 2.0: wyszukiwanie od 01.01.2017; tryby inne niż osie czasu ograniczone do ostatnich 3 miesięcy; tryb `timelinetone` zwraca średni ton zasięgu medialnego — [GDELT blog](https://blog.gdeltproject.org/doc-2-0-updates-1-5-year-searching-and-updated-mobile-interface/); [gdeltdoc (PyPI)](https://libraries.io/pypi/gdeltdoc/1.8.0)
- Źródła trzecie podają sprzeczny zasięg GDELT (kroczące 3 miesiące vs od 2017) — wymaga sprawdzenia w aktualnej dokumentacji — [jentic (GDELT API)](https://jentic.com/apis/api.gdeltproject.org/gdelt.md); [GDELT blog](https://blog.gdeltproject.org/doc-2-0-updates-1-5-year-searching-and-updated-mobile-interface/)
- Glasserman i Lin musieli scrapować nagłówki z sieci, bo RavenPack zabrania przesyłania tekstów do zewnętrznych usług (np. GPT) — licencja źródła wiadomości może wykluczać przetwarzanie przez API LLM — [arXiv 2309.17322](https://arxiv.org/abs/2309.17322)
- CryptoTrade używał GNews API (Google News) — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)

### Inferences

- Znacznik czasu publikacji w agregatorach bywa czasem indeksowania, nie publikacji (i odwrotnie); w backteście dziennym błąd o kilka godzin może wprowadzić look-ahead. Najuczciwsze: własny kolektor zapisujący `seen_at` przy pobraniu (forward collection) i ocena tylko na danych zebranych w ten sposób.
- GDELT `timelinetone` (agregat tonu, bez LLM) może być darmową cechą bazową do porównania z sentymentem LLM.

### Gaps

- Nie potwierdzono głębokości archiwum CryptoPanic ani cen planów płatnych (strona deweloperska nie została pobrana w całości).
- Nie znaleziono dokumentacji opisującej wiarygodność pola `seendate` w GDELT ani częstotliwości aktualizacji DOC API.
- Archiwa RSS (np. CoinDesk, The Block) — nie badano.

## 5. Co zalecałby rygorystyczny praktyk: LLM jako ekstraktor cech vs. decydent; łączenie z modelami ilościowymi; realia budżetu ~10 USD

### Takeaway

Dowody przemawiają za LLM (lub małym lokalnym modelem językowym) wyłącznie jako ekstraktorem cech (sentyment, klasyfikacja zdarzeń, filtr kalendarza) wchodzącym do skalibrowanego modelu ilościowego i ocenianym na danych po odcięciu wiedzy z kosztami — a nie jako decydentem „kup/sprzedaj”. Agenci-decydenci nie mają niezależnie potwierdzonej przewagi, są drodzy (dziesiątki wywołań na decyzję) i niemożliwi do uczciwego backtestu na danych sprzed odcięcia.

### Cited Findings

- FINSABER zaleca skupienie na zarządzaniu ryzykiem i logice finansowej zamiast złożoności agentów oraz wliczanie kosztów API do oceny wyników — [arXiv 2505.07078](https://arxiv.org/html/2505.07078v5)
- TradingAgents: ok. 11 wywołań LLM + 20+ wywołań narzędzi na jedną decyzję; backtest ograniczony do 3 miesięcy z powodu budżetu — [arXiv 2412.20138](https://arxiv.org/html/2412.20138v4)
- Organizator Alpha Arena: LLM „nie radzą sobie dobrze z numerycznymi szeregami czasowymi” — [ForkLog](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/)
- Lopez-Lira, Tang, Zhu: zadania oceny (sentyment) przed odcięciem są nieważne; preferować modele chronologicznie spójne; testy na danych po odcięciu — [arXiv 2504.14765](https://arxiv.org/html/2504.14765v2)
- Najtańsze modele (DistilBart-MNLI Sharpe 1,26, MiniLM 1,42) dają istotną część sygnału GPT-4 (2,97) w akcjach; FinBERT wypada źle (−0,33) — [arXiv 2304.07619v6](https://arxiv.org/html/2304.07619v6)
- CryptoTrade: prosta SMA/SLMA dorównuje lub pobija agenta LLM w większości reżimów — [arXiv 2407.09546](https://arxiv.org/html/2407.09546)

### Inferences

- Realny plan dla małej aplikacji z budżetem ~10 USD:
  1. Zbierać wiadomości od teraz (CryptoPanic darmowe API, RSS, GDELT) z własnym znacznikiem czasu — tylko dane zebrane w przód są wolne od look-ahead.
  2. Sentyment liczyć lokalnie darmowym modelem (DistilBart-MNLI zero-shot, MiniLM + regresja, ewentualnie ChronoBERT do backtestu historycznego); płatny LLM najwyżej do etykietowania małej próbki walidacyjnej lub do wyjaśnień tekstowych.
  3. Sentyment jako jedna z cech w istniejącym modelu ilościowym (np. obok cech cenowych/carry), z kalibracją pewności; ocena przyrostowa (czy dodanie cechy poprawia log-loss/Brier i wynik po kosztach na danych po odcięciu), z korektą na wielokrotne testy.
  4. Oczekiwanie wstępne: brak przewagi dla BTC/ETH w horyzoncie dziennym; uczciwy raport „brak sygnału”, jeśli tak wyjdzie (zgodne z ADR-0011).
- LLM-decydent jest niezgodny z wymogiem kalibrowanej pewności ≥ 60%: werbalna „pewność” LLM nie jest skalibrowanym prawdopodobieństwem, a jego backtestów nie da się uczciwie przeprowadzić na danych sprzed odcięcia.
- Z budżetem 10 USD agent wielowywołaniowy (TradingAgents-podobny) wyczerpałby środki na kilkuset decyzjach — za mało na test o jakiejkolwiek mocy statystycznej.

### Gaps

- Nie zweryfikowano aktualnych cenników modeli (np. gpt-4o-mini, Claude Haiku, Gemini Flash) — liczba nagłówków możliwych do przetworzenia za 10 USD nie została policzona z oficjalnego źródła.
- Brak badań bezpośrednio porównujących „LLM jako cecha w modelu ilościowym” vs „LLM jako decydent” na krypto po odcięciu wiedzy.
