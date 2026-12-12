# Makiety widoków AI i konta (E12c, G12p2)

Nowe widoki rozszerzenia 07.12.2026 (ADR-0009): „Dlaczego?” (SHAP) i ocena słowami (Narrator,
Adwokat diabła) na stronie aktywa, czat z pytaniami o rynek, generator strategii
w laboratorium oraz Konto (logowanie Google, wylogowanie, usunięcie konta).

> **Stan (audyt końcowy 10.12.2026).** Zrzuty w tym katalogu pokazują panel E12c sprzed
> sceny „Grań” (E12d, ADR-0010) i sprzed „Mojego konta” z 08.12.2026 (e-mail i hasło,
> sesje, eksport danych, strona _Prywatność_). Aktualny wygląd tych widoków jest w zrzutach
> sceny w `docs/praca/gui/kino/` (m.in. `konto-zalogowany.jpg`, `konto-dane.jpg`,
> `czat-odpowiedz.jpg`, `generator-podglad.jpg`, wersje na telefon). Tutaj zostają jako
> zapis etapu E12c.

**Skąd są obrazy (decyzja asystenta, zgoda ogólna właściciela 07.12.2026).** Makiety E12a
powstały w Figma Free na koncie właściciela; w rozszerzeniu asystent nie zakłada kont i nie
loguje się do usług zewnętrznych, więc makiet wysokiej wierności nowych widoków nie
rysujemy w Figmie. Zamiast nich są **zrzuty wersji produkcyjnej panelu** (ramka 1440 px,
cała strona; na stronie aktywa i przy wyniku generatora obszar nowych sekcji, bo cała długa
strona przekracza limit 500 kB na plik) w każdym stanie, robione testem Playwright `apps/web/e2e/ai.spec.ts`
z `AI_ZRZUTY=1` na atrapie API i atrapie dostawcy OIDC. To makiety „po fakcie”: pokazują
dokładnie to, co widzi użytkownik, w tym samym systemie projektowym co E12a
(`docs/praca/gui/design-system.md`), ale nie były etapem projektowania przed kodem.
Odstępstwo jest zapisane w ADR-0009 „Zmiany”. Ponowne wygenerowanie:

    cd apps/web && pnpm build && AI_ZRZUTY=1 pnpm exec playwright test e2e/ai.spec.ts --trace off

Kontrola (`make web-ai-mockups-check`, `scripts/web_ai_mockups_check.py`): każdy stan z listy
niżej ma plik PNG o szerokości 1440 px i wysokości ≥ 700 px, bez duplikatów treści. Strona
aktywa po zalogowaniu wygląda tak samo jak bez logowania (dane publiczne), więc test sprawdza
ten stan, ale nie ma on osobnej makiety.

| Widok         | Stan                                           | Plik                            |
| ------------- | ---------------------------------------------- | ------------------------------- |
| Strona aktywa | niezalogowany (tekst modelu językowego)        | `aktywo-niezalogowany.png`      |
| Strona aktywa | model językowy niedostępny (szablon platformy) | `aktywo-llm-niedostepny.png`    |
| Strona aktywa | brak wyjaśnienia i opisu                       | `aktywo-brak.png`               |
| Czat          | niezalogowany                                  | `czat-niezalogowany.png`        |
| Czat          | logowanie wyłączone na serwerze                | `czat-logowanie-wylaczone.png`  |
| Czat          | zalogowany (odpowiedź z krokami agenta)        | `czat-zalogowany.png`           |
| Czat          | zalogowany (odmowa poza zakresem)              | `czat-odmowa.png`               |
| Czat          | limit wyczerpany                               | `czat-limit.png`                |
| Czat          | model językowy niedostępny                     | `czat-llm-niedostepny.png`      |
| Generator     | niezalogowany                                  | `generator-niezalogowany.png`   |
| Generator     | podgląd przed potwierdzeniem                   | `generator-podglad.png`         |
| Generator     | wynik testu po potwierdzeniu                   | `generator-wynik.png`           |
| Generator     | parametry poza zakresem                        | `generator-poza-zakresem.png`   |
| Generator     | limit wyczerpany                               | `generator-limit.png`           |
| Generator     | model językowy niedostępny                     | `generator-llm-niedostepny.png` |
| Konto         | niezalogowany                                  | `konto-niezalogowany.png`       |
| Konto         | zalogowany                                     | `konto-zalogowany.png`          |
| Konto         | logowanie wyłączone                            | `konto-logowanie-wylaczone.png` |
