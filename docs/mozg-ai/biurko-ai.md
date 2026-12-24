# Biurko AI: moc ze zdjęć właściciela (cel, mapa, plan, postęp)

- **Skąd:** 23.12.2026 właściciel przekazał ponownie specyfikację Mózgu AI
  ([`mozg-ai.md`](../dokumentacja/mozg-ai.md), bez zmian) i 12 zdjęć z Instagrama z prośbą:
  „chcę, żeby to miało taką moc jak na zdjęciach – nie chodzi o wygląd, chodzi o to, żeby to
  właśnie tak działało w efekcie końcowym” oraz „wszystko masz najpierw opisać
  w dokumentacjach, plan i cały czas postępy tam wpisywać”.
- **Czym jest ten plik:** jedno miejsce na pytanie „ile z tego, co na zdjęciach, już działa
  i co dalej”. Plan szczegółowy kroków M1–M7 zostaje w roadmapie (karty E20, E21, E14).
  Decyzje właściciela i asystenta: [ADR-0014](../adr/0014-biurko-ai.md).
- **Aktualizacja:** po każdym kroku, sekcja „Postęp” na końcu.

## 1. Co jest na zdjęciach, a czego na nich nie ma

Wspólny obraz ze wszystkich zdjęć: wielu wyspecjalizowanych agentów patrzy na rynek, jeden
mózg składa ich dowody w decyzję, kontrola ryzyka w kodzie może ją zablokować, wykonawca
otwiera i prowadzi pozycję z celem i stopem, a krytyk uczy się na stratach. Wszystko na żywo,
na jednym ekranie. **Taką maszynę da się zbudować i większość jej części opisuje już
specyfikacja.**

Wyników ze zdjęć nie da się natomiast „wbudować”. To materiały reklamowe i ich własne liczby
to pokazują:

| Zdjęcie                                        | Co twierdzi                                              | Co widać po sprawdzeniu liczb z ekranu                                                                                                                                                                                                                                                            |
| ---------------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| „22 AI Agents, $120 → $2945 in 24 hours”       | 24,5 raza w dobę                                         | Na pokazanej klatce jest 3,6 raza po 51 transakcjach, nie 24,5. Pozycja to 40% kapitału z dźwignią 10x, czyli 4x kapitału: ruch 1% przeciw zabiera 4% konta. Wyniku nie da się sprawdzić (brak adresu konta i historii). Nasz limit dźwigni to 2x                                                 |
| „An entire AI trading desk” (seb.ai)           | portfel 342 780 $, +27,4%, trafność 68,2%                | Makieta: podpis „Imagine…”, na slajdzie 5 „Illustrative Metrics” i „Simulates approved entries”. Ten sam portfel 342 780 $ ma na slajdzie 2 wynik +4,85% i trafność 62,8%, a na slajdzie 7 +27,4% i 68,2%. „Dzisiejszy” zysk 73 420 $ to też 27%, czyli tyle, ile wykres podaje za 30 dni         |
| „Claude Trading” (BTC, 25x)                    | pozycja z zyskiem +1,10 $                                | Cel to +1,45 $ przy pozycji 1997 $, czyli 0,07% ruchu. W naszym modelu kosztów wejście i wyjście zleceniem rynkowym to 0,16% (3,20 $), więc nawet trafiony cel dałby stratę. Opłat tej giełdy nie znamy. Nasz próg kosztu (M57) odrzuciłby taką transakcję                                        |
| „AI trading bot that fixes itself” (8 slajdów) | bot sam się naprawia, Sharpe z −0,21 na 0,64 w 2 próbach | Najlepszy materiał z zestawu: zamknięte dane, koszty ×2, limity w kodzie, konto papierowe. Słaby punkt: poprawianie reguły aż „przejdzie” na tej samej historii. Przy 5 próbach i 5% szans na przypadek w każdej fałszywy sukces zdarza się w 23% przypadków. U nas każda próba idzie do rejestru |
| „The modern AI ecosystem”                      | mapa narzędzi                                            | Lista logo, nie system. Z niej używamy tego, co potrzebne: Claude i dostawcy zapasowi przez własną bramę LLM, PostgreSQL, OTel. Nowe narzędzie dokładamy tylko, gdy krok go wymaga                                                                                                                |

