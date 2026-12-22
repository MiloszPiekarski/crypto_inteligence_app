# Recenzja: E13 PR 2, zalew, API alertów, bot Telegrama, konta (rozmowa 08)

Niezależny recenzent (osobny agent), 21.12.2026, gałąź `claude/E13-zalew-api` względem
`claude/E13-reguly-kanaly`. Zakres: autoryzacja API `/v1/alerts` (IDOR), wypisanie bez
logowania (HMAC), kody Telegrama, uprawnienia kont `goatcash_users` i `goatcash_alerts`,
ochrona przed zalewem, zadanie workera, migracja 0027 (obowiązek z „Tryb ścieżki produktu”,
pkt 5: logowanie i uprawnienia, sekrety). Testy z bazą recenzenta: 153 zielone.

Mutacje: wykryte: `require_owner` w PATCH reguły, porównanie HMAC, `used_at IS NULL`
(oba magazyny), `used=0` w planie, cisza przez północ, klucze podsumowania i systemu,
`sent_last_hour` bez JOIN. Przeżyły (dopisane testy niżej): TTL w `store.link_telegram`,
grupa bez ciszy, klucz grupy z czasem.

## Ustalenia W (poprawione przed scaleniem)

| Nr  | Ustalenie                                                                                                               | Poprawka i test                                                                                                                                                                                                                                                                                                              |
| --- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | Ciche godziny łamały limit: odłożone wysyłki wychodziły naraz po ciszy (symulacja: 90 o 7:00)                           | w ciszy alerty tylko w aplikacji, na koniec ciszy jedno powiadomienie na okno ciszy (`quiet:<user>:<koniec>`); `test_quiet_night_does_not_flood_morning`, `test_quiet_hours_in_app_and_one_notice_at_quiet_end`                                                                                                              |
| W2  | Limit liczony po czasie migawki (świeca sprzed godziny nie liczyła się)                                                 | `sent_last_hour` po `alert_events.created_at` (czas zapisu); `test_hourly_limit_counts_by_write_time_not_snapshot_time`                                                                                                                                                                                                      |
| W3  | Domyślny link wypisania prowadził do panelu (`app.goatcash.app`), gdzie nie ma `/v1`                                    | `https://api.goatcash.app/v1/alerts/unsubscribe`; test sprawdza, że host w Caddyfile prowadzi do `api:8000`                                                                                                                                                                                                                  |
| W4  | Dwie ścieżki zużycia kodu, testowana martwa (`consume_link_code` konta `users`)                                         | ścieżka usunięta z Protocol i Postgresu (w pamięci tylko atrapa bota w testach API), prawo `UPDATE(used_at)` konta `users` odebrane (i zakaz w teście kont); wyścig, wygaśnięcie i limit kanałów testowane na `store.link_telegram` kontem `goatcash_alerts`                                                                 |
| W5  | Powiązanie Telegrama omijało limit 10 kanałów; czat obcej osoby mógł dostawać alerty konta napastnika bez wiedzy, czyje | limit kanałów pod tą samą blokadą doradczą co API (kod zużyty, kanał nie powstaje); odpowiedź bota mówi, że to konto, na którym wygenerowano kod, i jak odpiąć (`/stop`); `chat_user` jednoznaczny (`ORDER BY channel_id`). Zamaskowanego e-maila w odpowiedzi nie ma: konto `goatcash_alerts` celowo nie czyta e-maili kont |
| W6  | Zablokowane konto dalej dostawało alerty                                                                                | reguły, podsumowania, administratorzy i wiersze dostarczeń pomijają konta z `profiles.blocked_at` (prawo `SELECT(blocked_at)` konta `alerts`); `test_blocked_account_gets_no_alerts`                                                                                                                                         |

## Uwagi U

| Nr  | Uwaga                                                                                                          | Rozstrzygnięcie                                                                                                                       |
| --- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| U1  | `before` i `ids` ponad bigint dawały 500                                                                       | granica `2**63-1`, 422; `test_huge_ids_are_422_not_500`                                                                               |
| U2  | Błąd bazy przy aktualizacji bota blokował kolejkę; słownik prób rósł bez końca                                 | wyjątek łapany na aktualizację, przesunięcie dalej; czyszczenie starych wpisów; `test_store_error_on_one_update_does_not_block_queue` |
| U3  | Po błędzie przebieg co sekundę; brak `statement_timeout`                                                       | czas przebiegu ustawiany także po błędzie; `statement_timeout` 5 s jak w API                                                          |
| U4  | „Limit osiągnięty” tylko przy grupie                                                                           | ostatnie miejsce w limicie zawsze mówi o limicie; `test_limit_message_when_single_alert_reaches_limit`                                |
| U5  | GET wypisania zwraca JSON; brak widocznego linku w treści; token bez terminu, rotacja sekretu unieważnia linki | do PR 3 (strona wypisania w panelu z przyciskiem POST, widoczny link w stopce e-maila); zapis w `docs/produkt/stan/08.md`             |
| U6  | Kanał e-mail z adresem i `verified` z chwili dodania                                                           | do PR 3: odświeżenie kanału po zmianie adresu konta (przycisk „Odśwież” w widoku Alerty); zapis w stanie                              |
| U7  | Migracja 0027: indeks, downgrade, blokada przy CHECK                                                           | indeks używany od W2; downgrade usuwa tylko zdarzenia bez reguły (opis w migracji); blokada bez znaczenia przy pustej tabeli          |
| U8  | Nagłówek skryptu ról bez konta `alerts`; `ROLE_LIMITS` bez niego                                               | opis konta w nagłówku, suma limitów z `alerts`, `ROLE_LIMITS` w teście połączeń uzupełnione                                           |
| U9  | Klucz grupy zależny od `used`                                                                                  | klucz `<pierwszy alert>:group`; `test_group_key_does_not_depend_on_used`                                                              |

Autoryzacja (IDOR, `require_owner`, warunki `user_id` w SQL, brak UPDATE kolumn właściciela),
HMAC wypisania (stały czas, separacja domeny, GET bez zmian, 503 bez sekretu, limit per IP)
i kody Telegrama (`secrets`, 31^8, TTL, skrót SHA-256, atomowe zużycie) bez zastrzeżeń.
