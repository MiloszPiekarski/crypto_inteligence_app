# ADR-0013: Powrót do ścieżki produktu

- **Status:** przyjęta (decyzja właściciela 16.12.2026; szczegóły wykonania: decyzje asystenta
  oznaczone „decyzja asystenta, zgoda ogólna właściciela 16.12.2026”, które właściciel może
  zmienić)
- **Data:** 2026-12-16
- **Etap:** wszystkie etapy E4–E18 („Dokończenie w ścieżce produktu” i karty ⏸)
- **Zastępuje:** punkt 1 ADR-0008 („ścieżka pracy jest ścieżką bieżącą”). Pozostałe punkty
  ADR-0008 (mapy w `gates/requirements.yaml`, pełne bramki G4–G18 nienaruszone, `track`
  w wymaganiach) obowiązują dalej.
- **Źródło:** `docs/start-nowej-rozmowy.md`, sekcja „Przełączenie na ścieżkę produktu (po
  obronie)”; inwentaryzacja `docs/produkt/inwentaryzacja.md`; koordynacja
  `docs/produkt/koordynacja.md`.

## Kontekst

Decyzja właściciela 16.12.2026 (cytat): „ok. koniec inzynierki. chce dokonczyc produkt. wrocmy
od poczatku i zacznijmy robic rzeczy ktore pominelismy. podziel to na chaty”.

Stan w chwili decyzji:

- ścieżka pracy (ADR-0008) jest zakończona: wszystkie wiersze tabeli „Kolejność prac” mają ✅,
  bramki pracy G4p–G12p3 są zaliczone (G10p ⚠️ na obecnym `main`, zbiór odłożony generatora);
