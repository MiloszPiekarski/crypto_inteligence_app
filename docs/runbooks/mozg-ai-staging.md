# Mózg AI na serwerze (staging)

Biurko papierowe: wirtualny portfel, bez kluczy giełd i bez zleceń. Decyzja: ADR-0014, BA-17.
Mózg startuje sam po każdym udanym wdrożeniu (ostatni krok `deploy-staging.yml` → `brain-up.sh`).
Pierwszy raz ruszy dopiero, gdy detektor stanu rynku ma zaliczony pomiar (`MEASURED`); do tego
czasu przebieg pokazuje „Mózg AI czeka” i to nie jest błąd.
Jego awaria nie cofa wdrożenia aplikacji: widać ją w ostrzeżeniu przebiegu i w `staging-logs`.

**Alarm.** Mózg po każdym zapisanym cyklu podaje chwilę zapisu
(`goatcash_brain_last_cycle_timestamp_seconds`). Reguła Grafany „Mozg AI nie zapisuje decyzji” alarmuje
po 20 minutach ciszy. Do pierwszego startu mózgu jest wstrzymana (`is_paused = true`
w `infra/terraform/observability/main.tf`), bo bez metryki wyłaby od razu. Włącza ją zmiana na `false`
w tym samym PR, który wpisuje zaliczony pomiar do `MEASURED`, a potem `terraform apply` właściciela, gdy
mózg już pracuje. Celowe zatrzymanie mózgu też włącza alarm: wtedy regułę wycisza się w Grafanie na
czas przerwy.

Usługa `brain` co minutę pobiera ceny z OKX, podejmuje decyzje i zapisuje wpis w `brain_ledger`. Jest
zdrowa, gdy ostatni wpis ma mniej niż 5 minut.

Wszystkie polecenia niżej uruchamia się na serwerze w `/srv/goatcash/compose`. Najpierw:

```bash
export GOATCASH_IMAGE_TAG="$(cat .image-tag)"
```

## Czy działa

```bash
docker compose --profile brain ps
docker compose --profile brain logs --since 10m brain
```

Co minutę ma być linia „mózg: wpis …” z liczbą okazji, zgód i powodami odmów.

## Przebieg wdrożenia ma ostrzeżenie „Mózg AI nie działa”

Aplikacja działa, nie działa tylko mózg. Przyczynę podaje linia nad ostrzeżeniem:

- **„dziennik niezgodny, mózg zatrzymany”**: ktoś albo coś zmieniło zapisane wpisy. Linia
  „NIEZGODNY” mówi, który. Nie usuwaj plików `.brain-tag` i `.brain-checked`, żeby to obejść: to
  jedyny ślad, dokąd dziennik był sprawdzony. Do udanego sprawdzenia żadna wersja nie ruszy
  (`.brain-blocked`), także starsza. Jeśli baza była odtwarzana z kopii: „Po odtworzeniu z kopii”;
- **„sprawdzony tylko w części, mózg stoi”** albo **„nie udało się sprawdzić”** (baza, limit czasu):
  nowa wersja ma inne reguły silnika i czeka, aż stara sprawdzi resztę. Powtórz
  `./brain-up.sh "$GOATCASH_IMAGE_TAG"`: zaczyna od miejsca, w którym skończyła. Jedno
  uruchomienie liczy ok. 5 dni wpisów, więc po dłuższej przerwie we wdrożeniach trzeba kilku;
- **„nie podał wersji silnika”**: starego obrazu nie ma już na serwerze ani w rejestrze. Pobierz go
  (`docker pull`) albo zbuduj z tamtego commitu; bez niego jego wpisów nie da się sprawdzić;
- **„brain-up.sh już działa”**: trwa poprzednie uruchomienie, poczekaj do 25 minut;
- **kontener `brain` „unhealthy”**: zobacz logi. „Cykl niezapisany” = baza, „nieudane zapytania” =
  giełda (cykle powstają dalej, strażnik odmawia z powodu starych danych).

Ostrzeżenie **„Dziennik mózgu niesprawdzony”** przy działającym mózgu: sprawdzenie nie zdążyło albo baza
nie odpowiedziała, a następne wdrożenie spróbuje znowu. Gdy powtarza się przy każdym wdrożeniu,
zajmij się nim przed zmianą reguł silnika, bo wtedy mózg stanie.

