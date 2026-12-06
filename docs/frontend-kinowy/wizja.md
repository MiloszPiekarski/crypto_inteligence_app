# Kinowy frontend GoatCash: wizja „Grań”

Stan: **wizja zaakceptowana przez właściciela 06.12.2026** („Tak, akceptuję”). Zastępuje
wcześniejszą wizję „Mennica Prawdopodobieństwa” (zaakceptowaną tego samego dnia), bo nowy
brief właściciela zmienił wymagania: fotorealistyczne sceny z Higgsfield, złoto tylko jako
akcent, świat opowiadający historię danych (giełdy → agenci → informacja zwrotna), góry
dozwolone, jeśli są piękne, realistyczne i lekkie. Poprzednia wersja pliku jest w historii gita.

**Zmiana 07.12.2026 (decyzja właściciela): „Grań z danych” zamiast fotografii gór.** Po
prototypie z fotorealistycznymi nocnymi górami (etap A Higgsfield, `zasoby.md`) właściciel
ocenił, że góry są „za dosłowne, turystyczne” i „nie fintech / nie tech”, i wybrał kierunek
„Grań z danych”: abstrakcyjny krajobraz zbudowany z danych, rzeźba ze szkła i światła,
warstwice, wykresy jako lekka grań w ciemnym studiu. Związek z kozą zostaje, ale bez
pocztówki. Silnik cząstek, intro z kozą, przejścia cząstkowe, panele i dane bez zmian;
zmieniają się tła i to, w co składają się cząstki. Fotografie gór z etapu A zostają tylko
w historii gita (do usunięcia z `public/kino` przy podmianie teł).

Prace poza ścieżką pracy inżynierskiej (ADR-0008): gałąź `claude/frontend-kinowy`, bez
scalania do `main` przed akceptacją właściciela; zmiana kodu objętego G12p wymaga ponownego
przejścia bramki i decyzji zapisanej w roadmapie. Funkcje, dane, obliczenia i API bez zmian.

## Świat

**Od 07.12.2026: Grań z danych.** Ciemne studio (jak sesja produktowa premium), w nim grań
zbudowana z danych: rzeźba z przydymionego szkła i cienkich świecących warstwic, jakby wykres
świec przekuto w bryłę. Żadnych zdjęć gór, nieba z gwiazdami, chat ani stacji; skojarzenie
z górą (koza z logo) przez kształt grani, nie przez pejzaż. Miękkie światło studyjne,
odbicia na szkle, głęboka czerń i grafit, chłodny lód; **złoto tylko jako akcent** (koza,
mediana, aktywna wartość). Typografia: duży szeryf w nagłówkach + czysty sans w danych, dużo
powietrza; dane w szklanych panelach wtopionych w scenę.

**Wybór właściciela 07.12.2026: wariant 2 z próby** (`zasoby.md`): grań z samych cienkich,
świecących lodowo-niebieskich warstwic w głębokiej czerni, bez brył, siatki i kropek; jedyny
ciepły punkt to złote światło na szczycie. Cząstki (nurty danych, stożek, przejścia) są z tego
samego „materiału” co warstwice.

Poprzednio (06.12.2026, odrzucone 07.12.2026): fotorealistyczne pasmo górskie o niebieskiej
godzinie ze stacją obserwacyjną na grani.

## Historia apki opowiadana przez świat

1. **Dane są dostarczane:** z dwóch stron studia płyną do grani dwa nurty światła, OKX i Bybit
   (`goatcash.marketdata`: adaptery OKX i Bybit, świece 1 h). Co godzinę do stacji dociera
   puls; przy nim czas ostatniej świecy z API.
2. **Agenci analizują:** w stacji kilka przyrządów, jeden na agenta, podpisanych nazwą z API.
3. **Informacja zwrotna = pogoda na rynku:** reżim z API to pogoda w scenie (trend w górę:
   przejrzyście; trend w dół: mrok; konsolidacja: mgła; wysoka zmienność: wiatr; kryzys:
   burza); ryzyko = siła wiatru; zmienność = ruch chmur; pewność prognozy = widoczność.

## Miejsca (zakładki)

| Zakładka              | Miejsce           | Co niesie ruch (tylko dane z API)                                                                                                           |
| --------------------- | ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Wejście (intro)       | Nad chmurami      | z cząstek składa się koza z `apps/web/public/logo.png` (kształt i kolory 1:1), potem rozwiewa się jak śnieg, kamera przelatuje przez chmury |
| Przegląd rynku        | Panorama grani    | pogoda = reżim BTC; pulsy danych; tabela 20 par w szklanym panelu                                                                           |
| Strona aktywa         | Obserwatorium     | stożek prognozy jako wachlarz mgły i światła; gęstość = prawdopodobieństwo (kwantyle)                                                       |
| Laboratorium          | Stół reliefowy    | teren z historii cen, trasa strategii = krzywa kapitału, koszty = ubytek trasy                                                              |
| Metody i wiarygodność | Stacja kalibracji | prognozy agentów wobec bazy; brak przewagi widać uczciwie                                                                                   |