**Zasada:** kopiujemy działanie, nie liczby. Biurko pokazuje wyłącznie wyniki, które samo
zmierzyło, także ujemne.

**Uczciwy stan przewagi (23.12.2026):** żadna z czterech rodzin setupów nie zarabia po kosztach
na historii 20 par (`brain-study-2026-12-23.md`: wybicie −0,08 R na transakcję na minutach
i −0,04 R na godzinach, powrót do średniej i ściśnięcie ok. −0,21 R). Pełna maszyna nie zmieni
tego sama z siebie. Daje za to coś, czego historia nie da: codzienny pomiar na żywo, własne
dane z arkusza zleceń i szybkie sprawdzanie nowych pomysłów. Zysku nie obiecujemy.

## 2. Mapa: funkcja ze zdjęć → co mamy

Oznaczenia: ✅ działa i ma dowód · 🟡 jest część · ⬜ nie ma. „Krok” odsyła do planu w sekcji 3.

### Agenci

| Rola ze zdjęć                                 | Stan | Co jest w repozytorium                                                                                     | Czego brakuje                                                               | Krok |
| --------------------------------------------- | ---- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- | ---- |
| Coin Picker, Market Agent                     | 🟡   | skanery czterech rodzin (`brain/_impl/scanners.py`), 20 par                                                | praca co minutę na żywo zamiast na historii, ranking okazji                 | BA2  |
| Technical, Price (RSI, VWAP, zmienność)       | 🟡   | cechy minutowe `fm-1` (trend, zmienność, RSI, wolumen), agent Trend co godzinę                             | VWAP, cechy liczone na żywo                                                 | BA2  |
| Book, CVD, Spread                             | 🟡   | arkusz 20 poziomów i transakcje na żywo od 17.12.2026; nierównowaga, spread, udział kupujących             | skumulowana delta (CVD) jako dowód agenta; za krótka historia do treningu   | BA6  |
| Funding Watch, OI Tracker, Basis              | 🟡   | zbierane na żywo i w historii; rodziny carry i ściśnięcie; plan carry na `/sygnaly`                        | dowód agenta co minutę w karcie decyzji                                     | BA6  |
| Liq Mapper                                    | 🟡   | likwidacje obu giełd na żywo i z REST                                                                      | mapa skupisk likwidacji                                                     | BA6  |
| Squeeze Gate                                  | 🟡   | skaner rodziny „ściśnięcie” w badaniu                                                                      | działanie na żywo jako bramka                                               | BA2  |
| News Filter, News Agent                       | 🟡   | zbieranie RSS i ogłoszeń giełd co 5 min; moduł `events` (reakcja cen, wiarygodność źródeł)                 | rekord zdarzenia z modelu językowego, wstrzymanie pozycji po groźnym newsie | BA6  |
| Macro Scout                                   | 🟡   | kalendarz FOMC i CPI, FRED i DefiLlama za flagą                                                            | dowód agenta na żywo                                                        | BA6  |
| Whale Watch, ETF Flows                        | ⬜   | przepływy ETF tylko w jednorazowym badaniu S13 (bez przewagi)                                              | źródło na żywo; najpierw darmowe, płatne tylko z decyzją właściciela (W2)   | BA6  |
| Fundamental, Sentiment                        | 🟡   | on-chain Coin Metrics, podaż stablecoinów, strach i chciwość (dzienne)                                     | dowód agenta w karcie                                                       | BA6  |
| Regime                                        | 🟡   | agent Reżim (HMM) co godzinę                                                                               | 5 nazwanych stanów i lista reżimów dozwolonych dla strategii                | BA2  |
| Skeptic                                       | 🟡   | Adwokat diabła: kontrargument do godzinnej oceny                                                           | głos przeciw przy każdej karcie decyzji, z osobnym kontekstem               | BA6  |
| Sizer                                         | ⬜   | kalkulator kapitału w planie sygnałów                                                                      | wielkość z ¼ Kelly przycięta limitami strażnika                             | BA1  |
| Risk Agent, Compliance, Stop Guard, `risk.py` | ⬜   | reguły oceny ryzyka co godzinę (nie blokują transakcji)                                                    | strażnik z prawem weta w kodzie, limity, wyłącznik                          | BA1  |
| Executor, TP Manager                          | ⬜   | księga pozycji i model wypełnień (`bot_core`, `backtest`); proces `executor` jest pusty                    | wirtualne wejście, cele częściowe, przesuwany stop, zamknięcie              | BA4  |
| Scribe, Ledger, Performance                   | 🟡   | dzienniki sygnałów, prognoz i trybu cienia; rejestr prób                                                   | dziennik każdej decyzji mózgu z odtwarzaniem, wynik na żywo                 | BA2  |
| Breaker                                       | 🟡   | koszty, funding, poślizg i okna krachów w laboratorium, zamrożone 6 miesięcy                               | test przy podwojonych kosztach, pięć historycznych krachów przez strażnika  | BA3  |
| Critic                                        | 🟡   | krytyk w kodzie (`brain/_impl/critic.py`): przyczyna strat i zmiana jednej reguły, sprawdzone na symulacji | przebieg na prawdziwej historii, potem na wynikach biurka                   | BA5  |
| Mózg centralny („decision engine”)            | 🟡   | klasy A, B i Obserwacja, zespół 20 modeli, detektor nowości, przedziały (na historii)                      | działanie na żywo i silnik decyzji                                          | BA2  |

