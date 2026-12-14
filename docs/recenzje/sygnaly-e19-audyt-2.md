# Niezależny audyt ścieżki sygnałów E19 (S0–S7), 14.12.2026

Recenzent: osobny agent, tylko odczyt. Gałąź `claude/E19-S7-przewaga` (`75d41a0` = `main` + PR #332)
plus niezatwierdzone zmiany w `ci.yml` i `gates/G19*.yaml`. Uruchomione: `uv run pytest tests/signals`
(74 passed), `tests/api/test_api_signals.py`, `test_api_future.py`, `tests/alerts` (15 passed),
Vitest `lib/sygnaly.test.ts`, `components/PlanTransakcji.test.tsx` (10 passed), dwa małe skrypty
sprawdzające (symulacja dotknięcia poziomu, polityka `simulate` z S7 wobec `policy_mask`).

Waga: **B** blokujące cel właściciela, **W** ważne, **D** drobne. Status: CONFIRMED (sprawdzone
w kodzie i/lub skryptem/testem) albo PLAUSIBLE.

## Wniosek ogólny

Rdzeń jest szczelny: żaden sygnał z pewnością < 0,60 albo z wynikiem ≤ 0 nie może powstać ani
trafić do API (obiekt `Plan`, `make_plan`, `PostgresSignalStore.insert`, CHECK w bazie, schemat),
typy wyłączone nie dają kandydatów, etykieta, rozliczenie, strażnik i walk-forward nie zaglądają
w przyszłość, liczby raportu S7 zgadzają się z JSON-ami. Problem leży w **tym, co strona pokazuje
obok „Brak sygnału”**: tabela typów na `/sygnaly` pokazuje liczby ze starego przebiegu S0 liczone
inną metodą niż opisana, z fałszywym podpisem i bez informacji, że są statystycznie bez wartości
(B1, W1). Do tego kalkulator stopu zaniża szansę wybicia (W2), a liczby analogii pokazują ukrytą
szansę ~50% (W3).

---

## Ustalenia

### B1. Tabela „Typy sygnałów i strażnik przewagi” pokazuje liczby S0 policzone inaczej, niż mówi podpis (CONFIRMED)

**Gdzie:** `services/platform/src/goatcash/signals/config/types.json:2-3` (`"source": "docs/praca/raport-sygnaly.md (ceny.json, …)"`),
`apps/web/app/sygnaly/page.tsx:74-78` (podpis), `services/platform/src/goatcash/http_api/signals.py:47-52`
(`NO_EDGE`), `ml/sygnaly/eksperyment.py:38,236` (S0), `docs/praca/raport-sygnaly.md` sekcja 2 i
„Uzupełnienie po audycie”.

**Co jest źle (odpowiedź na pytania właściciela 1 i 3):**

1. **Źródło liczb.** `walk_forward` w `types.json` to dosłownie `docs/praca/raport-sygnaly/ceny.json`
   (np. H24_k1 short: n 13, hit 0,846154, mean_net 0,02132935, 3 z 4; H24_k1 long: 158, 0,3418,
   +0,0055; H12_k0.5 long: 302, 0,4338). Sprawdzone porównaniem plików. To przebieg
   `ml/sygnaly/eksperyment.py` z S0: **każdy kandydat co 4 h z pewnością ≥ 0,60, z nakładaniem
   transakcji**, a nie polityka z produkcji (jedna transakcja na parę, najwyżej 3 naraz;
   `report.policy_mask`). Sam raport S0 pisze, że te liczby „zawyżają liczbę sygnałów i miesięcy”,
   a decyzja S20 wymaga, żeby raport walk-forward liczył polityką z produkcji. `types.json` nigdy
   nie został przeliczony `python -m goatcash.signals report` (który ma `policy_mask`).
2. **Niestabilne i z innego modelu.** Raport S0 podaje, że pierwszy przebieg tego samego
   eksperymentu (inne ziarno) dał dla H24_k1 short **23 sygnały i 39% trafności** zamiast 13 i 85%.
   Nowszy i dłuższy eksperyment S7 (4 lata, polityka z produkcji) dla H24_k1 short nie ma ani
   jednego progu z ≥ 30 sygnałami (`bazowy.json`, `chronos.json`: best = brak). Strona pokazuje
   więc stary, przypadkowy ogon, a nie najlepszą wiedzę projektu.
3. **Podpis nieprawdziwy.** „Historia: wynik testu na danych od 2023 r. przy pewności co najmniej
   60% (poza próbą, po kosztach)”: dane są od 2023, ale **wynik poza próbą jest od 2024-01-01**
   (`FIRST_FOLD`) do 2026-12-04; „sygnałów” to kandydaci z nakładaniem, nie sygnały, jakie wydałby
   silnik; „miesiące” to 30-dniowe przedziały od epoki Unix, nie miesiące kalendarzowe (D3).
   „Po kosztach” i „poza próbą” są prawdziwe. Ten sam błąd „od 2023 r.” jest w powodzie `NO_EDGE`
   z API, pokazywanym na karcie planu każdej waluty.
4. Nic w `catalog.parse` nie wiąże `walk_forward` z raportem z polityką produkcji: liczby można
   wkleić z dowolnego przebiegu (tak się stało), a test sprawdza tylko zgodność statusu.

**Scenariusz:** użytkownik wchodzi na `/sygnaly` → widzi „H24_k1 sprzedaż: 13 sygnałów, trafność
85%, ▲2,2%, 3 z 4 miesięcy” z podpisem „wynik testu … poza próbą” → wnioskuje, że ten typ działa
w 85% przypadków. W rzeczywistości to 13 nakładających się kandydatów z jednego przebiegu, który przy
innym ziarnie dał 39%, a model obiecywał przy nich średnio 95% (czyli nawet te 85% to przeszacowanie
o 10 pp).

**Poprawka:** (a) przeliczyć `types.json` przez `python -m goatcash.signals report` (polityka
produkcji) albo wziąć wynik S7 dla tych samych typów, zapisać pełny JSON w repo i dodać test, że
`types.json.walk_forward` = liczby z tego JSON-a (z `source` wskazującym plik i commit); (b) podpis
liczony z danych: „wynik poza próbą od <data pierwszego foldu> do <data końca>, polityka jak na żywo
(1 transakcja na parę, najwyżej 3 naraz), koszty 0,3%”, okres w API (`walk_forward_from/to`), nie
na sztywno w tekście; (c) w `NO_EDGE` usunąć „od 2023 r.” albo podać okres z danych; (d) do czasu
przeliczenia ukryć kolumny historii i zostawić „wyłączony: brak przewagi w teście poza próbą (raport
S0, S7)”.

### W1. Trafność, wynik i miesiące pokazywane przy n < 30, bez przedziału i bez powodu wyłączenia (CONFIRMED)

**Gdzie:** `apps/web/app/sygnaly/page.tsx:97-109` (kolumny historii i „Na żywo”),
`page.tsx:245-250` (opis warunków), `components/PlanTransakcji.tsx:53-61`.

**Co jest źle (pytanie właściciela 2):** strażnik (S8, S20) uznaje wynik za ważny dopiero od 30
sygnałów i 6 miesięcy, a strona pokazuje „85%” przy 13, „33%” przy 6 (H72_k1.25 short) i na żywo
„2, trafność 50%” bez zastrzeżeń. Przy n = 13 95-procentowy przedział Wilsona dla 11/13 to ok.
58–96%, czyli liczba nic nie mówi. Opis nad tabelą wymienia tylko trafność ≥ 60%, zysk i ≥ 60%
miesięcy na plusie, a pomija n ≥ 30, ≥ 6 miesięcy i warunek „trafność ≥ średnia pewność − 5 pp”;
H24_k1 short spełnia wszystkie wymienione warunki (85%, ▲2,2%, 75% miesięcy) i ma status
„wyłączony (brak przewagi)”, co wygląda na sprzeczność albo fałsz. Prawdziwe powody: 13 < 30,
4 < 6 miesięcy i 85% < 95% − 5 pp (przeszacowana pewność).

**Scenariusz:** typ z n = 13 i 85% → użytkownik czyta „działa, ale aplikacja go wyłączyła” zamiast
„za mało danych, a model był zbyt pewny siebie”.

**Poprawka:** API zwraca powody wyłączenia ze strażnika (lista: `n<30`, `miesiące<6`,
`trafność<60%`, `trafność<pewność−5pp`, `wynik≤0`, `miesiące na plusie<60%`) i średnią pewność
`mean_p`; strona: przy n < 30 zamiast procentów „za mało sygnałów (13 z wymaganych 30)”, przy
n ≥ 30 trafność z przedziałem (np. „61% (52–70%)”) i obok „model obiecywał 66%”; „Na żywo”
analogicznie (liczba sygnałów, bez procentu do 30). Opis warunków pełny (wszystkie progi S8/S20).

### W2. Kalkulator stopu i „szansa dotknięcia” zaniżają szansę wybicia; stożek nie był sprawdzony na danych (CONFIRMED / część PLAUSIBLE)

**Gdzie:** `services/platform/src/goatcash/signals/_impl/paths.py:85-95`,
`apps/web/components/WykresPrzyszlosci.tsx:127-160`, `tests/signals/test_signals_paths.py:58-69`.

**Co jest źle:** symulacja losuje tylko zwroty zamknięć 1 h i liczy dotknięcie z minimum/maksimum
zamknięć godzinowych. Stop na giełdzie wybija knot (low/high świecy), więc prawdziwa szansa jest
wyższa. Sprawdzone skryptem (ruch Browna, 24 h, 60 podkroków na godzinę vs zamknięcia 1 h):
σ_1h = 0,8%, stop 2%: **52,8% vs 59,5%**; stop 3%: 37,6% vs 43,0%; σ_1h = 0,4%, stop 1%: 52,5%
vs 59,1%. Zaniżenie 4–7 pkt proc. (10–20% względnie), na prawdziwych świecach z grubymi ogonami
pewnie więcej. Test referencyjny sam to przyznaje („dyskretne kroki dają trochę mniej”) i dopuszcza
wynik do 40% poniżej wzoru. Tekst dla użytkownika: „sam zwykły ruch ceny dotknie stopu … z szansą
około X%” bez tego zastrzeżenia. Dodatkowo (PLAUSIBLE): pokrycie stożka (5–95%) i szanse dotknięcia
nie zostały sprawdzone walk-forwardem na danych; raport S0 uzasadnia S3 „skalibrowaną zmiennością
(pokrycie 89–90%)”, ale to pomiar agenta Ryzyko (GARCH) i fuzji, nie tej symulacji EWMA + bootstrap.

**Scenariusz:** użytkownik ustawia stop 2% na alt-coinie o σ_1h 0,8%; kalkulator mówi „około 53%”,
realnie ok. 60% lub więcej → stawia stop za blisko.

**Poprawka:** losować trójki (zwrot zamknięcia, low/prev close, high/prev close) z tych samych
godzin i liczyć dotknięcie z low/high (albo korekta mostu Browna / Broadie–Glasserman
`bariera·e^{∓0,5826·σ}`); dodać test walk-forward pokrycia stożka i trafności szans dotknięcia na
świecach staging (tabela w `metody.md`) i podać jego wynik pod wykresem.

### W3. Liczby analogii i częstości pokazują szansę ~50%, którą S21 ukrywa (CONFIRMED)

**Gdzie:** `apps/web/lib/scenariusze.ts` (`analogie`), `apps/web/components/PerspektywaCeny.tsx:132-149`,
`apps/web/lib/fakty.ts:41-42,49` („Liczba podobnych sytuacji”, „W tym zakończonych wzrostem po
24 h”, „Liczba okien 24 h”), `services/platform/src/goatcash/llm/_impl/narrator.py:212-236`
(`_plain_facts` przepuszcza `n_up`, `k`, `n_windows`), źródło: `agents/_impl/agents.py:461-477`
(Historyczny: `p_up = (n_up+1)/(k+2)`) i `506-510` (częstość: `(n_up+1)/(n+2)`).

**Co jest źle:** S21 i ADR-0011 pkt 2 ukrywają szansę agenta poniżej 60% i „częstość wzrostów” jako
szansę, ale te same liczby idą do panelu i modelu językowego jako liczniki. Karta „Co może się stać
w 24 h”: „20 najbardziej podobnych sytuacji: po 24 h wzrost w 11, spadek w 9” (= 55%), a
„Dlaczego?” agenta Częstość: „Liczba okien 24 h: 26 000, W tym zakończonych wzrostem: 13 200”
(= 50,8%). Walidator LLM (`chance_problems`) sprawdza procent przy słowie „szansa”, więc zdanie
„11 z 20 podobnych sytuacji skończyło się wzrostem” przejdzie.

**Scenariusz:** agent Historyczny ma p_up 0,54 → lina i karta agenta piszą „brak przewagi”, a pod
spodem „wzrost w 11, spadek w 9” → użytkownik widzi rzut monetą w innej formie.

**Poprawka:** jedna reguła `edge_shown` także dla `n_up/k` i `n_up/n_windows`: poniżej progu
„podobne sytuacje kończyły się podobnie często wzrostem i spadkiem (brak przewagi)” bez liczników;
`_plain_facts` pomija `n_up` przy `edge_shown(p_up)=False`; test panelu i LLM.

### W4. S7: `simulate` nie wybiera sygnałów według pewności, choć raport mówi „polityka z produkcji” (CONFIRMED)

**Gdzie:** `ml/sygnaly/eksperyment_s7.py:469-485`; porównanie: `signals/_impl/report.py:239-257`
(`policy_mask`) i `plan.select` (pierwszeństwo wyższej pewności).

**Co jest źle:** kolejność to `argsort(as_of, stable)`, czyli przy kilku kandydatach w tej samej
godzinie wygrywają pary alfabetycznie (AAVE, ADA, APT …), nie najwyższa pewność. Sprawdzone
skryptem: 4 pary w tej samej chwili, p = 0,61/0,62/0,63/0,95 → S7 bierze trzy pierwsze alfabetycznie
i odrzuca 0,95; `policy_mask` bierze 0,95, 0,63, 0,62. Test `test_simulate_production_policy` nie ma
remisu w czasie, więc tego nie łapie.

**Wpływ:** przy progach 0,6–0,75 kandydaci skupiają się w godzinach ruchów całego rynku, więc
liczby z tabeli S7 dla zdarzeń i barier nie są polityką z produkcji. Zmiana raczej nie odwróci
wniosku (wyniki daleko od strażnika), ale raport twierdzi coś, czego kod nie robi.

**Poprawka:** sortowanie `(as_of, −p)` jak `policy_mask` (najlepiej wspólna funkcja), test z remisem,
ponowne uruchomienie i aktualizacja JSON-ów i tabeli.

### W5. Niezatwierdzona zmiana CI: G19a i G19c w macierzy także na macOS bez Dockera (CONFIRMED w kodzie, nie uruchomione w CI)

**Gdzie:** `.github/workflows/ci.yml:316-337` (diff roboczy), `gates/G19a.yaml` (check `db`),
`gates/G19c.yaml` (`derivatives`, `alerts`), `scripts/ci/zmiany.sh:37` (`["ubuntu-latest","macos-15"]`).

**Co jest źle:** `signals-db-test`, `derivatives-test` (`-m "db or not db"`) i `alerts-test` używają
`testcontainers` (`PostgresContainer`, bez pomijania przy braku Dockera). Inne bramki z takimi testami
mają `skip_on_ci_os: [macOS]` z `reason` (np. `gates/G2.yaml:17`); G19a i G19c nie mają. Na `main`
(macierz z macOS) joby `8 bramka G19a (macos-15)` i `G19c (macos-15)` będą czerwone, więc `ci-ok`
padnie i dowód `G19<faza>.passed.json` nie powstanie.

**Poprawka:** rozdzielić w `G19a.yaml` i `G19c.yaml` checki Postgresowe i dodać im
`skip_on_ci_os: [macOS]` + `reason` (jak G2); przed scaleniem przebieg CI z `macos-15`.

### D1. Statusy w roadmapie i `testy.md` nieaktualne po scaleniu #317 (CONFIRMED)

`docs/dokumentacja/roadmapa.md:168-173` (S1–S6 „⏳ zrobione lokalnie … ⚠️ CI”), karta E19
„Stan 13.12.2026 po S1–S5 (lokalnie, przed CI)”, `testy.md` 3b „Stan 13.12.2026”; tymczasem
`stan-pracy.md` mówi, że #317 jest scalony i wdrożony 14.12. ⚠️ dla G19a–c jest poprawne (brak
`docs/gates/G19*.md` i `.passed.json`), ale opis „lokalnie, czeka na CI” już nie. Poprawka: „scalone
w #317 (`b8bd691`), wdrożone; ⚠️ dowód bramki po G19 w macierzy CI”.

