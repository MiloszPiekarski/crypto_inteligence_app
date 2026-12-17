# Recenzja: kontrola bramek, rozmowa produktu 02 (#60, #61, #62)

Niezależny recenzent (osobny agent), 17.12.2026. Recenzja obowiązkowa według „Tryb ścieżki
produktu”, pkt 5 (zmiana kontroli bramek: `scripts/gate_guard.py`).

## Kontekst

`scripts/gate_guard.py` decyduje, czy PR z etykietą etapu może być scalony: każda wymagana
bramka musi mieć na `origin/main` dowód (`docs/gates/G<nr>.passed.json`) zweryfikowany przez
API GitHuba. `scripts/gate.py` uruchamia bramkę lokalnie i w CI, w tym próg pokrycia
z `coverage.xml`. Zmiana naprawia:

- #60: uszkodzony plik dowodu kończył skrypt wyjątkiem (traceback) zamiast komunikatu;
- #61: `verify_ci` i `verify_workflow_run` czytały tylko pierwszą stronę jobów (100);
- #62: `check_coverage` mógł zaliczyć próg z `coverage.xml` z poprzedniego przebiegu.

## Zakres

`git diff origin/main -- scripts/`: `scripts/gate_guard.py` (`find_job`, `load_proof`, `main`),
`scripts/gate.py` (`check_coverage`, `main`), `scripts/tests/test_gate_guard.py`,
`scripts/tests/test_gate.py`. Główne pytanie: czy uszkodzony, spreparowany albo częściowy
dowód, albo spreparowana odpowiedź API, może teraz dać wynik zielony, gdy wcześniej był
czerwony, albo zawiesić skrypt.

Sprawdzone:

- `uv run -q --frozen pytest scripts/tests/test_gate_guard.py scripts/tests/test_gate.py -q`:
  193 passed.
- Próby na `find_job` z atrapami API (skrypt poza repo): pełne strony bez `total_count`,
  `total_count = 10**9`, `total_count = 0` z pełną stroną, `total_count = True`, ten sam job na
  dwóch stronach z różnym wynikiem, duplikat na jednej stronie (failure przed success),
  `jobs` jako napis, słownik, lista liczb, `null`, odpowiedź będąca listą.
- Ścieżki wyjątków w `main` i ich wpływ na wynik.
- Sprawdzenie mtime w `gate.py`: zaokrąglenie, zegar plików, systemy plików z mtime co 2 s,
  plik `coverage.xml` w repozytorium (jest w `.gitignore`).

## Ustalenia

### R1 (niska): `find_job` nie ma górnej granicy liczby stron

Pętla kończy się tylko na stronie krótszej niż 100 albo po przeczytaniu `total_count` jobów.
Odpowiedź z pełnymi stronami bez `total_count` (albo z `total_count` ogromnym, albo z API,
które ignoruje parametr `page` i zwraca stale tę samą pełną stronę) daje pętlę bez końca:
próba przerwana sztucznie po 5000 stronach w obu wariantach. Wynik nie może przez to stać się
zielony (skrypt nie kończy się kodem 0; job CI zostanie ubity limitem czasu, czyli czerwony),
a API GitHuba jest uwierzytelnionym źródłem po HTTPS, więc to nie jest obejście kontroli.
Skutek to zawieszenie joba `gate-guard` do limitu czasu (domyślnie 6 h) i zużycie limitu API.
Zalecenie: twardy limit stron, np. `MAX_PAGES = 20` (2000 jobów; GitHub ogranicza macierz do
256 jobów na przebieg), po którym `find_job` zwraca `None` (czerwony wynik z komunikatem),
oraz test z atrapą zwracającą stale pełną stronę.

### R2 (informacyjna): pierwszy job o danej nazwie wygrywa

`find_job` zwraca pierwszy job o pasującej nazwie. Gdy job o tej samej nazwie występuje dwa
razy (na jednej stronie albo na dwóch), wynik zależy od kolejności: success na stronie 1
i failure na stronie 2 daje zielony, odwrotnie czerwony (potwierdzone próbą). To zachowanie
było takie samo przed zmianą (`next(...)` na pierwszej stronie), więc zmiana go nie pogarsza.
Re-run: endpoint jobów domyślnie zwraca `filter=latest`, czyli joby ostatniej próby,
spójnie z `conclusion` przebiegu, a job bramki ma unikalną nazwę `ci_job_name(gate)`.
Zalecenie (bezpieczniej, fail-closed): zbierać wszystkie joby o tej nazwie ze wszystkich stron
i wymagać, żeby każdy miał `conclusion == "success"`. Nie blokuje scalenia.

### R3 (informacyjna): łapanie wyjątków w `main` jest fail-closed, ale komunikat bywa mylący

