# Recenzja S27b: prognoza wahań na żywo (`git diff 56c16c7 9c3c8e5`)

Recenzent niezależny (osobny agent), 20.12.2026. Zakres: migracja 0023 (przenumerowana na 0025 po scaleniu #403 i #407), konta workera i api,
`signals/_impl/volatility.py`, okablowanie workera, API, panel, atrapa, `ml/sygnaly/s27b_wahania.py --config`.
Pliki czytane z commitu 9c3c8e5 (tymczasowy worktree, usunięty po recenzji).

## Uruchomione testy

| Polecenie                                                                  | Wynik                 |
| -------------------------------------------------------------------------- | --------------------- |
| `pytest test_signals_volatility.py test_api_volatility.py`                 | 11 passed             |
| `pytest -m migration test_migration_0023.py test_signals_volatility_db.py` | 6 passed              |
| `pytest -m db test_writer_role_script.py test_api_role_script.py`          | 188 passed            |
| `vitest run lib/wahania.test.ts`                                           | 4 passed              |
| `vitest run test/spojnosc-kina.test.ts` (dodatkowo)                        | 33 passed             |
| `scripts/web_fixtures_check.py` (dodatkowo)                                | PASS, 1232 odpowiedzi |

Własne próby (skrypty w scratchpad, poza repo):

- `exp/db_exp.py`: baza z migracją 0023, rola z uprawnieniami dokładnie jak w `ensure-writer-role.sh`;
- `exp/guard_exp.py`: strażnik na scenariuszu zmiany reżimu oraz zgodność `decide` z badaniem na 72
  wierszach z wszystkimi dniami tygodnia.

## Co jest dobrze (sprawdzone)

- CHECK okna: `extract(epoch FROM timestamptz)` liczy sekundy UTC niezależnie od strefy sesji; ułamki
  sekund działają; 00:15:00,000000 jest wykluczone i w bazie (`< … + 900`), i w Pythonie
  (`>= DECIDE_UNTIL_MS`). Sekund przestępnych Postgres nie modeluje, więc nie ma tu luki.
- Konto workera: tylko `SELECT`, `INSERT` ośmiu kolumn treści (bez `created_at`, `r_next`,
  `settled_at`, `decision_id`), `UPDATE(status, r_next)`. Próba: `TRUNCATE`, `ALTER TABLE … DISABLE
  TRIGGER`, `UPDATE … SET created_at` dają `InsufficientPrivilege`; wczesne rozliczenie przez
  `INSERT … ON CONFLICT DO UPDATE SET status='hit'` odrzuca CHECK `volatility_ledger_check5`.
  Wyzwalacz blokuje zmianę treści, drugie rozliczenie i rozliczenie abstencji. Konto api ma tylko
  `SELECT` (trzy listy w `ensure-api-role.sh` i `MARKET` w teście są spójne).
- Szczęśliwa ścieżka `PostgresVolatilityStore.insert` kontem z uprawnieniami skryptu (z usuniętymi na
  potrzeby próby CHECK-ami czasu, bo była 00:15 UTC): zapis, `ON CONFLICT DO NOTHING` i abstencja
  działają.
- Brak zaglądania w przyszłość: decyzja na dzień `day` bierze świece `[day−22, day)` (`ts < day·86400 s`)
  i cechy z dni `day−22 … day−1`; ingest zapisuje tylko zamknięte świece (`external.py:137`), ten sam
  endpoint Binance spot `klines` 1 h co `dane_s15.binance`.
- Zgodność z badaniem: `day_ranges` = `daily_ranges`, `decide` = `_design @ coef`; moja próba: 72
  wiersze, wszystkie 7 dni tygodnia, z dziurami w danych, 0 rozbieżności (|Δ| < 1e−9).
- Trafienie: remis `r_next = r_today` to pudło w kodzie i w CHECK, zgodnie z preregistracją.
- Tekst „Wczoraj od najniższej do najwyższej ceny X%”: `expm1(ln(hi/lo)) = hi/lo − 1`, poprawnie
  (0,112 → 11,9%).

## Ustalenia

### B1 (blokujące): strażnik ogłasza „potwierdzone” wstecz i potem nie może już wyłączyć

`signals/_impl/volatility.py:363`:
`elif decided is None and llr <= lower and len(by_day) >= CONFIRM_DAYS:` — `len(by_day)` to liczba
**wszystkich** dni w danych, a nie dni do bieżącego dnia `d` pętli. Gdy dni jest już ≥ 100,
pierwsze zejście LLR poniżej dolnej granicy (np. w 63. dniu) jest uznane za potwierdzenie, a skoro
„pierwsze przekroczenie jest ostateczne”, późniejsze przekroczenie górnej granicy (H1 = 75%) już
niczego nie zmienia.

Dowód (`exp/guard_exp.py`): 70 dni po 92% i 230 dni po 69% (13 twierdzeń dziennie):
implementacja zwraca `potwierdzony`, choć końcowe LLR = 3,17 > górna granica ln 19 = 2,94,
a trafność łączna 74,6% (próg 72% nie zadziała). Poprawna procedura sekwencyjna daje `wyłączony`
w dniu 292. Panel pisze wtedy „Potwierdzone na żywo.” przy trafności na żywo poniżej 75%, czyli
narusza S47.

Poprawka: licznik dni w pętli (`for i, d in enumerate(sorted(by_day), 1)` i `i >= CONFIRM_DAYS`)
plus test ze zmianą reżimu (dobry początek, słaby koniec).

### W1: brak decyzji do 00:15 nie liczy się jako pudło (odstępstwo od preregistracji)

Preregistracja („Na żywo”) mówi: „Zapis decyzji … najpóźniej 00:15 UTC dnia t+1 (później: void,
pudło)”. W kodzie para bez decyzji (świece spóźnione, `CheckViolation` na granicy 00:15, krok
workera zablokowany dłuższym treningiem carry, awaria workera) nie ma wiersza i nie trafia do
wyniku na żywo (`run`, `volatility.py:292-299`; `live_state` liczy tylko `hit`/`miss`). To
odstępstwo nie jest opisane w raporcie. Może zawyżyć wynik na żywo, bo awarie giełdy i ingestu
częściej zdarzają się w burzliwe dni.

Poprawka: przy rozliczeniu policzyć decyzję wstecz z tych samych świec i, jeśli byłoby twierdzenie,
zapisać je jako pudło z oznaczeniem „spóźniona” (np. status `void` z CHECK: liczony jak pudło).
Druga możliwość: jawnie zapisać odstępstwo i dodać alarm, gdy para nie ma decyzji.

### W2: odświeżenie pliku typu zeruje wynik na żywo i strażnika

`http_api/volatility.py:138` czyta dziennik od `cfg.test_to_day`. Zadanie stałe w `stan-pracy.md`
każe co miesiąc uruchamiać pełne `pobierz` + `ocen --config`, a `app_config` zapisuje wtedy
`test_to_day` = ostatni dzień nowych danych (`s27b_wahania.py`, docstring: test „do ostatniego dnia
t, dla którego t+1 mieści się w danych”). Każde odświeżenie:

1. przesuwa początek okna strażnika, więc gubi dotychczasowy wynik na żywo, LLR i stan „wyłączony”;
2. wlicza dni, które były już na żywo, do „testu”, zmienia wyświetlane trafności i może przełączyć
   flagi `shown` par.

Poprawka: stała data początku pracy na żywo (np. `live_from_day` w pliku, której odświeżenie nie
zmienia, albo pierwsza decyzja w dzienniku). Odświeżać tylko `coef` i `fitted_until_day`, a wyniki
testu i flagi `shown` zostawić z preregistrowanego testu. Do tego test, że nowa wersja pliku nie
zmienia `live_state`.

### W3: nieprawdziwy powód „nie przeszło progu 78% w teście”

`apps/web/lib/wahania.ts:17`. 16 z 27 niezaliczonych par i stron ma w teście trafność ≥ 78%, np.
UNI „burzliwiej” 81,8%, FIL „burzliwiej” 81,3%, AAVE „burzliwiej” 81,1%, LINK „burzliwiej” 80,8%,
XRP „spokojniej” 78,6%. Odpadły na Holmie albo na 5. percentylu, nie na progu 78%. Tekst jest więc
fałszywy dla większości stanów `para_bez_zaliczenia`.

Poprawka: „nie przeszło preregistrowanego testu (próg 78% i korekta na wiele prób)” albo powód
z pliku typu.

### W4: `created_at` to początek transakcji, więc zapis po fakcie jest możliwy

`created_at DEFAULT now()` daje chwilę rozpoczęcia transakcji. Konto workera (np. przejęte albo
z błędem) może otworzyć transakcję przed 00:15 dnia T, trzymać ją do końca dnia T i wtedy zapisać
decyzję wybraną po poznaniu wyniku. CHECK `created_at < target_day + 900 s` przejdzie, a
rozliczenie zrobi w nowej transakcji. Próba (`exp/db_exp.py`): w transakcji otwartej 3 s wcześniej
`created_at` = 00:15:38,81, rzeczywisty zapis 00:15:41,83 (opóźnienie 3,02 s). Kod workera używa
autocommit, więc w zwykłej pracy problemu nie ma. Tu jednak chodzi o gwarancję bazy wobec samego
konta: migracja twierdzi „chwila zapisu z bazy”. Konto nie ma ustawionego
`idle_in_transaction_session_timeout` (`ensure-writer-role.sh` robi `RESET ALL`).

Poprawka: w wyzwalaczu dla INSERT `NEW.created_at := clock_timestamp();`, a dla UPDATE
`NEW.settled_at := clock_timestamp();`, plus test migracji: `BEGIN; pg_sleep; INSERT` daje
`created_at` równe chwili zapisu. Dobrze też ustawić limit bezczynnej transakcji dla konta.

### W5: panel przez cały dzień mówi „Jutro…” o dniu, który już trwa

API pokazuje decyzję dla bieżącego dnia UTC (`forecast`, `target_day == day`), a nagłówek brzmi
„Jutro spokojniej czy burzliwiej?” (`PrognozaWahan.tsx:19`). Po południu UTC twierdzenie
„spokojniej” bywa już rozstrzygnięte przeciw niemu (zakres dnia przekroczył wczorajszy), a strona
dalej pisze „będą prawdopodobnie wahać się mniej”. 81% dotyczy chwili decyzji, nie dowolnej pory
dnia.

Poprawka: nagłówek „Dziś (dzień UTC): spokojniej czy burzliwiej?”, chwila decyzji w tekście
(„decyzja z 00:05 UTC”). Najlepiej też stan „już się nie sprawdzi” albo „już się sprawdziło”
z bieżącego zakresu dnia.

### D1: wyjątek w rozliczeniu blokuje decyzje

`run` najpierw rozlicza (`_settle`), potem decyduje. Wyjątek w rozliczeniu (zapytanie, CHECK)
przerywa cały krok w oknie decyzji. Lepiej najpierw decyzja, potem rozliczenie, w osobnym
`try`.

### D2: 15-minutowe okno jest napięte

`volatility_step` w kroku o 00:05 idzie po `carry_step` (cotygodniowy trening o dowolnej godzinie),
prognozach i trzech trybach cienia (`agents/__main__.py:531-541`). Ponowienia działają tylko
w gałęzi `else`, czyli gdy nic nie blokuje pętli. Ingest `ext_klines` startuje o hh:02 po świecach,
derywatach i kontraktach kwartalnych. Brak alarmu, gdy para została bez decyzji. Proponuję
`volatility_step` przed `carry_step` i log/metrykę „pary bez decyzji”.

### D3: test zgodności sprawdza mało

`test_same_range_and_design_as_research` porównuje jeden wiersz (dzień 20759, poniedziałek, czyli
wszystkie zmienne dnia tygodnia = 0), więc nie sprawdza kodowania dnia tygodnia. Kod jest poprawny
(moja próba: 72 wiersze, 7 dni, 0 rozbieżności), ale test warto rozszerzyć na kilka tygodni.
Drobna różnica danych: ingest odrzuca świece niespełniające `_kline_ok` (`external.py:120`),
a badanie liczy wszystkie. Przy anomalii w danych na żywo wyjdzie „brak zakresu”, a w badaniu
zakres.

### D4: zapis kontem workera nie ma testu na bazie

`test_signals_volatility_db.py` sprawdza tylko odrzucenie zapisu. Udany `insert` i `ON CONFLICT`
sprawdziłem ręcznie (działają), ale w repo nie ma na to testu. Można go dodać przez wstrzyknięcie
dnia albo przez tabelę testową bez CHECK-ów czasu.

### D5: opis czasu potwierdzenia w raporcie jest nieścisły

Raport podaje „potwierdzone zwykle ok. 200+ dni”. Przy trafności równej testowi (80,6%) dryf LLR
wynosi −0,0088 na dzień, czyli ok. 330 dni. Przy H1 (75%) wyłączenie przez SPRT zajmie ok. 315
dni. W praktyce działa tylko próg 72%, więc trafność 73–75% może być na stronie miesiącami. To
konstrukcja z preregistracji, nie błąd kodu, ale warto ją jawnie opisać.

### D6: brakujące dopiski w tekstach

`effect_median_ratio` to mediana zbiorcza wszystkich par, a stoi w zdaniu o jednej parze: dopisać
„(wszystkie pary)”. Brakuje też dopisku „reguła powrotu wahań do średniej”, którego wymagają
preregistracja („Co robimy przy wyniku”) i `plan-75.md` (pkt 3). Strona ma tylko „nie kierunku”.

### D7: baza nie sprawdza `r_next`

Konto workera może wpisać dowolne `r_next` zgodne z CHECK: baza nie porównuje go z `ext_klines`.
To zaufanie do workera, opisane jak przy wcześniejszych dziennikach. Opcja: wyzwalacz liczący
zakres z `ext_klines`.

### D8: każde żądanie API liczy strażnika od nowa

Każde żądanie czyta plik JSON i wszystkie wiersze dziennika od `test_to_day` (ok. 7300 na rok,
bez indeksu poza częściowym `open`) i liczy strażnika od nowa. Na teraz to tanie, później warto
dodać pamięć podręczną.

### D9: odstępstwo od preregistracji jest opisane uczciwie

Współczynniki pochodzą z jednego dopasowania na danych do 18.12.2026, a nie z rozszerzającego się
okna co 30 dni, i obowiązują 45 dni zamiast 30. Raport opisuje to jawnie, a ryzyko jest niskie
(liniowy HAR, stabilne współczynniki). Wyniki testu w pliku dotyczą jednak procedury z ponownymi
dopasowaniami, a nie dokładnie tych współczynników. Najważniejsze ryzyko tego odstępstwa to sposób
odświeżania (W2).

## Werdykt

**Nie scalać przed poprawką B1.** Przed scaleniem poprawić też W2 i W3 (proste zmiany w kodzie
i tekście). W1, W4 i W5 poprawić albo jawnie zapisać jako odstępstwo lub ryzyko. Pozostała część
(uprawnienia, CHECK-i okna, wyzwalacz, brak zaglądania w przyszłość, zgodność zakresu i cech
z badaniem) jest poprawna i potwierdzona testami oraz własnymi próbami.

## Odpowiedź asystenta (20.12.2026)

| Ustalenie | Decyzja              | Co zmieniono                                                                                                                                                                                                                                                                                 |
| --------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1        | naprawiamy           | `live_state`: licznik dni do bieżącego dnia pętli (`enumerate`); test: 70 dni po 92%, potem 230 po 66% → „wyłączony” (stary kod: „potwierdzony”).                                                                                                                                            |
| W1        | naprawiamy           | Kolumna `late` (migracja 0025, przy recenzji 0023): decyzja uzupełniona po końcu dnia z tych samych świec, twierdzenie = pudło, abstencja bez wpływu; tylko od pierwszego wpisu w dzienniku i najwyżej 3 dni wstecz; CHECK: zapis dopiero po końcu dnia; testy migracji, magazynu i zadania. |
| W2        | naprawiamy           | `live_from_day` w pliku typu (stały); API czyta dziennik od niego; `s27b_wahania.py odswiez` zmienia tylko współczynniki, datę i wersję (test; na tych samych danych te same współczynniki).                                                                                                 |
| W3        | naprawiamy           | Powód: „nie przeszło preregistrowanego testu (trafność co najmniej 78% z korektą na sprawdzanie wielu par naraz)”.                                                                                                                                                                           |
| W4        | naprawiamy           | Wyzwalacz: `created_at` i `settled_at` z `clock_timestamp()` dla każdego konta poza superużytkownikiem; test z kontem bez superużytkownika.                                                                                                                                                  |
| W5        | naprawiamy           | Panel: „Dziś spokojniej czy burzliwiej niż wczoraj?”, zdanie z dniem UTC i godziną decyzji.                                                                                                                                                                                                  |
| D1        | naprawiamy           | `run`: najpierw decyzja w oknie, potem rozliczenie i uzupełnienie.                                                                                                                                                                                                                           |
| D2        | odpowiadamy          | Brak decyzji jest teraz kosztowny (pudło), a log workera wypisuje pary bez danych; alarm w monitoringu przy porządkach E16.                                                                                                                                                                  |
| D3        | naprawiamy           | Test zgodności dla 7 kolejnych dni (wszystkie dni tygodnia). Różnica `_kline_ok`: świece odrzucone przez ingest dają brak zakresu (pudło), czyli ostrożniej niż badanie.                                                                                                                     |
| D4        | naprawiamy częściowo | Test magazynu: zapis spóźniony i `ON CONFLICT DO NOTHING` na Postgresie; zapis w oknie 00:00–00:15 da się sprawdzić tylko o tej porze (CHECK), co sprawdziłeś ręcznie.                                                                                                                       |
| D5        | naprawiamy           | Raport: ok. 330 dni do „potwierdzone”, ok. 315 do wyłączenia przy 75%; w praktyce działa próg 72% po 30 dniach.                                                                                                                                                                              |
| D6        | naprawiamy           | „(wszystkie pary)” przy wielkości efektu i opis modelu („wahania wracają do średniej z ostatnich dni, z poprawką na dzień tygodnia”).                                                                                                                                                        |
| D7        | znany dług           | `r_next` liczy worker ze świec `ext_klines`; baza nie sprawdza go względem świec (jak w dzienniku prognoz S14).                                                                                                                                                                              |
| D8        | znany dług           | Odczyt pliku i dziennika przy każdym żądaniu; tanie przy obecnej skali, pamięć podręczna przy wzroście.                                                                                                                                                                                      |
| D9        | odpowiadamy          | Dopisane w raporcie: wynik testu dotyczy procedury, nie tych współczynników; ryzyko leży w odświeżaniu (W2, naprawione).                                                                                                                                                                     |
