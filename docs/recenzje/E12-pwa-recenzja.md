# Recenzja bezpieczeństwa: PWA panelu (E12-7, rozmowa produktu 07)

Niezależny recenzent (osobny agent), 21.12.2026, gałąź `claude/E12-narzedzia-pwa`. Zakres:
`apps/web/lib/csp.ts` (`worker-src 'self'`, `manifest-src 'self'`), `public/sw.js`,
`public/offline.html`, `components/RejestracjaSW.tsx`, `app/manifest.ts`, `app/layout.tsx`;
kontekst `proxy.ts`, Caddyfile, logowanie i eksport konta.

## Ustalenia i co z nimi zrobiono

| Nr  | Waga    | Ustalenie                                                                                                   | Decyzja                                                                                                                                        |
| --- | ------- | ----------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | istotne | brak planu awaryjnego usunięcia workera                                                                     | naprawione: `apps/web/scripts/sw-awaryjny.js` i procedura w `docs/gates/G12.md`; próba na stagingu po tygodniu pomiaru G20a (⚠️)               |
| 2   | istotne | `sw.js` może utknąć w pamięci pośredników (Cloudflare)                                                      | naprawione: `Cache-Control: no-cache, no-store, must-revalidate` dla `/sw.js` i `/offline.html` w `next.config.ts`, sprawdza `e2e/pwa.spec.ts` |
| 3   | drobne  | `offline.html` w pamięci nie aktualizuje się bez zmiany nazwy pamięci                                       | naprawione: nazwa pamięci ze skrótem `offline.html`, test `test/pwa-wersja.test.ts`                                                            |
| 4   | drobne  | komentarz w `sw.js` nieścisły (przejścia na `/konto` i powrót z logowania idą przez worker, prosto z sieci) | naprawione: komentarz; `e2e/logowanie.spec.ts` i `e2e/konto.spec.ts` z workerem (`E2E_SW=1`): 33/33                                            |
| 5   | drobne  | przerwana nawigacja daje stronę offline                                                                     | bez zmian (kosmetyczne, zgodnie z recenzją)                                                                                                    |

Brak problemu (zdaniem recenzenta, z uzasadnieniem w raporcie agenta): dane innego
użytkownika ani stara strona konta po wylogowaniu nie trafiają do pamięci (tylko
`/_next/static/*`, `offline.html`, ikona; odpowiedzi `ok` i `basic`); XSS nie daje trwałego
złośliwego workera (rejestracja tylko skryptu z tego samego źródła, `worker-src 'self'`
blokuje `blob:` i `data:`, sam `sw.js` ma CSP z `proxy.ts`); `offline.html` z CSP z nonce
działa (bez skryptów, style w atrybutach dozwolone).

Werdykt recenzenta: zmiana bezpieczna do scalenia po punktach 1, 2 i 4; wszystkie zrobione.
