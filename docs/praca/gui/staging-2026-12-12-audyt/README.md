# Staging 12.12.2026: zrzuty w audycie końcowym rozszerzenia

Zrzuty `https://app.goatcash.app` w audycie końcowym rozszerzenia (ponownym, 12.12.2026),
wdrożenie `deploy-staging` z `main` `0f98e64` (po #309 budżet narratora, #310 odstęp tytułu,
#311 konto i dane, #307 i #308 z innej rozmowy: przejście i koza z cząstek). Każdy plik to
pierwszy ekran strony. Chromium (Playwright), `pl-PL`, strefa Europe/Warsaw, ograniczony
ruch (scena statyczna); 1440×900 i 390×844 przy gęstości 2, obraz zmniejszony do 1400 px
szerokości (telefon 780 px).

Test dymny tym samym skryptem (14 wejść): każda strona odpowiada 200, ma tytuł `h1`
i stopkę z informacją, że to nie porada; nigdzie nie ma przewijania w poziomie; 0 błędów
JavaScript na stronach.

| Strona                        | 1440                            | 390                            |
| ----------------------------- | ------------------------------- | ------------------------------ |
| Strona główna `/`             | ![](glowna-1440-gora.jpg)       | ![](glowna-390-gora.jpg)       |
| Przegląd rynku `/rynek`       | ![](rynek-1440-gora.jpg)        | ![](rynek-390-gora.jpg)        |
| Aktywo BTC                    | ![](aktywo-btc-1440-gora.jpg)   | ![](aktywo-btc-390-gora.jpg)   |
| Trafność modeli `/metody`     | ![](metody-1440-gora.jpg)       | ![](metody-390-gora.jpg)       |
| Laboratorium strategii        | ![](laboratorium-1440-gora.jpg) | ![](laboratorium-390-gora.jpg) |
| Zapytaj rynek (niezalogowany) | ![](zapytaj-1440-gora.jpg)      | ![](zapytaj-390-gora.jpg)      |
| Polityka prywatności          | ![](prywatnosc-1440-gora.jpg)   | ![](prywatnosc-390-gora.jpg)   |

Widoków po zalogowaniu (czat z odpowiedzią, generator, „Moje konto”) nie ma: asystent nie
loguje się do usług zewnętrznych, a konto Google i poczta są krokiem właściciela (runbook
`docs/runbooks/logowanie-i-ai-staging.md`). Te widoki pokazują zrzuty z atrapy w CI
(`docs/praca/gui/kino/`, `docs/praca/gui/ai/`).
