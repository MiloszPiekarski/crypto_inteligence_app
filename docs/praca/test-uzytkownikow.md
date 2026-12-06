# Test sposobu prezentacji wyników z 3 osobami (E12b, G12p)

Status: NIE PRZEPROWADZONO

> **⏸ Odłożone do ścieżki produktu:** decyzja właściciela 05.12.2026 („nie robimy test
> z 3 osobami”, ADR-0008). Raport nie jest częścią bramki G12p; szablon, materiały
> i kontrola (`make user-test-report-check`) zostają na ścieżkę produktu.

Raport z testu panelu GoatCash z trzema osobami: 4 zadania kluczowe (Z1–Z4,
[gui/zadania.md](gui/zadania.md)) i kwestionariusz SUS. Materiały do przeprowadzenia testu:
[test-uzytkownikow/](test-uzytkownikow/README.md).

**Zasada:** ten raport zawiera wyłącznie dane z prawdziwych sesji przeprowadzonych przez
właściciela projektu. Asystent nie wpisuje tu wyników, cytatów ani osób, których nie dostał
od właściciela. Dopóki w pliku są niewypełnione pola szablonu, `make user-test-report-check`
jest czerwony. Od decyzji właściciela 05.12.2026 („nie robimy test z 3 osobami”, ADR-0008)
ten test nie jest częścią bramki G12p (zaliczonej bez niego); kontrola wraca w ścieżce
produktu. Kontrola sprawdza kompletność i rachunki
(wynik SUS liczony z odpowiedzi), nie potrafi sprawdzić, czy sesje się odbyły: za to
odpowiada podpisane niżej oświadczenie.

## Przebieg

- Wersja panelu (commit na `main` wdrożony na staging w dniu testu): DO UZUPEŁNIENIA
- Adres: https://app.goatcash.app
- Sposób: sesja moderowana, myślenie na głos, bez podpowiedzi w zadaniach; po zadaniach SUS.
- Oświadczenie: dane w tabelach pochodzą z sesji, które przeprowadził DO UZUPEŁNIENIA
  (imię i nazwisko moderatora) w dniach podanych w tabeli „Uczestnicy”.

## Uczestnicy

Bez danych osobowych: tylko identyfikator, data sesji i doświadczenie z rynkiem kryptowalut
(brak / podstawowe / zaawansowane).

| Uczestnik | Data sesji      | Doświadczenie   | Urządzenie i przeglądarka |
| --------- | --------------- | --------------- | ------------------------- |
| U1        | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA           |
| U2        | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA           |
| U3        | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA           |

## Zadania

Wynik: `wykonane`, `wykonane z pomocą` albo `niewykonane` (kryteria sukcesu:
[gui/zadania.md](gui/zadania.md)). Czas w sekundach od przeczytania zadania do odpowiedzi.

| Uczestnik | Zadanie | Wynik           | Czas (s)        | Uwagi           |
| --------- | ------- | --------------- | --------------- | --------------- |
| U1        | Z1      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U1        | Z2      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U1        | Z3      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U1        | Z4      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U2        | Z1      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U2        | Z2      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U2        | Z3      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U2        | Z4      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U3        | Z1      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U3        | Z2      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U3        | Z3      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |
| U3        | Z4      | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA | DO UZUPEŁNIENIA |

## SUS

Odpowiedzi 1–5 na pytania P1–P10 ([test-uzytkownikow/sus.md](test-uzytkownikow/sus.md)).
Wynik uczestnika: (suma (odpowiedź − 1) dla pytań nieparzystych + suma (5 − odpowiedź) dla
parzystych) · 2,5; zakres 0–100. Kontrola przelicza wynik z odpowiedzi.

| Uczestnik | P1  | P2  | P3  | P4  | P5  | P6  | P7  | P8  | P9  | P10 | Wynik SUS       |
| --------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --------------- |
| U1        |     |     |     |     |     |     |     |     |     |     | DO UZUPEŁNIENIA |
| U2        |     |     |     |     |     |     |     |     |     |     | DO UZUPEŁNIENIA |
| U3        |     |     |     |     |     |     |     |     |     |     | DO UZUPEŁNIENIA |

Średni wynik SUS: DO UZUPEŁNIENIA

Trzy osoby to próba jakościowa: średnia SUS jest opisem tych trzech sesji, nie oszacowaniem
dla populacji użytkowników. Kwestionariusz to robocze tłumaczenie SUS na polski, a nie
walidowana polska adaptacja ([test-uzytkownikow/sus.md](test-uzytkownikow/sus.md)), więc wyniki
nie są wprost porównywalne z normami SUS z literatury.

## Obserwacje

- DO UZUPEŁNIENIA

## Wnioski i zmiany

- DO UZUPEŁNIENIA
