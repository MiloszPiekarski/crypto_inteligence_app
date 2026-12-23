# Ćwiczenie DR: RTO i RPO (E15-7, bramka G15, NF-04)

Wymaganie: RTO ≤ 4 h, RPO ≤ 24 h w becie (NF-04; tabela „Testy” karty E15). Ćwiczenie G15:
zniszczenie serwera staging i odtworzenie na nowej VM (wariant A, Oracle), opcjonalnie na VPS
innego dostawcy (wariant B: koszt, decyzja właściciela).

## Dowody, które już są (21.12.2026)

| Część                       | Dowód                                                                                                                                          | Wynik                                                                                          |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| RPO (projekt)               | `infra/compose/staging/compose.yaml`: `archive_mode=on`, `archive_timeout=300`, `archive_command` pgBackRest do R2; kopia pełna co dobę        | WAL w R2 najpóźniej co 5 min: **RPO ≤ 5 min** (wymaganie ≤ 24 h)                               |
| Odtworzenie bazy (pomiar)   | `restore-test.yml`, przebieg 50793205851 (harmonogram, 21.12.2026): kopia z R2 + WAL do nazwanego punktu w czasie na czystej instancji runnera | 67 tabel, 18 588 022 wierszy, sumy kontrolne zgodne; **2134 s** (odtworzenie + porównanie sum) |
| Przebudowa serwera (pomiar) | `scripts/g3_rebuild.sh`, raport `docs/gates/G3/rebuild-20261125T105824Z.log` (G3, 25.11.2026): nowe maszyny i wolumen, DNS, Ansible, wdrożenie | **1388 s**, 0 ręcznych kroków; baza z R2                                                       |

Suma części mierzonych osobno: ok. 1388 s + 2134 s ≈ **59 min** wobec RTO ≤ 4 h. To nie jest
jeszcze ćwiczenie G15: pomiary pochodzą z różnych dni i rozmiarów bazy (25.11 mniej danych niż
dziś), a odtworzenie bazy w `restore-test` biegło na runnerze, nie na nowej VM.

## Ćwiczenie G15 (do zrobienia)

Warunki: po 24.12.2026 16:00 UTC (tydzień pomiaru G20a), w oknie uzgodnionym z rozmową 01
(serwer dzielą Mózg AI i ścieżka sygnałów), **uruchamia właściciel** (klucze Oracle, Cloudflare
i Terraform: twardy stop; `docs/runbooks/wymiana-serwera.md`).

1. Punkt odniesienia: znacznik czasu ostatniego zapisu (najnowsza świeca w `candles_ref`)
   i nazwany punkt przywracania.
2. `scripts/g3_rebuild.sh` (zniszczenie i odtworzenie na nowej VM) z pomiarem czasu od początku
   do zielonego `/v1/health` i świeżej oceny w panelu: **RTO**.
3. Po odtworzeniu: najnowszy zapis w bazie względem punktu z kroku 1: **RPO** (utracone dane).
4. Wynik: raport `docs/gates/G15/dr-<czas>.log` i blok `evidence` w `gates/G15.yaml` (PR rozmowy 09).

Wariant B (VPS innego dostawcy): decyzja właściciela z kosztem
(`docs/produkt/stan/09.md`, „Sprawy właściciela”).
