# Recenzja niezależna: lista dozwolonych faktów dla modelu językowego (E10, narrator)

- **Data:** 02.01.2027
- **Recenzent:** niezależny agent (osobna sesja; kod tylko czytany, mutacje na kopii przywracanej z kopii zapasowej)
- **Gałąź:** `claude/E10-narrator-fakty` (zmiany niescommitowane, baza `origin/main` = `6c189779`)
- **Zakres:** nowy `services/platform/src/goatcash/llm/_impl/facts_policy.py`, zmiana
  `llm/_impl/narrator.py` (`_plain_facts` → `shown_facts`, `up_share`), testy
  `tests/llm/test_llm_facts_policy.py` (nowy) i `tests/llm/test_llm_owner_threshold.py`.
  Dla porównania: `agents/_impl/agents.py` (fakty agentów), `ml/_impl/forecaster.py`,
  `ml/_impl/explain.py`, `llm/_impl/chat.py`, `llm/_impl/generator.py`, `llm/_impl/validator.py`,
  `http_api/chat.py`, `fusion/_impl/assessment.py` (`BASELINES`, `DIRECTION_PROVEN`,
  `edge_shown`), `apps/web/lib/quant.ts` i `docs/recenzje/E12-2-quant-recenzja.md` z PR #621
  (`pr621` = `ccda424a`).
- **Kryterium:** ADR-0011 pkt 2 (żadna liczba szansy w okolicy 50% do zacytowania; liczba tylko
  przy ≥ 60% w którąś stronę i, dla agentów, tylko w `DIRECTION_PROVEN`), zgłoszenie W1
  z recenzji E12-2.

## Podsumowanie

Poprawka robi to, co obiecuje: odwraca regułę na listę dozwolonych, a wszystkie klucze
ze zgłoszenia W1 (`logit`, `p_same_direction`, `n_same_direction`/`n_windows`,
`bucket_up`/`bucket_n`, dotknięcia i odbicia poziomów, `shap_dir_base`) są ukryte blisko 50%,
także u agenta z potwierdzoną przewagą. Zbiory są identyczne z panelem (`quant.ts` z PR #621;
`test_allowlist_matches_panel` przechodzi). Nie znalazłem drogi, którą **bezpośrednio podana**
liczba szansy blisko 50% albo para licznik/próba docierałaby do modelu: czat używa tego samego
`build_data`, generator strategii nie dostaje danych agentów, a SHAP ma osobną sekcję bez
wartości bazowej i bez reszty. Reguła zamknięta domyślnie działa: nieznany agent, nowy klucz,
liczba zapisana jako tekst, `bool`, NaN/inf, licznik > próby, próba ≤ 0 i liczby niecałkowite
w parze dają ukrycie.

