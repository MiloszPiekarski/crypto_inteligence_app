# Specyfikacja ekranów (E12a, ścieżka pracy)

Cztery widoki ścieżki pracy (roadmapa E12b, punkt 2). Ramka projektu: desktop 1440 px,
12 kolumn (`apps/web/design/tokens.json`, grupa `siatka`); widoki działają od 1280 px.
Każdy widok ma sekcję z nazwą i identyfikatorem w nawiasie oraz podsekcje `### Stan: <stan>` dla stanów
z `widoki.yaml`; sprawdza to `scripts/check_gui.py` (bramka G12p). Komponenty w nawiasach
`(komponent)` opisuje `komponenty.md`. Makiety niskiej wierności: `lofi/<id>.svg`
(generowane z `scripts/gui_wireframes.py`), wysokiej wierności: eksport z Figmy
w `eksport/hifi/`.

Wspólne dla wszystkich widoków (`architektura-informacji.md`): nagłówek (`naglowek`),
pod nim baner „To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie
informacyjnej; decyzje inwestycyjne należą do Ciebie.” (`baner-porady`), stopka ze źródłami
danych. Błąd API (odpowiedź RFC 9457) w dowolnym widoku: komponent `stan-bledu` w miejscu
sekcji, której dotyczy, z tytułem błędu z pola `title` i przyciskiem „Spróbuj ponownie”.

## Przegląd rynku (`przeglad`)

Odpowiada na Z1 (i częściowo Z3). Adres `/`.

Układ (12 kolumn):

1. Tytuł „Przegląd rynku” i zdanie-odpowiedź, np. „W ostatnich 24 h rośnie 12 z 20 par;
   3 pary mają podwyższone ryzyko.” Pod nim „Stan na 30.11.2026, 14:00 UTC (ostatnia
   zamknięta świeca 1 h)”.
2. Rząd 4 kart podsumowania (po 3 kolumny): „Reżim rynku” (reżim BTC, E7), „Ryzyko”
   (liczba par niskie / podwyższone / wysokie, E9), „Rosnące i spadające” (liczby z ▲/▼),
   „Jakość danych” (20/20 par z danymi aktualnymi; `dq_status`).
3. Tabela 20 par (`tabela-przegladu`), 12 kolumn szerokości: Aktywo (symbol, nazwa), Cena
   (USDT), Zmiana 24 h (`zmiana-procentowa`), Wolumen 24 h, Szansa wzrostu 24 h (E9),
   Ryzyko (E9, etykieta i kolor), Reżim (E7), Dane (status DQ). Sortowanie po każdej
   kolumnie, wyszukiwanie. Cały wiersz prowadzi do strony aktywa.
4. Baner „To nie jest porada inwestycyjna” (`baner-porady`) nad tytułem, jak na każdym widoku.

### Stan: dane

Wszystkie sekcje wypełnione. Kolumny z etapów, które jeszcze nie działają, w E12b nie
pojawiają się wcale (zamiast pustych kolumn); makieta pokazuje stan docelowy.

### Stan: ladowanie

Karty i wiersze tabeli jako szkielety (`stan-ladowania`), nagłówki kolumn widoczne.
Zdanie-odpowiedź zastąpione szkieletem jednej linii. Bez migających liczb.

### Stan: brak-danych

Dwa warianty na jednej makiecie:

- **brak części danych:** para bez świecy sprzed 24 h ma w kolumnie „Zmiana 24 h” tekst
  „brak danych” z ikoną ⓘ (podpowiedź: „Brak świecy sprzed 24 h. Zmiana pojawi się po
  uzupełnieniu danych.”); para z `dq_status` = `stale` albo `down` ma w kolumnie „Dane”
  etykietę „nieaktualne” / „brak” i wyszarzone liczby;
