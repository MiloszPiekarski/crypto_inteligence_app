# Recenzja: usługa analityka newsów (`brain-news`, E21b, BA6)

Niezależny recenzent (osobny agent), 30.12.2026, commit `f5271c00`. Obowiązkowa: warstwa modeli językowych, konto bazy
i start na serwerze. Model zastępowała atrapa, serwera recenzent nie dotykał.

**Werdykt:** można scalić po poprawce uwagi 3; uwagi 1, 2 i 4 zamknąć przed wpisaniem budżetu większego od zera.
Poprawione wszystkie, poprawek recenzent nie oglądał.

| Nr  | Waga                | Uwaga                                                                                                        | Co zrobiono                                                                           |
| --- | ------------------- | ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| 1   | wysoka po włączeniu | Gdy mózg nie ruszył, stary analityk działał dalej ze starym budżetem, także po jego wyłączeniu               | `brain-up.sh` usuwa starego na samym początku; test dla czterech wcześniejszych wyjść |
| 2   | wysoka po włączeniu | Po restarcie `stream-history` 50 ogłoszeń Bybit wypierało z pliku całą prasę, więc news o włamaniu przepadał | plik trzyma 28 ostatnio opublikowanych wpisów na źródło; test z restartem             |
| 3   | średnia             | Pytanie obrazu o budżet trwało 16–20 s (raz ponad 30 s) przy limicie 30 s: fałszywe ostrzeżenie już dziś     | limit 120 s, start 180 s, 0,5 rdzenia; limity wdrożenia i `brain-switch` podniesione  |
| 4   | średnia             | Zatrzymanie w trakcie newsa gubiło zapłacone odpowiedzi (Docker zabija po 10 s)                              | `stop_grace_period: 60s`; zwykły news kończy się w kilkanaście sekund                 |
| 5   | niska               | „Najwyżej dwa razy” znika przy restarcie                                                                     | opis: „na jedno uruchomienie”; granicą jest budżet dnia i miesiąca                    |
| 6   | niska               | Analityk może dołożyć trzeci błąd do wspólnego wyłącznika modeli                                             | opis: „sam go nie otworzy”                                                            |
| 7   | niska               | Szacunek „najwyżej” nie był najgorszym przypadkiem                                                           | polecenie podaje dwie liczby: bez ponowień i najgorszą                                |
| 8   | niska               | Logi analityka wypchną z `staging-logs` zdarzenia mózgu                                                      | osobna sekcja i jedna linia na przebieg zamiast dziesięciu na news                    |
| 9   | niska               | Brak limitu czasu poleceń bazy                                                                               | te same limity co w mózgu                                                             |
| 10  | niska               | Dwie z 16 mutacji przeszły (znak życia, próg `healthcheck`)                                                  | dwa testy                                                                             |

Bez zastrzeżeń (sprawdzone uruchomieniem): budżet 0 nie wyśle pytania nawet z kluczem, 19 zabronionych poleceń
konta `goatcash_news` odrzuconych, tytuły nie trafiają do logów usługi, błąd analityka nie obala mózgu, proces mózgu nie
ładuje modeli językowych.

**Nie sprawdzono:** prawdziwego modelu, serwera (arm64) ani prawdziwej liczby newsów.
