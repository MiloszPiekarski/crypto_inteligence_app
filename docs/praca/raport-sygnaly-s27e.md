# S27e: wachlarz, szanse dotknięcia i agent Ryzyko w stanach rynku (decyzja S47)

Decyzja asystenta, zgoda ogólna właściciela 13.12.2026 i 19.12.2026. Ciąg dalszy S27c
(`raport-sygnaly-s27c-pomiar.md`), w którym wyniki „w stanach rynku” liczyliśmy na etykietach
z parametrów produkcyjnych HMM, dopasowanych na całej historii, czyli znających okres testu.

## Po niezależnej recenzji 21.12.2026 (obowiązuje; tabela „✓/✗” niżej to pierwsza wersja)

Strona widzi etykiety produkcyjnego HMM, więc stan jest potwierdzony tylko wtedy, gdy mieści się
w ±3 pkt w **obu** pomiarach: na etykietach z walk-forward i na produkcyjnych
(`ocena_stany_prod.json`). Strona podaje gorszy z dwóch wyników (K2 recenzji):

| Stan             | 24 h: pasmo 90% | 24 h: błąd dotknięć | 7 dni: pasmo 90% | 7 dni: błąd dotknięć | liczby na stronie |
| ---------------- | --------------- | ------------------- | ---------------- | -------------------- | ----------------- |
| trend spadkowy   | 90,5%           | 2,4 pkt             | 90,9%            | 2,1 pkt              | **tak**           |
| trend wzrostowy  | 83,1%           | 6,3 pkt             | 81,2%            | 9,0 pkt              | nie               |
| boczny           | 87,8%           | 5,4 pkt             | 87,2%            | 3,9 pkt              | nie               |
| wysoka zmienność | 93,9%           | 7,1 pkt             | 96,4%            | 16,8 pkt             | nie               |
| skrajne wahania  | 92,2%           | 3,01 pkt            | 95,5%            | 4,6 pkt              | nie               |

## Etykiety bez znajomości testu (`ml/sygnaly/s27e_stany.py`)

Model HMM agenta Reżim (ten sam kod: prototypy stanów, Baum-Welch, nazwy stanów
`label_states`) dopasowujemy co 91 dni od 2021-01-01 tylko na danych sprzed początku okresu
i filtrujemy każdą dobę na oknie 120 dób, jak agent na żywo. W teście 2024–2026 te etykiety
zgadzają się z produkcyjnymi tylko w **48,8%** przypadków (21 660), więc wyniki S27c „w stanach”
były w dużej części artefaktem dopasowania.

## Wyniki na tych etykietach (test 2024-01-01 – 2026-12-17)

**Agent Ryzyko** (`ocena_ryzyka_stany.json`): zakres 90% w stanach: trend wzrostowy **88,5%**
(w S27c 86,3%), spadkowy 90,3%, boczny 90,3%, skrajne wahania 91,1%, wysoka zmienność 93,6%
(133 dni, przedział 90,2–96,2). VaR 95%: 1,8–5,6%, najostrożniejszy przy wysokiej zmienności.
Wszystko w ±3 pkt poza wysoką zmiennością (+3,6, mała próba, za ostrożnie), więc **poprawka K2
nie jest potrzebna** (K2 na tych etykietach: 89,4–92,3%, bez istotnej poprawy).

**Wachlarz i szanse dotknięcia** po rekalibracji S27c (mapa w koszyku wahań; `ocena_stany.json`):

| Stan             | 24 h: pasmo 90% | 24 h: błąd dotknięć | 7 dni: pasmo 90% | 7 dni: błąd dotknięć | dni  |
| ---------------- | --------------- | ------------------- | ---------------- | -------------------- | ---- |
| trend wzrostowy  | **85,2%** ✗     | 4,6 pkt ✗           | **83,7%** ✗      | **7,3 pkt** ✗        | 916  |
| trend spadkowy   | 90,5% ✓         | 2,4 pkt ✓           | 90,9% ✓          | 2,1 pkt ✓            | 1015 |
| boczny           | 89,3% ✓         | 2,3 pkt ✓           | 90,3% ✓          | 2,6 pkt ✓            | 1020 |
| wysoka zmienność | 93,9% ✗         | 7,1 pkt ✗           | 96,4% ✗          | **16,8 pkt** ✗       | 133  |
| skrajne wahania  | 92,2% ✓         | 2,1 pkt ✓           | **95,5%** ✗      | 4,6 pkt ✗            | 614  |

Mapa w komórce koszyk × stan dopasowana na 2021–2023 (wariant R2bs/T1bs z S27c) **nie naprawia**
tych stanów poza próbą (trend wzrostowy 7 dni: 84,0%, wysoka zmienność: błąd dotknięć do 12,4
pkt), bo znaczenie stanów zmienia się między kolejnymi dopasowaniami HMM.

## Zmiana na stronie

Liczby tylko tam, gdzie test je potwierdził (S47; tak jak w panelu S27d):

- `signals/config/future_check.json`, blok `by_regime` każdego horyzontu (skrypt
  `ml/sygnaly/s27e_sprawdzenie.py`): dni, pokrycie, błąd dotknięć i `reliable` (pokrycie w ±3
  pkt i błąd ≤ 3 pkt, wartości punktowe, w obu pomiarach);
- `GET /v1/assets/{id}/future`: pole `regime_check` ze stanu w aktywnym, świeżym (≤ 2 h)
  dowodzie agenta Reżim;
- strona: w stanie bez potwierdzenia opis wachlarza podaje pokrycie zmierzone w tym stanie
  („w paśmie, które w obecnym stanie rynku (trend wzrostowy) obejmowało w teście 84% przypadków
  (nie 90%)”), a kalkulator stopu nie podaje szans dotknięcia, tylko powód.

## Zastrzeżenia

- Etykiety stanu na stronie pochodzą z parametrów produkcyjnych; tabela pochodzi z etykiet
  z walk-forward, które naśladują zachowanie modelu na nowych danych.
- Wysoka zmienność ma tylko 133 dni testu; reguła ukrywa w niej liczby (ostrożnie).

## Odtworzenie

```
uv run python ml/sygnaly/s27c/dane.py <katalog bn_*.json z S27b> <dane>
uv run python ml/sygnaly/s27e/sciezki.py . <dane> sciezki.npz
uv run python ml/sygnaly/s27c/ryzyko.py . <dane> ryzyko.npz
uv run python ml/sygnaly/s27e_stany.py ryzyko.npz stan_wf.npz
uv run python ml/sygnaly/s27e/ocena_sciezek2.py . sciezki.npz stan_wf.npz docs/praca/raport-sygnaly-s27e/ocena_stany.json
uv run python ml/sygnaly/s27e_sprawdzenie.py
```

Test `tests/api/test_api_future.py` pilnuje, że blok `by_regime` równa się pomiarowi.
