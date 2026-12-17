# Recenzja S20 (H3 w trybie cienia): commity 466af8b i eb0f474 względem `claude/E19-S19-fabryka`

Recenzent niezależny, 17.12.2026. Przeczytany cały diff i źródła prawdy: preregistracja S20,
zasady trybu cienia S16, reguła F11 w `ml/sygnaly/s19_fabryka.py`, ingest
(`marketdata/_impl/external.py`, migracja 0017) i `PostgresH2Data.daily_as_of`.

Uruchomione testy (wszystkie zielone):

- `tests/signals/test_signals_h3.py`, `test_signals_shadow.py` i `tests/api/test_api_shadow.py`: 37 passed;
- `-m migration tests/migrations/test_migration_0019.py`: 6 passed;
- `-m db tests/marketdata/test_writer_role_script.py -k shadow`: 1 passed.

Własny test w Dockerze (`review_s20/test_dup.py`, poza repo) sprawdził trzy rzeczy:

- nazwę ograniczenia;
- czy decyzja dokładnie 168 h później przechodzi;
- co robi powtórny zapis z `ON CONFLICT DO NOTHING`.

## Ustalenia

| #   | Poziom | Plik:linia                                                                                                                      | Opis                                                                                                                                  |
| --- | ------ | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| B1  | **B**  | `signals/config/cien.json:6`, `docs/praca/preregistracja-s20.md` („Test sekwencyjny…”), `apps/web/app/sygnaly/page.tsx:208-209` | Rodzina urosła do 3, ale α zostało 0,025, czyli poprawka Bonferroniego dla 2 hipotez. Strona podaje przez to fałszywą informację.     |
| W1  | W      | `docs/praca/preregistracja-s20.md` („Dane” i „Różnice wobec S19”)                                                               | Preregistracja przeczy sama sobie w tym, którą wartość dnia D − 2 liczymy.                                                            |
| D1  | D      | `migrations/versions/v0019_shadow_h3.py:62-67`                                                                                  | Wyzwalacz nakładania odrzuca też duplikat tej samej chwili, więc `ON CONFLICT DO NOTHING` nie działa. Zapis H3 nie jest idempotentny. |
| D2  | D      | `tests/migrations/test_migration_0019.py:172-177, 146-147`                                                                      | Testy nie wyłapią zmiany kontroli 193 h (void) w `shadow_ledger_h3_settle`. Nakładanie jest sprawdzone tylko w jedną stronę.          |
| D3  | D      | `agents/__main__.py:258-260, 286-292`; `shadow_h3.py:183, 201-213`                                                              | H3 może być wyłączona albo pominąć dzień bez śladu w logu. Log nie pokazuje też `missing`.                                            |
| D4  | D      | `page.tsx:208`, `cien.json:3`; `sygnaly.ts:762-764`; `http_api/signals.py:737-740`                                              | Drobne nieścisłości tekstów: data preregistracji, „decyzja codziennie” bez reguły nakładania, trafność bez średniego wyniku.          |

### B1. α bez poprawki na trzecią hipotezę; strona pokazuje fałsz

Zasada S16 (`preregistracja-s16.md`, wiersze 29–30 i 46–49):

- „α = 0,025 (0,05 podzielone na 2 hipotezy, Bonferroni)”;
- „2 hipotezy, α = 0,025 na każdą (Bonferroni dla łącznego 0,05)”;
- „każda zmiana = nowa hipoteza … i rodzina rośnie o 1”.

S20 zwiększa rodzinę do 3 (`"family": 3`), ale zostawia `"alpha": 0.025` („ten sam co rodzina
S16”). Łączny błąd pierwszego rodzaju (z nierówności Bonferroniego) rośnie do 3 · 2,5% = 7,5%
zamiast 5%.

Panel pokazuje (`page.tsx:208-209`) zdanie: „hipotez 3, każda testowana na poziomie
istotności 2,5% (poprawka na liczbę hipotez)”. To fałsz. Poprawka na 3 hipotezy daje 1,67%,
a 2,5% to poprawka na 2. Ten sam tekst trafia do zrzutu e2e (fixture: `family` 3,
`alpha` 0.025). Opis pola w schemacie API też mówi „poprawka Bonferroniego”.