### D2. Strona główna zestawia średni wynik jednego sygnału z całkowitym wynikiem „kup i trzymaj BTC” (CONFIRMED, dziś niewidoczne)

`apps/web/app/page.tsx:228-233`: „Średni wynik jednego sygnału po kosztach: +0,4% (30 rozliczonych);
kup i trzymaj BTC od pierwszego rozliczonego sygnału: +18%”. Różne jednostki (średnia na transakcję
vs suma za okres) obok siebie sugerują porównanie. ADR-0011 pkt 6 mówi o „wyniku gdybyś wykonywał
każdy sygnał” obok „kup i trzymaj”. Poprawka: krzywa kapitału z Ledgera przy stałym ryzyku na
transakcję (bez nakładania, jak polityka) albo usunąć porównanie z BTC.

### D3. „Miesiące” to 30-dniowe przedziały od epoki Unix (CONFIRMED)

`signals/_impl/report.py:46,280`, `ml/sygnaly/eksperyment.py:236`, `eksperyment_s7.py:494`.
Kryterium „≥ 6 miesięcy, ≥ 60% na plusie” i kolumna „Miesiące z zyskiem” liczą przedziały
`as_of // (30·doba)`, które nie pokrywają się z miesiącami kalendarzowymi. Wpływ mały, ale tekst
mówi „miesiące”. Poprawka: grupowanie po miesiącu kalendarzowym UTC albo podpis „okresy 30-dniowe”.

