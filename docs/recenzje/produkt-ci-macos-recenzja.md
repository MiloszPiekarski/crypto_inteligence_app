# Recenzja: bramki na macOS w 4 grupach (`gate-macos`), 16.12.2026

Niezależny recenzent (osobny agent), zgoda ogólna właściciela 16.12.2026 (CLAUDE.md, „Tryb
ścieżki produktu”, pkt 5: zmiana dotyka wymaganego sprawdzenia `ci-ok`). Zmiana: gałąź
`claude/produkt-ci-macos`, commit recenzowany `ed98945`; poprawki po recenzji w kolejnym
commicie tej gałęzi.

**Werdykt: OK** (bez blokera i bez uwag ważnych; 6 drobnych).

## Co recenzent sprawdził

- `pytest scripts/tests`: 553 zielone; actionlint 1.7.12 (wersja z `install-tools.sh`, suma
  SHA-256 sprawdzona) na `ci.yml`: bez błędów (w tym `join(matrix.bramki, …)` w `env` i `name`,
  `if: matrix.przegladarka`).
- Obejście `ci-ok`: pominięcie `gate-macos` tylko przy `MACOS == "false"` i zielonym `zmiany`;
  pusty output, `cancelled`, `failure` dowolnej grupy i pominięcie przez czerwony `lint` dają
  czerwone; uzasadnienie pominięcia obrazów nie przenosi się na macOS i odwrotnie. Zakres reguły
  `zmiany.sh` bez zmian (`systemy` i `macos` z tej samej zmiennej; stan `ed98945`, wyjście `macos` usunięte w `23ffef1`).
- Mutacje: `zbedne.get → True`, `|| true` w pętli, inny warunek kroku Chromium, `always()` w `if`
  joba, zawężenie reguły w `zmiany.sh`: wyłapane przez testy.
- Zakres na macOS: te same 19 bramek, każda raz; ten sam `PATH`; libomp; Chromium dla grupy
  panelu (zgodnie z wykrywaniem celów Playwright). Krok listy testów migracji G2 zniknął z macOS
  bez straty (`migration` ma `skip_on_ci_os: [macOS]`).
- Stan po poprzedniej bramce w grupie: pokrycie tylko w G1 (sama w grupie), `reports:` to pliki
  w repo, Playwright ma osobny katalog wyników na cel, `auth-e2e-test` czyści swój plik, każdy
  serwer panelu budowany od nowa (`reuseExistingServer: false` w CI). Bez drogi do fałszywej
  zieleni; pozostały stan może dać najwyżej fałszywą czerwień.
- Zależności od nazw: ruleset wymaga tylko `ci-ok` i `gate-guard`; `gate_guard` i `gate_pass`
  używają „8 bramka G<nr> (ubuntu-latest)” (bez zmian); `wait-for-ci.sh` patrzy na `ci-ok`;
  nic nie pobiera artefaktów `gate-G<nr>-macos-15`.
- Dane w komentarzu sprawdzone przez API (kolejka do 207 min: G8p2, utworzony 15:08:13,
  start 18:35:13).

## Ustalenia i co z nimi zrobiono

| Nr  | Ustalenie (drobne)                                                                  | Rozstrzygnięcie                                                                                                                   |
| --- | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Pusta lista bramek grupy dawała zielony krok                                        | Poprawione: strażnik w kroku (`::error::pusta lista bramek grupy`), testy pustej grupy i `env`                                    |
| 2   | Warunek `RUNNER_OS` zbędny; jego zepsucie (bez `/bin:/usr/bin`) przechodziło testy  | Poprawione: `export PATH` bez warunku; atrapa `make` jako funkcja bash zapisuje `PATH` i test wymaga `/bin:/usr/bin:` na początku |
| 3   | Brak testów na libomp i `continue-on-error`                                         | Poprawione: test wymaga kroku libomp i braku `continue-on-error` na jobie i krokach                                               |
| 4   | Zapas czasu grupy panelu ok. 1,5× przy spowolnieniu runnera 1,4–1,7×                | Poprawione: limit z macierzy (`limit`): panel 75 min, reszta 60; dane w komentarzu z pomiaru recenzenta                           |
| 5   | Nieaktualne opisy (`testy.md:108`, komentarz nad `gate`, docstring testu limitu G1) | Poprawione                                                                                                                        |
| 6   | Test kroku przez `bash -e` zamiast `bash --noprofile --norc -eo pipefail`           | Poprawione                                                                                                                        |