**Scenariusz awarii:** wszystkie trzy hipotezy są bez przewagi (p = 0,5). Szansa, że któraś
zostanie „potwierdzona”, dochodzi do 7,5%. Właściciel czyta na stronie, że poprawka chroni
przed tym na poziomie łącznym 5%.

**Poprawka.** Nie ma jeszcze żadnej decyzji na żywo: S16 i S18 nie są scalone do `main`, a H1
zaczyna 21.12. Uczciwe erratum przed pierwszą decyzją jest więc możliwe:

1. α = 0,05 / 3 dla H1, H2 i H3:
   - górna granica ln(0,95 / 0,016667) ≈ 4,043;
   - dolna ln(0,05 / 0,983333) ≈ −2,979.
2. W `parse_shadow` sprawdzić `alpha * family ≤ 0,05`, a najlepiej liczyć α z `family` i z łącznego 0,05.
3. Dodać test, który pada przy family 3 i α 0,025.
4. Przeliczyć liczby symulacji w `SHADOW_NOTE` (mediany 141 i 112).
5. Zaktualizować preregistrację S16 (erratum), S20 i fixture e2e.

Każdy inny podział α (np. ważony 0,02 / 0,02 / 0,01) też jest dopuszczalny, ale suma musi wynosić ≤ 0,05 i podział trzeba zapisać jawnie.

### W1. Preregistracja: „ostatnia” czy „pierwsza” zobaczona wartość dnia D − 2

Sekcja „Dane” mówi: „ostatnia z `seen_at` < decyzja”. Sekcja „Różnice wobec S19” mówi: „Na
żywo liczy się pierwsza zobaczona wartość dnia D − 2”.

Kod (`daily_as_of`: `DISTINCT ON … ORDER BY seen_at DESC`) bierze ostatnią wartość zobaczoną
przed decyzją. Moim zdaniem to dobry wybór: bliżej danych S19, a przyszłości i tak nie widać.

**Scenariusz:** ingest zapisuje D − 2 o 00:05 dnia D − 1 i ponownie pobiera dane co 6 h
(`DAILY_EVERY_MS`). DefiLlama poprawia wartość. Kod liczy na poprawce, a jedno zdanie
preregistracji każe liczyć na pierwszej wartości. Audytor nie rozstrzygnie, która reguła
była zapisana przed testem.

**Poprawka:** erratum przed pierwszą decyzją. Zdanie z sekcji „Różnice” zamienić na „ostatnia
wartość dnia D − 2 zobaczona przed decyzją”.

### D1. Powtórny zapis H3 kończy się wyjątkiem zamiast „nic”

Warunek nakładania (`s.made_at > NEW.made_at − 168 h AND s.made_at < NEW.made_at + 168 h`)
obejmuje także `s.made_at = NEW.made_at`. W PostgreSQL wyzwalacz BEFORE INSERT działa przed
sprawdzeniem konfliktu, więc `INSERT … ON CONFLICT (hypothesis, made_at) DO NOTHING`
(`PostgresShadowStore.insert_decision`) zgłasza „decyzje H3 nie mogą się nakładać”. Sprawdziłem
to w Dockerze: powtórny zapis daje `RaiseException`.

**Scenariusz:** przy wdrożeniu przez chwilę działają dwa kontenery workera (stary i nowy).
Oba o 00:05 zapisują decyzję. Drugi dostaje wyjątek i ślad błędu w logu, a za 5 minut widzi
już zapisany wiersz. Danym nic się nie dzieje, ale docstring `shadow_h3_step` („zapis decyzji
jest idempotentny”) nie jest prawdziwy, a w logu pojawia się fałszywy alarm.

**Poprawka:**

- w wyzwalaczu dodać `AND s.made_at <> NEW.made_at` (dokładny duplikat obsługuje UNIQUE);
- dodać test: drugi `store.insert_decision(d)` zwraca `False`.

### D2. Luki w testach migracji

- `test_not_settled_before_exit` sprawdza `void` 100 h po decyzji, a to odrzuca już ogólny
  CHECK z 0016 (≥ 168 h). Zamiana 193 h na 192 h w `shadow_ledger_h3_settle` przejdzie
  wszystkie testy.
  - Propozycja: decyzja z `made_at` = now() − 192,5 h i `void`. Ogólny CHECK (192 h) ją
    przepuszcza, a CHECK H3 (193 h) musi odrzucić.
  - Granicy 169 h dla hit i miss w praktyce pilnuje już kontrola cen: świeca z made + 168 h
    nie może istnieć przed made + 169 h, bo w `ext_klines` obowiązuje `ts + 1 h ≤ ingested_at`.
