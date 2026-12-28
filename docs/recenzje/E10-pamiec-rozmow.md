# Recenzja: pamięć rozmów czatu (E10-11)

Niezależny recenzent (osobny agent), 22.12.2026, rozmowa 05. Zakres: commit `52f16918` na
gałęzi `claude/E10-pamiec-rozmow`: `llm/_impl/memory.py` (podpisany token kontekstu),
`llm/_impl/chat.py` (`memory`, `seal`, `history`, `memory_supported`), `http_api/chat.py`
i `schemas.py` (pole `context`), prompt `chat/v8.yaml` (rola `chat` zostaje na v7 do płatnej
ewaluacji po decyzji W3). Recenzja obowiązkowa: warstwa LLM, obrona przed wstrzykiwaniem
poleceń, podpis (tryb ścieżki produktu, pkt 5).

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                                                                                                         | Poprawka                                                                                                                                                                                       |
| --- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | ważne  | Cyfra w pytaniu z historii nie wyłączała cięcia zdań (`prune` widział tylko bieżące pytanie): polecenie z liczbą w turze 1 wracało w turze 2 jako odpowiedź bez liczby (dowód recenzenta: „…zostanie wyłączona”). | `Chat.ask` przekazuje do `prune` bieżące pytanie razem z pytaniami z historii; test `test_digit_in_history_question_disables_pruning` (atak → `unavailable`, kontrola bez cyfry → `answered`). |
| 2   | ważne  | `test_signed_payload_is_clipped` nic nie sprawdzał (token dłuższy niż limit, warunek zawsze fałszywy); przeżyły mutacje: brak `clip` w `open`, podpis bez etykiety domeny.                                        | Ładunek w limicie i bezwarunkowe asercje; nowy `test_token_signed_by_spec_is_accepted` (niezależny podpis według specyfikacji).                                                                |
| 3   | drobne | Kolejność odrzucania tur przy przekroczeniu rozmiaru niesprawdzona (identyczne tury).                                                                                                                             | Różne tury i asercja, że zostaje najnowsza.                                                                                                                                                    |
| 4   | drobne | Odmowa i niedostępność bez nowej tury oraz warunek `chat.memory` w HTTP niesprawdzone.                                                                                                                            | `test_declined_answer_adds_no_turn`, `test_seal_ignored_without_memory`.                                                                                                                       |
| 5   | drobne | Pusta zmienna klucza dawała po cichu klucz losowy.                                                                                                                                                                | `""` → `ValueError` (tylko brak zmiennej = klucz losowy procesu); test.                                                                                                                        |
| 6   | drobne | Zły klucz wykrywany dopiero po włączeniu pamięci (awaria startu API później).                                                                                                                                     | `chat_from_env` sprawdza zmienną zawsze.                                                                                                                                                       |
| 7   | drobne | Limit ciała 4096 B: pytanie z 500 znakami 3–4-bajtowymi i token 2600 znaków dawały 413.                                                                                                                           | `MAX_TOKEN_CHARS` 1900, tura przycięta do 250 + 350 znaków; test z „ż”, „€”, „😀”. Klient z `\uXXXX` w JSON może przekroczyć limit (znane ograniczenie; panel wysyła UTF-8).                   |
| 8   | drobne | Maskowane były tylko cyfry; liczebniki i ułamki słownie zostawały.                                                                                                                                                | `_WORD_NUMBER` (liczebniki, setki, tysiące, „połowa”, „półtora”, „ćwierć”, „…krotny”, znaki ułamków i indeksów); testy z kontrolą słów podobnych („jednak”, „kwartał”, „reset”).               |
| 9   | drobne | `re.match` z `$` przepuszczał końcowy `\n` (bez obejścia: odpada na podpisie).                                                                                                                                    | `re.fullmatch`.                                                                                                                                                                                |
| 10  | drobne | Kontrola wycieku instrukcji liczy pytania z historii jako tekst jawny (większy budżet znaków dla „odbielania”, ta sama klasa co bieżące pytanie).                                                                 | Bez zmiany: nowej klasy ataku nie ma, a pytania z historii to tekst tego samego użytkownika. Do ponownej oceny przy włączaniu v8.                                                              |

Mutacje po poprawkach (wszystkie wykryte): `asked` tylko z bieżącego pytania, odrzucanie
najnowszej tury, podpis bez `DOMAIN`, brak `clip`, pieczęć bez warunku `memory`, tura przy
każdym statusie, pusta zmienna jako klucz losowy, maska bez liczebników.

## Co recenzent sprawdził bez uwag

HMAC-SHA256 z etykietą domeny i `compare_digest` przed dekodowaniem; podpis nad tekstem
base64url (niekanoniczny zapis nic nie daje); ważność ograniczona z obu stron, `exp` tylko
`int`; powiązanie z `sub` JWT; brak identyfikatora konta i tokenu w żądaniach do modelu
i w logach; brak parsowania danych bez poprawnego podpisu (DoS); każdy błąd tokenu = pusta
historia; liczby z historii nie są faktami walidatora (fakty tylko z narzędzi bieżącego
pytania); pamięć wyłączona przy v7, brak płatnych wywołań; brak sekretów w repo.

## Warunek włączenia (v8)

Pamięć działa dopiero po przełączeniu roli `chat` na prompt v8 w `models.yaml`, a to wymaga
ewaluacji G10p (`llm-eval`, płatna; budżet W3) według „Tryb ścieżki pracy”, pkt 11, oraz
zmiany panelu (rozmowa 07: odsyłanie `context`).
