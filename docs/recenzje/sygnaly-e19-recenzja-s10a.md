# Recenzja niezależna: S10a pewne prognozy (granice dotknięcia, 30 dni)

Data: 15.12.2026. Recenzent: osobny agent, tylko odczyt, z własnymi skryptami na świecach
eksperymentu. Zakres: `git diff origin/claude/E19-S9-carry 5b97059` (gałąź
`claude/E19-S10-pewne-prognozy`).

## Werdykt recenzenta

**Nie scalać w tej postaci.** Brak zaglądania w przyszłość i ta sama σ w produkcji co
w eksperymencie (sprawdzone co do bitu), ale dwa blokery: kwantyle w konfiguracji liczone inaczej
niż zmierzone w teście (B1) i pewność nieprawdziwa w stanie wahań, który strona sama pokazuje (B2).

## Ustalenia (skrót)

- **B1.** Kwantyle produkcyjne z ogona ramki ułożonej według par (11 par, cała historia od
  2023-03), a nie z 20 par z ostatnich 730 dni jak w walk-forward; np. 30 dni z 0,95: 2,65
  w konfiguracji wobec 1,74 w procedurze testu. Błąd był już w S8 dla `quantiles_z`.
- **B2.** σ_EWMA wraca do średniej: przy wahaniach niższych niż mediana z 30 dni pasmo 90% na
  24 h trafiało w 85,4%, przy wyższych w 93,7% (dotknięcie w dół 95%: 93,2% / 97,2%).
  Poprawka: conformal warunkowy w koszykach r = σ_EWMA / mediana σ z 30 dni.
- **W1.** Zdanie z S8 „Z 95% pewnością nie spadnie poniżej X” zmierzono na cenie zamknięcia po H,
  a brzmi jak cała droga (dołek nie zszedł poniżej X w 88,4% / 86,9% / 84,0% przypadków).
- **W2.** 30 dni: ok. 35 niezależnych miesięcy, a nie ~20 000 przypadków; wybór i pomiar na
  tych samych danych; przedział blokowy np. dotknięcie w dół 95%: 90,5–97,7%.
- **W3.** Kalibracja tylko z decyzji o 00:00 UTC, a produkcja liczy o dowolnej godzinie (o 12:00
  dotknięcie w dół 95% na 24 h → 93,96%).
- **D1.** `reliable` przepuszczała wpis bez lat. **D2.** Liczba prognoz na 30 dni na sztywno
  w stronie. **D3.** Brak testu e2e nowej sekcji. **D4.** Docstringi opisywały kalibrację,
  której kod nie robił. **D5.** Brak chwili startu i źródła „ani razu”. **D6.** Zwrot przez
  lukę: produkcja go pomija, skrypt wstawiał 0.

## Poprawki (15.12.2026, asystent; zgoda ogólna właściciela 15.12.2026)