### Funkcje całego systemu

| Funkcja ze zdjęć                                              | Stan | Co jest                                                                       | Czego brakuje                                            | Krok |
| ------------------------------------------------------------- | ---- | ----------------------------------------------------------------------------- | -------------------------------------------------------- | ---- |
| Dane na żywo, wiele monet                                     | 🟡   | dwie giełdy, 20 par, świece, arkusz, transakcje (raport tygodnia: 24.12.2026) | formalny dowód G20a                                      | M1   |
| Zamknięte dane, których optymalizator nie widzi               | ✅   | okna 60/20/20 i zamrożone 6 miesięcy z jedną próbą                            | —                                                        | M3   |
| „No trade without risk approval”: zgoda lub odmowa z powodami | ⬜   | projekt w karcie E21                                                          | strażnik                                                 | BA1  |
| Kill switch, którego model nie przegada                       | ⬜   | projekt w karcie E21 i E14                                                    | wyłącznik w kodzie                                       | BA1  |
| Automatyczne wejście i wyjście z TP i SL na żywo              | ⬜   | te same reguły w backteście                                                   | biurko papierowe                                         | BA4  |
| Pomysł zwykłym zdaniem → strategia → test                     | ✅   | generator strategii i backtest w panelu                                       | podłączenie do konta papierowego                         | BA7  |
| Krytyk poprawia jedną regułę, najwyżej 3–5 prób               | 🟡   | krytyk z pięcioma próbami w rejestrze                                         | przebieg na prawdziwej historii                          | BA5  |
| Jeden ekran: agenci, pozycje, wynik, ryzyko, dziennik         | 🟡   | `/mozg` (dane na żywo), `/sygnaly`                                            | widok biurka na prawdziwych danych                       | BA8  |
| Handel prawdziwymi pieniędzmi                                 | ⬜   | —                                                                             | testnet, potem mały kapitał; włącza wyłącznie właściciel | BA9  |

## 3. Plan

Kolejność według zdania z jednego ze zdjęć: „Protect capital first”. Kroki BA nie zastępują
kroków M, tylko układają je w działającą pętlę. Nowe wobec karty E21 są: BA3 (koszty ×2), BA4
(biurko w trybie cienia przed dowodem przewagi), BA5 (krytyk) i BA7.

