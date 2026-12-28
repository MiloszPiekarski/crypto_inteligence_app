# Lista gotowości produkcji i publicznego startu (E16, bramka G16)

Źródło: roadmapa, karta E16 (zakres prac 1–9, tabela „Testy”, bramka G16); inwentaryzacja
E16-1…E16-10, E0-2; ADR-0015. Bramka G16 wymaga **100% pozycji odhaczonych** (`make
production-readiness-check`, `scripts/check_readiness.py`): pozycja `- [x]` musi mieć
dowód: ścieżkę w repozytorium w odwrotnych apostrofach (istniejący plik) albo adres przebiegu lub PR tego
repozytorium; pozycje G-22…G-24 wskazują raport `docs/gates/G16/beta.json` z progami
(`days` ≥ 30, `availability_pct` ≥ 99,5, `security_incidents` 0, `open_critical_bugs` 0).
Komplet pozycji G-01…G-24 jest stały (usunięcie pozycji = bramka czerwona). Odhaczenie bez
dowodu albo pozycja `- [ ]` = bramka czerwona. Kryteriów nie osłabiamy; pozycję, której nie da
się spełnić, zostawiamy nieodhaczoną z uczciwym opisem w `docs/produkt/stan/10.md`.

Stan: 20.12.2026, start rozmowy 10. Wszystkie pozycje otwarte.

## Decyzje i środowisko

- [x] **G-01** ADR-0015 zatwierdzony przez właściciela (wariant hostingu i kwota miesięczna). dowód: `docs/adr/0015-hosting-produkcji.md` (kierunek przyjęty 28.12.2026: wariant B; zakup po osobnym „tak” z kwotą)
- [ ] **G-02** środowisko `production`: zasoby z `terraform apply` (właściciel), osobna baza, osobne sekrety (`production.enc.yaml`, klucz age), GitHub Environment `production` z wymaganym recenzentem, tylko gałęzią `main` i `can_admins_bypass: false` (wynik `gh api …/environments/production` w raporcie; ta polityka, nie kroki workflow, chroni sekrety). dowód:
- [ ] **G-03** zmiany aplikacji dla produkcji (ADR-0015, „Konsekwencje”): adres panelu w CORS API z konfiguracji, `noindex` zależny od środowiska w panelu (`apps/web/app/layout.tsx`) i w Caddy (`X-Robots-Tag` dziedziczony ze stagingu przez `render.py`; zdjęty przy GA, warunek G-18). dowód:
- [ ] **G-04** bot w produkcji wyłącznie papierowo albo na testnecie (twardy stop, `CLAUDE.md`), bez executora do decyzji właściciela. dowód:

## Wdrożenie, kopie, testy dymne

- [ ] **G-05** `deploy-production.yml`: pełny pipeline z zatwierdzeniem, test dymny zielony (przebieg na `main`). dowód:
- [ ] **G-06** wdrożenie blue-green na poziomie kontenerów: przełączenie bez przerwy, automatyczny powrót przy błędzie (E16-3). dowód:
- [ ] **G-07** WAL produkcji do R2 co ≤ 5 min; kopia produkcji odtworzona na osobnej maszynie, dane spójne (E16-3, F-02). dowód:
- [ ] **G-08** zestaw 20 kluczowych sprawdzeń po wdrożeniu (API, oceny świeże, narracje, logowanie): 100%, porażka = automatyczny powrót. dowód:
- [ ] **G-09** migracja danych ze stagingu (historia rynkowa, cechy), Ledger z pełną historią prognoz od E7 (E16-4). dowód:

## Obserwowalność i koszty

- [ ] **G-10** monitoring syntetyczny produkcji: ścieżka logowania i strona aktywa co 5 min, alert do właściciela (E16-10). dowód:
- [ ] **G-11** strona statusu (Better Stack) i kanał komunikatów o awariach (E16-6). dowód:
- [ ] **G-12** alerty produkcji skierowane do właściciela (dysk, zatrzymany kontener, dostępność). dowód:
- [ ] **G-13** Sentry na koncie projektu, przegląd błędów co tydzień (E0-2). dowód:
- [ ] **G-14** limity kosztów: dzienne limity LLM w bramce, alarm budżetu u dostawcy serwera, przegląd miesięczny (E17-5). dowód:
- [ ] **G-15** rotacja sekretów produkcji: runbook i pierwsza rotacja (E17-7). dowód:

## Treści i strona publiczna

- [ ] **G-16** dokumentacja użytkownika: jak czytać oceny i prawdopodobieństwa, metodologia, ograniczenia, FAQ, słownik pojęć (E16-7). dowód:
- [ ] **G-17** teksty prawne w wersji roboczej: regulamin, polityka prywatności, informacja o ryzyku (E16-8); analiza prawna przed GA według decyzji właściciela. dowód:
- [ ] **G-18** SEO stron publicznych: sitemap, robots, metadane stron aktywów (E16-9). dowód:
- [ ] **G-19** analityka bez ciasteczek śledzących: decyzja właściciela (np. Umami albo Plausible na własnym serwerze, albo brak) i wdrożenie decyzji (E16-9). dowód:

## Beta i kryteria G16

- [ ] **G-20** zamknięta beta: 30–50 zaproszonych osób, formularz zgłoszeń błędów w aplikacji (E16-5). dowód:
- [ ] **G-21** otwarta beta: rejestracja publiczna z limitem kont dziennie, monitoring kosztów LLM i obciążenia (E16-5). dowód:
- [ ] **G-22** 30 dni bety z dostępnością ≥ 99,5% (raport z monitoringu, NF-03; `docs/gates/G16/beta.json`). dowód:
- [ ] **G-23** 0 incydentów bezpieczeństwa w becie. dowód:
- [ ] **G-24** błędy krytyczne z bety zamknięte w ≤ 48 h, żaden otwarty. dowód:
