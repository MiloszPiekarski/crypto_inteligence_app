# Spójność frontendu: każda nowa rzecz pasuje do całości

Prośba właściciela 07.12.2026: nowe funkcje (także robione w innych rozmowach) mają być
dopasowane do strony tak, żeby całość wyglądała ładnie i spójnie. Ten plik to zasady dla
każdej zmiany w `apps/web`, która dodaje albo zmienia widok. Pilnują ich test
`apps/web/test/spojnosc-kina.test.ts` (cel `web-kino-consistency-test` bramki G12p3) i testy
e2e sceny (`apps/web/e2e/kino*.spec.ts`). Wizja i świat sceny: `wizja.md`. Plan zamiany
panelu na kino: `plan-zamiany.md`.

Stan na `main`: od PR 2 etapu E12d (zamiana, ADR-0010) kino jest całym panelem pod adresami
głównymi (`/`, `/aktywa/<id>`, `/laboratorium`, `/metody`, `/zapytaj`, `/konto`); dawne
adresy `/kino/*` przekierowują kodem 308.

## Zasada nadrzędna

**Nowa funkcja to zakładka albo panel w scenie, nie osobny wygląd.** Wspólne komponenty
(`components/*.tsx`) piszemy z klasami panelu (`karta`, `stos`, `przycisk`, `drugorzedny`,
`etykieta-karty`, `formularz`); scena nadaje im wygląd sama (warstwa spójności
w `app/kino.css`). Komponent nie dostaje własnych kolorów, teł, cieni ani czcionek.

## Zasady

1. **Strona = zakładka w scenie.** Każda strona panelu (`app/**/page.tsx`; scena owija je
   w `app/layout.tsx`):
   zgłasza się scenie (`<MiejsceSceny miejsce=… dane=… />`), ma tytuł sceny
   (`kino-kicker` krótko, czego dotyczy zakładka, `h1.kino-h1`, opis `kino-drugorzedny`), a treść
   trzyma w panelach (`.kino-panel` z `data-kino-panel`). Zakładka jest w nagłówku sceny
   (`components/kino/Scena.tsx`; pasek zakładek, a Konto jako ikona „Moje konto” w prawym
   rogu, decyzja właściciela 08.12.2026), a `trasaKina` (`lib/kino/trasy.ts`) zna jej adres.
2. **Bez nowych metafor na siłę.** Nowe miejsce w świecie (własne tło, własny kształt
   z cząstek) tylko wtedy, gdy niesie dane z API (jak grań = zmiany 24 h, stożek = kwantyle).
   Pozostałe zakładki (Zapytaj rynek, Konto) stoją na przygaszonym tle Panoramy, same panele.
   Od trzeciej fali 11.12.2026 (decyzja P13 w roadmapie E12d, prośba właściciela) każda
   zakładka bez danych ma własne tło bez gór (strona główna: wstęga nici, Laboratorium:
   nurty, Trafność modeli: konstelacja, Zapytaj rynek: fala głosu, Konto: gwiazdy nad
   horyzontem; od fali 4, 12.12.2026, ostre powierzchnie z linii w perspektywie, P16); to
   dekoracja bez danych i bez kształtów z cząstek, więc nie łamie zasady
   „kształt z cząstek tylko z danymi z API”.
   Bez kozy nad szczytem grani Przeglądu rynku (prośba właściciela 17.12.2026, decyzja P20
   w karcie E12d; znak z fali 4 usunięty razem z `lib/kino/kozaZnak.ts`); kóz ani maskotek
   nie ma w scenach, logo zostaje w intro i w nagłówku. Pilnuje tego
   `e2e/kino-bez-kozy.spec.ts`.
   Strona główna (`/`, miejsce `start`) ma od fali 3 własny kadr (`kino/start.webp`, inny
   niż Przegląd rynku, decyzja P13); dawne odnośniki `/?szukaj=…` i `/kino` prowadzą do `/rynek`.
   Od fali 4 (12.12.2026) układ dużych giełd: hasło na środku, rząd trzech faktów, duże
   zaokrąglone panele zakładek (`kino-start__produkt`, obraz to motyw tła zakładki albo ceny
   z API), tabela „Rynki teraz” z zakładkami w adresie (`?rynki=…`, jak przełącznik źródła
   w Trafności modeli), bez nowych barw i animacji. Tła zakładek z pasem (`PASY` w
   `Scena.tsx`) leżą tuż pod nagłówkiem, tytuł zakładki pod pasem (scena ustawia
   `--pas-odstep`); nowa zakładka z własnym tłem dostaje wpis w `PASY`.
3. **Panele i karty.** Jeden temat = jeden panel z nagłówkiem `h2` (scena daje mu krój
   szeryfowy). Karta będąca całą treścią panelu nie ma ramki; karty wewnątrz panelu (lista
   dowodów, odpowiedzi, kafle) dostają ramkę karty wewnętrznej automatycznie. Długi tekst:
   `kino-panel--czytanie` (szerokość do czytania).
4. **Kolory.** Tylko zmienne sceny (`--kino-*`, źródło `apps/web/design/kino-tokens.json`,
   kontrola `scripts/kino_tokens.py` z kontrastem WCAG AA) i tokeny panelu. Złoto to akcent: bieżąca
   zakładka, wybrany element, główna czynność, odnośnik. Nie dekoracja i nie tło dużych
   powierzchni. Wzrost i spadek zawsze kolor **i** znak (▲ ▼), ryzyko także stylem linii.
   Wyjątek, część silnika sceny (decyzja asystenta, zgoda ogólna właściciela 09.12.2026,
   audyt 12.12.2026): zapasowe gradienty pod obrazami tła w `app/kino.css` (widać je tylko,
   zanim obraz się wczyta; bez tekstu na nich) i kolory szczytów mapy przejścia
   w `lib/kino/mapa.ts` (dekoracja na ok. 2 s, P10; nazwa zakładki i tak stoi w `h1`).
   Nie są tokenami, więc `kino_tokens.py` ich nie sprawdza; nowe kolory w komponentach
   nadal tylko ze zmiennych.
   **Tryb jasny (E12-6, 01.01.2027):** każdy kolor arkuszy sceny ma wariant jasny w
   `app/jasny.css`, generowany (`node scripts/motyw-jasny.mjs` w `apps/web`) z arkuszy i grup
   tokenów `motyw-jasny` i `kino-jasny`; ręczne poprawki w `app/jasny-reczne.css`, tylko pod
   `:root[data-motyw="jasny"]`. Po zmianie koloru w arkuszu sceny uruchom generator (test
   spójności pada, gdy `jasny.css` jest nieaktualny). Elementy na obrazach sal (pas sali,
   orbita startu, etykiety giełd, plan biura) są „wyspami ciemnymi” i w obu trybach wyglądają
   tak samo (lista `WYSPY` i `WSPOLNE` w generatorze). Kolory wpisane w komponentach
   (`style={{ color: kolor(…) }}`) dostają wariant jasny tylko dla tokenów `motyw`.
5. **Typografia.** Krój szeryfowy (Fraunces) tylko w `h1` zakładki i `h2` paneli; reszta
   to krój panelu. Etykiety kart: wersaliki z rozstrzeleniem (warstwa spójności).
6. **Przyciski.** Jedna główna czynność na panel (`przycisk--glowny`, złoty); pozostałe
   `przycisk`. Czynność nieodwracalna (`przycisk--niebezpieczny`) oddzielona od zwykłych
   i z potwierdzeniem. Przyciski nie rozciągają się na całą szerokość.
7. **Stany.** Każdy widok ma stany dane, ładowanie, brak danych i błąd (`components/Stany`).
   Ładowanie: od 21.12.2026 (E12-10, decyzja asystenta, zgoda ogólna właściciela 16.12.2026)
   zakładki Strona główna, Przegląd rynku, Aktywo, Laboratorium i Trafność modeli nie mają
   `loading.tsx`. Szkielet za granicą Suspense opóźniał malowanie treści (React odsłania
   granice partiami), a Lighthouse liczył do LCP cały JS (telefon 44–72 pkt). Przy wolnym API
   czeka scena: chowa starą treść, pokazuje „Wczytywanie zakładki…” (ze znakiem zakładki
   albo bez) i oznacza obszar zakładek `aria-busy` do przyjścia strony (`e2e/stany.spec.ts`).
   Zakładki innych rozmów (Sygnały, Mózg AI, nowe zakładki) mogą mieć `loading.tsx`
   z `LadowanieSceny`, z wpisem w `WIDOKI` (stan „wolno”); nowa zakładka tej sceny bez
   szkieletu sprawdza czekanie sceny jak `e2e/stany.spec.ts`,
   funkcje AI także: niezalogowany, logowanie wyłączone, limit wyczerpany, model językowy
   niedostępny. Stan mówi, co się stało i co działa dalej; bez pustych miejsc.
