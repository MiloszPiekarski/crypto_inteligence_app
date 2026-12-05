# Zadania kluczowe (E12a, ścieżka pracy)

Cztery zadania z roadmapy E12 („Ścieżka pracy inżynierskiej”, punkt 1). Każde ma scenariusz,
ścieżkę w interfejsie i kryterium sukcesu. Te same zadania są w E12b scenariuszami testów
Playwright (G12p); test z 3 osobami (`docs/praca/test-uzytkownikow.md`, z SUS) przeszedł do
ścieżki produktu (decyzja właściciela 05.12.2026, ADR-0008).
Powiązanie zadanie → widok: `widoki.yaml`.

Sformułowania zadań dla uczestników testu są neutralne: nie podpowiadają nazw przycisków
i nie zawierają słów decyzyjnych („kup”, „sprzedaj”).

## Z1: Jak wygląda dziś rynek?

- **Scenariusz dla uczestnika:** „Sprawdź, jak dziś zachowuje się rynek kryptowalut:
  ile par rośnie, a ile spada, i czy któraś ma podwyższone ryzyko.”
- **Ścieżka:** Przegląd rynku (`/`), karty podsumowania nad tabelą, tabela 20 par.
- **Dane:** `GET /v1/market/overview` (E6: zamknięcie, zmiana i wolumen 24 h, status DQ);
  od E7 reżim, od E9 ocena łączna i poziom ryzyka w tej samej odpowiedzi.
- **Sukces:** uczestnik podaje liczbę par rosnących i spadających (± 1) oraz nazywa co
  najmniej jedną parę z ryzykiem podwyższonym albo wysokim; wie, z której godziny są dane.

## Z2: Co mówią agenci o tym aktywie i dlaczego?

- **Scenariusz:** „Otwórz ETH i powiedz, co o nim sądzą poszczególne moduły analizy
  i na jakiej podstawie.”
- **Ścieżka:** Przegląd rynku → wiersz ETH → Strona aktywa (`/aktywa/{id}`), sekcja
  „Agenci”, rozwinięcie „Dlaczego?” na karcie agenta.
- **Dane:** `GET /v1/assets/{id}/evidence` (E7: Trend, Ryzyko i zmienność, Reżim,
  Historyczny; E8: model ML), `GET /v1/agents/{name}/metrics` (E7: Brier, ECE).
- **Sukces:** uczestnik wymienia wniosek co najmniej dwóch agentów i jeden powód (fakt
  z `facts`) każdego; wskazuje, który agent był trafniejszy w historii.

## Z3: Jakie jest ryzyko i jakie są scenariusze?

- **Scenariusz:** „Dla tego samego aktywa sprawdź, jak duże jest teraz ryzyko i w jakim
  przedziale może być cena za 24 godziny.”
- **Ścieżka:** Strona aktywa: karta „Ocena ryzyka” (pasek ryzyka z powodami), „Stożek
  scenariuszy 24 h”, komunikaty ostrzegawcze; na Przeglądzie kolumna „Ryzyko”.
- **Dane:** `GET /v1/assets/{id}/assessment` (E9: ocena łączna, poziom ryzyka, powody,
  ostrzeżenia, kwantyle), świece `GET /v1/assets/{id}/candles` (E6).
- **Sukces:** uczestnik podaje poziom ryzyka słowem i co najmniej jeden powód oraz przedział
  ceny 24 h (pasmo zewnętrzne stożka) z jednostką; nie interpretuje mediany jako pewnej ceny.

## Z4: Jak wypadłaby moja strategia na historii?

- **Scenariusz:** „Sprawdź, jak wypadłaby strategia przecięcia średnich EMA na BTC
  w ostatnich dwóch latach, w porównaniu z samym trzymaniem BTC.”
- **Ścieżka:** Laboratorium (`/laboratorium`): formularz strategii → „Uruchom test na
  historii” → kafle metryk, krzywa kapitału, lista transakcji.
- **Dane:** `POST /v1/backtests` (E11: krzywa kapitału, obsunięcia, transakcje, metryki).
- **Sukces:** uczestnik uruchamia test, podaje zwrot całkowity i maksymalne obsunięcie obu
  wariantów i mówi, który miał mniejsze obsunięcie; widzi ostrzeżenie, że wynik historyczny
  nie przesądza o przyszłości.

## Pokrycie zadań przez widoki

| Zadanie | Przegląd rynku | Strona aktywa | Laboratorium | Metody i wiarygodność |
| ------- | -------------- | ------------- | ------------ | --------------------- |
| Z1      | główny         |               |              |                       |
| Z2      |                | główny        |              | uzupełniający         |
| Z3      | uzupełniający  | główny        |              |                       |
| Z4      |                |               | główny       |                       |

Widok „Metody i wiarygodność” nie jest głównym widokiem żadnego zadania. Odpowiada na
pytanie P2 „czy tym ocenom można ufać?” i jest w zakresie E12b (kalibracja, Brier w czasie,
porównanie z punktami odniesienia).
