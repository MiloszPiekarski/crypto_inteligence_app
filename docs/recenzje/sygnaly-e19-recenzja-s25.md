# Niezależna recenzja S25: kontrakty Deribit w typie „kontrakt z datą wygaśnięcia”

Zakres: `git diff f56080f~1 f56080f` (gałąź `claude/E19-S25-deribit-plan`) i pliki kontekstu.
Recenzent: osobny agent, 19.12.2026. Nic nie zmieniałem w repo.

## Co sprawdziłem i jak

- Testy: `uv run pytest -q tests/marketdata/test_quarterly.py tests/signals/test_signals_quarterly.py tests/signals/test_signals_s24_research.py tests/api/test_api_signals.py -k "quarterly or deribit or s24 or mechanika"`: 23 passed;
  `uv run pytest -q -m migration tests/migrations/test_migration_0022.py`: 2 passed (Docker);
  `npx vitest run lib/sygnaly.test.ts`: 32 passed.
- `DeribitQuarterly(...).rows()` na prawdziwym publicznym API (ccxt 4.5.94, Deribit i Binance, bez klucza):
  11 wierszy (BTC: 25DEC26, 29JAN27, 26FEB27, 26MAR27, 25JUN27, 24SEP27; ETH bez 25JUN27, bo w tej
  świecy nie było obrotu), `failed = {}`. Kształt odpowiedzi (`result.status/ticks/close/volume`)
  zgadza się z kodem, zapytanie `start=open_ms, end=open_ms+H−1` zwraca dokładnie jedną, zamkniętą świecę.
- `public/get_instruments?currency=BTC|ETH&kind=future` (19.12.2026): wszystkie kontrakty `reversed`,
  rozliczenie w BTC/ETH, `maker_commission 0.00015`, `taker 0.00035`, `contract_size` BTC 10 USD,
  ETH 1 USD (`min_trade_amount` 10 i 1). `kind=spot`: **BTC_USDT i ETH_USDT 0% / 0%**, BTC_USDC 0,02% / 0,05%.
- Dokumentacja Deribit (docs.deribit.com, `private/get_settlement_history_by_currency`): „Settlement
  is a daily event (at 08:00 UTC) for futures … that converts unrealized profit and loss into realized”;
  dostawa jednorazowo przy wygaśnięciu. Stron support.deribit.com (opłaty, rozliczenie) nie dało się
  pobrać (HTTP 403), więc **opłaty za rozliczenie 0,025% nie potwierdziłem niezależnie**.
- Mechanikę i resztę po sprzedaży policzyłem symulacją (niżej, B1).

## Mechanika kontraktu odwrotnego (pkt 1 zlecenia)

Zysk przy wejściu jest poprawny. Kupujesz B BTC za B·S USD, sprzedajesz kontrakt o wartości N = B·F USD.
Przy dostawie po R masz B + N(1/R − 1/F) = N/R BTC; sprzedane po P dają N·P/R USD. Wynik
= (F/S)(P/R) − 1 − koszty, czyli przy P ≈ R jest to F/S − 1 − koszty, liczone od wydanych B·S USD.
Wzór w `s24_deribit.py`, w preregistracji i w `krokiOdwrotne` (wielkość N = B × F) jest spójny.

„Konto nie wymaga dopłat” jest prawdziwe **do chwili wyjścia**, jeśli na koncie jest tylko ta pozycja.
Kapitał w BTC = N/F_t (po cenie znacznikowej), wymagany depozyt utrzymania to stały procent N/F_t,
więc stosunek się nie zmienia (dźwignia 1×) i likwidacji nie ma. Codzienne rozliczenie 08:00
przenosi wynik do salda w BTC. Twierdzenie przestaje działać w oknie wyjścia, kiedy depozyt się
sprzedaje (B1, B2).

---

## B: blokujące

### B1. Krok wyjścia zwykle kończy się ujemnym saldem BTC, a tekst obiecuje „resztę”

`apps/web/lib/sygnaly.ts:643-646` (krok 6 `krokiOdwrotne`), opis w `sygnaly.ts:617-624`.