### D4. Błędna etykieta CVaR w „Dlaczego?” (CONFIRMED)

`apps/web/lib/fakty.ts:32`: `cvar_95: ["CStrata w złym dniu, raz na 20 dni (VaR 95%)", …]`:
literówka i zła miara (CVaR opisany jako VaR). Użytkownik widzi dwa wiersze „VaR 95%” z różnymi
liczbami. Poprawka: „Średnia strata w 1 z 20 najgorszych dni (CVaR 95%)”.

### D5. Predyktor sygnałów na jednym połączeniu bez ponownego łączenia (PLAUSIBLE, dziś uśpione)

`services/platform/src/goatcash/agents/__main__.py:185-187` (`PostgresRefSource(_connect(url))`),
`features/_impl/pgstore.py:73-75`. Po restarcie Postgresa (`Ledger` ma `_Connection` z ponowieniem,
predyktor nie) każdy krok rzuca wyjątek w `candidates`, rozliczenia działają, nowe sygnały nie
powstają aż do restartu workera; log tylko w `logging.exception`. Dziś bez wpływu (brak włączonych
typów). Poprawka: źródło świec przez `_Connection` (jak `PostgresSignalStore`) i metryka „krok
sygnałów bez kandydatów z powodu błędu”.

### D6. `market_from_closes` liczy σ przez luki w świecach (PLAUSIBLE)