8. **Ruch.** Ruch należy do sceny (przejścia, cząstki). Komponent nie dodaje własnych
   animacji; wszystko działa przy „ogranicz ruch”, przy przełączniku animacji i bez WebGL.
   Obraz z cząstek tylko z danych API i zawsze z tymi samymi liczbami w tekście lub tabeli.
   **Wyjątki (zapisane w audycie końcowym 09.12.2026, F4; decyzja asystenta, zgoda ogólna
   właściciela 09.12.2026):** trzy animacje CSS komponentów sprzed sceny, każda jednorazowa
   albo stanu ładowania i każda wyłączana przełącznikiem i „ogranicz ruch” (`globals.css`):
   obrót monety przy werdykcie „brak przewagi” (`rzut`, 1,2 s raz po wejściu; audyt E12b,
   nr 18), wejście kropek liny agentów (`lina-wejscie`, 0,7 s raz) i połysk szkieletu
   ładowania (`szkielet`). Nowa animacja poza `kino.css` wymaga wpisu tutaj; pilnuje tego
   `test/spojnosc-kina.test.ts` (lista `ANIMACJE_KOMPONENTOW`).
   Ruch sceny z 10.12.2026 (decyzja asystenta, zgoda ogólna właściciela 10.12.2026) jest
   w silniku, nie w CSS komponentów: falowanie grani o 3 px z okresem kilku sekund
   (`lib/kino/fala.ts`, WebGL2, tylko od 700 px szerokości), paralaksa tła i cząstek
   (do 18% wysokości okna), przejście zakładek „widok i tło rozsypują się w cząstki → wiatr
   składa je w znak zakładki docelowej → znak rozwiewa się w nowy widok” (ok. 2,5 s,
   `lib/kino/przedmioty.ts`, `lib/kino/tlo.ts`, od fali 3 11.12.2026; bez wiru i mapy), liczone czasem sceny, bez pętli CSS. Przy „ogranicz ruch” i wyłączonych animacjach zostaje przenikanie i nieruchome
   zdjęcie; bez WebGL scena jest statyczna.
9. **Telefon.** 390 px bez przewijania w poziomie; szerokie tabele w przewijanym
   kontenerze; pasek zakładek przewija się do bieżącej zakładki.
10. **Czas.** Chwile w strefie użytkownika (`czas(iso, strefa)` z `lib/format.ts`;
    na serwerze `strefaZadania()`, w kliencie `useStrefa()`), dni danych dziennych
    `dzienDanych` (UTC). Bez stałego „UTC” w nowym widoku (decyzja właściciela 08.12.2026).
11. **Teksty i dostępność.** Po polsku; od ADR-0011 (13.12.2026) słowa „kup”, „sprzedaj”,
    „zamknij” i tryb rozkazujący są dozwolone, a `scripts/web_text_check.py` sprawdza tylko
    integralność tekstu (znaki niewidoczne, litery udające łacinę); „kup / sprzedaj” pochodzi
    wyłącznie z silnika sygnałów, nie z tekstów modeli językowych; jeden `h1`, fokus na `h1` po
    przejściu, axe bez naruszeń krytycznych i poważnych; informacja o braku porady na każdym
    widoku: baner z krzyżykiem nad treścią i ten sam tekst stale w stopce (P9, 11.12.2026).
12. **Najpierw prosty język, potem szczegóły (prośba właściciela 10.12.2026).** Na górze
    widoku i panelu jeden wniosek zwykłymi słowami, pod nim liczby z podpisem „co to
    znaczy”; nazwy techniczne (Brier, ECE, VaR, SHAP, kwantyle, wersje modeli) tylko
    w nawiasie albo w zwiniętym `details.szczegoly-zaawansowane` („Szczegóły dla
    zaawansowanych”). Bez metafor sceny w tekstach (Panorama grani, Stół reliefowy, Stacja
    kalibracji, Obserwatorium); zakładki: Strona główna, Przegląd rynku, Aktywo,
    Laboratorium strategii, Sygnały, Trafność modeli, Mózg AI, Zapytaj rynek, Moje konto.
    Każda liczba w zdaniu pochodzi z API albo jest z niego policzona w `lib/` z testem.

## Lista kontrolna nowej funkcji (w opisie PR)

- [ ] strona albo panel w scenie według zasad 1–3; `test/spojnosc-kina.test.ts` zielony;
- [ ] widok w `WIDOKI` (`e2e/pomoc.ts`): axe, CSP, baner porady w każdym stanie;
- [ ] test e2e w scenie (`e2e/kino.spec.ts`): przejście, fokus, stany; tekst do kontroli
      języka (`zapiszTekst`, przedrostek `kino-`);
- [ ] zrzut komputer 1440×900 i telefon 390×844 w opisie PR albo, gdy opis PR nie
      przyjmuje obrazów (PR otwierany przez API), w `docs/praca/gui/<katalog>` z odnośnikiem
      w opisie PR (wygląd sprawdzony okiem, nie tylko testem); bez zrzutu pole zostaje
      puste `[ ]` z powodem;
- [ ] bez nowych kolorów, czcionek i animacji w komponencie;
- [ ] tryb jasny: `node scripts/motyw-jasny.mjs` po zmianie arkuszy, zrzut w trybie jasnym
      (ciasteczko `motyw=jasny`), axe w trybie jasnym (`e2e/motyw.spec.ts`, widok w `WIDOKI`).