- **brak wszystkich danych** (pusta lista `items`): w miejscu tabeli `stan-brak-danych`:
  „Brak danych rynkowych. Ostatnie pobranie nie powiodło się albo trwa uzupełnianie
  historii.” z czasem ostatniej świecy, jeśli jest znany.

## Strona aktywa (`aktywo`)

Odpowiada na Z2 i Z3. Adres `/aktywa/{id}`, `id` = publiczny UUID aktywa (D2 z E6).

Układ:

1. Okruszki „Przegląd rynku / ETH”. Nagłówek aktywa: symbol, nazwa, cena, zmiana 24 h
   (`zmiana-procentowa`), status danych, czas ostatniej świecy.
2. Kolumny 1–8: wykres ceny (`wykres-ceny`) z przełącznikiem 1h / 4h / 1d i przełącznikami
   wskaźników (EMA 20 i 50, wstęgi Bollingera, RSI w panelu pod wykresem).
3. Kolumny 9–12, od góry: karta oceny łącznej (`karta-oceny`: „Szansa wzrostu w 24 h: 58%”,
   reżim, czas oceny), karta ryzyka (`pasek-ryzyka` z powodami), komunikaty ostrzegawcze
   i podpowiedzi (`komunikat-ostrzegawczy`, z szablonów E9).
4. Pełna szerokość: „Scenariusze na 24 h” (`stozek-scenariuszy`): ostatnie 72 h ceny
   i stożek q05–q95 / q25–q75 / mediana na kolejne 24 h, z podpisami wartości na końcu
   stożka i zdaniem „W 9 na 10 przypadków o podobnym rozrzucie cena mieściła się w pasmie
   zewnętrznym” (gdy pokrycie z Ledgera jest znane).
5. Pełna szerokość: „Co mówią agenci”: 5 kart (`karta-agenta`): Trend, Ryzyko i zmienność,
   Reżim, Historyczny (analogie), Model ML. Każda: wniosek w jednym zdaniu, `p_up` albo
   kwantyle, trafność w historii względem punktu odniesienia, „Dlaczego?” (rozwija fakty,
   warunek unieważnienia, `as_of`, `data_cutoff`, wersję).
6. Baner „To nie jest porada inwestycyjna” (`baner-porady`) nad nagłówkiem aktywa.

### Stan: dane

Wszystkie sekcje wypełnione; jedna karta agenta pokazana rozwinięta („Dlaczego?”).

### Stan: ladowanie

Wykres: prostokąt szkieletu z osiami; karty: szkielety. Sekcje ładują się niezależnie
(wykres z E6 może być gotowy przed oceną z E9).

### Stan: brak-danych

Warianty na jednej makiecie:

- **agent bez aktualnego dowodu:** karta agenta z `stan-brak-danych` „Brak aktualnego
  dowodu (ostatni: 29.11.2026 08:00 UTC, wygasł)”; nigdy nie pokazujemy wygasłego dowodu
  jako aktualnego (G9p: „nigdy z nieaktualnym dowodem”);
- **ocena łączna z adnotacją:** „Ocena bez agenta Historycznego (brak dowodu)”;
- **brak kwantyli:** stożek zastąpiony komunikatem „Brak scenariuszy dla tego aktywa”;
- **brak świec w zakresie wykresu:** luka na wykresie zaznaczona szarym pasem
  z podpisem „brak danych 03:00–05:00 UTC” (zamiast linii łączącej punkty).

## Laboratorium (`laboratorium`)

Odpowiada na Z4. Adres `/laboratorium`.

Układ:

1. Tytuł „Laboratorium: test strategii na historii” i zdanie: „Sprawdź, jak prosta
   strategia zachowywałaby się w przeszłości. Wynik historyczny nie przesądza
   o przyszłych wynikach.”
2. Kolumny 1–4: formularz (`formularz-strategii`): aktywo, okres (od, do; maks. 3 lata),
   strategia (kup i trzymaj / przecięcie EMA: szybka, wolna / sygnał oceny łącznej: próg),
   opcjonalny stały SL i TP (%), koszty (prowizja taker, poślizg; wartości domyślne
   z giełdy), przycisk „Uruchom test na historii”.
