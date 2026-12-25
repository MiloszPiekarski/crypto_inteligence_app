# Niezależna recenzja wdrożenia Mózgu AI na serwer (BA2, ADR-0014 BA-17, 24.12.2026)

- **Co recenzowano:** konto bazy `goatcash_brain`, usługi `brain` i `brain-regime`, `brain-up.sh`,
  `deploy.sh`, sprawdzanie dziennika przy każdym wdrożeniu (`replay --seconds`), testy i runbook.
- **Dlaczego:** nowe konto bazy i hasło, a dziennik decyzji jest dowodem tego, co zrobił mózg.
- **Kto:** osobny agent, tylko odczyt; 21 mutacji (15 wykrytych), próby na prawdziwym Postgresie i w kontenerach,
  gałęzie `brain-up.sh` na atrapie `docker`.
- **Wynik:** bez błędów, które psują aplikację. 5 uwag ważnych i 6 drobnych.
- **Czego nie sprawdził:** całego `compose_staging_test.sh`, bash 3.2, arm64, prawdziwego OKX i prawdziwej
  historii.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                | Poprawka                                                                                                                     |
| --- | ------ | -------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| 1   | WAŻNE  | Podrobiony wpis z tekstem „dziennik pusty” udawał pusty dziennik i nowa wersja ruszała mimo niezgodności | pusty dziennik ma własny kod wyjścia 4; skrypt czyta kod i początek wyniku; test z takim wpisem                              |
| 2   | WAŻNE  | Ponowne wdrożenie obrazu, który już pracował, albo brak `.brain-tag` omijały sprawdzenie                 | plik `.brain-blocked` blokuje każdą wersję do udanego sprawdzenia; nieznany poprzedni obraz = sprawdzenie ścisłe             |
| 3   | WAŻNE  | Po odtworzeniu bazy z kopii mózg stał na stałe, a runbook nie podawał wyjścia                            | historia sum i obrazów w `.brain-sums` i w logu wdrożenia; sekcja „Po odtworzeniu z kopii” w runbooku                        |
| 4   | WAŻNE  | Uszkodzony plik historii: restart `brain-regime` co kilka sekund                                         | błąd uczenia nie kończy procesu; chwila próby zapisana na wolumenie przed uczeniem, więc 6 godzin przerwy także po restarcie |
| 5   | WAŻNE  | Mózg opóźniał testy aplikacji z internetu i nie mieścił się w opisanym limicie                           | osobny, ostatni krok wdrożenia z limitem 25 minut; blokada przed dwoma uruchomieniami naraz                                  |
| 6   | DROBNE | Brak wersji silnika z obu obrazów liczył się jako „te same reguły”                                       | wymagany format wersji                                                                                                       |
| 7   | DROBNE | Jedno sprawdzenie to ok. 5 dni wpisów, a przejście łańcucha po ok. 9 miesiącach przekroczy limit         | zapisane jako dług w ADR-0014, opis w runbooku                                                                               |
| 8   | DROBNE | Sprawdzanie i praca mózgu naraz zajmują oba rdzenie                                                      | niższy priorytet procesora także dla `brain`                                                                                 |
| 9   | DROBNE | Runbook uruchamiał sprawdzanie w działającym kontenerze                                                  | osobny kontener                                                                                                              |
| 10  | DROBNE | Brak alertu o zatrzymanym mózgu; hasło konta nieopisane w rotacji sekretów                               | rotacja opisana; brak alertu zapisany jako dług (reguła Grafany wymaga właściciela)                                          |
| 11  | DROBNE | Stary obraz usunięty z rejestru blokuje wdrożenie bez wyjaśnienia                                        | opis w runbooku                                                                                                              |

Dwie niewykryte mutacje limitów czasu mają teraz test (`test_every_call_has_a_time_limit`).

Zmiana względem propozycji recenzenta: krok mózgu nie ma `continue-on-error`, bo ten job jest dowodem
wdrożenia (G3) i pilnuje tego test. Błąd mózgu jest jawnie zamieniany na ostrzeżenie.

## Runda 2 (poprawki)

Wniosek: można scalić po poprawieniu N1. Asystent uruchomił osobno cały `brain-up.sh` na prawdziwych
kontenerach: pierwszy start, zmiana reguł, podmieniony wpis, blokada dla starego i nowego obrazu oraz
powrót po przywróceniu wpisu.

| Nr  | Waga   | Ustalenie                                                                                            | Poprawka                                                                                                                                 |
| --- | ------ | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | WAŻNE  | Po zerwaniu ssh skrypt ginął przy pierwszym wypisaniu tekstu, więc „NIEZGODNY” nie zostawiał blokady | pliki stanu i zatrzymanie mózgu przed wypisywaniem; test z zamkniętym odbiorcą                                                           |
| N2  | WAŻNE  | Instrukcja po odtworzeniu z kopii miała dwa ślepe zaułki, a mózg mógł pisać do cofniętego dziennika  | `deploy.sh` przy odtwarzaniu zatrzymuje mózg i stawia blokadę; pierwszy start też zostawia ślad w `.brain-sums`; oba runbooki poprawione |
| N3  | DROBNE | Nieudane sprawdzenie przy tych samych regułach nie było widoczne                                     | ostrzeżenie w przebiegu wdrożenia                                                                                                        |

## Runda 3 (25.12.2026: start dopiero po zaliczonym pomiarze, kod złożony na nowym `main`)

Wniosek: blokada startu działa, pracujący mózg od niej nie staje, a wdrożenie aplikacji przez nią nie padnie.
PR po poprawieniu uwag 1 i 2, bez kolejnej rundy. 11 mutacji, 10 wykrytych.

| Nr  | Waga    | Ustalenie                                                                                         | Poprawka                                                                                                      |
| --- | ------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| 1   | ŚREDNIA | Metrykę mózgu czytał wspólny eksporter: przejęty mózg mógł podać „kopia zrobiona” i uciszyć alarm | osobny `brain-exporter`; kolektor bierze z niego jedną nazwę, a ze wspólnego z `goatcash_` tylko kopie; testy |
| 2   | ŚREDNIA | Dokumenty podawały agentów, ekran i „Zatrzymaj” jako gotowe                                       | opisy i recenzje BA6 i BA8 przeniesione do PR z ich kodem                                                     |
| 3   | MAŁA    | Alarm o ciszy mózgu wyłby przez cały czas czekania na pomiar                                      | reguła wstrzymana, dopóki `MEASURED` jest puste; pilnuje tego test                                            |
| 4   | MAŁA    | Ręczny start kontenera albo wpisany `.brain-tag` omija blokadę                                    | bez zmian: mózg odmawia wtedy każdej karty, powstaje tylko dziennik odmów                                     |
| 5   | MAŁA    | Brak testu, że o detektor pytany jest nowy obraz; mylący komunikat                                | test i nowy komunikat                                                                                         |
