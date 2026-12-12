# Zrzuty sceny „Grań” (E12d, G12p3)

Frontend kinowy „Grań” (ADR-0010, `docs/frontend-kinowy/wizja.md`) zastąpił panel E12b
i E12c pod tymi samymi adresami. Zgodnie z decyzją Z3 planu zamiany
(`docs/frontend-kinowy/plan-zamiany.md`) zamiast nowych makiet w Figmie są **zrzuty wersji
produkcyjnej sceny** każdego widoku i stanu z listy `WIDOKI` (`apps/web/e2e/pomoc.ts`) na
atrapie API, plus stany po zalogowaniu na atrapie OIDC. Pierwszy ekran, JPEG (jakość 72),
żeby repozytorium nie puchło; hi-fi E12a (`gui/eksport/`) zostają jako zapis projektu.
Odstępstwo od makiet przed kodem jest zapisane w ADR-0010. Ponowne wygenerowanie:

    cd apps/web && pnpm build && KINO_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-kina.spec.ts --trace off

Wygląd zrzutów obejrzany 07.12.2026 (asystent, PR #236); zrzuty nie są częścią bramki
(G12p3 sprawdza widoki testami, nie obrazami). Odświeżone 10.12.2026 po poprawkach interfejsu
(strona główna `/` w plikach `page-*`, Przegląd rynku pod `/rynek` w `rynek-*`, nazwy
zakładek prostym językiem, perspektywa 24 h z API).

| Ekran             | Widok i stan                                              | Plik                             |
| ----------------- | --------------------------------------------------------- | -------------------------------- |
| komputer 1440×900 | Strona aktywa, stan „blad”                                | `aktywa-id-blad.jpg`             |
| komputer 1440×900 | Strona aktywa, stan „braki”                               | `aktywa-id-braki.jpg`            |
| komputer 1440×900 | Strona aktywa, stan „dane”                                | `aktywa-id-dane.jpg`             |
| komputer 1440×900 | Strona aktywa: szkielet ładowania (stan „wolno”)          | `aktywa-id-loading-wolno.jpg`    |
| komputer 1440×900 | Strona aktywa, stan „ocena-stara”                         | `aktywa-id-ocena-stara.jpg`      |
| komputer 1440×900 | Strona aktywa, stan „pusto”                               | `aktywa-id-pusto.jpg`            |
| komputer 1440×900 | Zapytaj rynek z odpowiedzią                               | `czat-odpowiedz.jpg`             |
| komputer 1440×900 | Błąd aplikacji (`error.tsx`)                              | `error-awaria-widoku.jpg`        |
| komputer 1440×900 | Generator strategii: podgląd szkicu                       | `generator-podglad.jpg`          |
| komputer 1440×900 | Intro sceny (pierwsze wejście)                            | `intro.jpg`                      |
| komputer 1440×900 | Konto, stan „dane”                                        | `konto-dane.jpg`                 |
| komputer 1440×900 | Konto po zalogowaniu                                      | `konto-zalogowany.jpg`           |
| komputer 1440×900 | Moje konto, Dane: zapisane strategie z usuwaniem (¹)      | `konto-strategie.jpg`            |
| komputer 1440×900 | Laboratorium strategii, stan „blad”                       | `laboratorium-blad.jpg`          |
| komputer 1440×900 | Laboratorium strategii, stan „dane”                       | `laboratorium-dane.jpg`          |
| komputer 1440×900 | Laboratorium strategii: szkielet ładowania (stan „wolno”) | `laboratorium-loading-wolno.jpg` |
| komputer 1440×900 | Laboratorium strategii z wynikiem testu                   | `laboratorium-wynik.jpg`         |
| komputer 1440×900 | Strona główna: szkielet ładowania (stan „wolno”)          | `loading-wolno.jpg`              |
| komputer 1440×900 | Trafność modeli, stan „blad”                              | `metody-blad.jpg`                |
| komputer 1440×900 | Trafność modeli, stan „braki”                             | `metody-braki.jpg`               |
| komputer 1440×900 | Trafność modeli, stan „dane”                              | `metody-dane.jpg`                |
| komputer 1440×900 | Trafność modeli: szkielet ładowania (stan „wolno”)        | `metody-loading-wolno.jpg`       |
| komputer 1440×900 | Trafność modeli, stan „pusto”                             | `metody-pusto.jpg`               |
| komputer 1440×900 | Nie znaleziono (404), stan „dane”                         | `not-found-dane.jpg`             |
| komputer 1440×900 | Strona główna, stan „blad”                                | `page-blad.jpg`                  |
| komputer 1440×900 | Strona główna, stan „dane”                                | `page-dane.jpg`                  |
| komputer 1440×900 | Prywatność, stan „dane”                                   | `prywatnosc-dane.jpg`            |
| komputer 1440×900 | Przegląd rynku, stan „blad”                               | `rynek-blad.jpg`                 |
| komputer 1440×900 | Przegląd rynku, stan „braki”                              | `rynek-braki.jpg`                |
| komputer 1440×900 | Przegląd rynku, stan „dane”                               | `rynek-dane.jpg`                 |
| komputer 1440×900 | Przegląd rynku: szkielet ładowania (stan „wolno”)         | `rynek-loading-wolno.jpg`        |
| komputer 1440×900 | Przegląd rynku, stan „ocena-stara”                        | `rynek-ocena-stara.jpg`          |
| komputer 1440×900 | Przegląd rynku, stan „pusto”                              | `rynek-pusto.jpg`                |
| telefon 390×844   | Strona aktywa                                             | `telefon-aktywa-id.jpg`          |
| telefon 390×844   | Zapytaj rynek z odpowiedzią                               | `telefon-czat-odpowiedz.jpg`     |
| telefon 390×844   | Generator strategii: podgląd szkicu                       | `telefon-generator-podglad.jpg`  |
| telefon 390×844   | Konto po zalogowaniu                                      | `telefon-konto-zalogowany.jpg`   |
| telefon 390×844   | Moje konto, Dane: zapisane strategie z usuwaniem (¹)      | `telefon-konto-strategie.jpg`    |
| telefon 390×844   | Konto                                                     | `telefon-konto.jpg`              |
| telefon 390×844   | Laboratorium strategii                                    | `telefon-laboratorium.jpg`       |
| telefon 390×844   | Trafność modeli                                           | `telefon-metody.jpg`             |
| telefon 390×844   | Strona główna                                             | `telefon-page.jpg`               |
| telefon 390×844   | Zapytaj rynek                                             | `telefon-zapytaj.jpg`            |
| komputer 1440×900 | Zapytaj rynek, stan „dane”                                | `zapytaj-dane.jpg`               |

(¹) Zrzut z testu e2e `konto.spec.ts` („obserwowanie aktywa i zapis strategii…”) na atrapie
API, 12.12.2026 (audyt końcowy rozszerzenia, usuwanie strategii z potwierdzeniem); daty
zapisu pochodzą z atrapy. `zrzuty-kina.spec.ts` ich nie odświeża.
