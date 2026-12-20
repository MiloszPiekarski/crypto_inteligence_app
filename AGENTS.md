# Codex: praca w repozytorium GoatCash

## Kontekst i zakres

Pracuj po polsku. Na początku zadania przeczytaj `CLAUDE.md`, `docs/stan-pracy.md`,
`docs/lekcje.md`, `docs/produkt/koordynacja.md` oraz stan odpowiedniej rozmowy.
Obowiązują aktualna roadmapa, własność modułów i bramki opisane w tych dokumentach.
Ten plik dodaje zasady dla Codexa; nie zmienia zasad pracy Claude'a.

Codex używa gałęzi `codex/<zadanie>` zamiast `claude/*`. Nowy PR jest domyślnie
szkicem, aż zmiana będzie gotowa i sprawdzona. Nie traktuj samej prośby o analizę
jako polecenia modyfikowania aplikacji. Bieżący stan Codexa zapisuj w
`docs/produkt/stan/codex.md`; nie przejmuj numerów ani plików stanu innych rozmów.

## Izolacja lokalna

- Przed edycją sprawdź `pwd`, `git status --short --branch`, `git worktree list`
  i `git branch --show-current`. Edytuj tylko własny worktree na gałęzi `codex/*`.
- Na tym komputerze katalog Codexa to `.worktrees/codex` względem głównego
  katalogu projektu. Główny katalog i worktree Claude'a pozostają pod ich opieką.
  W nowym środowisku utwórz własny worktree z aktualnego `origin/main`.
- Nie przełączaj cudzych gałęzi, nie używaj na cudzych zmianach `reset`, `clean`,
  `stash`, `restore` ani automatycznego rozwiązywania konfliktów.
- Worktree współdzielą referencje, konfigurację repo i hooki. Nie zmieniaj
  globalnego ani wspólnego `core.hooksPath`, ustawień podpisów czy zdalnych adresów.
  Nie wyłączaj hooków. Niepodpisany commit zgodny z zasadami projektu wykonuj
  przez `git -c commit.gpgsign=false commit`.
- Każdy worktree ma własne zależności, cache i pliki wynikowe. Nie współdziel
  zapisywalnych `.venv`, `node_modules`, `.next` ani lokalnej bazy z Claude'em.
  Przy uruchamianiu usług sprawdź wolne porty; nie zatrzymuj cudzych procesów.
- Nie odczytuj ani nie kopiuj `.env.local`, kluczy SSH, age i danych chmury.
  Do testów używaj konfiguracji przykładowej i atrap opisanych w repo.

## Współpraca przed kodem i przed pushem

1. Odśwież `origin` przez `git fetch origin`. Sprawdź bieżący `main`, otwarte PR-y
   z ich plikami oraz dokument koordynacji. Brak otwartego PR nie oznacza wolnego
   modułu: uwzględnij też pliki stanu trwających rozmów.
2. Zapisz zakres, własne pliki i zależności w stanie Codexa. Nie edytuj plików
   należących do innej aktywnej rozmowy bez zapisanego uzgodnienia lub polecenia
   właściciela. Tabelę koordynacji prowadzi rozmowa 01.
3. Migracje numeruj i rezerwuj według `docs/produkt/koordynacja.md`, uwzględniając
   migracje w otwartych PR-ach. Sprawdź ponownie numer przed scaleniem.
4. Przed wypchnięciem przejrzyj cały diff, uruchom właściwe testy i hooki oraz
   sprawdź próbne scalenie z gałęziami aktywnych PR-ów Claude'a przez
   `git merge-tree --write-tree HEAD <ref>`. Polecenie nie zmienia plików roboczych,
   ale wynik bez konfliktów tekstowych nie dowodzi zgodności działania.
5. Dodawaj do commitu jawnie wskazane pliki. Wypychaj jawnie własną gałąź:
   `git push -u origin codex/<zadanie>`. Nie wypychaj do `main`, cudzych gałęzi
   ani tagów; nie używaj force-push. Aktualizację swojej opublikowanej gałęzi
   wykonuj bez przepisywania jej historii.

## Scalanie i strona

- Używaj PR z właściwymi etykietami projektu. Nie zmieniaj ani nie obchodź
  ochrony `main`, `ci-ok`, `gate-guard` lub kontroli CodeQL.
- Przed scaleniem sprawdź aktualność względem `main`, wyniki dla bieżącego SHA,
  rozwiązane uwagi i zależności od cudzych PR-ów. Nie scalaj szkicu.
- Scalaj tylko własne gotowe PR-y, zgodnie z upoważnieniem użytkownika i zasadami
  projektu, metodą squash. Nie scalaj PR-ów Claude'a ani Dependabota.
- Po scaleniu sprawdź CI i `deploy-staging` dokładnie tego commitu na `main`,
  a potem zdrowie API i stronę. Dopiero wtedy raportuj wdrożenie jako ukończone.
  Kolejny merge wykonuj po zakończeniu poprzedniego wdrożenia.
- Przestrzegaj bieżących ograniczeń obciążenia stagingu i budżetów opisanych
  w koordynacji. Nie uruchamiaj prawdziwego handlu, płatnych prób ani operacji
  nieodwracalnych bez wymaganej zgody.
- Instrukcje ograniczają ryzyko, ale nie są blokadą techniczną ani gwarancją
  braku konfliktów. Techniczną ochronę zapewniają istniejące reguły GitHuba,
  hooki, testy i procedura wdrożenia; nie osłabiaj ich.
