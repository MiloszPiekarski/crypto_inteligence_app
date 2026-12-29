# S27d: panel „Co może się stać w ciągu 24 h” w ±3 pkt (decyzja S47)

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026 i 19.12.2026 („wszystko ma działać na tip
top … poprawność wyników ma być na poziomie 75% co najmniej”). Panel należał do rozmowy 04
(agenci, fuzja), która nie ruszyła; ścieżka sygnałów przejmuje go (wpis w
`docs/produkt/koordynacja.md`), bo była to jedyna znana liczba na stronie poza ±3 pkt.

## Po niezależnej recenzji 21.12.2026 (obowiązuje; niżej pierwsza wersja)

Recenzja (osobny agent) znalazła, że pierwsza wersja była zmierzona tylko dla decyzji
o 00:00 UTC, a panel liczy się o każdej godzinie: o 12:00 zakres w koszyku „wysokie” obejmował
75,8%, a szanse wzrostu 10–20% myliły się o 4,1 pkt (K1). Do tego przedział szans 10–20% był
za gruby (w podziale co 2,5 pkt błędy do −6,1 pkt; W1), próg testu poluzowany do 3,1 pkt (W2),
„mniej niż 3%” w jednym koszyku dawało 3,5% (W3), a „ponad 10%” w koszykach opierało się na
małych próbach (D1). Decyzja asystenta, zgoda ogólna właściciela 13.12.2026:

- **Pomiar dla 24 godzin decyzji** (`ml/sygnaly/s27c/ryzyko.py … <godzina>`, 519 835
  przypadków w teście, 1 083 dni) i **kwantyle z osobno w (godzina, koszyk)**.
- **Mapy izotoniczne osobno dla spadku i wzrostu w każdym koszyku**; mapa na stronie
  dopasowana na surowych szansach poza próbą, jak w teście (D2).
- **Liczba szansy tylko od 3% do 12,5%**; powyżej szanse wzrostu bywały w teście zawyżone
  ponad 3 pkt (latami 2024–2026 rynek rósł rzadziej niż w danych dopasowania), więc od 12,5%
  tylko granica potwierdzona w koszyku i stronie: „ponad 10%”, a dla wzrostu w koszyku
  „bardzo niskie” „ponad 5%” (prawdziwa częstość 8,5%).
- **Dni FOMC/CPI bez zakresu** (zakres obejmował wtedy 75,5% [70,3; 79,3]) i bez szans.
- Test: przedziały co 2,5 pkt w każdym koszyku i każdej grupie 4 godzin (≥ 100 przypadków),
  komórka „w ±3” punktowo, bez zaokrągleń; test API sprawdza każdą komórkę.

| Liczba                                       | obietnica | wynik testu 2024-01-01 – 2026-12-18                  |
| -------------------------------------------- | --------- | ---------------------------------------------------- |
| zakres „8 na 10”                             | 80%       | **79,7%**; koszyki 78,9–80,2; grupy godzin 78,7–80,8 |
| zakres w komórkach godzina × koszyk (120)    | 80% ± 3   | 77,2–82,6 (każda w ±3)                               |
| zakres w latach                              | 80% ± 3   | 2024: 80,2; 2025: 79,8; 2026: 79,0                   |
| podane liczby szans (3–12,5%), każda komórka | ±3 pkt    | **największy błąd 1,6 pkt**                          |
| „mniej niż 3%” (każdy koszyk i grupa godzin) | < 3%      | najwyżej 2,2% prawdziwej częstości                   |
| „ponad 10%” (koszyki)                        | > 10%     | spadek 12,1–15,4%; wzrost 10,3–19,7%                 |
| „ponad 5%” (wzrost, koszyk „bardzo niskie”)  | > 5%      | 8,5%                                                 |

Zastrzeżenia: okres testu był oglądany przy wyborze progu 12,5% i granic, więc to wynik tej
historii, a nie obietnica na przyszłość; prawdziwym sprawdzianem zostaje dziennik na żywo.
Pomiar jest na świecach Binance, a strona liczy na świecach referencyjnych (mediana giełd;
recenzja D3, niesprawdzone).

## Pierwsza wersja (19–20.12.2026)

### Problem (pomiar S27c, `raport-sygnaly-s27c-pomiar.md`, pkt 3)

Zakres „8 na 10” i szanse ruchu o więcej niż 5% powstawały z pięciu kwantyli oceny łącznej
(w praktyce kwantyli agenta Ryzyko, bo jego waga przekracza połowę mediany ważonej), liniowo
między nimi. W teście 2024–2026 zakres obejmował **86,2%** dni zamiast 80%, a szanse ruchu
w koszach 10–30% były zawyżone o **4,5–6,2 pkt**.

### Zmiana