- trwają dwie ścieżki spoza pracy: **sygnały E19** (ADR-0011, kroki S10b–S13 w PR-ach
  #341–#345) i **Mózg AI E20/E21** (ADR-0012 w PR #347, kroki M0–M7, krok M7 = bot E14);
  czasem wraca rozmowa interfejsu E12d;
- żadna pełna bramka G4–G18 nie jest zaliczona; `gates/requirements.yaml` ma `sciezka: praca`;
- inwentaryzacja (181 punktów) pokazuje, że ok. 35 punktów „Dokończenia” przejmują E19
  i Mózg AI (np. websockety i dane minutowe w M1, paper trading w M6, bot w M7), a ok. 123
  zostaje do zrobienia.

Pisanie pracy inżynierskiej odbywa się poza repozytorium; praca opisuje aplikację w wersji
sprzed tej decyzji (commit `4564d2e`, sekcja „Wersja z pracy inżynierskiej”
w `docs/produkt/koordynacja.md`).

## Decyzja

1. **Ścieżka produktu jest ścieżką bieżącą.** Realizujemy „Dokończenie w ścieżce produktu”
   każdego etapu E4–E12 i całe karty etapów odłożonych (E10a, E11a, E13, E15–E18) według
   `docs/produkt/inwentaryzacja.md`, z pełnymi bramkami z `testy.md` (sekcja 3) jako warunkiem
   zaliczenia. Status etapu ⏸ → ⬜ zmienia rozmowa, która go zaczyna.
2. **Nic nie dublujemy.** Punkt przejęty przez E19 albo Mózg AI (🔀 w inwentaryzacji) robi
   tamta ścieżka. Ścieżki E19, E20, E21 biegną dalej bez zmian zakresu, w swoich trybach
   (`CLAUDE.md`). Bot E14 to krok M7 Mózgu AI; paper trading to M6. Rozmowa produktu, która
   potrzebuje wyniku kroku M, czeka na jego bramkę (graf w `koordynacja.md`).
3. **Podział na rozmowy.** Reszta pracy jest podzielona na rozmowy 02–11 z jawnym podziałem
   własności plików (`docs/produkt/koordynacja.md`); każda rozmowa ma gotowy prompt
   w `docs/produkt/rozmowy/`. Rozmowa 01 (ta decyzja) jest koordynacyjna i prowadzi
   inwentaryzację i koordynację.
4. **Przełącznik i reguła przejściowa.** `gates/requirements.yaml`: `sciezka: produkt`
   (w PR #348 razem z dokumentacją, osobnym commitem, z niezależnym recenzentem). Mapa `produkt` dla E4–E18 zostaje pełna, z dwoma
   wyjątkami niżej (`E11` i podetap `E12d`). Mapa `produkt` nie przyjmuje bramek pracy
   (`gate_guard`), a trwające rozmowy mają otwarte PR-y z etykietą `E11` (ścieżka sygnałów
   #341–#345, Mózg AI #347, wbrew decyzji S3 o etykietach `E19a/b/c`), kolejne PR-y ścieżki
   sygnałów mają mieć `E19a–c`, a trwająca rozmowa interfejsu używa `E12d`. Do czasu zaliczenia
   pełnych bramek te etykiety wymagają **pełnej bramki, która już ma dowód na `main`
   i została zaliczona po bramkach pracy etapu z mapy `praca`** (dowody i ich kolejność
   sprawdził niezależny recenzent; test `test_transitional_gate_followed_the_work_gates_of_its_stage`):
   - `E11`: G19a (zaliczona po G5p, G9p, G11p); pełne: G5, G9;
   - `E19a`: G19a; pełne: G9, G11;
   - `E19b`: G19a, G19b (G19b zaliczona po G12p3); pełne: G12, G19a;
   - `E12d`: G19b (po G12p3, a ta po G6p2, G12p, G12p2); pełne: G6, G9, G10, G11; **tylko dla
     poprawek trwającej rozmowy interfejsu** — praca pełnego E12 (rozmowa 07) zaczyna się po
     G6, G9, G10, G11, pod etykietami `E12b`/`E12c`;
   - `E19c`: bez zmian (G19a).

   Kryteria bramek w `testy.md` się nie zmieniają; zmienia się tylko, która zaliczona bramka
   wpuszcza PR z daną etykietą. Wpis wraca do pełnego, gdy jego pełne bramki mają dowód albo
   gdy rozmowa produktu przejmuje etap: `E11` w pierwszym PR rozmowy 06 (warunek jej startu:
   brak otwartych PR-ów E19 i Mózgu AI z etykietą `E11`), `E12d` w pierwszym PR rozmowy 07
   (startuje po G6, G9, G10, G11; test `test_transitional_entries_end_when_targets_pass` pada,
   gdy pełne bramki wpisu mają dowód, a wpis nadal jest przejściowy),
   `E19a`/`E19b` po zakończeniu ścieżki sygnałów albo zaliczeniu G9, G11, G12. Każdy powrót
   to zmiana kontroli bramek: symulacja `gate_guard` dla otwartych PR-ów i niezależny
   recenzent. Zmiana etykiet otwartych PR-ów innych rozmów na `E19a–c` (propozycja recenzenta,
   która pozwoliłaby od razu przywrócić `E11`) jest poza zakresem tej rozmowy (nie ruszamy cudzych
   PR-ów); zalecenie zapisane dla rozmów E19 i Mózgu AI w `koordynacja.md`. Nowe PR-y ścieżki
   sygnałów mają etykiety `E19a`, `E19b`, `E19c` (decyzja S3),
   Mózgu AI `E20a`… po wpisie z kroku M1, poprawki utrzymaniowe: zasada w `koordynacja.md`.
   Wpisy E20a–E21c dodaje pierwszy PR kodu M1 (ADR-0012, decyzja M11) w obu mapach;
   `requirements.yaml` opisuje to miejsce w komentarzu.
5. **Sposób pracy: tryb ścieżki produktu** (decyzja asystenta, zgoda ogólna właściciela
   16.12.2026, do zmiany przez właściciela; zastępuje powrót pełnych „Zasad współpracy”
   z procedury przełączenia, bo właściciel chce pracować dalej szybko i autonomicznie):
   - autonomia i samodzielne scalanie jak w „Tryb ścieżki pracy”, pkt 9 i 10 (`CLAUDE.md`):
     sesja w chmurze, PR do `main` z etykietą etapu, poprawki do zielonego CI, scalenie przez
     API po zielonych `ci-ok`, `gate-guard` i CodeQL;
   - 1–3 PR-y na etap (mały PR z dowodem bramki poza limitem);
   - pełna bramka z `testy.md` jako warunek zaliczenia etapu (`docs/gates/G<nr>.passed.json`
     z `gate_pass.py`); ✅ tylko z dowodem;
   - niezależny recenzent (osobny agent) obowiązkowy przy: bezpieczeństwie (logowanie, JWT,
     uprawnienia, warstwa LLM i wstrzykiwanie poleceń), sekretach, kontroli bramek
     (`gates/requirements.yaml`, `gate_guard.py`, `gate_pass.py`, `check_requirements.py`,
     `gate-guard.yml`) i pieniądzach (bot, E14, zlecenia); recenzja w `docs/recenzje/`;
   - **twarde stopy** (asystent zatrzymuje się i czeka na „tak” właściciela): wszystko, co
     kosztuje (np. płatny serwer w E16, płatne dane, LLM ponad budżet); wszystko
     nieodwracalne na prawdziwych zasobach (usuwanie danych, wolumenów, kopii, DNS,
     `terraform destroy`); prawdziwy handel i pieniądze: bot pracuje wyłącznie w trybie
     papierowym i na testnecie, dopóki właściciel jawnie nie zdecyduje inaczej; klucze
     i konsole właściciela;
   - płatne próby (LLM) dopiero po dopracowaniu („Tryb ścieżki pracy”, pkt 11);
   - CI raz na końcu PR, wcześniej testy lokalne („Tryb ścieżki sygnałów”, pkt 4);
   - podpisy commitów i Graphify zostają **wyłączone**; ich powrót to decyzja właściciela
     (lista w `docs/stan-pracy.md`, sekcja „Ścieżka produktu: koordynacja”).
6. **Wersja z pracy inżynierskiej** to commit `4564d2e` na `main` (ostatni przed tą decyzją).
   Tag `praca-inzynierska` na tym commicie utworzył właściciel 17.12.2026 (sesja asystenta nie
   może wypychać tagów; `koordynacja.md`). Zrzuty i opisy w pracy dotyczą tej wersji.

## Rozważane alternatywy

| Opcja                                                                                   | Za                                                               | Przeciw                                                                                                                                                     |
| --------------------------------------------------------------------------------------- | ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Przełącznik bez reguły przejściowej (`sciezka: produkt`, pełna mapa)                    | najprostsze; mapa od razu docelowa                               | 6 otwartych PR-ów E19 i Mózgu AI (`E11`) i każdy PR `E12d` czerwone przy kolejnym pushu; zatrzymuje dwie rozmowy w trakcie pracy                            |
| Zostać przy `sciezka: praca` i dopisywać etapy produktu do mapy `praca`                 | zero ryzyka dla trwających PR-ów                                 | etapy produktu z bramkami pracy; sprzeczne z ADR-0008 (pełne bramki w produkcie); przełącznik traci sens                                                    |
| Zmiana `gate_guard`: osobna sekcja przejściowa z bramkami pracy w trybie `produkt`      | wpisy przejściowe wprost z bramkami pracy                        | zmiana kodu kontroli bramek (testy, recenzja) dla stanu tymczasowego; luzuje regułę „mapa produkt bez bramek pracy”                                         |
| **Przełącznik + reguła przejściowa na zaliczonych pełnych bramkach (G19a, G19b)**       | bez zmiany kodu; trwające PR-y zielone (symulacja); E4–E18 pełne | etykiety `E11` i `E12d` do czasu powrotu wpuszczają PR bez pełnych bramek (pilnują tego `koordynacja.md`, warunki startu rozmów 06 i 07, test końca reguły) |
| Powrót pełnych „Zasad współpracy” (szkice, łatki, jedna rzecz na PR, podpisy, Graphify) | zgodne z dawną procedurą                                         | właściciel chce pracować szybko i autonomicznie; tryb pracy sprawdził się przez E4–E19                                                                      |

## Konsekwencje

- **Zyskujemy:** jeden spis tego, co zostało (z dowodem stanu w kodzie), automat wymagający
  pełnych bramek dla E4–E18, równoległe rozmowy z podziałem plików i gotowe prompty; trwające
  ścieżki nie są przerywane.
- **Tracimy / koszt:** część pracy produktu czeka na kroki Mózgu AI (M1 dla danych, M5 dla
  newsów, M6–M7 dla bota); pełne bramki wymagają czasu na żywo (72 h, 7, 14 i 30 dni), więc
  etapy trwają dłużej niż w ścieżce pracy. Od E16 pojawia się koszt serwera produkcyjnego
  (60–140 USD/mies., decyzja właściciela).
- **Ryzyko:** reguła przejściowa luzuje `E11` i `E12d` (wpis przejściowy sprawdza tylko dowód
  G19a albo G19b, a nie każdej bramki pracy osobno; usunięcie dowodu wymaga PR do `main`);
  ograniczenie: wpisy opisane w ADR i komentarzu mapy, warunki powrotu w promptach rozmów 06
  i 07, test końca reguły, symulacja przy każdej zmianie. Recenzja:
  `docs/recenzje/produkt-przelacznik-recenzja.md`. Ryzyko konfliktów między rozmowami (migracje, pliki wspólne): zasady
  w `koordynacja.md` i test jednej głowy migracji
  (`services/platform/tests/migrations/test_migration_heads.py`).
- **Ryzyko:** wiele autonomicznych rozmów naraz zwiększa ruch w CI i kolejkę wdrożeń; limit
  3–4 rozmów naraz (licząc trwające) i zasady CI w `koordynacja.md`.
- **Odwracalność:** przełącznik cofa jeden PR zmieniający `sciezka: produkt` na `praca` (mapa
  `praca` zostaje nietknięta). Tryb pracy zmienia właściciel jednym zdaniem.
- **Sprawdzenie, że decyzja była dobra:** po każdej zmianie mapy `gate-guard` otwartych PR-ów
  zielony; liczba punktów ⬜ w inwentaryzacji maleje z dowodami; kolejne pełne bramki mają
  `G<nr>.passed.json`.

## Zmiany

- **20.12.2026, reguła przyspieszenia (decyzja właściciela):** „nie czekamy az jakies bramki sie zrobia - lecimy dalej z robota i nie czekamy bo nie ma czasu - jest zgoda odemnie”. Rozmowy produktu
  03–11 startują od razu, bez warunków startu z grafu bramek (`docs/produkt/koordynacja.md`).
  Żeby `gate-guard` nie blokował ich PR-ów, etapy E5–E13 i E15–E18 mają w mapie `produkt`
  wpisy przejściowe na pełnych bramkach, które już mają dowód i przechodnio poświadczają bramki
  pracy etapu (G19a; G6 i G19b), tą samą zasadą co punkt 4; dla etapów bez bramek pracy
  (E10a, E11a, E13, E15–E18) wpis to tylko drzwi otwarte decyzją właściciela. Kolejność
  zaliczania pełnych bramek pilnuje test `test_stage_gate_not_before_its_targets`. Kryteria pełnych bramek w `testy.md`
  się nie zmieniają: etap jest zaliczony dopiero z dowodem swojej pełnej bramki, a wpis wraca
  do pełnego, gdy jego bramki mają dowód. Bez zmian: E14a–E14c (bot: papier i testnet, decyzja
  Mózgu AI i właściciela), E20–E21 (Mózg AI) i twarde stopy (koszty, np. serwer w E16, prawdziwy
  handel, klucze właściciela). Ryzyka: etapy budowane na danych i cechach przed G4 i G5 mogą
  wymagać poprawek po ich zaliczeniu; więcej równoległych rozmów to więcej konfliktów
  w plikach i wyścigów o aktualność gałęzi (strict) w CI, więc obowiązuje własność plików
  z `koordynacja.md`. Niezależna recenzja: `docs/recenzje/produkt-przyspieszenie-recenzja.md`.
  Cofnięcie: jeden PR przywracający pełne wpisy (lista w komentarzach `requirements.yaml`).
  Uchylony jest też limit 3–4 rozmów naraz (Konsekwencje wyżej): od 20.12.2026 biegną
  wszystkie rozmowy 02–11 obok E19, Mózgu AI i Codexa, przy ścisłej własności plików.