**Ruch:** zmiana zakładki = widok rozpada się w chmurę cząstek, kamera leci nad pasmem do
kolejnego miejsca, cząstki składają się w nowy widok (ok. 1 s, do pominięcia kliknięciem,
dane ładowane w tle). Po dotarciu do zakładki spokój: powolna mgła i lekka paralaksa za myszą.

## Podział pracy grafiki

- Higgsfield: sceny studyjne „Grani z danych” (szkło, światło, warstwice), warianty pogody (5 reżimów z API = 5 wariantów tej
  samej sceny), przeloty kamery (wideo), pętle. Przed każdą generacją: liczba assetów
  i koszt w kredytach, zgoda właściciela.
- Kod (WebGL, cząstki, wykresy): wszystko, co niesie informację, nad fotorealistycznym tłem.
- Dane na pierwszym planie: te same liczby, tabele, wykresy, formularze i zastrzeżenia
  (baner porady, „metody nie biją bazy”) co dotąd.

## Wymagania (streszczenie briefu właściciela, 06.12.2026)

- Poziom premium/kinowy jak strony z Higgsfield (screeny właściciela), ciemny klimat.
- Nie: prymitywne bryły, low-poly, pusta czerń z siatką, naciągane metafory, składanka
  pomysłów, cząstki w przypadkowe kształty, ozdoby bez związku z danymi, za dużo złota,
  „biedny” efekt (kilka linii i kropek), cięte przejścia.
- Używalność jak dotąd; WCAG (kontrast, klawiatura, focus); 60 fps na laptopie; szybkie
  pierwsze wczytanie; mobile; `prefers-reduced-motion` = wersja spokojna premium; bez
  WebGL lżejsza wersja z pełnymi danymi.
- Narzędzia: Higgsfield, GetLayers (MCP), Prompts Library, 21st.dev (shadcn), HyperFrames.
- Sposób pracy: (1) wizja — ten plik; (2) prototyp: intro z kozą + jeden ekran z przejściem
  cząstkowym do drugiego, nagranie i zrzuty, **STOP do OK właściciela**; (3) zakładka po
  zakładce, po każdej nagranie i zrzuty; (4) pełne nagranie desktop i mobile + potwierdzenie,
  że wszystkie funkcje działają.

## Ryzyka i ograniczenia powiedziane wprost (06.12.2026)

1. Fotorealizm z Higgsfield to obrazy i wideo przygotowane wcześniej, nie scena 3D liczona
   na żywo; wideo nie zmienia się w locie od danych. To, co niesie dane, jest warstwą kodu
   nad tłem; pogoda = gotowe warianty sceny wybierane reżimem z API.
2. 60 fps i szybkie wczytanie a ciężkie wideo: pierwsza wczytuje się scena startowa,
   przeloty w tle; na telefonie zdjęcia z przenikaniem; przy `prefers-reduced-motion` bez
   cząstek.
3. Higgsfield: konto na okresie próbnym, CLI odrzuca generację
   (`only_mcp_usage_on_trial_is_available`); podłączony konektor tylko czyta (saldo 160
   kredytów, plan ultra). Generacja wymaga pełnego konektora `https://mcp.higgsfield.ai/mcp`
   dodanego przez właściciela. Budżet (szacunek): prototyp ok. 65 kredytów, cała apka ok.
   150–170.
4. GetLayers MCP wymaga planu Full Stack (169 USD jednorazowo); regulamin zakazuje
   rozpowszechniania ich plików źródłowych, a repo jest publiczne (AGPL): wzorce i prompty
   tak, ich kod w repo nie.
5. „Prompts Library”: produkt do ustalenia z właścicielem (najbliżej: biblioteka promptów
   GetLayers).
6. 21st.dev: plan darmowy 2 komponenty dziennie, Builder 6 USD/mies. (rocznie) albo
   8 USD/mies. (kwartalnie); klucz API tylko jako zmienna środowiskowa `API_KEY_21ST`
   u właściciela; komponenty wymagają Tailwinda i shadcn; licencja każdego komponentu
   sprawdzana osobno.
7. HyperFrames renderuje własne kompozycje HTML z wstrzymanej osi czasu, nie nagrywa
   działającej aplikacji. Nagranie: aplikacja ma tryb zegara sterowanego z zewnątrz,
   Playwright zapisuje klatka po klatce prawdziwe ekrany, HyperFrames składa z nich film.
