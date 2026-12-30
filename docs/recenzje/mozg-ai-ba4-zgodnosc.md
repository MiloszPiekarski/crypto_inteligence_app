# Recenzja: sprawdzian zgodności biurka z badaniem (BA4, ADR-0014 BA-24)

Data: 30.12.2026. Recenzent: osobny agent, tylko odczyt, bez serwera i GitHuba. Zakres: `brain compare`, akcja
`zgodnosc` w `brain-switch.yml`, testy i opis.

**Werdykt pierwszej wersji:** rachunek pojedynczej transakcji poprawny, ale „zgodne” zapadało także wtedy, gdy
biurko gubiło transakcje. Nie używać jako dowodu BA4 przed poprawkami W1–W4.

| Nr  | Uwaga                                                                                   | Co zrobiono                                                                                                |
| --- | --------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| W1  | zgubiona albo niezamknięta transakcja niewykryta (usunięte 6 z 7, nadal „zgodne”)       | naprawione: punktem wyjścia są karty ze zgodą; brak końca ponad 10 minut po końcu w badaniu to niezgodność |
| W2  | „zgodne” mimo innego końca, innej minuty i brakujących okazji                           | naprawione: ten sam koniec w tej samej minucie dla każdej transakcji, wspólne co najmniej 99% okazji       |
| W3  | niezgodność opisana jako „za mało danych”                                               | naprawione: niezgodność zawsze wygrywa z brakiem danych                                                    |
| W4  | transakcje sprzed okresu wypadały po cichu, a trzy doby nie mieściły transakcji na 72 h | naprawione inaczej niż w propozycji: transakcje sprzed okresu są policzone, a okres ma 6 dób               |
| S1  | brak najnowszych świec dawał fałszywą niezgodność                                       | naprawione: najnowsze świece z tego samego adresu co na żywo, brak końca to błąd                           |
| S2  | pusta strona udawała początek notowań                                                   | naprawione: historia zaczynająca się za późno to błąd pary                                                 |
| S3  | jedna zepsuta para kasowała raport                                                      | naprawione: do dwóch par pominiętych z nazwą i powodem; gdy mózg na nich handlował, „nie da się ocenić”    |
| S4  | stawki co godzinę nie mieściły się na jednej stronie                                    | naprawione: stawki pobierane stronami                                                                      |
| D1  | karta pozwala wejść później niż badanie                                                 | naprawione: badanie zaczyna od minuty z karty, takie wejścia mają osobną liczbę                            |
| D2  | funding jeszcze nieznany w chwili pomiaru                                               | bez zmian: różnica ok. 0,3–0,4 USD na transakcję liczy się do progu 1%; powtórzyć pomiar po rozliczeniu    |
| D3  | stawka spóźniona na pełnej godzinie zmienia okazje `carry`                              | po to zostaje 1% niewspólnych okazji; karta przyjęta na takiej stawce: N2                                  |
| D4  | wyjścia na raty                                                                         | jawna niezgodność z opisem zamiast błędnego wyniku (funkcja jest wyłączona)                                |
| D5  | wspólny skaner i koszty                                                                 | zapisane w BA-24 jako granica sprawdzianu                                                                  |

## Druga runda

Werdykt: W1–W4, S1 i S3 zamknięte, fałszywego „zgodne” nie udało się już uzyskać. Zostały fałszywe alarmy:

| Nr  | Uwaga                                                                       | Co zrobiono                                                                                                  |
| --- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| N1  | mózg, który stoi, wyglądał jak biurko gubiące transakcje                    | naprawione: 10 minut liczy się do ostatniego cyklu mózgu, a raport mówi, od kiedy mózg nie pracuje           |
| N2  | karta `carry` przyjęta na stawce sprzed rozliczenia była „nieznana badaniu” | naprawione: koniec liczony z samej karty, osobna liczba; dalej niż 10 minut po rozliczeniu nadal niezgodność |
| N3  | pusta albo urwana historia stawek przechodziła bez błędu                    | naprawione: błąd pary, jak przy świecach                                                                     |
| N4  | próg 99% okazji nie był mierzony na prawdziwym mózgu                        | bez zmian; przy pierwszym przebiegu sprawdzić, czy brakujące okazje to nie brak świecy na żywo               |
| N5  | start w pierwszych sekundach minuty                                         | naprawione: zapas 2 s, jak w pętli mózgu                                                                     |

Z mutacji recenzenta testy pierwszej wersji nie złapały 23 z 33. Testy przepisano, wynik ponownych mutacji jest w
opisie PR. Recenzent nie sprawdził prawdziwych odpowiedzi OKX ani przebiegu na serwerze; to pokaże pierwszy
przebieg akcji `zgodnosc`.

## Pierwszy przebieg na serwerze (30.12.2026, `brain-switch` 52848038826)

N4 zmierzone: wspólnych jest 3374 z 3375 okazji (99,97%), próg 99% zostaje bez zmian. Brakującą okazję (NEAR-USDT,
28.12.2026 15:37) widać tylko na historii. Czy to brak świecy na żywo, nie ustalono: raport tego nie rozróżnia,
a jedna minuta na ponad 4000 nie zmienia oceny.
