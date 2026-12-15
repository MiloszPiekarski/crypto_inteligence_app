# Recenzja niezależna: S10b prognoza fundingu

Data: 15.12.2026. Recenzent: osobny agent, tylko odczyt, z własnymi skryptami na danych
eksperymentu i testami na Postgresie z Timescale. Zakres: `git diff
origin/claude/E19-S10-pewne-prognozy e02fec0` (gałąź `claude/E19-S10b-funding`), w tym zmiana
uprawnień konta `goatcash_api` (SELECT na `funding_rates`).

## Werdykt recenzenta

**Nie scalać w tej postaci:** 1 bloker, 4 ważne. Uprawnienia i zapytanie bez zastrzeżeń
(tylko SELECT na publicznych danych rynkowych, kontrole skryptu rozszerzone spójnie, test na
skompresowanych chunkach, błąd bazy nie wycieka), eksperyment odtworzony co do cyfry, brak
zaglądania w przyszłość.

## Ustalenia i poprawki (asystent, zgoda ogólna właściciela 15.12.2026)

| Ustalenie | Stan | Co zrobiono |
| --- | --- | --- |
| B1: kwantyle i znak zamrożone w konfiguracji bez daty ważności; test mierzył kalibrację przeliczaną na bieżąco (po 30–90 dniach przedział 95% w stanie bazowym → 93,0%) | poprawione | Kalibracja na żywo w API (`calibrate_funding`, `FundingService`, co 10 min) z `funding_rates` z 90 dni, ta sama procedura co skrypt (test równości z `final_config`); bez pełnych 90 dni brak prognozy; ingest uzupełnia funding wstecz do 120 dni raz na proces (`FUNDING_HISTORY_DAYS`, test). |
| W1: interwały 1/2/4 h pokazywane bez pomiaru | poprawione | Prognoza tylko przy interwale 8 h (produkcja i kalibracja); przypadki skryptu tylko z odstępów 8 h; `interval_hours` w API = 8. |
| W2: „znak także poniżej 60%” nieprawdziwe w stanie bazowym | poprawione | `sign_omitted` (`ponizej_60` / `nie_przeszedl_testu`) w API, tekst zależny od powodu, testy obu przypadków. |
| W3: obietnica 1,0 → błąd schematu i HTTP 500 całego wykresu | poprawione | Obietnica najwyżej 95% w skrypcie i produkcji, schemat `le=0.95`, cała prognoza fundingu w `try` (log, `null`), test p = 1. |
| W4: wybór okna 90 dni na tym samym teście | zapisane | Wybór sprawdzony na 2023 r. (przed testem): 90 i 180 dni po 11 prognoz, 365 dni 9; zostaje 90; ograniczenie w raporcie. |
| D1: „kolejne rozliczenie 08:00” po 08:00 | poprawione | Po minięciu rozliczenia prognozy nie ma (test). |
| D2: atrapy powielały mapowanie API; nieużywana stała | poprawione | Atrapy przez `FundingService` + `funding_out` (`scripts/atrapy_przyszlosci.py`); stałe usunięte. |
| D3: testy przechodzące zawsze | poprawione | Testy reguły dla znaku według poziomu, powodu braku znaku, poziomu 95%. |
| D4: zdania bez „w kolejnym rozliczeniu”; jeden tekst braku prognozy | poprawione | „stawka w kolejnym rozliczeniu …”; tekst braku prognozy wymienia możliwe powody (świeżość, 90 dni historii, pomiar). |
| D5: jedno połączenie i zapytanie na każde żądanie, `load_universe` co żądanie | poprawione | Jedno zapytanie co 10 min dla wszystkich par (`FundingService`), usługa tworzona raz. |