`signals/_impl/job.py:61-71`: ostatnie 169 zamknięć bez sprawdzenia ciągłości, podczas gdy etykieta
i trening liczą σ tylko na ciągłych odcinkach (`segmented_label`). Luka kilku godzin w ostatnim
tygodniu = zwrot wielogodzinny jako jedna godzina → σ zawyżona → bariery i EV inne niż w treningu.
Cechy `fs-1p` przy luce zwykle odpadną (próg 90%), ale nie musi tak być dla starej luki. Poprawka:
`ts` z `view.bars` i odrzucenie pary przy luce w oknie σ.

### D7. Powiadomienia: brak etykiety „testowy”, możliwy brak komunikatu o wejściu (CONFIRMED)

`alerts/_impl/notify.py:69-77`: treść nowego sygnału nie mówi, że typ jest `testowy`
(ADR-0011 pkt 4: „testowy: jeszcze bez potwierdzenia na żywo”). Po przerwie workera rozliczenie
może przejść `active → closed_*` w jednym kroku, więc zdarzenie `open` („wejście po …”) nigdy nie
powstaje. Poprawka: dopisek o statusie typu; przy zamknięciu bez wcześniejszego `open` dołączyć cenę
i chwilę wejścia do treści zamknięcia.

### D8. Rozliczenie stopu po cenie stopu także przy luce przez stop (CONFIRMED, rzadkie)