Instrukcja: „sprzedawaj BTC w równych częściach za łącznie wartość kontraktu w USD. Po rozliczeniu
zostanie mała reszta BTC (sprzedaj ją albo dokup)”. Na koniec saldo wynosi
N/R − N·średnia(1/p_i)/(1+g) − opłaty w BTC (wejście w kontrakt 0,015% i rozliczenie 0,025%, obie
pobierane w BTC). Instrukcja tych opłat nie uwzględnia, więc przy P = R saldo jest **ujemne**.

Dowód (symulacja: N = 10 000 USD, R = 47 000, 30 sprzedaży po N/30 USD, g = P/R − 1 z D3 w `wynik.json`):

| g (P/R − 1)              | reszta po dostawie |
| ------------------------ | ------------------ |
| −0,0931% (1. percentyl)  | **−13,33 USD**     |
| 0                        | **−4,01 USD**      |
| +0,0285% (średnia)       | **−1,16 USD**      |
| +0,1642% (99. percentyl) | +12,39 USD         |
| −0,1846% (najgorsze)     | **−22,52 USD**     |

Saldo jest więc ujemne w typowym przypadku, a nie w wyjątkowym. Wtedy albo ostatnie zlecenia
zostaną odrzucone, albo powstanie dług w BTC, który trzeba dopłacić. To przeczy krokowi 3 („konto
nie wymaga dopłat”), a sformułowanie „zostanie mała reszta” wprowadza w błąd. Kwota jest mała
(0,01–0,2% N), ale tekst jest fałszywy w instrukcji na prawdziwe pieniądze.

**Poprawka:** w oknie sprzedawaj za N × (1 − 0,5%) USD (zapas większy niż opłaty 0,04% plus
najgorsza różnica wyjścia 0,18%), a resztę sprzedaj po dostawie (to ok. 0,3–0,5% pozycji bez
zabezpieczenia przez kilka minut). Do tekstu: „po dostawie zostanie dodatnia reszta ok. 0,3–0,5%”.
Potrzebny test vitest na treść kroku i test w Pythonie (symulacja przepływów z opłatami w BTC), że
reszta jest dodatnia dla g w [p01, max] z D3.

### B2. Wyjście nie mówi, gdzie sprzedać, i może być niewykonalne (zabezpieczenie sprzedawane przed dostawą)

`apps/web/lib/sygnaly.ts:628-630` (krok 1), `634-637` (krok 3), `643-646` (krok 6).

- Krok 1 pozwala kupić „na Binance z przelewem na Deribit”, krok 3 każe trzymać BTC na Deribit
  („Nie wypłacaj tego depozytu do wygaśnięcia”), a krok 6 każe je sprzedać przed 08:00, kiedy
  nadal zabezpieczają kontrakt. Na Binance się tego nie zrobi (trzeba by wypłacić depozyt).
  Zostaje sprzedaż na Deribit (BTC_USDT / BTC_USDC), ale tej drogi plan nie podaje.
- Liczba z kroku 6 („różniła się od ceny rozliczenia najwyżej o 0,18%”) dotyczy **spotu Binance**
  (D3: `spot_exit` = minutowe zamknięcia BTCUSDT Binance). Sprzedaży na Deribit, z jej płynnością,
  test nie mierzył.
- Wykonalność: sprzedaż spotu na Deribit zmniejsza zabezpieczenie krótkiego kontraktu. Przy
  standardowym depozycie bez cross collateral pod koniec okna BTC zostaje mniej niż depozyt
  początkowy/utrzymania kontraktu N USD. Zależnie od zasad Deribit ostatnie zlecenia zostaną
  odrzucone (brak `available_funds`) albo grozi częściowa likwidacja z opłatą. Dokumentacja wspomina
  „cross collateral status” w portfelu (`user.portfolio.{currency}`), ale z publicznych stron nie
  ustaliłem, czy USDT/USDC z sprzedaży liczy się domyślnie jako zabezpieczenie. **Tego nie
  sprawdzono ani w kodzie, ani w raporcie S24** (raport, „Ograniczenia”, milczy o tym).

**Poprawka:** (a) w kroku 6 nazwać miejsce: „na Deribit, para BTC_USDT (opłata 0% według API)”,
z zastrzeżeniem, że różnica 0,18% zmierzona była dla spotu Binance; (b) przed pierwszym prawdziwym
użyciem sprawdzić całą sekwencję na **testnecie Deribit** (test.deribit.com, bez pieniędzy):
zakup, krótki kontrakt, sprzedaż w oknie, dostawa. Zapisać, czy trzeba włączyć cross collateral,
i dopisać to do kroku 3; (c) albo zmienić wyjście na „zostaw do dostawy, potem sprzedaj N/R BTC”
i w S24 zmierzyć różnicę ceny 08:00–08:30 wobec R (nowa liczba do kroku). Do czasu (b) albo (c)
plan Deribit powinien mieć dopisek „wyjście niesprawdzone na żywo”. Inaczej tekst jest zbyt pewny.

