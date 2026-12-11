# Staging 11.12.2026: zrzuty po poprawkach interfejsu (E12d)

Zrzuty `https://app.goatcash.app` po scaleniu #281 (interfejs), #283 (perspektywa 24 h z API)
i #287 (czat), wdrożenie `deploy-staging` z `main` `feaab3f`. Każdy plik to pierwszy ekran
strony (pełne strony zostały w sesji asystenta, za duże do repozytorium). Chromium (Playwright),
`pl-PL`, strefa Europe/Warsaw, ograniczony ruch (scena statyczna); 1440×900 i 390×844 przy
gęstości 2, 2560×1440 przy gęstości 1, obraz zmniejszony do 1400 px.

| Strona                        | 1440                            | 2560                            | 390                            |
| ----------------------------- | ------------------------------- | ------------------------------- | ------------------------------ |
| Strona główna `/`             | ![](glowna-1440-gora.jpg)       | ![](glowna-2560-gora.jpg)       | ![](glowna-390-gora.jpg)       |
| Przegląd rynku `/rynek`       | ![](rynek-1440-gora.jpg)        | ![](rynek-2560-gora.jpg)        | ![](rynek-390-gora.jpg)        |
| Aktywo BTC                    | ![](aktywo-btc-1440-gora.jpg)   | ![](aktywo-btc-2560-gora.jpg)   | ![](aktywo-btc-390-gora.jpg)   |
| Trafność modeli `/metody`     | ![](metody-1440-gora.jpg)       | ![](metody-2560-gora.jpg)       | ![](metody-390-gora.jpg)       |
| Laboratorium strategii        | ![](laboratorium-1440-gora.jpg) | ![](laboratorium-2560-gora.jpg) | ![](laboratorium-390-gora.jpg) |
| Zapytaj rynek (niezalogowany) | ![](zapytaj-1440-gora.jpg)      | ![](zapytaj-2560-gora.jpg)      | ![](zapytaj-390-gora.jpg)      |

`przejscia-klatki-1440.jpg`: klatki co 1 s z nagrania przejść bez ograniczenia ruchu (intro
z kozą z logo → strona główna → Przegląd rynku → BTC → powrót), 18,7 s; nagranie WebM
przekazane właścicielowi w rozmowie, bez kopii w repozytorium (rozmiar).

Uwaga z przeglądu: na telefonie między grzbietem grani a tytułem zostaje ok. 100–150 px
pustego tła (P7 zsuwa kadr pod nagłówek); do oceny właściciela, bez zmiany w tej fali.
