# Runbooki

Procedury na incydenty i operacje na stagingu (a od E16 na produkcji). Każdy runbook incydentu
ma sekcje „Objawy”, „Działania” i „Sprawdzenie po działaniach”; ścieżki plików w nim muszą
istnieć (pilnuje `scripts/tests/test_runbooks.py`, cel `runbooks-test` w bramce G15).

| Runbook                                                | Kiedy                                                       | Punkt roadmapy |
| ------------------------------------------------------ | ----------------------------------------------------------- | -------------- |
| [rotacja-sekretow.md](rotacja-sekretow.md)             | wyciek klucza albo sekretu, rotacja planowa (co 12 mies.)   | E3, E15-9      |
| [awaria-gieldy-bot.md](awaria-gieldy-bot.md)           | awaria giełdy przy otwartych pozycjach bota                 | E15-9          |
| [przeciazenie.md](przeciazenie.md)                     | przeciążenie serwera, alert CPU, wolne API                  | E15-9          |
| [bledne-dane-gieldy.md](bledne-dane-gieldy.md)         | błędne dane z giełdy (knot, zamrożona cena, zmiana API)     | E15-9          |
| [koszt-llm.md](koszt-llm.md)                           | koszt modeli językowych poza budżetem                       | E15-9          |
| [odtworzenie-z-kopii.md](odtworzenie-z-kopii.md)       | utrata bazy, odtworzenie z kopii pgBackRest                 | E3, E15-7      |
| [wymiana-serwera.md](wymiana-serwera.md)               | utrata albo wymiana VM staging                              | E3, E15-7      |
| [logowanie-i-ai-staging.md](logowanie-i-ai-staging.md) | włączenie logowania Google i funkcji AI                     | E6, E10        |
| [sygnaly-telegram.md](sygnaly-telegram.md)             | powiadomienia o sygnałach na Telegram                       | E19c           |
| [alerty-staging.md](alerty-staging.md)                 | włączenie alertów i powiadomień użytkowników na stagingu    | E13            |
| [mozg-ai-staging.md](mozg-ai-staging.md)               | Mózg AI na serwerze: stan, ostrzeżenie przy wdrożeniu, stop | E21a           |
| [produkcja.md](produkcja.md)                           | uruchomienie produkcji po decyzji o hostingu (ADR-0015)     | E16            |
| [skaner-solana.md](skaner-solana.md)                   | włączenie skanera Solana kluczem RPC (Helius, plan darmowy) | E18            |

Tabela zachowania przy awarii każdej zależności: `docs/bezpieczenstwo/degradacja.md`.
