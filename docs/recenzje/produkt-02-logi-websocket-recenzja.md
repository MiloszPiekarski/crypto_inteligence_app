# Recenzja: logi kontenerów bez roota (#139) i WebSocket `/v1/stream` (E6-8), 20.12.2026

Rozmowa 02 ścieżki produktu, gałąź `claude/E6-139-logi-fluentd`. Dwie niezależne recenzje
(osobne agenty, tylko odczyt): zmiana obsługi sekretów (#139) i nowy publiczny punkt wejścia
API (E6-8). Polecenie właściciela 20.12.2026: „nie czekamy aż jakieś bramki się zrobią … jest
zgoda”. Decyzje: 18 i 19 w `docs/produkt/stan/02.md` (asystent, zgoda właściciela).

## #139: logi przez sterownik `fluentd` Dockera

Werdykt recenzenta: ekspozycja sekretów usunięta (kolektor bez roota, bez katalogu kontenerów
Dockera i bez `docker.sock`; rekord sterownika to tylko `log`, `container_name`,
`container_id`, `source`). Nic krytycznego ani wysokiego.

| ID  | Waga            | Ustalenie                                                                                                               | Stan                                                                                                 |
| --- | --------------- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| F1  | średnia (oper.) | pierwsze wdrożenie odtwarza wszystkie kontenery (zmiana `logging`), także `stream*` i bazę: krótka przerwa zbierania M1 | przyjęte; rozmowa 01 uprzedzona 20.12.2026 (raport G20a), opis w PR                                  |
| F2  | niska           | odbiornik `fluentforward` (jak OTLP 4317/4318) przyjmuje dane z sieci `backend` bez uwierzytelnienia                    | utwardzone: kolektor `read_only`, `tmpfs /tmp`, `cap_drop: ALL`, `no-new-privileges`; test statyczny |
| F3  | niska           | test montaży: potok z `grep -q` przy `pipefail` mógł przejść fałszywie; sprawdzał tylko źródło montażu                  | naprawione: dokładny cel montaży = tylko `/etc/otelcol/collector.yaml`                               |
| F4  | niska           | test statyczny nie bronił przed dopisaniem `env`, `labels`, `env-regex` (sekrety do każdego rekordu logu)               | naprawione: dokładny zbiór opcji sterownika                                                          |
| F5  | niska           | linie > 16 KB Docker dzieli, `fluentforward` ich nie skleja (filelog sklejał)                                           | przyjęte (długie ślady wyjątków w Grafanie w częściach; pełne w `docker logs`)                       |
| F6  | niska           | kolektor niedostępny: bufor sterownika, potem utrata w Grafanie; brak backpressure jak w filelog                        | przyjęte (kopia zostaje w `docker logs`, kontenery nie blokują się)                                  |
| F7  | info            | logowanie na 127.0.0.1 działa przez domyślny `userland-proxy`                                                           | bez zmian (Ansible go nie wyłącza)                                                                   |

Sprawdzone bez zastrzeżeń: kontenery nie sięgają portu hosta (połączenie otwiera dockerd),
zapora i NSG bez zmian, kolejność wdrożenia (`fluentd-async`), `docker logs` i
`staging-logs.yml` przez podwójne logowanie, Docker z Ansible ≥ 20.10, smoke testy
`deploy.sh` bez zależności od logów.

## E6-8: WebSocket `/v1/stream`

Werdykt recenzenta: nic krytycznego ani wysokiego; trzy średnie z obszaru DoS.

| ID  | Waga    | Ustalenie                                                                                                 | Stan                                                                                                                    |
| --- | ------- | --------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| W1  | średnia | brak limitu tempa połączeń (ReadLimit obejmuje tylko HTTP): pętla połącz i rozłącz omijała limit GET      | naprawione: każde połączenie liczy się do `LIMITS["read"]` (adres i sieć), odmowa 1013; wspólna gotowa wiadomość; testy |
| W2  | średnia | klucz adresu bez walidacji i bez łączenia IPv6 w sieć; spadek do adresu połączenia przy wymaganym adresie | naprawione: `ipaddress`, limit sieci /48 (`MAX_PER_NET`), wymagany adres: 1008; testy                                   |
| W3  | średnia | uvicorn: ramki klienta do 16 MiB, kolejka 32 (× 200 połączeń)                                             | naprawione: `--ws-max-size 4096`, `--ws-max-queue 1` w poleceniu api; test statyczny                                    |
| N1  | niska   | test w compose pomijał Caddy                                                                              | naprawione: połączenie `wss://` przez Caddy z `CF-Connecting-IP` w `compose_staging_test.sh`                            |
| N2  | niska   | brak sprawdzania `Origin`: obca strona mogła zajmować miejsca przeglądarkami odwiedzających               | naprawione: tylko `APP_ORIGIN` albo brak `Origin`; test                                                                 |
| N3  | info    | limity w pamięci jednego procesu                                                                          | komentarz przy poleceniu api i test „bez `--workers`”                                                                   |
| N4  | info    | brak testów: wyjątek w obsłudze, IPv6, zły nagłówek                                                       | dodane; wyjątek: log i zamknięcie 1011, miejsce zwolnione                                                               |

Zakres względem roadmapy (karta E6, „subskrypcja świec i ocen”): strumień stanu zbierania M1
(ostatnie ceny, stan kontraktów, likwidacje, newsy); świece 1 min M1 są tylko w archiwum
plików, a oceny zmieniają się co godzinę i dobę (REST), więc to realizacja częściowa
(decyzja 19).

## Audyt końcowy rozmowy 02 i recenzja poprawek (21.12.2026)

Niezależny audyt końcowy (osobny agent, tylko odczyt, gałąź #439 na `b076088`) sprawdził cele
z promptu rozmowy 02, bezpieczeństwo, siłę testów (8 mutacji: 7 wykrytych lokalnie, 1 tylko
w CI na Postgresie) i spójność dokumentacji. Ustalenia i stan: decyzja 22 w
`docs/produkt/stan/02.md` (F1–F12). Zmiany po audycie (`GOATCASH_APP_ORIGIN`, `GET /v1/admin/dq`
i widok „Jakość danych”, `fluentd-buffer-limit`, testy strażnika składników) przejrzał drugi
niezależny recenzent: nic krytycznego ani wysokiego.

| ID  | Waga   | Ustalenie                                                                                | Stan                                                       |
| --- | ------ | ---------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| R1  | niska  | limit wierszy DQ przed sortowaniem w Pythonie mógł uciąć najgorsze                       | naprawione: kolejność według stanu w SQL                   |
| R2  | niska  | instrumenty wyłączone szumiałyby w podglądzie DQ                                         | naprawione: `WHERE i.active`                               |
| R3  | niska  | parametr `app_origin=` w `create_app` omijał walidację                                   | naprawione: ta sama walidacja; test                        |
| R4  | niska  | port `:0`, `:99999`, `:0443` przechodził                                                 | naprawione: 1–65535 bez wiodących zer; testy               |
| R5  | drobna | komentarz `pobierzAudyt` przy złej funkcji                                               | naprawione                                                 |
| R6  | drobna | brak gałęzi testu strażnika: błąd kont i kluczy, granica 12 h, `pro_tester`, słaby `amr` | dodane (21 testów); mutacja „bez sprawdzenia roli” wykryta |
| R7  | uwaga  | przy pełnym buforze `fluentd` dockerd loguje każdy odrzucony wpis                        | przyjęte; `docker logs` zostaje (podwójne logowanie)       |
