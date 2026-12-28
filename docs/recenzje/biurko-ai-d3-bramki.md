# Recenzja: ADR-0014 D3, wpis przejściowy E21b i projekt BA6/BA8 (24.12.2026)

Niezależny recenzent (osobny agent), obowiązkowy przy zmianie `gates/requirements.yaml`.
Recenzowany commit: `abe15d92`, osobny worktree. Werdykt: **można scalić**; uwagi do projektu
rozstrzygnąć przed kodem.

## Mapy bramek: bez uwag

- Jedyna różnica to `E21b: [G21a]` → [G19a] w obu mapach.
- Symulacja `gate_guard` na dowodach z `main` (sama obecność i odczyt dowodu): E21a i E21b zielone;
  E21c, E14a, E14b i E14c czerwone.
- Próby w kopii, wszystkie wykryte: dowód G21a przy pozostawionym wpisie przejściowym, G21b bez
  G21a, G21a bez G20c, G21b zapisana wcześniej niż G21a, E21c albo E14a na [G19a], różne mapy.

## Uwagi do projektu i rozstrzygnięcia (asystent)

| Nr  | Waga    | Uwaga                                                                 | Rozstrzygnięcie w `zespol-i-ekran.md`                                                   |
| --- | ------- | --------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| 1   | poważna | Po „Zatrzymaj” nie ma jak wznowić: polecenia właściciela nie istnieją | `owner restart` na serwerze powstaje przed przyciskiem                                  |
| 2   | poważna | Zatrzymanie ≤ 10 s niewykonalne w pętli co minutę                     | osobne zadanie co 3 s z własnym połączeniem; ekran odróżnia „wysłane” od „zatrzymane”   |
| 3   | poważna | Powtórzone „zmniejsz ryzyko” dzieli limity w nieskończoność           | jedna transakcja z wpisem dziennika, jedna oczekująca prośba, 3 na dobę, ważność 15 min |
| 4   | poważna | `goatcash_api` nie może niczego dopisywać                             | osobne konto `goatcash_desk`, prawa per kolumna, bez e-maila w dzienniku                |
| 5   | poważna | Wstrzymanie po newsie przeczy „dowody nie decydują”                   | pole `CycleInput` w silniku, osobny test, limity czasu i liczby; atrapa tylko w testach |
| 6   | średnia | Część G21b znika bez słowa                                            | lista „zostaje do G21b”; mapa likwidacji jako odstępstwo BA-21                          |
| 7   | średnia | Arkusz i przepływ są ze spotu, a mózg handluje kontraktami            | źródło przy liczbie mówi „spot”                                                         |
| 8   | średnia | Świece mózgu nie mają wolumenu                                        | VWAP z transakcji procesu `stream`, okno 60 min                                         |
| 9   | średnia | Niepełne okno po restarcie zbierania                                  | plik minuta po minucie; mniej niż 90% minut = brak dowodu                               |
| 10  | średnia | Próg 30 transakcji, a BA-14 mówi 100                                  | 100                                                                                     |
| 11  | średnia | Dowody mogą opóźnić mózg i użyć danych późniejszych niż decyzja       | liczone po cyklu, z limitem czasu; odcięcie w chwili decyzji; dowód z sumą wpisu        |
| 12  | drobna  | „Kup / sprzedaj”, retencja, procesor, lista coinów, odnośniki         | dopisane                                                                                |
| 13  | drobna  | Nagłówek ADR-0014 i zmiany ADR-0012 bez D3                            | dopisane                                                                                |

Tych poprawek recenzent nie oglądał: zmieniają tylko tekst projektu.

## Czego nie sprawdzono

Przebiegów CI dowodów przez API GitHuba, pełnego CI i zachowania na serwerze.