## Zatrzymanie i wznowienie handlu (właściciel)

Mózg działa dalej i pilnuje otwartych pozycji, tylko nie otwiera nowych. To samo „Zatrzymaj” jest
w panelu, w zakładce „Mózg AI”. Wznowić można tylko tutaj:

```bash
docker compose --profile brain run --rm --no-deps -T brain python -m goatcash.brain owner status
```

```bash
docker compose --profile brain run --rm --no-deps -T brain python -m goatcash.brain owner stop
```

```bash
docker compose --profile brain run --rm --no-deps -T brain python -m goatcash.brain owner restart
```

- `stop --close-positions` zamyka też otwarte pozycje. Tego nie da się cofnąć;
- `restart` odmówi, gdy czeka prośba z panelu, i pokaże jej numer. `--drop-requests NUMER` unieważnia
  tylko podane prośby. Gdy ktoś w tym czasie kliknął „Zatrzymaj” drugi raz, panel odpowiedział „już czeka”,
  więc unieważnienie obejmuje też to kliknięcie;
- po wstrzymaniu za duży spadek kapitału potrzebne jest jeszcze `--accept-drawdown`.

### Powrót limitów po „Zmniejsz ryzyko”

Każde kliknięcie dzieli limity ryzyka na pół i zostaje tak, dopóki nie wydasz polecenia. Limity wracają do
wartości początkowych 24 godziny po nim, a nowe „Zmniejsz ryzyko” w tym czasie kasuje powrót. Bez `--restore`
polecenie tylko pokazuje limity:

```bash
docker compose --profile brain run --rm --no-deps -T brain python -m goatcash.brain owner limits --restore
```

## Wyłączenie procesu i ponowny start

```bash
docker compose --profile brain stop brain
```

```bash
./brain-up.sh "$GOATCASH_IMAGE_TAG"
```

Zatrzymany mózg nie traci pozycji: po starcie biurko dolicza przerwę świeca po świecy.
Następne wdrożenie uruchomi go znowu.

## Sprawdzenie dziennika

```bash
docker compose --profile brain run --rm --no-deps -T brain python -m goatcash.brain replay --checked-to "$(cat .brain-checked)"
```

Wpisów sprzed sumy nie liczy od nowa, tylko sprawdza ich łańcuch. Bez pliku `.brain-checked`
(pierwsze wdrożenie) pomiń `--checked-to`.

## Po odtworzeniu z kopii

Cofnięty dziennik trzeba sprawdzić, zanim mózg dopisze do niego nowe decyzje. Przy pustym wolumenie
`deploy.sh` sam zatrzymuje mózg i stawia blokadę. Przy ręcznym odtwarzaniu zrób to **przed**
odtworzeniem:

```bash
docker compose --profile brain stop brain && touch .brain-blocked
```

Potem `./brain-up.sh "$GOATCASH_IMAGE_TAG"` (albo wdrożenie). Często wystarczy. Gdy mówi „nie ma
wpisu z podaną sumą” albo „z innej wersji silnika”:

1. Weź historię: `cat .brain-sums`, a na nowym serwerze linie „… dalej …” z logów kroku „Mózg AI”
   w przebiegach `deploy-staging`.
2. Zacznij od najnowszej linii „suma … dalej …”. Zapisz jej sumę i obraz:

```bash
echo "SUMA_Z_LINII" > .brain-checked
```

```bash
echo "OBRAZ_Z_LINII" > .brain-tag
```

3. Uruchom `./brain-up.sh "$GOATCASH_IMAGE_TAG"`. Gdy nadal „nie ma wpisu z podaną sumą”, weź
   poprzednią linię. Przy linii „pusty dalej …” usuń `.brain-checked` i zapisz tylko obraz.

Sumy nie da się wymyślić: musi być w dzienniku i pasować do całego łańcucha przed nią.

Gdy żadna linia nie pasuje, są dwie możliwości: ktoś zmienił wpisy albo po cofnięciu bazy nowa wersja
zdążyła dopisać decyzje do starego dziennika (pominięta blokada). W drugim przypadku odtwórz bazę
jeszcze raz, tym razem z blokadą.