`signals/_impl/settle.py:63-72` i `barriers.label`: wyjście zawsze po `p.stop`, także gdy świeca
otwiera się za stopem; realnie wyjście po otwarciu (gorzej). Na rynku 24/7 i świecach 1 h rzadkie,
ale zawyża wynik Ledgera i etykiety. Poprawka: `min(open, stop)` dla long, `max(open, stop)` dla
short przy otwarciu za stopem (w etykiecie i rozliczeniu jednakowo).

### D9. S7 carry: wynik na nominał jednej nogi (PLAUSIBLE, istotne dla decyzji o carry)

`ml/sygnaly/eksperyment_s7.py:359-390`: `net` = funding + zmiana premii − 4 × 0,15% na nominał
jednej nogi, a kapitał to spot + depozyt kontraktu (ok. 2× nominał bez dźwigni). „+0,27% na
transakcję” dla carry 30 dni to ok. połowa tego na zaangażowanym kapitale. Raport (pkt 4.3)
przedstawia carry jako najlepszy trop; przy decyzji właściciela trzeba podawać wynik na kapitał.

---

## Pytanie 4 właściciela: pozostałe teksty i liczby na `/sygnaly`, karcie planu i wykresach

| Miejsce                       | Tekst / liczba                                                       | Źródło                                                 | Ocena                                                         |
| ----------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------- |
| `/sygnaly` lead               | „żaden typ … nie ma potwierdzonej przewagi, więc aplikacja milczy”   | `enabled_types` z API                                  | prawda                                                        |
| `/sygnaly`                    | „Następne sprawdzenie: …”                                            | `next_check` (+5 min po pełnej godzinie, jak worker)   | prawda                                                        |
| `/sygnaly`                    | `note` = `NO_EDGE` „W teście na danych od 2023 r. …”                 | stała w `http_api/signals.py`                          | fałszywy okres (B1)                                           |
| `/sygnaly` „Dziennik i wynik” | „Jeszcze żaden sygnał nie został rozliczony”                         | `settled` z Ledgera                                    | prawda                                                        |
| `/sygnaly` tabela typów       | Historia: n, trafność, wynik, miesiące                               | `types.json` = S0 `ceny.json`                          | B1, W1, D3                                                    |
| `/sygnaly` tabela typów       | „Na żywo: brak”                                                      | Ledger                                                 | prawda; przy małym n W1                                       |
| `/sygnaly` opis strażnika     | warunki działania typu                                               | stała w `page.tsx`                                     | niepełny (W1)                                                 |
| `/sygnaly` „Wynik”            | `exp(mean_net)−1`                                                    | API                                                    | poprawne przeliczenie (▲2,2% = e^0,0213−1)                    |
| Karta planu (brak)            | „Brak sygnału dla X” + powód                                         | API                                                    | powód z błędnym okresem (B1)                                  |
| Karta planu (sygnał)          | pewność, trafność typu, kroki, ilość                                 | API, `krokiPlanu`, `wielkoscPozycji` = `position_size` | zgodne z silnikiem; zależne od B1                             |
| Wykres przyszłości            | „w 9 na 10 symulacji między q05 a q95”, „w połowie między q25 a q75” | `/future`                                              | dosłownie prawda o symulacji, brak sprawdzenia na danych (W2) |
| Wykres przyszłości            | `note` (bootstrap 30 dni, 2000 symulacji, zmienność bieżąca)         | `FUTURE_NOTE` = kod                                    | prawda                                                        |
| Kalkulator stopu              | „sam zwykły ruch ceny dotknie stopu … z szansą około X%”             | `touch` z zamknięć 1 h                                 | zaniżone (W2)                                                 |
| Strona główna                 | średni wynik sygnału vs kup i trzymaj BTC                            | Ledger, świece 1d                                      | mylące zestawienie (D2)                                       |

