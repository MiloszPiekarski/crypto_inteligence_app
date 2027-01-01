# Recenzja: soak 24 h w porcjach po 30 min (rozmowa 09, E15, 30.12.2026)

Niezależny recenzent (osobny agent), zmiana w `load-test-staging.yml` (polecenia zdalne przez SSH
na staging), `tests/k6/soak.sh`, `tests/k6/beta10.js` i `scripts/tests/test_workflows.py`.
Powód zmiany: pierwszy soak 24 h przerwany po 1 h 13 min, bo pamięć k6 rosła ok. 10 MiB/min do
limitu kontenera 768 MiB (`docs/bezpieczenstwo/obciazenie.md`).

**Werdykt recenzenta:** bez uwag blokujących; powierzchnia ataku bez zmian (nowe montowanie
z katalogu testu tylko do odczytu, polecenia zdalne stałe, flagi R7 bez zmian, `SOAK_PORCJE`
nigdzie nie ustawiane, `SOAK_PORCJA` tylko liczba z pętli); pętla sprawdzona symulacją pod `dash`.
Ustalenia R1–R3, R5, R7–R9 z `E15-pr3.md` bez zmian; R4 i R6 osłabione (U1, U2, U4).

| Nr  | Waga              | Uwaga                                                                                 | Co zrobiono                                                                                         |
| --- | ----------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| U1  | do poprawy        | soak-wynik nie wypisywał podsumowań JSON porcji ani `iterations`/`dropped_iterations` | ✅ `cat` każdego `porcja-N.json` i `iterations` w wyciągu z logu porcji                             |
| U2  | do poprawy        | zmieszczenie porcji w 768 MiB tylko wyliczone                                         | ✅ `GOMEMLIMIT=600MiB` w pliku env; procedura: soak-wynik ok. 33. minuty porcji 1, k6 < ok. 500 MiB |
| U3  | do poprawy (dok.) | „przerwa kilka sekund” zbyt optymistyczne                                             | ✅ komentarz w `soak.sh`: ok. 20–40 s na porcję (ok. 1,5% czasu); zaliczenie: 48 wierszy z kodem 0  |
| U4  | drobna            | okno wdrożeń 25 h krótsze niż ok. 24 h 50 min soaku                                   | ✅ 26 h                                                                                             |
| U5  | drobna            | glob sortuje porcje leksykalnie                                                       | ✅ pętla 1..48                                                                                      |
| U6  | drobna            | dowiązania symboliczne z katalogu zapisywalnego przez kontener                        | ✅ pomijane (`[ ! -L … ]`)                                                                          |
| U7  | drobna            | `sh` jako PID 1 ignoruje SIGTERM                                                      | bez zmian: workflow używa `docker rm -f`                                                            |
| U8  | drobna (testy)    | brak asercji na soak-wynik i 48 × 30 min                                              | ✅ `test_load_test_staging_soak_runs_in_bounded_portions`                                           |

Ocena wartości dowodowej (recenzent): 24 h obciążenia w 48 oknach po 30 min to ważny dowód
wytrzymałości serwera (stan serwera narasta ciągle, progi w każdym oknie są surowsze niż jeden
próg za 24 h), pod warunkiem uczciwego opisu w raporcie G15.