- Nakładanie jest sprawdzone tylko dla decyzji 6 dni później. Brakuje:
  - decyzji wcześniejszej (granica „w obie strony”);
  - granicy dokładnie 168 h, która ma przejść. Sprawdziłem ją ręcznie: przechodzi.
- „H1 i H2 bez zmian” sprawdzają tylko odrzucenia. Tani test tekstu:
  `_STAMP_19.replace(_H3_INSERT, "").replace(_H3_LEGS, "") == _STAMP_18`.

### D3. H3 może przestać działać bez śladu w logu

- `shadow_h3_job` zwraca `None` bez wpisu w logu, gdy `cfg.stable is None` albo gdy BTC lub
  ETH nie ma w uniwersum.
- Przy „brak danych” log pokazuje sam powód, a lista `out.missing` nie jest wypisywana (H2 ją
  wypisuje).
- Krok H3 działa w kroku sygnałów o 00:05, ale po `carry_step` (cotygodniowy trening),
  `forecast_step`, H1 i H2. Jeśli w tym samym kroku trening carry potrwa dłużej niż do 00:50,
  dzień przepada bez logu, bo `run` po oknie po prostu wraca. Ten sam problem ma H1.

**Scenariusz:** ingest DefiLlama przestaje działać na kilka dni. H3 co dzień pisze „decyzja
nie (brak danych)” bez szczegółów albo nie pisze nic.

**Poprawka:**

- wypisywać `missing`;
- `logging.warning` w `shadow_h3_job`, gdy H3 jest wyłączona;
- opcjonalnie wpis „okno decyzji H3 minęło bez oceny”, gdy `_done != made` po oknie, albo
  kroki trybu cienia przed `carry_step`.

### D4. Drobne nieścisłości tekstów

- Panel: „Preregistracja z 16.12.2026: hipotez 3”. H3 zapisano 17.12.2026 (górne pole
  `preregistered` pochodzi z S16). Lepiej: „Preregistracja z 16–17.12.2026” albo data każdej
  hipotezy osobno.
- `cienSlowami` (przed pierwszą decyzją) i tytuł: „Decyzja codziennie o 00:00 UTC, tylko
  gdy…” nie mówi, że przez 7 dni po decyzji nowej nie ma. Notatka to mówi, ale lepiej:
  „sprawdzenie codziennie…, najwyżej jedna pozycja naraz”.
- Tytuł H3 podaje „trafione 58%” bez średniego wyniku (+1,82% po kosztach). Liczba jest
  prawdziwa, ale w duchu W1 (trafność tylko ze średnim wynikiem) warto ją dopisać.

## Sprawdzone i poprawne

- **Zgodność z F11 (S19):**
  - d0 = D − 2, g = S(d) / S(d − 30) − 1, wymagane S(d − 30) > 0;
  - historia k = 1…365, co najmniej 300 wartości, `np.quantile(…, 0.8)` liniowy, warunek g ≥ próg;
  - long BTC i ETH;
  - wejście po otwarciu świecy made + 1 h (`o[i+1]`), wyjście po zamknięciu świecy otwartej
    made + 168 h (`c[i+H]`), czyli `due_ms` = made + 169 h;
  - wynik: średni zwrot nóg − 0,003, co odpowiada średniej z (zwrot − 0,003) w S19;
  - bez nakładania: następna decyzja od made + 168 h włącznie, jak w S19 `t >= blocked`, i blokują tylko decyzje z transakcją.
  - Test zgodności dzień po dniu daje te same chwile i wyniki co S19.
  - Jedyna świadoma różnica to `void` przy braku nogi (S19 uśrednia nogi, które są). Opisuje ją preregistracja.
- **Brak zaglądania w przyszłość:**
  - `seen_at < made`;
  - `seen_at` = `clock_timestamp()`, tabela tylko do dopisywania;
  - CHECK `ext_daily`: dzień DefiLlama ≤ `first_seen_at::date` − 1, więc dnia D − 1 nie da się zobaczyć przed 00:00 dnia D;
  - historia używa dni ≤ D − 3.
