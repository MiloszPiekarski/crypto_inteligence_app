# ADR-0003: Magistrala zdarzeń (Valkey Streams)

- **Status:** zatwierdzona 2026-11-22 (scalenie PR #24, commit `2e4cb62`)
- **Data:** 2026-11-22
- **Etap:** E2
- **Źródło:** roadmapa E2 („Kontrakty”), Fundamenty sekcja 2 (procesy, przepływy 1–5), ADR-0001

## Kontekst

Procesy `ingest`, `worker`, `scheduler`, `api` i `web` reagują na zdarzenia (zamknięta świeca,
gotowe cechy, nowy dowód agenta, ocena, narracja, alert, intencja zlecenia). Zdarzenie nie może
zginąć ani zostać przetworzone dwa razy z innym skutkiem, a przy awarii Valkey dane w Postgresie
muszą pozostać spójne. Valkey jest już w stosie (ADR-0001) i nie jest widoczny z internetu.

## Decyzja

1. **Valkey Streams**, jeden strumień na typ zdarzenia: `ev:<typ>` (np. `ev:candle.closed`).
   Typy z roadmapy: `candle.closed`, `features.ready`, `evidence.published`,
   `assessment.updated`, `narrative.ready`, `alert.triggered`, `order_intent.created`,
   `order.updated`.
2. **Koperta każdego komunikatu** (JSON Schema w `packages/contracts/events/`, PR
   `feat/E2-schematy-zdarzen`):
   `event_id` (UUIDv7), `type`, `schema_version` (liczba całkowita), `occurred_at` (UTC),
   `producer` (proces i wersja), `correlation_id`, `payload` (schemat per typ).
   Zmiana niezgodna wstecz = nowy `schema_version`; konsument obsługuje bieżącą i poprzednią.
3. **Postgres jest źródłem prawdy, strumień tylko powiadamia.** Zdarzenie wynikające z zapisu
   do bazy trafia najpierw do tabeli `event_outbox` w **tej samej transakcji** co zapis
   (transactional outbox), a proces przekaźnika publikuje je do strumienia i oznacza jako
   wysłane. Brak „podwójnego zapisu” baza + Valkey bez transakcji.
4. **Dostarczanie co najmniej raz:** grupy konsumentów (`XREADGROUP`), potwierdzenie `XACK`
   dopiero po skutku; konsumenci są idempotentni (klucz `event_id`, zapis wyniku z
   `ON CONFLICT DO NOTHING`). Wiadomości zawieszone dłużej niż 60 s przejmuje inny konsument
   (`XAUTOCLAIM`); po 5 nieudanych próbach komunikat trafia do `ev:dead-letter` z powodem
   i jest widoczny w alertach.
5. **Retencja:** `MAXLEN ~` dobrana tak, żeby strumień mieścił co najmniej 7 dni ruchu; historię
   ma Postgres, więc utrata strumienia oznacza tylko ponowną publikację z `event_outbox`.
6. **Kolejki zadań (arq) to osobny mechanizm** dla pracy do wykonania (obliczenia, narracje,
   backtesty), a strumienie są dla faktów, które się wydarzyły.
7. **Executor nie korzysta z Valkey** (ADR-0006): intencje zleceń pobiera z Postgresa, a
   `order_intent.created` i `order.updated` służą interfejsowi i alertom.

## Rozważane alternatywy

| Opcja                             | Za                              | Przeciw                                                                 |
| --------------------------------- | ------------------------------- | ----------------------------------------------------------------------- |
| Pub/Sub Valkey                    | najprostsze                     | brak trwałości i potwierdzeń: zdarzenie przy braku słuchacza ginie      |
| Postgres `LISTEN/NOTIFY` + outbox | jeden silnik                    | brak grup konsumentów i ponowień; ładunek do 8 kB                       |
| Kafka / Redpanda / NATS JetStream | dojrzałe strumienie, replikacja | kolejny serwis i pamięć na jednej VM; skala tego nie wymaga             |
| Publikacja bez outboxa            | mniej kodu                      | zapis w bazie bez zdarzenia (albo odwrotnie) przy awarii między krokami |

## Konsekwencje

- Tabela `event_outbox` w migracji 0001 (jawne rozszerzenie listy tabel, ADR-0002).
- Testy kontraktowe zdarzeń (G2, sprawdzenie `event-schemas`): poprawne komunikaty przechodzą,
  błędne są odrzucane; producenci i konsumenci walidują ładunek względem schematu (testy.md).
- W E7/E13 test: zabity konsument w trakcie przetwarzania → komunikat przejęty i przetworzony
  dokładnie raz w skutkach (G13: „dokładnie raz” dla alertów).
- Metryki: opóźnienie konsumentów, długość `pending`, liczba w `ev:dead-letter` (Grafana).

## Zmiany

- **27.11.2026 (E5, PR #134; zapis po audycie E5 28.11.2026):**
  - `event_outbox.correlation_id` (migracja 0004, opcjonalne): zdarzenie będące skutkiem
    innego (np. `features.ready` po `candle.closed`) niesie w kopercie `correlation_id`
    zdarzenia, które je wywołało; puste = zdarzenie nie jest skutkiem innego (korelacja =
    ono samo, jak dotąd).
  - Przekaźnik outbox publikuje tylko typy zdarzeń swojego procesu
    (`relay_outbox(..., types=...)`): ingest `candle.closed`, worker `features.ready`.
    Bez tego przekaźnik ingestu publikowałby też zdarzenia workera pod nazwą `ingest@…`
    w polu `producer`.
  - Nowa wersja schematu przy zmianie niezgodnej wstecz: `features.ready` v2 (para aktywów
    zamiast `instrument_id`, decyzja właściciela 27.11.2026); v1 zostaje w
    `packages/contracts/events/`. Konsument cech obsługuje `candle.closed` v1, grupa
    `features`, `XAUTOCLAIM` po 60 s, `ev:dead-letter` po 5 dostarczeniach
    (`goatcash.features`, punkt 4 tej decyzji).
- **28.11.2026 (E6, PR #138; zapis po audycie E6 30.11.2026), odstępstwo od punktu 4:**
  cache odpowiedzi procesu `api` (`goatcash.http_api.cache`) czyta `ev:candle.closed`
  przez `XREAD` **bez grupy konsumentów** (decyzja właściciela 28.11.2026). To nie jest
  przetwarzanie zdarzenia, tylko unieważnienie cache: każda instancja api musi dostać
  każde zdarzenie (grupa rozdzieliłaby je między instancje), a pominięte zdarzenie nie
  jest ponawiane. Zamiast „co najmniej raz” obowiązuje reguła bezpieczna: cache jest
  używany tylko przy zdrowym słuchaczu (udane `XREAD` w ostatnich 15 s), a po każdym
  (ponownym) połączeniu cały cache jest unieważniany (wersja globalna), bo w przerwie mogły
  przepaść zdarzenia. Konsumenci, którzy przetwarzają zdarzenia (cechy, agenci), nadal
  używają grup, `XACK` i `ev:dead-letter` zgodnie z punktem 4.
- **1.12.2026 (E7, PR #161 i #165; zapis przy domknięciu E7):** nowa wersja schematu przy
  zmianie niezgodnej wstecz: `evidence.published` v2 (`p_up` może być `null`, kwantyle
  w ładunku, para aktywów zamiast `instrument_id`; decyzja właściciela 1.12.2026, karta E7,
  decyzja 2); v1 zostaje w `packages/contracts/events/`, kontrakt `Evidence` v1 bez zmian.
  Producent: proces `worker` (`goatcash.agents`), zdarzenie w outbox w tej samej transakcji
  co dowód; przekaźnik workera publikuje tylko swoje typy (`features.ready`,
  `evidence.published`). Konsument `features.ready`: grupa `agents` (punkt 4 tej decyzji);
  zdarzenie po końcu horyzontu i z `as_of` w przyszłości (ponad 5 min) jest odrzucane
  (zapis prognozy tylko przed faktem; recenzja PR #165).