**Blokujących ustaleń brak.** Są dwa ważne: test właściwości jest niedeterministyczny
i w obecnej postaci pada (ok. 1 na 4 ziarna Hypothesis; w moim przebiegu `tests/llm` padł),
a test zgodności z panelem wymaga pliku, którego na `main` jeszcze nie ma (kolejność scalania
z #621). Jedna drobna luka rachunkowa (`mean_reversion`: szansa = Φ(zwrot/odchylenie)) jest
zablokowana przez walidator liczb, ale warto ją zapisać jawnie.

## Ustalenia

### W1 (ważne): test właściwości pada losowo (przepełnienie w teście i `$` w `_IDENT`)

**Scenariusz 1 (błąd testu).** `test_property_every_number_is_allowed_or_edge` liczy szansę
z logitu wzorem `1 / (1 + math.exp(-float(value)))` (linia 162). Dla `logit ≤ −710` u agenta
z `proven=True` kod poprawnie pokazuje fakt (szansa ≈ 0, przewaga w dół; `_chance` liczy
sigmoidę stabilnie), a test rzuca `OverflowError`. Powtarzalny przypadek od Hypothesis:
`facts={'adx_14': 0, 'logit': -710.0}, agent='baseline_freq', proven=True`. Na ziarnach
`--hypothesis-seed=1..8` padają 2 i 7.

**Scenariusz 2 (prawdziwy, mały błąd kodu, odziedziczony z `main`).**
`_IDENT = re.compile(r"^[a-z][a-z0-9_.-]{0,39}$")` z `.match`: w Pythonie `$` dopasowuje się
także przed końcowym `\n`, więc `shown_facts({"method": "laplace\n"}, "trend")` zwraca
`{'method': 'laplace\n'}`. Test (słusznie) używa `re.fullmatch` i pada na
`facts={'adx_14': 'a\n'}`. Skutek bezpieczeństwa znikomy (tekst pochodzi z kodu agentów,
znak nowej linii nie niesie liczby), ale to dokładnie ten rodzaj rozjazdu „kod ≠ deklaracja”,
który test miał łapać, i powód czerwonego CI.

**Dodatkowo:** test nie ma `derandomize=True`, a reszta repo stosuje je w testach Hypothesis
bramek (`tests/agents/test_agent_properties.py`, `tests/features/test_point_in_time.py` itd.:
„bramka na main daje zawsze ten sam wynik”). Pełny przebieg
`uv run pytest tests/llm -q -p no:cacheprovider -m "not db" -n 8`: **1 failed, 3272 passed**
(padł właśnie ten test, przypadek `'a\n'`). Uwaga: baza przykładów `.hypothesis/` w
`services/platform` zapamiętała ten przypadek, więc lokalnie test będzie padał do poprawki.

**Poprawka.** (a) `_IDENT.fullmatch(value)` (albo `\Z` zamiast `$`) w `facts_policy.py`
i przypadek `"laplace\n"` w `test_unknown_numbers_and_numeric_texts_hidden`; (b) w teście
właściwości liczyć szansę funkcją stabilną (np. `fp._chance(value, kind)` albo
`math.exp(x) / (1 + math.exp(x))` dla `x < 0`); (c) `@settings(..., derandomize=True,
database=None)` jak w innych testach bramek. Po (a) i (b) mutacje M14 i M17 przestaną być
„zabite” przypadkiem (zob. tabela) i okażą się mutantami równoważnymi, co jest w porządku.

### W2 (ważne, proces): `test_allowlist_matches_panel` wymaga `apps/web/lib/quant.ts` z #621

**Scenariusz.** Na `origin/main` (`6c189779`) pliku `apps/web/lib/quant.ts` nie ma; test robi
`QUANT_TS.read_text()` i na CI tej gałęzi skończy się `FileNotFoundError`, dopóki #621 nie
zostanie scalony. Bez tego testu trzy mutacje list są niewykrywalne (M11 przeżywa, M14
i M17 są równoważne), więc test jest potrzebny, a nie do pominięcia.

**Poprawka.** Scalić po #621 (albo #621 po rebase zawiera tę zmianę). Nie zamieniać na
`pytest.skip` przy braku pliku: cichy skip ukryłby rozjazd list, czyli dokładnie to, przed czym
test chroni. Jeśli kolejność musi być odwrotna, lepiej jawny `xfail(strict=True)` z odnośnikiem
do #621 i wpisem w `docs/stan-pracy.md`.

### D1 (drobne): `mean_reversion` podaje liczby, z których szansa wynika jednym wzorem

**Scenariusz.** `mean_reversion` (nie jest punktem odniesienia, więc trafia do `dowody`) przy
`active = True` ma `p_up = Φ(expected_log_return_24h / sd_log_24h)` (`agents.py:725–729`), a oba
klucze są na liście dozwolonych. Przykład: `0.002 / 0.03` → Φ(0,067) ≈ 52,7%.
`shown_facts({"expected_log_return_24h": 0.002, "sd_log_24h": 0.03}, "mean_reversion")`
zwraca oba. Model nie może jednak tej liczby napisać: walidator przepuszcza tylko liczby
obecne w danych (z ×100 dla ułamków), a `chance_problems` odrzuca „szansa/prawdopodobieństwo/
pewność X%” z przedziału (40%; 60%). Podobnie `trend`: `coef_*` i cechy są jawne, ale logit
wymaga ukrytych `intercept`, `mean`, `scale`, więc nie da się go odtworzyć dokładnie.
Recenzja panelu (E12-2, D1) uznała to samo za dopuszczalne dla quanta.

**Poprawka.** Bez zmiany kodu, ale jedno zdanie w docstringu `facts_policy.py` (i w stanie
rozmowy), że lista dozwolonych nie ukrywa parametrów i rozkładów, z których szansę da się
policzyć, bo obronę przed zacytowaniem wyliczonej liczby daje walidator liczb. Jeśli
właściciel woli ostrzej: `expected_log_return_24h` i `sd_log_24h` jako para w `CHANCE_FACTS`
z rodzajem „z-score” (ukryta bez `proven` i przewagi), zmiana po obu stronach (panel i model).

### D2 (drobne): tekst przechodzi bez względu na klucz i może nieść liczbę całkowitą

**Scenariusz.** `_plain_value_ok` dla `str` nie sprawdza `fact_allowed(key)`;
`_NUMBER_IN_TEXT` łapie tylko liczbę dziesiętną i procent. `{"label": "p53", "x": "szansa_53",
"y": "up-52-pct"}` przechodzi w całości. Dziś teksty pochodzą wyłącznie z kodu agentów
(`method`, `mode`, `bucket`, `overheat`, `regime`, `support_kind`, skróty hashy), więc to nie
jest droga ataku, ale nowy agent z tekstem w rodzaju `"hit_53"` przeszedłby bez decyzji, a to
przeczy zasadzie „nowy klucz wymaga decyzji tutaj i w panelu”. Walidator i tak nie pozwoli
napisać „szansa 53%”, ale „53 z 100” już tak, jeśli 53 i 100 są w danych.

**Poprawka.** Osobna mała lista dozwolonych kluczy tekstowych (`method`, `mode`, `bucket`,
`overheat`, `regime`, `support_kind`, `resistance_kind`, `model`, `commit`, `artifact_id`, …)
albo co najmniej odrzucenie tekstu z dowolną cyfrą dla kluczy spoza tej listy.

### D3 (drobne): martwy kod i brak pozytywnego przypadku pary oporu

- `narrator.up_share` nie ma już wywołań w kodzie produkcyjnym (tylko w teście
  `test_up_counts_hidden_near_half`); `shap_*` w `FACTS_ALLOWED` i `shap_dir_base`
  w `CHANCE_FACTS` są w narratorze nieosiągalne (prefiks `shap_` jest odrzucany wcześniej),
  służą tylko zgodności z panelem. Warto to napisać w komentarzu, żeby nikt nie uznał ich za
  działającą ochronę modelu.
- Para `resistance_rejections`/`resistance_touches` nie ma przypadku z przewagą (M11 przeżywa
  bez testu panelu). Mutacja jest bezpieczna (ukrywa więcej), ale przypadek `proven=True`,
  np. 1 odrzucenie z 9 dotknięć, domknąłby to.
- Przy `proven=True` para przechodzi już od próby 1 (`1/1` → 2/3 ≈ 67%). Dziś nieosiągalne
  (`DIRECTION_PROVEN` pusty); przy pierwszym agencie z przewagą warto rozważyć minimalną próbę.
- `p_same_direction` pokazane (gdy `proven` i przewaga) nie jest w `CHANCE_FRACTION_KEYS`
  walidatora, więc model nie może go nazwać „szansą 70%” (odrzuci to `chance_problems` jako
  „spoza pól szansy”). To bezpieczne, tylko do zapamiętania przy pierwszym agencie z przewagą.

## Inne drogi danych do modelu (sprawdzone, bez ustaleń)

| Droga                                                            | Wynik                                                                                                                                 |
| ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `narrator.build_data` → `fakty`                                  | przez `shown_facts`                                                                                                                   |
| `narrator._shap` (sekcja `wyjaśnienie_modelu_ml`)                | tylko top 5 `cecha`/`wkład`/`wartość_cechy` dla `ml_forecaster`; bez `shap_dir_base` i `shap_dir_rest`, więc logitu nie da się złożyć |
| `build_data`: `szansa_wzrostu_proc` agenta i oceny, `komunikaty` | bez zmian, warunek `DIRECTION_PROVEN` + `edge_shown` / strona oceny; komunikaty tylko zgodne z szablonami                             |
| czat `ocena_aktywa`                                              | ten sam `build_data`                                                                                                                  |
| czat `przeglad_rynku`                                            | szansa tylko przy `edge_shown` i kierunku                                                                                             |
| czat `metryki_agenta`                                            | Brier, log loss, ECE, pokrycie; bez trafności i bez `p_up`                                                                            |
| generator strategii                                              | nie dostaje danych agentów                                                                                                            |
| punkty odniesienia (`baseline_*`)                                | wykluczone z `dowody` przez `BASELINES`                                                                                               |
| `ml_forecaster_4h`, `_7d`                                        | fakty `shap_*` odrzucane prefiksem; SHAP tylko dla `ml_forecaster`                                                                    |
| `brain/news_model`                                               | korzysta z bramki LLM, ale bez faktów agentów                                                                                         |

## Przypadki brzegowe `shown_facts` (sprawdzone skryptem)

| Wejście                                                          | Wynik                                           |
| ---------------------------------------------------------------- | ----------------------------------------------- |
| `bucket_up=True, bucket_n=100`, `proven`                         | ukryte (`bool` nie jest licznikiem)             |
| `bucket_up=0, bucket_n=0`                                        | ukryte (próba ≤ 0)                              |
| `bucket_up="52"` albo `bucket_n="100"`                           | ukryte                                          |
| `bucket_up=120, bucket_n=100`                                    | ukryte (test)                                   |
| `10**30` / `10**31`, `proven`                                    | pokazane (przewaga w dół, poprawnie)            |
| `logit=nan`, `p_same_direction=1.5`                              | ukryte                                          |
| `logit=-1e308`, `proven`                                         | pokazane (poprawnie; test się wykłada, W1)      |
| `n_up` i `n_windows` u `historical` albo u agenta spoza rejestru | `n_windows` zostaje (liczebność), `n_up` ukryte |
| `P_UP`, `pUp`                                                    | ukryte (spoza listy)                            |
| `"laplace\n"`                                                    | **przechodzi** (W1)                             |

## Mutacje

Każda mutacja na kopii pliku, potem przywrócenie z kopii zapasowej; polecenie
`uv run pytest tests/llm/test_llm_facts_policy.py tests/llm/test_llm_owner_threshold.py -q -p no:cacheprovider -x`
(z `apps/web/lib/quant.ts` z `pr621` skopiowanym na czas testów). Kolumna „bez testu panelu”:
ten sam przebieg z `-k 'not test_allowlist_matches_panel'`, żeby zobaczyć, co łapią testy
zachowania.

| #   | Mutacja                                  | Wynik  | Bez testu panelu (który test)                                                                                  |
| --- | ---------------------------------------- | ------ | -------------------------------------------------------------------------------------------------------------- |
| M1  | para: bez `proven`                       | zabita |                                                                                                                |
| M2  | para: bez `edge_shown`                   | zabita |                                                                                                                |
| M3  | szansa w faktach: bez `proven`           | zabita |                                                                                                                |
| M4  | szansa w faktach: bez `edge_shown`       | zabita |                                                                                                                |
| M5  | bez `_NUMBER_IN_TEXT`                    | zabita |                                                                                                                |
| M6  | bez `_IDENT`                             | zabita |                                                                                                                |
| M7  | `FREQ_PAIRS` bez `derivatives`           | zabita | zabita (`test_pairs_and_chances…`)                                                                             |
| M8  | `FREQ_PAIRS` bez `historical`            | zabita | zabita (`test_up_counts_hidden_near_half`)                                                                     |
| M9  | `FREQ_PAIRS` bez `baseline_freq`         | zabita | zabita (`test_up_counts_hidden_near_half`)                                                                     |
| M10 | `FREQ_PAIRS` bez `baseline_persistence`  | zabita | zabita (`test_reported_leaks…`)                                                                                |
| M11 | `FREQ_PAIRS` `levels` bez pary oporu     | zabita | **przeżyła** (bezpieczna: ukrywa więcej; D3)                                                                   |
| M12 | `CHANCE_FACTS` bez `logit`               | zabita | zabita                                                                                                         |
| M13 | `CHANCE_FACTS` bez `p_same_direction`    | zabita | zabita                                                                                                         |
| M14 | `CHANCE_FACTS` bez `shap_dir_base`       | zabita | „zabita” tylko przez losowy `OverflowError` (W1); mutant równoważny w narratorze                               |
| M15 | `not 0 <= num <= den` → `num < 0`        | zabita |                                                                                                                |
| M16 | bez `den <= 0`                           | zabita |                                                                                                                |
| M17 | `any` → `all` we wzorach SHAP            | zabita | „zabita” tylko przez losowy `OverflowError` (W1); mutant równoważny w narratorze                               |
| M18 | `fact_allowed` zawsze `True`             | zabita |                                                                                                                |
| M19 | bez reguły `"p_up" in key`               | zabita |                                                                                                                |
| M20 | bez prefiksów `prob_`, `p_up_state_`     | zabita |                                                                                                                |
| M21 | bez prefiksu `shap_` w `_shown`          | zabita |                                                                                                                |
| M22 | `_chance` bez `isfinite`                 | zabita |                                                                                                                |
| M23 | `_chance` bez zakresu [0, 1]             | zabita |                                                                                                                |
| M24 | `_count`: `bool` jako liczba             | zabita |                                                                                                                |
| M25 | `_count`: `float` dozwolony              | zabita |                                                                                                                |
| M26 | `_plain_value_ok`: `bool` jako liczba    | zabita |                                                                                                                |
| M27 | `shown_facts`: `proven` domyślnie `True` | zabita |                                                                                                                |
| M28 | narrator: `proven=True` na sztywno       | zabita |                                                                                                                |
| M29 | narrator: `_plain_facts` bez filtra      | zabita |                                                                                                                |
| M30 | `shown_facts`: NaN przepuszczony         | zabita |                                                                                                                |
| M31 | `FACTS_ALLOWED` + nowy klucz `hit_rate`  | zabita | „zabita” przez losowy przypadek `'a\n'` (W1); poza testem panelu nic nie pilnuje listy przed dopisaniem klucza |
| M32 | logit traktowany jak szansa              | zabita |                                                                                                                |
| M33 | kolejność: para pominięta                | zabita |                                                                                                                |

Wynik: 33/33 zabite z testem panelu; bez niego 30 zabitych deterministycznie, M11 przeżywa
(bezpiecznie), a M14, M17 i M31 „giną” tylko dzięki losowym błędom testu właściwości. Po
`git diff --stat` i `git status` zestaw zmienionych plików jest taki sam jak na starcie
(`narrator.py`, `test_llm_owner_threshold.py` zmienione; `facts_policy.py`,
`test_llm_facts_policy.py` nowe; tymczasowy `apps/web/lib/quant.ts` usunięty); pliki
poprawki porównane bajt w bajt z kopią zapasową.

## Testy

- `tests/llm/test_llm_facts_policy.py tests/llm/test_llm_owner_threshold.py` (z `quant.ts`
  z #621): 31 passed przy pierwszym przebiegu; przy innych ziarnach Hypothesis test
  właściwości pada (W1).
- `uv run pytest tests/llm -q -p no:cacheprovider -m "not db" -n 8`: **1 failed, 3272 passed**
  (152,99 s); jedyny błąd to `test_property_every_number_is_allowed_or_edge`, przypadek
  `facts={'adx_14': 'a\n'}` (W1).

## Werdykt

Do scalenia po poprawce W1 (trzy małe zmiany) i w kolejności z W2 (po #621). D1–D3 można
zapisać jako decyzje albo zgłoszenia `tech-debt`; żadne z nich nie pozwala dziś modelowi
zacytować szansy w okolicy 50%.

## Odpowiedź autora (02.01.2027)

Decyzje asystenta, zgoda ogólna właściciela 16.12.2026.

- **W1 naprawione:** `_IDENT.fullmatch` w `facts_policy._plain_value_ok` (tekst z końcowym `\n`
  już nie przechodzi; przypadek `"laplace\n"` w `test_unknown_numbers_and_numeric_texts_hidden`),
  stabilna sigmoida w teście właściwości, `derandomize=True, database=None`. Pełny przebieg
  `tests/llm`: 3273 zielone (z `quant.ts` z #621 skopiowanym na czas testu).
- **W2:** bez `skip` i bez `xfail`: PR scalam dopiero po #621, a do tego czasu test zgodności
  pada w CI z jasnym powodem (brak `apps/web/lib/quant.ts`).
- **D1 (rozkład Mean Reversion):** zostaje jak w panelu (decyzja pkt 19 (e) w
  `docs/produkt/stan/07.md`): szansę z `expected_log_return_24h` i `sd_log_24h` da się policzyć
  tylko rachunkiem, a walidator przepuszcza wyłącznie liczby z danych i odrzuca „szansa X%”
  z przedziału (40%; 60%). Ta sama klasa co kwantyle kontraktu.
- **D2 (liczba całkowita w tekście):** reguła tekstów zostaje taka jak w panelu (bez liczby
  dziesiętnej i procentu); wszystkie dzisiejsze teksty faktów pochodzą z kodu agentów
  (identyfikatory metod, trybów, modeli). Lista dozwolonych kluczy tekstowych, gdyby agent
  zaczął emitować tekst z danych zewnętrznych, jest w sprawach do wspólnej decyzji z 07.
- **D3:** `up_share` zostaje (test i czytelność audytu S26); wpisy SHAP w liście są dla zgodności
  z panelem i są nieosiągalne w narratorze z powodu osobnej sekcji SHAP; para oporu z przewagą
  i próg próby dla agenta z przewagą: dziś `DIRECTION_PROVEN` jest pusty, więc bez skutku;
  przy pierwszym agencie z przewagą wraca do decyzji razem z panelem.