- **Semantyka dat DefiLlama:**
  - ingest i S19 kluczują dzień tak samo (`date` · 1000, 00:00 UTC);
  - bieżący, „żywy” dzień jest odrzucany (fixture: ostatni wpis to dzień pobrania z wartością ułamkową);
  - D − 2 jest zapisywany od 00:05 dnia D − 1 i poprawiany co 6 h;
  - dane spóźnione (po 00:00 D) oznaczają brak decyzji tego dnia, poprawnie bez ponowienia, bo i tak nie przeszłyby `seen_at < made`.
- **Migracja 0019:**
  - miejsce wstawienia jest jednoznaczne (kontrola przy imporcie);
  - fragment H3 przy INSERT leży w gałęzi INSERT, a nogi H3 wewnątrz zagnieżdżonych IF;
  - ceny: k1 = made + 1 h (open), k2 = made + 168 h (close), quote USDT zgodny z uniwersum;
  - downgrade odtwarza dokładnie funkcję z upgrade 0018 i stary CHECK, a przy wierszach H3 odmawia;
  - `shadow_ledger_hypothesis_check` istnieje w `pg_constraint`: to automatyczna nazwa CHECK kolumny, a CHECK tabeli z 0016 dostały nazwy `shadow_ledger_checkN`.
- **Worker:**
  - okno 00:00–00:50 przy kroku o 00:05;
  - po wyjątku ponowienie co 5 minut do 00:50, bez pętli;
  - `_done` ustawiane po ocenie (także „brak” i „poniżej progu”);
  - restart w oknie daje tę samą ocenę, bo dane są tylko do dopisywania;
  - po „odrzucona” nie ma nowych decyzji, a rozliczenie trwa;
  - błąd rozliczenia nie blokuje decyzji.
- **Teksty:** zgodne z `raport-sygnaly-s19.md`:
  - 38 decyzji, 57,9% ≈ 58%, Holm 0,68 („bez dowodu po korekcie”);
  - ok. 13 w roku (38 w ok. 2,96 roku);
  - „wiele lat”: około 140 obserwacji przy 13 w roku to około 11 lat.
- **Konfiguracja:** `_stable_config` odrzuca każdą wartość inną niż zapisana w preregistracji (test parametryzowany).

## Stan ustaleń (asystent, 17.12.2026)

| #   | Status        | Co zrobione                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --- | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| B1  | ✅ poprawione | Erratum 3 w `preregistracja-s16.md` i erratum 1 w `preregistracja-s20.md` przed pierwszą decyzją którejkolwiek hipotezy. `cien.json` zapisuje łączne α (`alpha_family` 0,05), kod dzieli je przez liczbę hipotez (α ≈ 0,0167, granice ≈ 4,043 / −2,979). Testy `test_family_alpha_is_split_across_hypotheses` i progi SPRT liczone ręcznie (23 trafienia, 14 pudeł). Tekst strony: „łącznie 5% dla całej rodziny”. Czas testu w API przeliczony symulacją (mediana 158 / 112). |
| W1  | ✅ poprawione | Erratum 1 w preregistracji S20: ostatnia wartość dnia D − 2 zobaczona przed decyzją; kod bez zmian.                                                                                                                                                                                                                                                                                                                                                                            |
| D1  | ✅ poprawione | Wyzwalacz pomija tę samą chwilę (`s.made_at <> NEW.made_at`); test: powtórny zapis kodem zwraca `False`.                                                                                                                                                                                                                                                                                                                                                                       |
| D2  | ✅ poprawione | Testy: `void` po 192,5 h odrzucony przez `shadow_ledger_h3_settle` (mutacja 193 → 192 h pada), nakładanie z decyzją wcześniejszą i granice 168 h w obie strony, tekst funkcji 0019 bez fragmentów H3 = funkcja z 0018.                                                                                                                                                                                                                                                         |
| D3  | ✅ poprawione | Ostrzeżenie w logu, gdy w uniwersum brak BTC albo ETH; krok wypisuje powód i brakujące dane (testy w `test_worker_cli.py`). Spóźniony krok po treningu carry: bez zmian (wspólne z H1, obserwacja po wdrożeniu).                                                                                                                                                                                                                                                               |
| D4  | ✅ poprawione | „Pierwsza preregistracja z … dziś hipotez 3”; tekst H3: po decyzji następna najwcześniej po 7 dniach; tytuł podaje średnio +1,8% po kosztach.                                                                                                                                                                                                                                                                                                                                  |