```mermaid
flowchart LR
  D[Dane na żywo] --> A[Agenci i skanery] --> M[Mózg: ocena i karta]
  M --> R{Strażnik ryzyka<br/>zwykły kod}
  R -- odmowa z powodem --> J[(Dziennik)]
  R -- zgoda --> E[Wykonawca papierowy<br/>TP, SL, czas]
  E --> J
  J --> K[Krytyk: jedna reguła,<br/>najwyżej 5 prób]
  K --> L[Laboratorium: rejestr prób,<br/>koszty ×2, krachy]
  L -- tylko z dowodem --> M
  J --> P[Panel i alerty]
```

| Krok | Co powstaje                                                                                                                                                                                  | Test, który kończy krok                                                                                                                                 | Należy do                            | Co blokuje                                                       | Status |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ | ---------------------------------------------------------------- | ------ |
| BA0  | Ten opis, ADR-0014, wpisy w roadmapie, `testy.md` i `stan-pracy.md`                                                                                                                          | dokumentacja na `main`                                                                                                                                  | dokumentacja                         | —                                                                | ✅     |
| BA1  | **Strażnik ryzyka i wyłącznik w kodzie.** Wszystkie reguły z tabeli specyfikacji, zgoda albo odmowa z listą powodów, wielkość pozycji (¼ Kelly), zatrzymanie, którego żaden model nie cofnie | przypadki równo na limicie i o grosz ponad; ≥ 1000 losowych ciągów kart bez złamania limitu; zero importów modeli AI w strażniku                        | M4 (a), G21a                         | nic (D1: zgoda)                                                  | ⏳     |
| BA2  | **Mózg na żywo.** Skanery co minutę, reżim, ocena, karta decyzji, dziennik każdej decyzji, także „nie handluję” z powodem                                                                    | zapisany strumień odtworzony daje te same decyzje; 100 losowych decyzji odtworzonych z dziennika                                                        | M4 (b), G21a                         | BA1                                                              | ⏳     |
| BA3  | **„Spróbuj to zabić”.** Każda strategia także przy kosztach ×2; pięć krachów z poślizgiem ×10                                                                                                | wynik przy kosztach ×2 = przeliczenie ręczne co do 0,01 USDT; 0 naruszeń limitów w krachach                                                             | koszty ×2: M2 (E20b); krachy: M4 (c) | koszty ×2: nic; krachy: BA1                                      | ⏳     |
| BA4  | **Biurko papierowe w trybie cienia.** Kandydaci po zgodzie strażnika wykonywani wirtualnie na prawdziwych cenach: wejście, cele częściowe, przesuwany stop, limit czasu, wynik po kosztach   | te same dni w backteście i na żywo różnią się o < 1%; każda pozycja ma kartę i zgodę strażnika                                                          | nowe, przygotowuje M6                | BA2 (D2: zgoda)                                                  | ⏳     |
| BA5  | **Krytyk.** Grupuje najgorsze straty po wspólnej przyczynie i proponuje zmianę jednej reguły, najwyżej 5 prób na strategię                                                                   | wstrzyknięta przyczyna strat znaleziona w ≥ 80% przebiegów; na szumie krytyk nie poprawia wyniku na danych, których nie widział; szósta próba odrzucona | nowe, M3 (E20c) i M6                 | wersja na wynikach laboratorium: nic; na żywo: BA4               | ⏳     |
| BA6  | **Zespół agentów.** Każdy daje jeden dowód z liczbą, źródłem i czasem; badacze z osobnym kontekstem; sceptyk przy każdej karcie                                                              | dowody zgodne ze schematem w 100%; brak świeżych danych = brak dowodu, nigdy wartość domyślna; tekst modelu nie zmienia decyzji ani limitów             | M5, G21b                             | BA2; `E21b` → G21a → G20c (przewaga); modele językowe: budżet W3 | ⬜     |
| BA7  | **Pomysł → biurko.** Strategia z generatora trafia na konto papierowe po backteście i kosztach ×2                                                                                            | ta sama strategia w panelu, backteście i na biurku daje te same zlecenia                                                                                | nowe, z E11                          | BA3, BA4                                                         | ⬜     |
| BA8  | **Ekran biurka.** Agenci na żywo, okazje z powodem odrzucenia, pozycje, wynik, limity, zdrowie strategii, dziennik, przycisk „zatrzymaj”                                                     | liczby na ekranie = API; telefon 390 px; protokół „karta bez pytania” 100%                                                                              | M5, G21b                             | BA2, BA4; `E21b` → G21a → G20c (przewaga)                        | ⬜     |
| BA9  | **Testnet, potem półautomat i automat z małym kapitałem**                                                                                                                                    | bramki G14b i G14c; co najmniej 2 miesiące zgodności z testami                                                                                          | M7, E14                              | dowód przewagi (G20c, G21c) i decyzja właściciela                | ⬜     |