---

## W: ważne

### W1. Cena kontraktu to ostatnia transakcja w godzinie, często nieaktualna; produkcja liczy co godzinę, test tylko o 00:00

`services/platform/src/goatcash/marketdata/_impl/quarterly.py:180-188` (`deribit_close`), `:155-175`.

Filtr „obrót > 0” przepuszcza świecę z jedną transakcją za 1 USD w dowolnej minucie godziny, a spot
Binance to zamknięcie z hh:59:59. Prawdziwe dane z 19.12.2026, ETH-26FEB27, ostatnie 49 świec:
obrót tylko w 18. Świeca 1797642000000 ma obrót 0,256 ETH (pewnie jedna transakcja), a po niej
6 świec bez obrotu (`close` stoi na 1562,5); ETH-25JUN27 ma obrót w 33/49. Przy ruchu BTC/ETH
0,5–2% w godzinę błąd F/S jest tego samego rzędu co zysk zamknięty (średnio 1,89%, najgorszy
0,13%). Sygnał „premia ≥ 5% rocznie” może więc wynikać z nieaktualnej transakcji, a pokazany
„zysk znany przy wejściu” może być nieosiągalny. Test S24 wchodził tylko o 00:00 i ma ten sam
problem (raport przyznaje: „Cena wejścia to zamknięcie świecy 1 h (ostatnia transakcja), nie cena
ofert”). Produkcja pokazuje sygnał o każdej godzinie, także w godzinach o słabszym obrocie, a tego
test nie obejmował.

**Poprawka:** w ingest do decyzji o sygnale brać `public/ticker` kontraktu (`best_bid_price` przy
sprzedaży kontraktu; `timestamp` w tej samej chwili co spot z tickera Binance) albo przynajmniej
wymagać minimalnego obrotu (`cost` w USD) i ostatniej transakcji w ostatnich ~10 min świecy.
W planie dopisać: „przed wejściem policz zysk z bieżących cen ofert: cena kontraktu (oferta kupna)
/ cena spotu (oferta sprzedaży) − 1 − 0,24%”. Dziś sygnału nie ma (najwyższa premia ok. 2,3%
rocznie), więc ryzyko jest uśpione, ale trzeba to zrobić, zanim pierwszy sygnał się pojawi.

### W2. Kolejność nóg przy zakupie na Binance: pozycja bez zabezpieczenia w czasie przelewu

`apps/web/lib/sygnaly.ts:628-630, 638`.

Kontraktu nie sprzedasz, zanim BTC dotrze na Deribit (to depozyt). Przelew to potwierdzenia sieci,
dziesiątki minut. Przez ten czas trzymasz całą pozycję bez zabezpieczenia, a premia może zniknąć.
Krok 4 („Jeśli wypełni się tylko jedna noga, anuluj drugą…”) tego nie opisuje: obie nogi nie są
składane naraz. **Poprawka:** domyślnie zakup na Deribit, BTC_USDT (opłata 0% według API, bez
przelewu, nogi niemal naraz). Binance tylko jako druga droga z zaznaczonym ryzykiem przelewu,
z kontraktem sprzedawanym zaraz po wpłynięciu i z wielkością liczoną z BTC, które dotarły
(po opłacie za wypłatę).

### W3. „Konto nie wymaga dopłat” tylko na osobnym (sub)koncie z samą tą pozycją

`apps/web/lib/sygnaly.ts:634-637`, `schemas.py:283-286`.

Wzór N/F_t jest prawdziwy dla konta, na którym są tylko te BTC i ten kontrakt. Inne pozycje
(depozyt krzyżowy) mogą zużyć to zabezpieczenie. **Poprawka:** „otwórz osobne subkonto Deribit
tylko dla tego planu”; zdanie o braku dopłat ograniczyć do czasu do okna wyjścia (B2).

### W4. Opłata za rozliczenie 0,025% niepotwierdzona niezależnie

