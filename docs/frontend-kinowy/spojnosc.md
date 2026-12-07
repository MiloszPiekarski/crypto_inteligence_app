# Spójność frontendu: każda nowa rzecz pasuje do całości

Prośba właściciela 07.12.2026: nowe funkcje (także robione w innych rozmowach) mają być
dopasowane do strony tak, żeby całość wyglądała ładnie i spójnie. Ten plik to zasady dla
każdej zmiany w `apps/web`, która dodaje albo zmienia widok. Pilnować ich będą test
`apps/web/test/spojnosc-kina.test.ts` i testy e2e (`apps/web/e2e/kino.spec.ts`), od PR
zamiany (do tego czasu cel `web-kino-consistency-test` w G12p3 jest czerwony). Wizja
i świat sceny: `wizja.md`. Plan zamiany panelu na kino: `plan-zamiany.md` (do zamiany kino
działa pod `/kino`, potem pod adresami głównymi).

Stan na `main`: zasady obowiązują od PR 1 etapu E12d (ADR-0010). Kod sceny, warstwa
spójności i oba testy wchodzą na `main` z PR 2 (zamiana); do tego czasu są na gałęzi
`claude/frontend-kinowy`, a nowa funkcja w `apps/web` dostaje zakładkę w scenie tam.

## Zasada nadrzędna

**Nowa funkcja to zakładka albo panel w scenie, nie osobny wygląd.** Wspólne komponenty
(`components/*.tsx`) piszemy z klasami panelu (`karta`, `stos`, `przycisk`, `drugorzedny`,
`etykieta-karty`, `formularz`); scena nadaje im wygląd sama (warstwa spójności
w `app/kino/kino.css`). Komponent nie dostaje własnych kolorów, teł, cieni ani czcionek.

## Zasady

1. **Strona = zakładka w scenie.** Każda strona panelu ma odpowiednik w scenie
   (`app/kino/<ta sama ścieżka>/page.tsx`, po zamianie: ta sama strona), który:
   zgłasza się scenie (`<MiejsceSceny miejsce=… dane=… />`), ma tytuł sceny
   (`kino-kicker` „Miejsce · Zakładka”, `h1.kino-h1`, opis `kino-drugorzedny`), a treść
   trzyma w panelach (`.kino-panel` z `data-kino-panel`). Zakładka jest w nawigacji sceny
   (`components/kino/Scena.tsx`), a `trasaKina` (`lib/kino/trasy.ts`) zna jej adres.
2. **Bez nowych metafor na siłę.** Nowe miejsce w świecie (własne tło, własny kształt
   z cząstek) tylko wtedy, gdy niesie dane z API (jak grań = zmiany 24 h, stożek = kwantyle).
   Pozostałe zakładki (Zapytaj rynek, Konto) stoją na przygaszonym tle Panoramy, same panele.
   Bez kóz i innych maskotek (decyzja właściciela).
3. **Panele i karty.** Jeden temat = jeden panel z nagłówkiem `h2` (scena daje mu krój
   szeryfowy). Karta będąca całą treścią panelu nie ma ramki; karty wewnątrz panelu (lista
   dowodów, odpowiedzi, kafle) dostają ramkę karty wewnętrznej automatycznie. Długi tekst:
   `kino-panel--czytanie` (szerokość do czytania).
4. **Kolory.** Tylko zmienne sceny (`--kino-*`) i tokeny panelu. Złoto to akcent: bieżąca
   zakładka, wybrany element, główna czynność, odnośnik. Nie dekoracja i nie tło dużych
   powierzchni. Wzrost i spadek zawsze kolor **i** znak (▲ ▼), ryzyko także stylem linii.
5. **Typografia.** Krój szeryfowy (Fraunces) tylko w `h1` zakładki i `h2` paneli; reszta
   to krój panelu. Etykiety kart: wersaliki z rozstrzeleniem (warstwa spójności).
6. **Przyciski.** Jedna główna czynność na panel (`przycisk--glowny`, złoty); pozostałe
   `przycisk`. Czynność nieodwracalna (`przycisk--niebezpieczny`) oddzielona od zwykłych
   i z potwierdzeniem. Przyciski nie rozciągają się na całą szerokość.
7. **Stany.** Każdy widok ma stany dane, ładowanie, brak danych i błąd (`components/Stany`),
   funkcje AI także: niezalogowany, logowanie wyłączone, limit wyczerpany, model językowy
   niedostępny. Stan mówi, co się stało i co działa dalej; bez pustych miejsc.
8. **Ruch.** Ruch należy do sceny (przejścia, cząstki). Komponent nie dodaje własnych
   animacji; wszystko działa przy „ogranicz ruch”, przy przełączniku animacji i bez WebGL.
   Obraz z cząstek tylko z danych API i zawsze z tymi samymi liczbami w tekście lub tabeli.
9. **Telefon.** 390 px bez przewijania w poziomie; szerokie tabele w przewijanym
   kontenerze; pasek zakładek przewija się do bieżącej zakładki.
10. **Teksty i dostępność.** Po polsku, bez słów decyzyjnych i trybu rozkazującego poza
    przyciskami i odnośnikami (`scripts/web_text_check.py`); jeden `h1`, fokus na `h1` po
    przejściu, axe bez naruszeń krytycznych i poważnych; baner porady na każdym widoku.

## Lista kontrolna nowej funkcji (w opisie PR)

- [ ] strona albo panel w scenie według zasad 1–3; `test/spojnosc-kina.test.ts` zielony;
- [ ] widok w `WIDOKI` (`e2e/pomoc.ts`): axe, CSP, baner porady w każdym stanie;
- [ ] test e2e w scenie (`e2e/kino.spec.ts`): przejście, fokus, stany; tekst do kontroli
      języka (`zapiszTekst`, przedrostek `kino-`);
- [ ] zrzut komputer 1440×900 i telefon 390×844 w opisie PR (wygląd sprawdzony okiem,
      nie tylko testem);
- [ ] bez nowych kolorów, czcionek i animacji w komponencie.
