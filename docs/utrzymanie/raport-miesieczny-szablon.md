# Raport miesięczny GoatCash: RRRR-MM

Szablon raportu E17 (F-34). Kopia trafia do `docs/utrzymanie/raporty/RRRR-MM.md`. Pola
`[WŁAŚCICIEL]` uzupełnia właściciel z konsol dostawców; resztę asystent z repo i CI.

## 1. Dostępność i incydenty

- Dostępność produkcji (Better Stack / Grafana): __% (cel: 99,5% w becie, 99,9% po GA)
- Incydenty (data, czas trwania, przyczyna, poprawka, PR):
- Incydenty bezpieczeństwa: \_\_

## 2. Kopie i odtworzenie

- Przebiegi `restore-test.yml` w miesiącu: __ zielonych / __ wszystkich (linki)
- Ostatnie ćwiczenie DR: \_\_

## 3. Koszty `[WŁAŚCICIEL]`

| Dostawca             | Kwota | Limit / plan | Uwagi |
| -------------------- | ----- | ------------ | ----- |
| Serwer produkcji     |       |              |       |
| Oracle (staging)     |       | Always Free  |       |
| Cloudflare (R2, DNS) |       |              |       |
| LLM                  |       | budżet W3    |       |
| Dane rynkowe         |       |              |       |
| Razem                |       | 60–140 USD   |       |

## 4. Jakość modeli i Ledger

- Prognozy rozliczone w miesiącu: __; Brier względem stałych 50%: __
- Sygnały E19: wydane __, rozliczone __, wynik po kosztach (R): __
- Mózg AI: karty A/B __, wynik po kosztach: __
- Raport dla użytkowników opublikowany: tak / nie (link)

## 5. Modele językowe

- Wersje modeli w `llm/config/models.yaml`; komunikaty o wycofaniu u dostawcy: \_\_
- Odrzucenia walidatora (szablon zamiast odpowiedzi modelu): __%

## 6. Zależności i bezpieczeństwo

- Dependabot: scalone __, otwarte __, alerty bezpieczeństwa __
- `external-scan.yml`: zielone __ / __

## 7. Błędy (Sentry) i zgłoszenia użytkowników

- Nowe błędy krytyczne: \_\_ (zamknięte w ≤ 48 h: __)
- Zgłoszenia z bety: \_\_

## 8. Decyzje i zmiany na następny miesiąc