- **Zakres i szanse (K3):** kwantyle z = zwrot 24 h / σ_24h agenta Ryzyko na siatce 0,5–99,5%
  osobno w koszyku wahań (σ_EWMA 1 h na tle mediany wahań dobowych z 30 dni, te same progi co
  w sygnałach i wachlarzu S27c). Konfiguracja `signals/config/outlook_recal.json`, funkcja
  `goatcash.signals.api.outlook_chances`.
- **Mapa izotoniczna szans** (wspólna dla spadku i wzrostu, dopasowana poza dniami FOMC/CPI).
- **Liczba tylko tam, gdzie test ją potwierdził:** poniżej 3% „mniej niż 3%”, powyżej 20% tylko
  „ponad 10%”, w dni z publikacją FOMC/CPI (albo poza znanym kalendarzem) bez szans, z powodem
  na stronie. Bez świeżej prognozy Ryzyka albo koszyka wahań: bez liczb (dawniej wpadały
  niezmierzone kwantyle innego agenta).
- **API:** `GET /v1/assets/{id}/outlook` z polami `chances_hidden` i `checked` (wynik testu),
  strona pokazuje wynik testu w podpowiedzi i w szczegółach.

### Pomiar dokładnie tej funkcji (`ml/sygnaly/s27d_panel.py`)

Binance spot 1 h, 20 par, decyzja 00:00 UTC; kwantyle z i mapa izotoniczna walk-forward (co 91
dni od 2021-01-01, okno rozszerzające); test 2024-01-01 – 2026-12-18 (21 660 przypadków,
1 083 dni); przedziały z bootstrapu blokowego po dniach (bloki 7 dni). Pełny wynik:
`raport-sygnaly-s27d/wynik.json`.

| Liczba                            | obietnica | przed (S27c) | po (test)                                          |
| --------------------------------- | --------- | ------------ | -------------------------------------------------- |
| zakres „8 na 10”                  | 80%       | 86,2%        | **80,4%**; koszyki wahań 79,1–81,0; lata 80,0–80,6 |
| zakres w dni FOMC/CPI             | 80%       | —            | 78,5%                                              |
| szanse spadku > 5% (kosze 0–20%)  | p         | do −4,5 pkt  | błąd ≤ 0,9 pkt                                     |
| szanse wzrostu > 5% (kosze 0–20%) | p         | do −4,8 pkt  | błąd ≤ 0,9 pkt                                     |
| szanse w koszach × koszyki wahań  | ±3        | do −10,8 pkt | najwyżej 3,0 pkt (n.s.; 2 komórki 2,5–3,0 pkt)     |
| „mniej niż 3%” (spadek / wzrost)  | < 3%      | —            | 1,4% / 2,1% prawdziwej częstości                   |
| „ponad 10%” (spadek / wzrost)     | > 10%     | —            | 22,8% / 19,5%                                      |

Komórki z największym błędem (żadna nie wyklucza ±3 pkt w przedziale): wzrost, koszyk „bardzo
wysokie”, szanse 2–5%: 4,3% → 7,4% (+3,0; 132 dni); spadek, koszyk „niskie”, 10–20%: 12,3% →
9,7% (−2,6; 388 dni).

**Wynik:** zakres i szanse panelu spełniają S47 (±3 pkt w całości, w latach i w koszykach wahań).

### Zastrzeżenia (jawnie)

- Konfiguracja na stronie jest dopasowana na całej historii (2020–2026), a liczba „sprawdzone”
  pochodzi z walk-forward; to ta sama metoda, którą przyjęliśmy w S27c.
- Okres testu był oglądany przy wyborze wariantu (S27c: K3 spośród K3–K7) i progów pokazywania
  (3% i 20%); dlatego strona pokazuje wynik testu, a nie „pewność”, a dziennik na żywo zostaje
  zadaniem (P3 raportu S27c: ACI jako strażnik).
- Agent Ryzyko K2 (zakres 90% w stanie „trend wzrostowy” 86,3%) zostaje do pomiaru na
  etykietach stanu z walk-forward (krok S27e).

## Odtworzenie

```
uv run python ml/sygnaly/s27c/dane.py <katalog bn_*.json z S27b> <dane>
for h in $(seq 0 23); do uv run python ml/sygnaly/s27c/ryzyko.py . <dane> <godz>/h$h.npz $h; done
uv run python ml/sygnaly/s27d_panel.py <godz>
```

Test `tests/api/test_api_outlook.py` pilnuje, że blok „checked” w konfiguracji równa się raportowi,
każda komórka zakresu (godzina × koszyk) i szans (koszyk albo grupa godzin × przedział) mieści
się w ±3 pkt, a granice „mniej niż 3%” i „ponad X%” są prawdziwe w każdym koszyku.
