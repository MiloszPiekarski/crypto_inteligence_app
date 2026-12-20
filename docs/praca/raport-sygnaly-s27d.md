# S27d: panel „Co może się stać w ciągu 24 h” w ±3 pkt (decyzja S47)

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026 i 19.12.2026 („wszystko ma działać na tip
top … poprawność wyników ma być na poziomie 75% co najmniej”). Panel należał do rozmowy 04
(agenci, fuzja), która nie ruszyła; ścieżka sygnałów przejmuje go (wpis w
`docs/produkt/koordynacja.md`), bo była to jedyna znana liczba na stronie poza ±3 pkt.

## Problem (pomiar S27c, `raport-sygnaly-s27c-pomiar.md`, pkt 3)

Zakres „8 na 10” i szanse ruchu o więcej niż 5% powstawały z pięciu kwantyli oceny łącznej
(w praktyce kwantyli agenta Ryzyko, bo jego waga przekracza połowę mediany ważonej), liniowo
między nimi. W teście 2024–2026 zakres obejmował **86,2%** dni zamiast 80%, a szanse ruchu
w koszach 10–30% były zawyżone o **4,5–6,2 pkt**.

## Zmiana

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

## Pomiar dokładnie tej funkcji (`ml/sygnaly/s27d_panel.py`)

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

## Zastrzeżenia (jawnie)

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
uv run python ml/sygnaly/s27c/ryzyko.py . <dane> ryzyko.npz
uv run python ml/sygnaly/s27d_panel.py ryzyko.npz
```

Test `tests/api/test_api_outlook.py` pilnuje, że blok „checked” w konfiguracji równa się raportowi
i mieści się w ±3 pkt.