`signals/config/kwartalne-deribit.json:9`, `ml/sygnaly/s24_deribit.py:28`.

API potwierdza 0,015% (limit) i 0,035% (rynkowe) dla kontraktów oraz 0% na BTC_USDT spot. Strona
opłat Deribit zwróciła mi 403. Koszty 0,24% są ostrożne po stronie spotu (0,1% × 2 wobec 0% na
Deribit BTC_USDT), więc nawet przy wyższej opłacie za rozliczenie suma pewnie się zmieści.
Do raportu warto dopisać cytat ze strony opłat (zrzut lub data i dokładne zdanie).

---

## D: drobne

1. `apps/web/components/PlanTransakcji.tsx:139` („sprzedaj kontrakt kwartalny {contract}”),
   `app/sygnaly/page.tsx:335, 345`, `PlanTransakcji.tsx:132`: kontrakty Deribit miesięczne
   (np. BTC-29JAN27, BTC-26FEB27) są nazwane „kwartalnymi”. To fałsz, choć niegroźny.
   Proponuję „kontrakt z datą wygaśnięcia”.
2. `sygnaly.ts:628-629`: „około {spot} USD (ceny spot z Binance …)”: Binance podaje cenę w USDT.
   Przy zakupie na BTC_USDC/BTC_USDT cena będzie inna; lepiej „USDT” albo „około … (cena spotu
   Binance w USDT)”.
3. `sygnaly.ts:654-656` (`kwartalnySlowami`): „od wartości jednej nogi, nie od całego
   zaangażowanego kapitału” jest prawdziwe dla Binance (depozyt 2,5×). Dla Deribit kapitał to tylko
   zakup spotu, więc procent jest liczony od całego kapitału. Zdanie zaniża atrakcyjność, nie
   zawyża, ale jest nieścisłe.
4. `http_api/schemas.py:944-948`: opis `test_worst_short` mówi „tyle depozytu w USDT potrzeba”. Dla
   Deribit pole ma wartość 3,07 i nie oznacza depozytu w USDT (zabezpieczeniem jest BTC). Panel tego
   pola dla Deribit nie pokazuje, ale API tak. Opis warunkowy albo `null` dla `inverse`.
5. `marketdata/_impl/quarterly.py:119-134` (`contracts`): filtr opiera się na
   `settlement_period == "month"` i wyrażeniu regularnym. Dla obrony warto sprawdzać też
   `instrument_type == "reversed"` i `settlement_currency == base` (dziś API zwraca tylko takie, ale
   zmiana po stronie Deribit, np. kontrakty liniowe w tej samej walucie, zmieniłaby mechanikę bez
   błędu). Pole `periods` w `kwartalne-deribit.json` nie jest czytane przez kod (ingest ma
   „month” na sztywno), więc może się rozjechać.
6. Spot w USDT a kontrakt w USD: wynik zawiera czynnik u_wejście/u_wyjście (kurs USDT/USD). Test
   historyczny go obejmuje, ale w planie nie ma o nim słowa (zwykle < 0,1%).
7. Błąd `publicGetGetInstruments` dla jednej waluty przerywa całe źródło Deribit (`failed["deribit"]`),
   więc ETH też znika. To zachowanie akceptowalne, ale niezgodne z zasadą „błąd jednego kontraktu
   nie zatrzymuje reszty”.
8. Nazwa testu `testderibit_close_needs_exact_candle_and_status` (brak `_`): jest zbierany, chodzi
   o kosmetykę.
9. Migracja 0022: nazwy ograniczeń są poprawne (kolumnowe CHECK z 0013 Postgres nazywa
   `futures_basis_exchange_check` i `futures_basis_contract_check`; test migracji w górę, w dół
   i znów w górę przechodzi). `ADD CONSTRAINT` sprawdza istniejące wiersze Binance (przechodzą).
   Uprawnienia kolumnowe w `ensure-writer-role.sh:101` i `ensure-api-role.sh` dotyczą tej samej
   tabeli, więc zmian nie wymagają. W dół usuwa wiersze Deribit nieodwracalnie (opisane w
   docstringu). Na staging to „nieodwracalne na prawdziwych zasobach”, więc tylko świadomie.

## Testy: czego brakuje (pkt 6)

