# Codex: przygotowanie do równoległej pracy

## Zakres ustalony 20.12.2026

Polecenie właściciela: przygotować środowisko Codexa do bezpiecznej pracy obok
Claude'a i publikacji zmian przez istniejący GitHub oraz wdrożenie GoatCash.

Ta rozmowa zajmuje tylko `AGENTS.md` i ten plik stanu. Nie przejmuje modułów
produktu, sygnałów E19, Mózgu AI E20/E21 ani koordynacji rozmowy 01.
Kolejne zadanie otrzyma własny zakres i gałąź po sprawdzeniu aktualnych PR-ów.

## Środowisko

- Worktree: `.worktrees/codex` w lokalnym katalogu projektu.
- Gałąź przygotowania: `codex/wspolpraca-claude`, baza `0ca49c5`.
- Główny katalog pozostał na `d87f305`; nie wykonano w nim pull ani checkout.
- `/.worktrees/` dodano do lokalnego `.git/info/exclude`, żeby główny katalog
  nie traktował izolowanych worktree jako plików do commitu. To ustawienie
  lokalne, nie przenosi się z klonem; nowy komputer wymaga własnego wykluczenia.
- Osobny indeks i pliki robocze; konfiguracja repozytorium i hooki pozostają
  wspólne, dlatego nie zmieniamy ich dla potrzeb jednej rozmowy.
- Zależności i sekrety aplikacji nie są skopiowane. Środowisko wykonawcze
  instalujemy w worktree, gdy będzie potrzebne do konkretnego zadania.

## Sprawdzone przy przygotowaniu

- GitHub: dostęp do odczytu i zapisu; `main-protection` aktywna, PR i squash,
  wymagane `ci-ok` i `gate-guard`, aktualność gałęzi, zakaz force-push/usunięcia.
- `main` na `0ca49c5`: CI i deploy zakończone sukcesem; strona HTTP 200,
  `/v1/health` zwróciło `status: ok`. Jest to stan z chwili kontroli, nie stała
  gwarancja dostępności.
- Otwarte PR-y Claude'a przy starcie: #401, #404, #408, #409, #411.
  Własność modułów sprawdzamy także w dokumentacji, nie tylko przez te PR-y.
- Obowiązuje ograniczenie obciążenia stagingu podczas G20a do 24.12.2026,
  16:00 UTC, opisane w `docs/produkt/koordynacja.md`.

## Dostarczenie i wznowienie

Jeden PR dokumentacyjny: instrukcje Codexa i własny stan rozmowy. Nie zmienia
kodu aplikacji, CI, sekretów, bazy ani ustawień serwera. PR zaczyna jako szkic.
Przygotowanie lokalnego worktree nie wymaga wdrożenia na staging.

Instrukcje w `AGENTS.md` obowiązują w tym worktree od razu; w innych gałęziach
pojawią się po przyjęciu PR i aktualizacji tych gałęzi. Nie zakładamy, że Claude
zna treść tej rozmowy — uzgodnienia muszą być widoczne w repozytorium.

Na początku następnego zadania: odczytać `AGENTS.md` i dokumenty tam wskazane,
sprawdzić stan własnej gałęzi/PR, odświeżyć `origin`, ustalić własność plików
i zapisać tutaj zakres. Nie zaczynać zmian aplikacji w gałęzi przygotowania.
