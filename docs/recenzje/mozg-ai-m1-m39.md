# Niezależna recenzja kroku M1: zakładka „Mózg AI: dane na żywo” (decyzja M39, 17.12.2026)

- **Co recenzowano:** `GET /v1/brain/data-status` (`services/platform/src/goatcash/http_api/brain.py`,
  rejestracja w `app.py`), zapis plików stanu (`stream/_impl/status.py`, `runner.py`,
  `news.py`), wolumen `streamstatus` w `infra/compose/staging/compose.yaml` i `Dockerfile`,
  zakładka `/mozg` (`apps/web/app/mozg/page.tsx`, `lib/mozg.ts`) i testy.
- **Dlaczego obowiązkowo:** nowy publiczny endpoint bez logowania w procesie wystawionym do
  internetu i nowa ścieżka danych z procesów, które parsują treści z internetu (RSS, ogłoszenia
  giełd), do api i panelu (`CLAUDE.md`, „Tryb ścieżki produktu”, pkt 5: bezpieczeństwo).
- **Kto:** osobny agent, tylko odczyt; sondy z wrogą treścią pliku (FIFO, dowiązanie, głęboki
  JSON, samotne surogaty) w katalogu roboczym.
- **Wynik:** bez ustaleń krytycznych; 2 ważne (obrona w głąb) i 7 drobnych. Poprawione
  z testami; test FIFO bez poprawki wisi (sprawdzone), test surogatu bez poprawki pada.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                        | Poprawka                                                                                                                                   |
| --- | ------ | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | WAŻNE  | FIFO albo dowiązanie podstawione w wolumenie przez przejęty proces zbierania zawiesza wątki api                  | odczyt `O_NONBLOCK \| O_NOFOLLOW`, tylko zwykły plik (`S_ISREG`); test z FIFO i dowiązaniem                                                |
| 2   | WAŻNE  | Samotny surogat w tytule ogłoszenia zatrzymywał newsy do restartu (błąd sprzed zmiany, nowy kod dokładał drugi)  | pola wpisu bez surogatów przed zapisem; plik stanu w ASCII, każdy błąd zapisu i budowy stanu tylko w logu; test                            |
| 3   | DROBNE | Bardzo głęboki JSON dawał 500 (`RecursionError`)                                                                 | „brak danych”; test                                                                                                                        |
| 4   | DROBNE | Adres newsa dłuższy niż limit przechodził obcięty (zepsuty link)                                                 | adres ponad limit odrzucany; test                                                                                                          |
| 5   | DROBNE | Możliwe powtórzone klucze React w likwidacjach i newsach                                                         | klucz ze wszystkich pól wiersza                                                                                                            |
| 6   | DROBNE | `last_message_at` sugerował czas połączenia, a jest z giełdy                                                     | opis pola w modelu                                                                                                                         |
| 7   | DROBNE | Api importowało cały moduł zbierania (aiohttp) dla dwóch nazw plików; adresy WS powtórzone                       | stałe w `brain.py` bez importu, zgodność z `goatcash.stream` pilnuje test                                                                  |
| 8   | DROBNE | Obciążenie całego serwera publicznie                                                                             | usunięte z odpowiedzi; zostaje procesor procesu zbierania                                                                                  |
| 9   | DROBNE | Newsy zamrożone wyglądały na bieżące; skróty (OI, funding, „8 h”) w głównej tabeli; brak „Mózg AI” w zasadzie 12 | zdanie o nieaktualnych newsach, nazwy zwykłymi słowami („opłata finansowania … za okres rozliczenia (funding)”), `spojnosc.md` uzupełniony |

## Bez zastrzeżeń

Tytuły jako tekst (bez `dangerouslySetInnerHTML`), link tylko `https://` z
`rel="noopener noreferrer nofollow"`, CSP bez zmian; stała ścieżka plików, limit 1 MB, złe typy,
NaN i daty poza zakresem odrzucane; api ma tylko `streamstatus:/data/status:ro`, zapisują tylko
`stream` i `stream-history`, żadna usługa w sieci `front` nie montuje archiwum ani tabel
Parquet (test); właściciel wolumenu poprawny przy pierwszym montowaniu.