Obecne testy wykrywają odwrócony znak (API: `locked == 0.021 − cost`), złą świecę (atrapa zwraca
`tick = start`, a wiersz musi mieć `ts = OPEN`), brak filtra obrotu (BTC-29JAN27 z obrotem 0
pominięty) i izolację giełd w ingest i w API. Brakuje:

- testu reszty po wyjściu z opłatami w BTC (B1) i treści kroku 6 z miejscem sprzedaży (B2);
- testu `instrument_type`/`settlement_currency` oraz `is_active: False` w `contracts()`;
- testu spotu `None` lub błędu spotu dla Deribit (spot pobierany raz na walutę: błąd przy pierwszym
  kontrakcie oznacza ponowną próbę przy następnym, co warto przypiąć testem);
- e2e (`apps/web/e2e`): brak atrapy z kartą Deribit (`exchange: "deribit"`, `contract_type: "inverse"`);
  e2e sprawdza tylko Binance;
- testu, że `kwartalne-deribit.json` jest dokładnie wynikiem `config()` z `s24_deribit.py` (dziś
  porównanie jest tylko z `wynik.json` `D1_month`; zgodność liczb: 3171 / 95 / 1,0 / 0,018938 /
  0,001274 / 3,0719 / 0,001846, sprawdziłem, zgadza się).

## Ingest, API, konfiguracja (pkt 3 i 5): bez zastrzeżeń poza wymienionymi

- Kontrakty: tylko `settlement_period == "month"` (miesięczne i kwartalne), wygasające w bieżącej
  godzinie pominięte, ponad 120 dni zapisane i pokazane jako „za_dlugo”. Spot i kontrakt z tej samej
  świecy `open_ms` (ostatnia zamknięta). Brak obrotu oznacza brak wiersza.
- API: konfiguracja ładowana raz; błąd jednej giełdy nie ukrywa drugiej (pętla z `try` na giełdę,
  test `test_quarterly_plans_deribit_inverse_and_isolation`); `exchange` i `contract_type`
  pochodzą z konfiguracji, a nie z kodu na sztywno. Teksty „(Binance)” na sztywno zostały
  zastąpione `GIELDA_KWARTALNA`.
- Konfiguracja Deribit = `D1_month` z `wynik.json` (test `test_deribit_config_equals_s24_report`),
  `exit_gap` = D3 `exit_gap_abs_max` (ze wszystkich 184 kontraktów, ostrożnie).

## Werdykt

**Po poprawieniu B1 i B2 można scalić.** B1 to zmiana tekstu i liczby (sprzedaż za N × (1 − 0,5%)
i dodatnia reszta) plus test. B2 to nazwanie miejsca sprzedaży, zastrzeżenie, że 0,18% dotyczy
spotu Binance, i dopisek „wyjście niesprawdzone na żywo”, dopóki sekwencja nie przejdzie na
testnecie Deribit. W1 (cena z tickera albo zabezpieczenie przed nieaktualną transakcją) zalecam
zrobić przed pierwszym sygnałem Deribit. Dziś sygnału nie ma, więc może to być osobny PR.
Mechanika zysku (F/S − 1 − koszty) i twierdzenie o braku dopłat w trakcie trzymania są poprawne.

---

## Odpowiedź asystenta i poprawki (19.12.2026)

Recenzja: osobny agent, commit `f56080f`. Poprawki w kolejnym commicie gałęzi
`claude/E19-S25-deribit-plan`.