---

## Sprawdzone i bez uwag

- **Silnik:** `barriers.label` (σ z 168 zwrotów do świecy T włącznie, wejście na otwarciu T+1,
  obie bariery = stop, wyjście na zamknięciu T+H, `known_ms` = koniec świecy wyjścia);
  `plan.make_plan` i `Plan.__post_init__` (≥ 0,60, EV > 0, kolejność poziomów, strefa ≤ 10% drogi
  do stopu); `worst_entry` i `position_size` = panel; `select` (S9, S10); `governor.status` = S8/S20
  (30, 60%, 55%, −5 pp, 6 miesięcy, 3/5 na całkowitych); `catalog.parse` (status = strażnik, typ
  włączony wymaga modelu z SHA-256); `model.walk_forward` (embargo 24 h, kalibracja na ostatnich
  20% bez etykiet sięgających za cięcie); artefakt bez pickle; `predictor` (te same cechy co trening,
  próg 90% cech, `MarketView` odrzuca świece po `as_of`).
- **Rozliczenie:** pierwsza świeca od `as_of`, luka = czekanie, `expire` po dobie, świeca wejścia
  z otwarciem poza strefą = tylko stop, `closed_time` na świecy kończącej się w `close_by`; granice
  godzin spójne z etykietą (decyzja = pełna godzina UTC, `close_by` = as_of + H).