Po poprawkach: mutacje „bez `PATH`”, „bez strażnika pustej listy”, „`continue-on-error`”,
„bez libomp” wyłapane; `pytest scripts/tests`: 553 zielone.

## Zmiana po recenzji: bez `scripts/ci/zmiany.sh`

Próbne scalenie z otwartymi gałęziami pokazało konflikt w `scripts/ci/zmiany.sh` z PR #350
(Mózg AI, M1), który wprowadza decyzję właściciela 16.12.2026 „bramki macOS tylko na main”
(w PR tylko z etykietą `macos`). Plik należy do otwartego PR innej rozmowy, więc ta zmiana
go nie dotyka: job `gate-macos` i `ci-ok` czytają istniejące wyjście `systemy`
(`contains(needs.zmiany.outputs.systemy, 'macos-15')`; w `ci-ok` `MACOS` = "false" tylko przy
dokładnym `["ubuntu-latest"]`, "true" przy `macos-15`, inaczej "" = czerwone). Nowy test
`test_systemy_output_matches_ci_ok_expression` wiąże format wyjścia skryptu z wyrażeniem
w `ci-ok`. Obie zmiany się uzupełniają: #350 zdejmuje macOS z PR-ów, ta skraca przebieg macOS
na `main` z 19 jobów do 4 (wdrożenie staging czeka na CI do 120 min). actionlint (z shellcheck)
i zizmor z `make tools`: bez uwag.

## Runda 2 recenzji (`a69f70d`, `23ffef1`): OK

- Wyrażenie `MACOS` w `ci-ok` i `if` joba `gate-macos` sprawdzone dla wszystkich wartości
  `systemy`: `["ubuntu-latest"]` → "false" (pominięcie tylko przy zielonym `zmiany`);
  z `macos-15` → "true" (pominięcie = czerwone); pusty (czerwony lub anulowany `zmiany`) → ""
  (czerwone z dwóch powodów); każdy inny format → "" (czerwone). Porównanie bez rozróżniania
  wielkości liter przepuszcza tylko „sam Linux” wielkimi literami, czego skrypt nie wypisuje.
  Mutacje „`MACOS: 'false'` na stałe” i „`contains(…, 'macos')`” wyłapane.
- Próbne scalenie z #350 bez konfliktów; na scalonym drzewie 84 testy zielone, actionlint
  bez błędów; reguły spójne: PR bez etykiety `macos` → `gate-macos` pominięty z uzasadnieniem,
  z etykietą i na `main` → 4 grupy.
- Wszystkie 6 uwag rundy 1 zaadresowane poprawnie (mutacje „bez strażnika”, „bez `export`”,
  „panel 60 min” padają); `pytest scripts/tests`: 554 zielone.
- Uwaga do #350 (nie do tej zmiany): `on.pull_request` bez typu `labeled`, więc etykieta
  `macos` działa od następnego pushu; to tylko mniej sprawdzeń w PR, zgodnie z decyzją
  właściciela.
- Rekomendacja: przed scaleniem zielone 4 grupy w CI tego PR (pierwszy prawdziwy przebieg).

## Czego recenzent nie sprawdził

Prawdziwego przebiegu `gate-macos` na GitHubie (pokaże go CI tego PR: `ci.yml` w zmianie, więc
macOS biegnie; przed scaleniem log każdej z 4 grup ma pokazać sekcje `make gate G=…`: 1/4/9/5),
shellcheck kroków `run:` (robi to `make audit` w CI), zachowania `needs.<job>.result` przy
`continue-on-error` (zakazane testem), rulesetu na żywo i limitu 5 runnerów macOS planu Free
(przyjęty z pomiaru kolejki).
