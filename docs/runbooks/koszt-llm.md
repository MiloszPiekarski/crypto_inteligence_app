# Runbook: koszt modeli językowych poza budżetem

E15-9 (bramka G15). Dotyczy warstwy LLM (`goatcash.llm`): Narrator, Adwokat diabła, czat
„Zapytaj rynek” i generator strategii. Budżet właściciela: łącznie ≤ 10 USD (`CLAUDE.md`,
„Tryb ścieżki pracy”, pkt 10); każde podniesienie limitów to twardy stop (decyzja właściciela).

## Objawy

- konsola Anthropic pokazuje wydatki szybciej niż budżety dzienne z
  `services/platform/src/goatcash/llm/config/models.yaml` (łącznie najwyżej ok. 0,15 USD/dzień);
- e-mail Anthropic o zbliżaniu się do limitu wydatków konta;
- w panelu narracje z szablonów i komunikat „Funkcja AI chwilowo niedostępna” w czacie
  (budżet dnia wyczerpany: zachowanie poprawne, nie awaria).

## Jak działa ochrona (stan kodu)

- **Budżet dzienny przed wywołaniem** (`services/platform/src/goatcash/llm/_impl/guard.py`):
  rezerwacja kosztu najgorszego przypadku w Valkey (skrypt Lua, równoległe wywołania nie
  przekroczą limitu), korekta do kosztu z `usage` po odpowiedzi; po błędzie dostawcy
  rezerwacja zostaje.
- **Brak Valkey = brak wywołań** (fail-closed): czat i generator 503, narracje z szablonów.
- **Wyłącznik obwodu:** 3 kolejne błędy dostawcy otwierają go na 300 s.
- **Limit konta:** czat i generator mają limit na użytkownika (`http_api/auth.py`,
  `limited(...)`).

Wydatek ponad budżet dzienny oznacza więc jedno z trzech: inny klient używa tego samego
klucza (wyciek), zmieniono `models.yaml` (ceny albo budżety) albo błąd w liczeniu kosztu.

## Działania

1. **Zatrzymaj wydatki (właściciel, konsola Anthropic):** ustaw limit wydatków konta albo
   wyłącz klucz API. To natychmiast przełącza staging na szablony (brama modeli traktuje
   błąd uwierzytelnienia jak błąd dostawcy i otwiera wyłącznik).
2. **Wyłącz AI na serwerze:** procedura „Tylko AI” z `docs/runbooks/logowanie-i-ai-staging.md`
   (właściciel: usunięcie całej sekcji `llm` w `infra/secrets/staging.enc.yaml` przez SOPS,
   PR, scalenie; w logu wdrożenia `funkcje AI na modelu: wyłączone`). Panel działa na
   szablonach. Klucz i tak unieważnić w konsoli Anthropic.
3. **Podejrzenie wycieku klucza:** procedura z `docs/runbooks/rotacja-sekretow.md`
   (sekcja o wycieku); nowy klucz dopiero po ustaleniu źródła.
4. **Diagnoza kosztu:** `staging-logs.yml` (linie warstwy LLM: grupa budżetu, koszt
   wywołania, otwarcie wyłącznika); porównanie z dziennym raportem kosztu w konsoli
   Anthropic. Zmiany `models.yaml` w historii git (`git log -p -- services/platform/src/goatcash/llm/config/models.yaml`).
5. **Poprawka:** błąd w liczeniu kosztu = test w `services/platform/tests/llm/` odtwarzający
   przypadek, poprawka, PR z etykietą właściciela modułu (rozmowa 05, E10).

## Sprawdzenie po działaniach

- konsola Anthropic: wydatek dnia nie rośnie;
- `curl -s https://api.goatcash.app/v1/health` zwraca `ok` (API działa bez AI);
- panel pokazuje narracje z szablonów i komunikat w czacie, bez błędów 5xx.

## Czego nie robić

- nie podnosić budżetów w `models.yaml` ani limitu konta bez „tak” właściciela z kwotą (W3);
- nie uruchamiać `llm-eval.yml` „żeby sprawdzić”, czy działa (płatny przebieg; pkt 11 trybu
  ścieżki pracy).