- **Ledger:** zapis przed faktem (≤ 1 h), idempotencja po (aktywo, kwotowanie, typ, strona, as_of),
  pewność ≥ 0,6 także w `insert`, `settled_of` bez `invalidated`.
- **Typy wyłączone:** `job.candidates` pomija typy `wyłączone` (także z rozliczeń na żywo), bez
  włączonych typów `predictor` nie powstaje; API pokazuje tylko sygnały `live` (strefa ważna albo
  otwarte przed `close_by`).
- **API:** `disclaimer` w każdej odpowiedzi czterech endpointów, `type_status` tylko
  testowy/potwierdzony, wynik dziennika = rozliczone `closed_tp/sl/time`, `first_settled_at`.
- **Panel:** każda liczba pewności sygnału pochodzi z sygnału (≥ 60%); karta oceny, lina agentów,
  karta agenta, SHAP, reżim i `prob_*` mają bramkę `szansaDoPokazania` (poza W3).
- **Alerty:** klucz `signal:<id>:<status>` (podwójne zdarzenie = jeden wiersz), przejęcie
  `FOR UPDATE SKIP LOCKED`, ponowienie tylko po błędzie przejściowym (≤ 5), nieaktualne nie wychodzą,
  token poza treścią błędu, brief raz dziennie.
- **Derywaty:** stronicowanie Bybit/OKX, zapis od ostatniej wartości bez nadpisywania, OI OKX
  z chwilą pomiaru; nie trafiają do modelu produkcyjnego (S18), więc brak ryzyka nieświeżych danych
  w sygnałach.
- **S7:** cechy point-in-time (metryki +5 min, funding od rozliczenia, DVOL i premia od zamknięcia
  świecy, Chronos z kontekstem do `as_of`), etykiety trzech barier tą samą funkcją co produkcja,
  carry: znak fundingu i premii poprawny, okno `(wejście, wyjście]` daje 21 rozliczeń na 168 h,
  ranking: wejście na otwarciu T+1, wyjście na otwarciu T+H+1, `known` = wyjście; walk-forward
  z embargiem, kalibracja i Optuna tylko na treningu, Wilson 90% jednostronnie (z = 1,2816); test
  `test_signals_s7_research.py` przechodzi. **Liczby w `raport-sygnaly-s7.md` (tabela i akapit
  Optuny) zgadzają się z `chronos.json` i `optuna.json`** (28 wariantów, wszystkie `pass: false`);
  nie znalazłem błędu, który mógłby ukryć przewagę na tyle, by typ przeszedł strażnika, ani takiego,
  który by ją sfałszował (W4 zmienia dobór, nie wniosek).