| Ustalenie | Stan       | Co zrobiono                                                                                                                                                                                                                                                                 |
| --------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1        | poprawione | `final_quantiles`: `calibration_mask` w chwili końca danych, wszystkie pary, ten sam koszyk; liczba przypadków kalibracji w konfiguracji; test na ramce dwóch par (pada na sposobie sprzed poprawki). Dotyczy też pasm z S8.                                                |
| B2        | poprawione | Koszyki wahań (po ponownej recenzji pięć: < 0,75; 0,75–0,9; 0,9–1,15; 1,15–1,5; ≥ 1,5) z osobnymi kwantylami i pomiarem; produkcja wybiera koszyk z σ i mediany w chwili prognozy (bez mediany: brak prognoz); `volatility_regime` w API; test.                             |
| W1        | poprawione | „Z 95% pewnością za 24 godziny / za 7 dni nie będzie niżej (wyżej) niż X”; „ani razu” tylko dla granic dotknięcia; test Vitest.                                                                                                                                             |
| W2        | poprawione | Pokrycie według lat, liczba miesięcy i dolna granica przedziału z bootstrapu bloków 3 miesięcy w raporcie i konfiguracji; reguła wymaga dolnej granicy ≥ poziom − 2 pkt proc.; na stronie „w najgorszym roku …”. Po poprawce na 30 dni nic nie przechodzi i strona to mówi. |
| W3        | poprawione | Decyzje co 6 h (00, 06, 12, 18 UTC) w kalibracji i pomiarze.                                                                                                                                                                                                                |
| D1        | poprawione | Brak lat albo przedziału = nie pokazujemy; test odwrócony.                                                                                                                                                                                                                  |
| D2        | poprawione | `omitted` w API (dla horyzontu i 30 dni), strona wyświetla tę liczbę.                                                                                                                                                                                                       |
| D3        | poprawione | Test Playwright w `e2e/kino.spec.ts` (sekcja 30 dni, pominięte, chwila startu).                                                                                                                                                                                             |
| D4        | poprawione | Docstringi skryptu i `ConfidentView`.                                                                                                                                                                                                                                       |
| D5        | poprawione | „Prognozy liczone od … (zamknięcie ostatniej świecy 1 h); „ani razu” na dołkach i szczytach świec 1 h”.                                                                                                                                                                     |
| D6        | poprawione | Skrypt pomija zwroty przez lukę jak produkcja (σ i mediana z 30 dni).                                                                                                                                                                                                       |

Wyniki po poprawkach: `docs/praca/raport-sygnaly-s10.md`.

## Ponowna recenzja (commit 68b837a)

Werdykt: bez blokerów; B1, W3, D1–D4 i D6 naprawione naprawdę (kwantyle w konfiguracji
odtworzone niezależnie, σ, mediana i koszyk ze skryptu równe `simulate` i `bucket_of` co do
bitu, decyzje o 03/09/15/21 UTC zgodne z konfiguracją). Pozostałe ustalenia i poprawki:

| Ustalenie                                                                                                   | Stan       | Co zrobiono                                                                                                                                                                                                                                 |
| ----------------------------------------------------------------------------------------------------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1: na skrajach trzech koszyków pewność nadal za niska (24 h, r < 0,75: pasmo 90% → 87,0%; 1,15–1,5: 88,1%) | poprawione | Pięć koszyków (< 0,75; 0,75–0,9; 0,9–1,15; 1,15–1,5; ≥ 1,5), eksperyment od nowa; reguła bez zmian; testy produkcji dla każdego koszyka i granic.                                                                                           |
| W2: tekst „Na 30 dni” podawał nieprawdziwy powód; ten sam tekst przy nieznanym koszyku                      | poprawione | Powód = warunki reguły (całość, każdy rok, dolna granica przedziału); liczba miesięcy z API (`months`); koszyk bez pomiaru w konfiguracji = `volatility_regime` null i osobny tekst „brak danych albo pomiaru”, a nie „nie przeszły testu”. |
| D1: atrapy tej samej chwili w różnych koszykach                                                             | poprawione | `scripts/atrapy_przyszlosci.py` w repo, jeden koszyk na walutę dla obu horyzontów, prognoza wahań zgodna z koszykiem.                                                                                                                       |
| D2: dwa opisy wahań (próg 1 i koszyki)                                                                      | poprawione | Pierwsze zdanie: „Wahania teraz: … (zakres mediany z 30 dni)”; prognoza doby: „większe / mniejsze niż mediana z ostatnich 30 dni”.                                                                                                          |
| D3: wybór prognoz na tym samym teście, progi koszyków po obejrzeniu danych                                  | zapisane   | Ograniczenie w raporcie S10a; pełne rozwiązanie: sprawdzenie na nowych miesiącach.                                                                                                                                                          |
| D4: brak źródła „ani razu”                                                                                  | poprawione | „na dołkach i szczytach świec 1 h ceny referencyjnej (mediana giełd, jak na wykresie)”.                                                                                                                                                     |