3. Kolumny 5–12: kafle metryk (`kafel-metryki`, 2 rzędy po 4): zwrot całkowity, CAGR,
   Sharpe, Sortino, maks. obsunięcie (i czas trwania), trafność, profit factor, liczba
   transakcji; każda z wartością dla „kup i trzymaj” pod spodem. Krzywa kapitału
   z obsunięciami (`krzywa-kapitalu`) i lista transakcji (data wejścia, wyjścia, wynik %,
   powód wyjścia: sygnał / SL / TP).
4. Ostrzeżenie pod wynikami (`komunikat-ostrzegawczy`): koszty uwzględnione, brak
   finansowania (funding) i poślizgu zależnego od wolumenu (uproszczenia ścieżki pracy).
5. Baner „To nie jest porada inwestycyjna” (`baner-porady`) nad tytułem.

### Stan: pusty

Formularz z wartościami domyślnymi (BTC, ostatnie 2 lata, kup i trzymaj); w miejscu wyników
`stan-pusty`: „Ustaw strategię i uruchom test, aby zobaczyć wynik.” z miniaturą przykładowej
krzywej kapitału (opisaną jako przykład).

### Stan: dane

Wynik przecięcia EMA (20/50) na BTC względem „kup i trzymaj”.

### Stan: ladowanie

Przycisk w stanie „Liczę…” (zablokowany), wyniki jako szkielety; limit czasu API
(synchroniczny endpoint E11) pokazany jako `stan-bledu` „Test trwał za długo; skróć okres”.

### Stan: brak-danych

Okres poza dostępną historią (dane od 01.01.2023) albo z lukami: komunikat
`stan-brak-danych` „Dla wybranego okresu brak pełnych danych (dostępne od 01.01.2023).
Zmień okres.” z zaznaczeniem pola okresu w formularzu; strategia bez żadnej transakcji:
metryki trafności i profit factor „nie dotyczy (0 transakcji)”, nie 0%.

## Metody i wiarygodność (`metody`)

Uzupełnia Z2 (P2: „czy tym ocenom można ufać?”). Adres `/metody`.

Układ:

1. Tytuł i zdanie-odpowiedź, np. „3 z 5 agentów ma lepszy wynik Briera niż prosty punkt
   odniesienia (90 dni, 24 h).”
2. Tabela porównania (12 kolumn): agent, metoda (link do opisu), Brier, log-loss, ECE,
   pokrycie przedziału (q05–q95), wynik względem `baseline_50` i `baseline_freq`, status
   („eksperymentalny”, gdy ECE > 0,05, G7p).
3. Dwa wykresy obok siebie (po 6 kolumn): kalibracja wybranego agenta (`wykres-kalibracji`,
   wybór agenta i reżimu) i Brier w czasie względem punktów odniesienia (`wykres-briera`).
4. Opis metod prostym językiem (po jednym akapicie na agenta, odnośnik do pełnego opisu),
   zasady: point-in-time, rozliczanie prognoz w Forecast Ledgerze, uczciwe raportowanie
   także bez przewagi.
5. Baner „To nie jest porada inwestycyjna” (`baner-porady`) nad tytułem.

### Stan: dane

Wszystkie sekcje wypełnione dla horyzontu 24 h.

### Stan: ladowanie

Tabela i wykresy jako szkielety.

### Stan: brak-danych

Agent z za małą liczbą rozliczonych prognoz (mniej niż 30): w tabeli „za mało rozliczonych
prognoz (12/30)” zamiast metryk, wykres kalibracji z `stan-brak-danych`; Ledger bez
żadnych rozliczeń (pierwsze 24 h po starcie): cały widok z komunikatem „Pierwsze prognozy
zostaną rozliczone po 24 h od uruchomienia.”