---

## Poprawki (gałąź `claude/E19-audyt-strona`, decyzja S24, 14.12.2026)

| Ustalenie | Poprawka                                                                                                                                                                                                                                                                                         | Dowód (test)                                                                                                                                                            |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1        | `types.json` z `python -m goatcash.signals report` (polityka z produkcji, miesiące kalendarzowe, luka przez stop), pełny raport w `docs/praca/raport-sygnaly/polityka/`; `period` w `types.json`, w API (`walk_forward_from/to`) i w powodzie „Brak sygnału” (`no_edge`), podpis tabeli z danych | `test_types_json_equals_production_policy_report`, `test_signals_now_lists_active_and_types_after_s0`                                                                   |
| W1        | `governor.reasons` (te same progi co `status`), API `disabled_reasons`, `walk_forward_mean_p`, `min_signals`; strona: „za mało sygnałów (8 z 30)”, „model obiecywał …”, kolumna „Dlaczego taki status”, pełny opis warunków                                                                      | `test_reasons_match_status_on_every_boundary`, Vitest „tabela typów”                                                                                                    |
| W2        | dotknięcie z knotów (`highs`, `lows`); sprawdzenie na danych `ml/sygnaly/kalibracja_przyszlosci.py` → `future_check.json`, pole `checked` i zdanie pod wykresem                                                                                                                                  | `test_wicks_never_lower_touch_chance_and_flat_wicks_equal_closes`, `test_wick_touch_close_to_continuous_brownian_reference`, `test_future_check_equals_measured_report` |
| W3        | `n_up` w faktach panelu, w analogiach i w danych dla modelu językowego tylko przy częstości ≥ 60% w którąś stronę                                                                                                                                                                                | `test_up_counts_hidden_near_half`, Vitest „analogie bliżej 50%”, „fakty: liczba wzrostów ukryta”                                                                        |
| W4        | `simulate` w S7: `lexsort((−p, as_of))` jak `policy_mask`; S7 przeliczony                                                                                                                                                                                                                        | `test_simulate_prefers_higher_confidence_at_same_time`                                                                                                                  |
| W5        | G19a i G19c: sprawdzenia z Postgresem `skip_on_ci_os: [macOS]`, nowe sprawdzenie bez bazy w G19c                                                                                                                                                                                                 | `RUNNER_OS=macOS CI=true make gate G=19c`: 1 PASS, 2 SKIP                                                                                                               |
| D1        | statusy S1–S6 w roadmapie, karta E19, `testy.md` 3b                                                                                                                                                                                                                                              | —                                                                                                                                                                       |
| D2        | strona główna bez zestawienia z „kup i trzymaj BTC” (decyzja S24)                                                                                                                                                                                                                                | Vitest całości                                                                                                                                                          |
| D3        | `calendar_month` w raporcie i S7                                                                                                                                                                                                                                                                 | `test_calendar_month_groups_by_utc_calendar`                                                                                                                            |
| D4        | „Średnia strata w 1 z 20 najgorszych dni (CVaR 95%)”                                                                                                                                                                                                                                             | `komponenty.test.tsx`                                                                                                                                                   |
| D5        | `ReconnectingRefSource` dla predyktora                                                                                                                                                                                                                                                           | `test_agents_reconnect.py`                                                                                                                                              |
| D6        | `market_from_closes(closes, ts_ms)`: luka w oknie σ = brak rynku                                                                                                                                                                                                                                 | `test_market_from_closes`                                                                                                                                               |
| D7        | dopisek „Typ testowy …”, wejście w treści zamknięcia                                                                                                                                                                                                                                             | `test_alerts_notify.py`                                                                                                                                                 |
| D8        | luka przez stop: wyjście po otwarciu (etykieta i rozliczenie, nie w świecy wejścia)                                                                                                                                                                                                              | `test_gap_through_stop_exits_at_open`, `test_gap_through_stop_after_entry_exits_at_open`, `test_stop_in_entry_bar_ignores_gap_before_entry`                             |
| D9        | raport S7: wynik carry podany także na zaangażowany kapitał (dwie nogi)                                                                                                                                                                                                                          | —                                                                                                                                                                       |
