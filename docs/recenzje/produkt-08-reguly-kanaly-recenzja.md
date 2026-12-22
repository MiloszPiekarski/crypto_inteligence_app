# Recenzja: E13 PR 1, reguły, dostarczenia i kanały (rozmowa 08)

Niezależny recenzent (osobny agent), 20–21.12.2026, gałąź `claude/E13-reguly-kanaly`.
Zakres: sekrety, SSRF w Web Push, VAPID, dokładnie raz, ewaluator, migracja 0026, testy
i bramka (obowiązek z „Tryb ścieżki produktu”, pkt 5: sekrety i bezpieczeństwo).
Mutacje recenzenta (9) wykryte przez testy.

## Ustalenia wymagające poprawki (W) i co zrobiono

| Nr  | Ustalenie                                                                                                                                                | Poprawka                                                                                                                                                                                                                                                                                                                                            |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | Sekret ze znakiem końca linii daje `InvalidURL` albo `ValueError` z tokenem albo kluczem w treści; trafiał do `last_error` i `disabled_reason`           | `_post` zamienia każdy inny wyjątek na `PermanentError("<kanał>: błąd żądania")`; `_err` zapisuje treść tylko błędów kanałów, z innych samą nazwę typu; `senders_from_env` obcina brzegi i odrzuca sekret ze znakiem niedrukowalnym; testy `test_secret_with_control_char_never_reaches_error_or_reason`, `test_other_exception_saved_as_type_only` |
| W2  | Jedna dzierżawa na paczkę 100 wierszy: koniec paczki po wygaśnięciu dzierżawy, drugi worker wysyła drugi raz, spóźnione `retry` zdejmuje cudzą dzierżawę | wynik (`sent`, `retry`, `failed`) tylko przy `status='pending' AND lease_until = <dzierżawa przejęcia>`; paczka 4 wiersze (4 × 25 s < 120 s), kolejne paczki w pętli z nową dzierżawą; wiersz bez zapasu dzierżawy nie jest wysyłany; testy na pamięci i na Postgresie (spóźniony worker), mutacja strażnika wykryta                                |
| W3  | `goatcash_readonly` miał SELECT na `alert_rules` i `alert_events` z v0001, a od 0026 są tam właściciel i treść alertów                                   | `REVOKE` w migracji (GRANT w downgrade), test `has_table_privilege` dla 7 tabel                                                                                                                                                                                                                                                                     |
| W4  | Długi `news_id` łamał CHECK klucza (200 znaków) i cofał cały zapis przebiegu (zatruta migawka)                                                           | klucz newsa z SHA-256 (32 znaki), tytuł i wartość w zdarzeniu przycięte do 300 znaków; test z identyfikatorem 500 znaków                                                                                                                                                                                                                            |

## Uwagi (U)

| Nr  | Uwaga                                                                                  | Rozstrzygnięcie                                                                                              |
| --- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| U1  | Brak uprawnień kont dla nowych tabel w `ensure-writer-role.sh`                         | PR 2 razem z podpięciem do workera i flagą (decyzja D5 w `docs/produkt/stan/08.md`)                          |
| U2  | Okno duplikatu w D1 szersze niż „milisekundy” (zerwana odpowiedź, limit czasu odczytu) | opis w `delivery.py` i D1 poprawiony; raport G13 powie to wprost                                             |
| U3  | Wiersze wyłączonego kanału czekały w nieskończoność (zalew po ponownym włączeniu)      | przy wyłączeniu oczekujące wiersze kanału kończą się `failed`; `claim` pomija alerty starsze niż doba; testy |
| U4  | Edycja reguły nie zeruje stanu                                                         | API w PR 2 usuwa `alert_rule_state` przy zmianie warunku                                                     |
| U5  | Zmiana stanu w czasie wyciszenia przepada                                              | opisane w docstringu ewaluatora (świadoma semantyka)                                                         |
| U6  | Kolizje kluczy zdarzeń                                                                 | brak realnego ryzyka                                                                                         |
| U7  | SSRF: obejścia nie znaleziono; odczyt odpowiedzi bez limitu                            | `read(65536)`                                                                                                |
| U8  | VAPID zgodny z RFC 8292                                                                | bez zmian                                                                                                    |
| U9  | `alerts-test` (G19c) uruchamiał też testy E13                                          | cele G19c zawężone do `test_alerts_notify.py` (zachowanie G19c bez zmian)                                    |
| U10 | Etykieta `macos` (zmiana `Makefile` i `gates/`)                                        | PR z etykietami `E13` i `macos`                                                                              |
| U11 | Brakujące testy W1–W4                                                                  | dopisane                                                                                                     |
| U12 | Migracja bezpieczna na pustych tabelach v0001                                          | bez zmian                                                                                                    |