### Zasady biurka

1. **Strażnik jest ostatni i jest zwykłym kodem.** Ani karta, ani krytyk, ani model językowy
   nie zmienia limitów. Zwiększenie limitu przez właściciela działa po 24 h, zmniejszenie od
   razu.
2. **Tryb cienia to pomiar, nie sygnał.** Wynik jest podpisany „wirtualne, bez dowodu
   przewagi”, bez klas A i B, bez „kup / sprzedaj”, bez powiadomień o wejściu. Sygnał na
   stronie nadal wymaga dolnej granicy wyniku > 0 (W1, ADR-0012).
3. **Wynik ujemny też jest na ekranie.** Przy dzisiejszych rodzinach spodziewamy się straty
   wirtualnej.
4. **Krytyk nie poprawia do skutku.** Każda próba jest w rejestrze i zaostrza próg (Holm),
   a nowa wersja wchodzi tylko po wygranej na danych, których nie widział ani krytyk, ani
   strategia. Zamrożony okres (M55) nie jest dla niego dostępny.
5. **Horyzont od minut do dni.** Skalpowanie jak na zdjęciu „Claude Trading” przegrywa
   z kosztami, więc próg M57 zostaje.
6. **Role modeli językowych:** czytanie newsów, streszczenie, głos przeciw. Kierunek, liczby
   i wielkość pozycji pochodzą z kodu i modeli ilościowych.

## 4. Czego potrzeba od właściciela

| Sprawa                                                          | Kiedy                             | Szczegóły                                                                                                          |
| --------------------------------------------------------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| **D1:** start M4 (BA1, BA2) bez czekania na G20c                | ✅ zgoda 23.12.2026               | ADR-0014. M4 stał w pętli: czekał na G20c, G20c na próbę na zamrożonym okresie, a ta (M56) na kandydata z przewagą |
| **D2:** biurko papierowe w trybie cienia przed dowodem przewagi | ✅ zgoda 23.12.2026               | ADR-0014. Tylko wirtualne pieniądze                                                                                |
| **W3:** budżet modeli językowych na żywo                        | przed częścią językową BA6        | ADR-0012; asystent poda kwotę z pomiaru liczby wywołań                                                             |
| **W4:** większy serwer                                          | tylko gdy pomiar pokaże brak mocy | CPU serwera p95 63,5% przy progu 70% (tydzień G20a), więc BA2 musi zmierzyć swój koszt przed włączeniem            |

## 5. Postęp

Najnowsze na górze. ✅ tylko z dowodem (PR, przebieg CI, raport).

