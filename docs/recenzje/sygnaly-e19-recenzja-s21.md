# Recenzja S21 wersja 2 (put tygodniowe Deribit, O1v2–O6v2), 17.12.2026

Zakres: preregistracja (sekcja „Wersja 2”), `ml/sygnaly/s21_opcje_v2.py`, `s21_opcje.py`
(net_return, stats), `s19_fabryka.py` (bootstrap, holm), `dane_opcje_s21v2.py`, dane
`data/s21v2/`, `docs/praca/raport-sygnaly-s21/wynik.json`. Wszystko przeliczyłem drugi raz
własnym kodem prosto z surowych plików (skrypty w tym katalogu: niezal.py, t1–t8.py).

## Ustalenia

1. **OK: wynik da się odtworzyć niezależnie.** Mój kod (osobny parser nazw z wyrażeniem
   regularnym, delta z `statistics.NormalDist`, własna funkcja kosztów) daje dla wszystkich
   6 hipotez te same instrumenty i ten sam `net` (różnica < 1e-12) oraz te same n
   (107/106/103/105/103/95). Preregistracja wymagała tego dla dwóch hipotez.
2. **OK: kod jest zgodny z preregistracją v2.** Okno [F 08:00, F 09:00) (`s21_opcje_v2.py:96-104`,
   pobieranie `dane_opcje_s21v2.py:41-43` z końcem włącznie −1 ms), termin F+7 z nazwy
   (`:98,106`), tylko `direction == "sell"` (`:103`), |Δ+δ| ≤ 0,05 i Δ = N(d1)−1 z `index_price`,
   `iv`, r = 0, τ/365 dni (`:87-92,110-111`), najwcześniejsza, remis: niższy K (`:115`),
   koszty bez zmian z v1 (`s21_opcje.py:145-151`), blok 4, B 10 000, ziarno 21, Holm m = 6,
   lata 2025 i 2026 (`s21_opcje_v2.py:51,148-156`). Testy: 6/6 zielone.
3. **OK: daty i zaglądanie w przyszłość.** Klucz `delivery.json` to dzień dostawy o 08:00 UTC:
   |cena dostawy(F)/index pierwszej transakcji po 08:00 − 1| ma medianę 0,10% (BTC) i 0,10%
   (ETH), a dla dnia F−1 i F+1 mediana 1,2–1,8%. S_T jest więc z właściwego dnia F+7. Ręcznie
   sprawdzona najgorsza obserwacja O6v2 (2026-01-30, ETH-6FEB26-2700-P): transakcja sell
   08:09:27 UTC, cena 0,027 ETH, index 2736,36, S_T 1902,5 → net −26,884%, zgodnie z plikiem.
   Wszystkie transakcje w plikach leżą w oknie; wybór korzysta tylko z danych z W.
4. **Drobny: stronicowanie `st = ostatni ts + 1`** (`dane_opcje_s21v2.py:69`) może zgubić
   transakcje z tej samej milisekundy na granicy strony (109 plików ma ≥ 1000 transakcji).
   Znalazłem 22 luki `trade_seq` na 244 749 transakcji, w tym 3 w putach terminu F+7. Wszystkie
   są po wybranej transakcji, więc żadna obserwacja się nie zmienia. Sumy SHA-256 są zgodne
   (214 plików, `wynik.json` = `sha256.json`).
5. **Istotny (dla opisu, nie dla wniosku): brakujące tygodnie skupiają się w spadkach.**
   W O6v2 w 12 brakujących tygodniach ETH zmienił się średnio o −5,2% (we wszystkich tygodniach
   −0,4%). Braki w O3/O4/O5 też są w spadkach (−3,4%, −5,4%, −8,1%). Brak nie wynika z wiedzy
   o przyszłości: zależy tylko od transakcji w W. Ale **zawyża** wynik O6v2: po uzupełnieniu
   braków najbliższą deltą (dowolna strona transakcji) średnia O6v2 spada z +0,22% do
   −0,12% (p5 −0,99%). Nawet w skrajnie optymistycznym założeniu (każdy brak = najlepszy tydzień
   +4,96%) O6v2 ma średnią +0,75%, p = 0,088, p5 = −0,22%, czyli nadal nie przechodzi.
   Wniosek: braki nie mogą zmienić werdyktu, a jedyna dodatnia średnia jest częściowo efektem
   braków. Warto to dopisać w raporcie.