`except (ValueError, TypeError, KeyError, AttributeError)` wokół `check_gate` zawsze dopisuje
niepusty problem, więc wynik zostaje czerwony; zielony z wyjątku jest niemożliwy. Błędy sieci
(`urllib.error.URLError`/`HTTPError` to `OSError`), `re.error` i `yaml.YAMLError` nie są
łapane i dalej przerywają skrypt (czerwony), jak przed zmianą. Uwaga: ten sam `except` łapie
też wyjątki niezwiązane z plikiem dowodu, np. `AttributeError` ze złej odpowiedzi API
(`jobs` jako napis lub lista liczb w próbach), `json.JSONDecodeError` z odpowiedzi API albo
`ValueError` z `gates/<G>.yaml`, i opisuje je jako „niepoprawny plik dowodu”. To tylko
diagnostyka. Zalecenie: neutralny tekst, np. „błąd sprawdzania dowodu (TypeError: …)”.

### R4 (informacyjna): `load_proof` poprawny; duplikaty kluczy JSON bez zmian

Zły JSON, pusty plik, lista i `null` dają komunikat bramki; obiekt przechodzi dalej do
sprawdzenia `gate`. `json.loads` przyjmuje duplikaty kluczy (wygrywa ostatni) oraz `NaN`;
tak było też przed zmianą, plik leży na `main` (zmiana tylko przez PR), a pola są dalej
sprawdzane co do typu i przez API, więc nie daje to obejścia. Bez wymaganej zmiany.

### R5 (niska): mtime w `gate.py` jest skuteczny, zostają rzadkie fałszywe czerwone

`started = float(int(time.time()))` (zaokrąglenie w dół do sekundy) usuwa fałszywe czerwone
z grubego zegara jądra (znaczniki plików mogą być o kilka ms za `time.time()`). Zostają rzadkie
przypadki: system plików z mtime co 2 s (FAT/exFAT obcina do parzystej sekundy) i zapis
`coverage.xml` w ciągu ok. 1 s od startu bramki; system plików sieciowy lub montowany z VM
z zegarem serwera opóźnionym względem klienta; cofnięcie zegara przez NTP w trakcie bramki.
W praktyce `make test` trwa znacznie dłużej niż 2 s, a repo leży na APFS albo ext4, więc
ryzyko jest pomijalne. Obejście: tylko ręczne `touch coverage.xml` albo zapis pliku przez inny
krok bramki, czyli działanie osoby z dostępem do maszyny, które i tak mogłaby sfałszować
wynik; w CI `coverage.xml` nie istnieje przed bramką (jest w `.gitignore`, świeży checkout).
Zalecenie (opcjonalne, prostsze i bez zależności od zegara): usuwać `coverage.xml` na starcie
bramki (`unlink(missing_ok=True)`) zamiast porównywać mtime, albo jedno i drugie.

### R6 (informacyjna): testy

Testy pokrywają przypadki z opisu zgłoszeń (job na stronach 2 i 3, brak joba przy pełnej
ostatniej stronie, brak `total_count`, zły JSON, nie-obiekt, wyjątek w jednej bramce nie
zatrzymuje pozostałych, stary `coverage.xml`). Brakuje testu na R1 (pętla) i na duplikat
nazwy (R2), jeśli zalecenia zostaną przyjęte.

## Werdykt

**Akceptacja.** Żadna z badanych spreparowanych odpowiedzi API (`total_count = 0`, puste
strony, `total_count` innego typu, duplikaty, złe typy pól) ani uszkodzony lub częściowy
dowód nie daje teraz wyniku zielonego tam, gdzie wcześniej był czerwony; łapanie wyjątków jest
fail-closed. Jedyne nowe ryzyko to możliwe zawieszenie `find_job` przy nieskończonej
paginacji (R1, niska: kończy się czerwonym przez limit czasu joba); zalecam dodać limit stron
przed scaleniem albo jako zgłoszenie `tech-debt`. R2–R6 nie blokują.

## Poprawki po recenzji (rozmowa 02, 17.12.2026)

- **R1:** przyjęte. `JOBS_MAX_PAGES = 20` w `find_job`; test `test_find_job_page_limit`.
- **R2:** przyjęte. Wszystkie joby o nazwie joba bramki muszą mieć sukces (zwracany pierwszy
  bez sukcesu); test `test_find_job_requires_all_namesakes_green`.
- **R3:** przyjęte. Komunikat „niepoprawny dowód albo odpowiedź API”.
- **R4, R5, R6:** bez zmian (R5: porównanie `mtime` zostaje, `coverage.xml` jest w `.gitignore`,
  więc w CI nie istnieje przed bramką; usuwanie pliku przy starcie zmieniałoby stan katalogu
  roboczego właściciela).