| Data       | Krok    | Co zrobiono                                                                                                                                                                                                                                                                                                                                                | Dowód                                                                                                                                                             | Co dalej                                                                                                     |
| ---------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| 24.12.2026 | BA5     | Krytyk (`brain/_impl/critic.py`), polecenie `critic` i workflow `brain-critic`: szuka wspólnej przyczyny najgorszych strat, proponuje jeden filtr i sprawdza go na późniejszych danych, najwyżej 5 razy na strategię. **Sprawdzony tylko na symulacji; na prawdziwej historii jeszcze nie biegł**                                                          | `make brain-critic-test`: przyczyna wskazana w ≥ 80% z 300 przebiegów, 0 fałszywych poprawek na 300 przebiegów po 5 prób, prawdziwa poprawka przyjęta w ≥ 16 z 20 | `brain-critic` na serwerze po wdrożeniu, potem krytyk na wynikach biurka                                     |
| 24.12.2026 | BA1     | Strażnik ryzyka i limity na `main`                                                                                                                                                                                                                                                                                                                         | PR #505 (squash `adda9774`), `ci-ok`, `gate-guard` i CodeQL zielone                                                                                               | PR z BA2, BA3 i BA4 (część 1), sam kod                                                                       |
| 24.12.2026 | BA2–BA4 | Szósta recenzja: „można scalić, bez wdrożenia na serwer”; 6 uwag poprawionych (krach w czasie awarii giełdy jest anomalią, rodzaj wpisu objęty sumą)                                                                                                                                                                                                       | `docs/recenzje/mozg-ai-e21a-silnik.md`, runda 6                                                                                                                   |
| 24.12.2026 | BA2–BA4 | Piąta recenzja: 7 uwag, wszystkie poprawione. Stare wpisy dziennika sprawdza stara wersja (`replay --checked-to`), przerwa w naszej sieci nie jest anomalią, wiszący funding nie blokuje decyzji                                                                                                                                                           | `docs/recenzje/mozg-ai-e21a-silnik.md`, runda 5                                                                                                                   |
| 24.12.2026 | BA2–BA4 | Czwarta recenzja: 10 uwag, wszystkie poprawione. Najważniejsze: spóźniony funding nie ginie, polecenie ze złym zegarem nie zatrzymuje mózgu, „zamknij wszystko” przetrwa szybkie wznowienie, krachy idą w trzech scenariuszach                                                                                                                             | `docs/recenzje/mozg-ai-e21a-silnik.md`, runda 4                                                                                                                   |
| 24.12.2026 | BA3     | Wynik biurka przy zwykłych kosztach i przy kosztach ×2 oraz polecenie `crash`: strażnik i biurko w pięciu krachach, poślizg ×10, limity sprawdza osobny kod. **Sprawdzone na sztucznych krachach; na prawdziwej historii dopiero po pomiarze G20a**                                                                                                        | `make brain-desk-test`: koszty ×2 przeliczone ręcznie, trzy rozluźnione strażniki i jeden bez wyłącznika anomalii wykryte                                         |
| 24.12.2026 | BA2     | Trzecia recenzja: 10 uwag (jedna blokująca: po restarcie stare świece uchodziły za nowe), wszystkie poprawione                                                                                                                                                                                                                                             | `docs/recenzje/mozg-ai-e21a-silnik.md`, runda 3                                                                                                                   |
| 24.12.2026 | BA4     | Biurko papierowe (`brain/_impl/desk.py`): karta ze zgodą strażnika → wirtualne zlecenie → pozycja → wynik po kosztach, wszystko w dzienniku i do odtworzenia; kapitał strażnika liczy biurko. Bez celów częściowych i przesuwanego stopu (ADR-0014, BA-13). **Niewdrożone, po recenzji (runda 4)**                                                         | `make brain-desk-test`: 300 losowych okazji daje ten sam wynik co etykieta z laboratorium                                                                         |
| 24.12.2026 | BA2     | Dziennik w bazie (`brain_ledger`, migracja 0031): łańcuch wpisów tylko do dopisywania, „porównaj i zamień”, polecenie `python -m goatcash.brain replay`. Zatrzymanie w trakcie cyklu unieważnia cykl i jego zgody. Jeszcze niepodłączony, konta procesów bez praw do tabeli                                                                                | `make brain-store-test` (11 testów na Postgresie z obrazu stagingu), `make brain-decision-test`                                                                   | skanery co minutę, uczenie detektora na historii, pomiar CPU                                                 |
| 24.12.2026 | BA2     | Dane i pętla na żywo (`feed.py`, `live.py`, `service.py`): co minutę świece 20 kontraktów z OKX, okazje tymi samymi skanerami co w laboratorium, cykl i wpis w dzienniku. Polecenia `live` i `regime` (uczenie i pomiar detektora). **Niewdrożone i niesprawdzone na prawdziwej giełdzie:** z tej sesji OKX i Bybit są niedostępne                         | `make brain-live-test`                                                                                                                                            | konto bazy i usługa na stagingu, pomiar detektora na historii z serwera                                      |
| 24.12.2026 | BA2     | Detektor 5 stanów rynku (`brain/_impl/regime.py`): panika jako jawna reguła, cztery pozostałe nazwy z ukrytego modelu, brak odczytu, gdy ostatnia doba przeczy nazwie. Silnik i detektor po dwóch rundach recenzji: 24 uwagi, wszystkie obsłużone. **Detektor zmierzony tylko na symulacji: nie wolno go podłączyć przed pomiarem na prawdziwej historii** | `docs/recenzje/mozg-ai-e21a-silnik.md`; `make brain-decision-test`                                                                                                | uczenie i pomiar detektora na historii sprzed 22.06.2026                                                     |
| 24.12.2026 | BA0     | Plan, ADR-0014 i wpis `E21a` na `main`                                                                                                                                                                                                                                                                                                                     | PR #498 (squash `93d60bd4`), `ci-ok`, `gate-guard` i CodeQL zielone                                                                                               | BA1: PR strażnika                                                                                            |
| 23.12.2026 | BA2     | Silnik decyzji (`brain/_impl/decision.py`): klasa tylko z `decide_class`, tabela reżimów, wybór najlepszych okazji, każda zaakceptowana karta ze zgodą strażnika, powód każdej odmowy. Dziennik (`journal.py`): suma wpisu i odtworzenie co do bajtu. Działa na danych testowych, bez bazy i bez rynku na żywo                                             | `tests/brain/test_decision_engine.py`: 400 losowych cykli odtworzonych, 100 cykli wzorcowych, 60 mutacji (58 wykrytych, 2 równoważne)                             | zapis w bazie („porównaj i zamień”), detektor 5 reżimów, skanery co minutę, pomiar CPU, niezależny recenzent |
| 23.12.2026 | BA1     | Strażnik ryzyka i limity w `goatcash.bot_core`: wszystkie reguły z tabeli, zatrzaski, ręczne zatrzymanie, „zmniejsz ryzyko”, zmiana limitów po 24 h, ¼ Kelly. Dwie rundy recenzji: 24 uwagi, wszystkie obsłużone; dwie zostawiają warunek dla BA2. Jeszcze niepodłączony                                                                                   | `docs/recenzje/mozg-ai-e21a-straznik.md`; `make brain-guard-test`: 1000 losowych ciągów po 60 kart i 8 po 1000 bez złamania limitu                                | BA2: mózg na żywo, karta i dziennik (zapis stanu „porównaj i zamień”, klasa tylko z `decide_class`)          |
| 23.12.2026 | BA1     | Zgoda właściciela na D1 i D2 („Zaczynaj oba”). `E21a` odblokowane wpisem przejściowym [G19a]; klasę A i B bez części ekonomicznej G20c blokuje w kodzie `decide_class` (pusta lista `PROVEN_FAMILIES`)                                                                                                                                                     | recenzja `docs/recenzje/biurko-ai-d1-bramki.md`, PR #498                                                                                                          | strażnik ryzyka w kodzie                                                                                     |
| 23.12.2026 | BA0     | Zdjęcia rozpisane na funkcje, porównane z kodem, plan BA0–BA9, ADR-0014 z decyzjami D1 i D2. Znaleziona pętla blokująca M4                                                                                                                                                                                                                                 | PR #498                                                                                                                                                           | D1, potem BA1; niezależnie od zgód: koszty ×2 (BA3) i krytyk na wynikach laboratorium (BA5)                  |