6. **OK: koszty nie są przyczyną wyniku.** Wpływ kosztów to ok. 0,04–0,05 pp tygodniowo.
   Przy zerowych kosztach p5 wynosi od −0,47% (O1) do −0,79% (O5), a średnie są od −0,18% do
   +0,27%. Przy cenniku Deribit (0,03% z limitem 12,5%, dostawa 0,015%, bez zamiany) wyniki
   prawie się nie zmieniają (O6v2 +0,235%, p5 −0,67%). Żadna hipoteza nie ma p5 > 0.
7. **OK: sposób wejścia nie jest przyczyną wyniku.** Nawet przy sprzedaży po `mark_price`
   (cena lepsza od bid o 1,5–7% w medianie) i zerowych kosztach wszystkie p5 są < 0
   (najlepsze O6v2: +0,30%, p5 −0,61%). Inne warianty też nie przechodzą: ostatnia transakcja
   w oknie, najbliższa delta zamiast najwcześniejszej i wykluczenie transakcji block, combo
   i liquidation (2–8 takich wejść na hipotezę). Delta z indeksu zamiast z kontraktu
   terminowego przy terminie 7 dni przesuwa się o tysięczne, poniżej tolerancji 0,05.
8. **OK: statystyka.** p = (#{m* − x̄ ≥ x̄} + 1)/(B + 1) to poprawne jednostronne p
   z wycentrowanego bootstrapu (`s21_opcje.py:212`). p5 to 5. kwantyl średnich (W1).
   Bootstrap stacjonarny działa po okręgu z prawdopodobieństwem skoku 1/blok (Politis i Romano).
   Holm jest standardowy (monotoniczny, obcięty do 1). Moje ziarno na hipotezę daje p różne
   o ≤ 0,003. Min p = 0,35, więc po Holmie wszystkie p = 1,0 (zgodnie z wynikiem).
9. **Drobny (kontekst):** okno 2024-11 – 2026-12 to głównie bessa (średni tydzień BTC −0,51%,
   ETH −0,40%; BTC ok. 95 tys. → 45 tys. USD). Wynik znaczy „brak przewagi w tym oknie i przy
   wejściu po bid”, a nie „premia za zmienność nie istnieje”. Preregistracja to zastrzega;
   raport powinien to powtórzyć.

## Werdykt

Wniosek „żadna hipoteza nie przechodzi, Brak sygnału” jest **poprawny i odporny**. Nie
znalazłem błędu krytycznego. Wynik odtwarza się co do cyfry. Daty i ceny dostawy są
prawidłowe. Wniosku nie zmieniają ani koszty (także zerowe), ani cena `mark_price`, ani inny
wybór transakcji. Braki danych działają na korzyść hipotezy, nie przeciw niej. Do raportu
warto dopisać pkt 5 (braki w tygodniach spadków; O6v2 po uzupełnieniu −0,12%) i pkt 9.

## Odpowiedź asystenta (17.12.2026)

- **Pkt 4, poprawione.** Stronicowanie zaczyna teraz kolejną stronę od czasu ostatniej transakcji, a powtórzenia usuwa `trade_id`. Gdy cała strona przypada na jedną milisekundę, pobieranie kończy się błędem zamiast cicho przerwać. Są na to 2 nowe testy, a mutacja „+1 ms” jest wyłapana.
- **Dane pobrane ponownie.** Odzyskano 25 transakcji w 18 plikach.
- **Sprostowanie do pkt 4:** jedna z odzyskanych transakcji zmienia obserwację. O1v2 z 29.08.2025, ta sama milisekunda i ta sama cena wykonania, ma cenę 0,0018 zamiast 0,0016. Średnia O1v2 zmienia się z −0,2141% na −0,2139%, a p z 0,891 na 0,890. Remis „ta sama ms i K” rozstrzyga teraz jawnie wcześniejszy `trade_seq` (doprecyzowanie w preregistracji i test).
- **Wynik końcowy** (`wynik.json`) jest policzony na poprawionych danych. Niezależne przeliczenie 4 hipotez jest znowu zgodne co do cyfry. Werdykt bez zmian.
- **Pkt 5 i 9** są dopisane w raporcie (`docs/praca/raport-sygnaly-s21.md`).