| Uwaga                          | Decyzja               | Co zrobione                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------------------ | --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1 saldo ujemne po wyjściu     | naprawione            | W oknie 07:30–08:00 sprzedajesz walutę za **95%** wartości kontraktu (`exit_in_window` w konfiguracji i API), resztę po rozliczeniu (08:05–08:35); reszta jest dodatnia także po opłatach w BTC (wejście 0,015%, rozliczenie 0,025%) i przy najgorszej różnicy wyjścia. Zniknęło „sprzedaj albo dokup”. Test `sygnaly.test.ts` (krok 6 i 7, brak słowa „dokup”).                                                                                                      |
| B2 gdzie sprzedać, wykonalność | naprawione            | Zakup i sprzedaż na Deribit (para `BTC_USDT` / `ETH_USDT`), osobne subkonto. 5% zostaje jako depozyt: według [Standard Margin Deribit](https://support.deribit.com/hc/en-us/articles/25944811528477-Standard-Margin) kontrakty BTC i ETH z datą wygaśnięcia są w poziomie 4 (depozyt początkowy 1/25 = 4%, utrzymania 2/3 tego). Plan mówi wprost, że sprzedaży na Deribit test nie mierzył i że całej kolejności nikt nie wykonał na żywo: najpierw testnet Deribit. |
| — wyjście po rozliczeniu       | sprawdzone, odrzucone | Zmierzone na danych S24 (spot Binance 08:05–08:35 wobec ceny rozliczenia, 184 kontrakty): różnica do ±3%, zysk w 96,75% wejść, najgorsze −2,69%; warunek D1 nie przechodzi (`D1_month_after` w `wynik.json`). Pozycja przez 30 minut bez zabezpieczenia.                                                                                                                                                                                                              |
| — wyjście 95/5                 | zmierzone             | `D1_month_product`: 3171 wejść, 95 kontraktów, zysk w 100%, najgorsze +0,08% (przy kosztach 0,30% +0,02%), D1 przechodzi; różnica wyjścia od ceny rozliczenia najwyżej 0,21%. Z tego są liczby w `kwartalne-deribit.json`.                                                                                                                                                                                                                                            |
| W1 nieaktualna cena            | naprawione            | Cena kontraktu = mniejsza z zamknięcia świecy (z obrotem) i bieżącej najlepszej oferty kupna (`public/ticker`, kontrakt w stanie `open`); bez oferty wiersza nie ma. Ostrożniej niż test S24 (premia nie bywa zawyżona). Testy `test_quarterly.py`.                                                                                                                                                                                                                   |
| W2 przelew z Binance           | naprawione            | Plan każe kupić na Deribit i mówi dlaczego.                                                                                                                                                                                                                                                                                                                                                                                                                           |
| W3 subkonto                    | naprawione            | Krok 3: osobne subkonto tylko na ten plan.                                                                                                                                                                                                                                                                                                                                                                                                                            |
| W4 opłata 0,025%               | potwierdzone          | [Strona opłat Deribit](https://support.deribit.com/hc/en-us/articles/25944746248989-Fees) odczytana 19.12.2026 we wbudowanej przeglądarce (strona blokuje pobieranie automatyczne): „BTC/ETH Futures 0.025%”, tygodniowe 0%; zapisane w raporcie S24.                                                                                                                                                                                                                 |
| D1 „kwartalne”                 | naprawione            | „Kontrakty z datą wygaśnięcia” w nagłówku, opisie i planie na stronie waluty.                                                                                                                                                                                                                                                                                                                                                                                         |
| D2 USD/USDT                    | naprawione            | Cena spotu w USDT.                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| D3 procent od kapitału         | naprawione            | Dla Deribit „od całego zaangażowanego kapitału, bo depozytem kontraktu jest kupiona waluta”.                                                                                                                                                                                                                                                                                                                                                                          |
| D4 opis `test_worst_short`     | naprawione            | Opis w schemacie: na Deribit przy depozycie w walucie nie dotyczy.                                                                                                                                                                                                                                                                                                                                                                                                    |
| D5 filtr kontraktów, `periods` | naprawione            | Sprawdzane `instrument_type == reversed` i `settlement_currency`; stała `DERIBIT_PERIODS` zgodna z `periods` w konfiguracji (test).                                                                                                                                                                                                                                                                                                                                   |
| D6 kurs USDT/USD               | naprawione            | Zdanie w kroku 7.                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| D7 błąd listy jednej waluty    | naprawione            | Błąd pod `deribit:<waluta>`, druga waluta dalej (test).                                                                                                                                                                                                                                                                                                                                                                                                               |
| D8 nazwa testu                 | naprawione            |                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| D9 migracja w dół              | bez zmian             | Opisane w docstringu; w dół tylko świadomie.                                                                                                                                                                                                                                                                                                                                                                                                                          |
| Testy e2e z kartą Deribit      | odłożone              | Atrapy e2e mają `contract_type`; dodatkowa karta Deribit zmieniłaby liczbę elementów `kwartalny-brak` w istniejącym teście e2e (tryb ścisły Playwrighta). Logikę planu pokrywają testy Vitest; e2e z kartą Deribit dopiszemy, gdy pojawi się pierwszy prawdziwy sygnał Deribit.                                                                                                                                                                                       |
