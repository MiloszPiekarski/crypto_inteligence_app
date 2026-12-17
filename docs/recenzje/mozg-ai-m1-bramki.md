# Niezależna recenzja: wpisy E20a–E21c w mapach bramek i newsy bez LLM (17.12.2026)

- **Co recenzowano:** commit 17cd060: `gates/requirements.yaml` (wpisy E20a–E21c w mapach
  `praca` i `produkt`), `scripts/github-setup.sh`, `scripts/tests/test_gate_guard.py`;
  `services/platform/src/goatcash/stream/_impl/news.py` (RSS 2.0 i Atom, ogłoszenia OKX
  i Bybit), proces `stream-history --news-root`, raport newsów, testy.
- **Dlaczego obowiązkowo:** zmiana kontroli bramek (`CLAUDE.md`, „Tryb ścieżki produktu”,
  pkt 5); parsowanie XML z obcych źródeł.
- **Kto:** osobny agent, tylko odczyt; usterkę 1 odtworzył lokalnym serwerem aiohttp.
- **Wynik:** bramki bez obejścia; newsy: 1 bloker, 1 ważna, 2 drobne. Poprawione z testami.

## Ustalenia i poprawki

| Nr  | Waga   | Ustalenie                                                                                                                          | Poprawka                                                                                                                                                     |
| --- | ------ | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | BLOKER | `resp.content.read(n)` w aiohttp zwraca to, co już przyszło: kanał RSS > 16 KB ucięty, błąd XML w każdym cyklu                     | odczyt kawałkami do końca, limit 5 MB także z `Content-Length`; test z prawdziwym serwerem aiohttp wysyłającym kawałki (mutacja: stary odczyt pada)          |
| 2   | WAŻNE  | Zły kształt odpowiedzi (`AttributeError`, `TypeError`, `LookupError`) albo błąd zapisu kończył proces razem z pobieraniem historii | każdy błąd źródła liczony i logowany; błąd zapisu archiwum logowany; zadanie newsów nie kończy procesu (historia działa dalej); testy pięciu złych kształtów |
| 3   | DROBNE | `published_ms` od wydawcy (przyszłość, brak strefy, `updated` w Atom); po restarcie stare wpisy z nowym `received_at`              | kontrakt w docstringu: czasem zdarzenia jest najwcześniejszy `received_at_ms` dla (źródło, identyfikator), `published_ms` tylko informacją                   |
| 4   | DROBNE | User-Agent może dostać 403 od Cloudflare                                                                                           | bez zmian: trafia do liczników błędów i raportu tygodnia                                                                                                     |
| 5   | DROBNE | `E20a` zielone na stałe po scaleniu; pracę kolejnego kroku pilnuje tylko konwencja                                                 | zasada w `docs/produkt/koordynacja.md` (jak `E19c`)                                                                                                          |
| 6   | DROBNE | `E21c` w roadmapie: „G21b + część ekonomiczna G20c”, w mapie tylko G21b                                                            | komentarz w `requirements.yaml`: część ekonomiczną sprawdza sama bramka G21c                                                                                 |
| 7   | DROBNE | Ten PR musi mieć `E11`: `gate-guard` czyta mapę z `main`, a etykiety muszą istnieć na GitHubie                                     | PR z `E11` (ostatni raz), etykiety `E20a`–`E21c` utworzone przez API                                                                                         |

Sprawdzone bez uwag: rozwinięcie encji (expat 2.6.1), encje zewnętrzne nierozwiązywane,
procesy `stream` i `stream-history` nie piszą do tych samych plików (różne katalogi i czas
startu w nazwie pliku), `E20a: [G19a]` zgodne z tabelą „Ścieżka Mózgu AI”, testy przypinają
wpisy w obu mapach, symulacja `gate_guard` dla 18 otwartych PR-ów bez zmiany wyniku.
