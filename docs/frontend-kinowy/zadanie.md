# ZADANIE: Kinowy frontend premium dla GoatCash (prompt właściciela, dosłownie)

Źródło: wiadomość właściciela z 06.12.2026, przepisana bez zmian treści (jedyna zmiana:
numeracja w sekcji 9 przywrócona do 1–5, w wiadomości rozjechała się na 10–14). To jest
**obowiązujące zadanie**; `wizja.md` to zaakceptowana odpowiedź na jego punkt 9.1.
Stan narzędzi na Macu właściciela (06.12.2026): Higgsfield CLI zalogowany, skille
`higgsfield-generate`, `higgsfield-websites`, `hyperframes`, `hyperframes-cli`,
`hyperframes-registry` (pozostałe usunięte: ostrzeżenia bezpieczeństwa albo zbędne),
MCP 21st.dev w `.mcp.json` (klucz w zmiennej `API_KEY_21ST`, nie w repo). GetLayers
i Prompts Library: jeszcze nie skonfigurowane (do ustalenia z właścicielem).

---

Przebudowujesz frontend aplikacji GoatCash, którą już znasz. Funkcje, dane, obliczenia, API i logika zostają bez zmian, zmieniasz wygląd, ruch i doświadczenie. Sam decydujesz, jak co pokazać. Poniżej są moje oczekiwania, wszystkie uwagi z dotychczasowych prób, narzędzia i sposób pracy. Przeczytaj całość, zanim zaczniesz.

## 1. Poziom, jakiego oczekuję

- To ma być Rolls-Royce w świecie IT. Tak jak Rolls-Royce jest marką najwyższej klasy w motoryzacji, tak ta apka ma być najwyższą klasą wśród aplikacji webowych. Premium, dopracowane w każdym detalu, kinowe. Odpicowane na poziomie turbo designera.
- Obecny frontend jest biedny: wygląda jak zwykły szablonowy dashboard. Ma być diametralnie lepiej. Nie chcę „lekko odświeżonej” wersji tego samego.
- Referencje poziomu: strony typu Emons czy Axle. Tam wszystko się rusza, ciężarówki jeżdżą, kontenery się przesuwają, a przejście między sekcjami to przelot kamery po mapie i wjazd do kolejnego miejsca (np. do hali z kontenerami). Ma być ten poziom ruchu, życia i płynności, ale z tematem mojej apki, nie logistyki.
- Klimat ciemny. Śmiało nadaj apce mroczności.

## 2. Świat i ruch

- Chcę wejść w świat, w którym ciągle coś się dzieje, rusza i żyje. Nie musi to być prawdziwy świat (Ziemia, miasto). Może być dowolny, wymyślony, byle spójny i na tym poziomie.
- Zmiana zakładki ma być przemieszczeniem się w tym świecie: kamera leci po mapie i dociera do kolejnego miejsca, w którym jest dana zakładka.
- Wszystko w tym świecie ma być powiązane z apką i jej tematem: kryptowaluty, rynek, prognozy probabilistyczne, ryzyko i zmienność, reżimy rynku, backtesty i laboratorium, wiarygodność metod i agentów, logo i marka GoatCash.
- To, co dzieje się na ekranie, ma być użyteczne i nieść informację. Ma się dać to łatwo zrozumieć i odczytać bez instrukcji. Ruch i efekty mają tłumaczyć dane, a nie być wodotryskiem dla samego efektu.
- Wymyśl jedną spójną, przemyślaną wizję, która ma sens dla całego produktu, i trzymaj się jej we wszystkich zakładkach.

## 3. Używalność (krytyczne)

- Apka musi zostać normalnie używalna jak stara wersja. Tam było czytelnie: panele, wykresy, tabelki, pola tekstowe z informacjami, i od razu było wiadomo, jak z tego korzystać.
- Efektowny świat nie może zasłaniać danych ani utrudniać pracy. Ktoś, kto przychodzi coś sprawdzić, policzyć czy uruchomić test, ma to zrobić szybko i wygodnie.
- Wszystkie liczby, ostrzeżenia, zastrzeżenia, formularze i ustawienia z obecnej wersji mają zostać dostępne i czytelne.
- Typografia, kontrast i hierarchia mają być najwyższej jakości, czytelne także na ciemnym tle.

## 4. Co mi się podoba (zachowaj i rozwiń)

- Cząstki. Lubię wszystko z cząstkami, na ciemnym tle.
- Przejście przy przełączaniu zakładek: cała zawartość nagle rozpada się na cząstki, które tworzą chmurę, lecą i składają się w nowy ekran. To jest mój ulubiony efekt i ma być dopracowany do perfekcji.
- Intro przy wejściu na stronę: cząstki układają się w kształt kozy. Ma to być dokładnie koza z mojego logo (plik w załączniku: złota głowa kozy z koroną, biała twarz, złoty pierścień), z jego kształtem i kolorami, a nie jakaś ogólna koza. (Logo w repo: `apps/web/public/logo.png`, `assets/goatcash-logo.png`.)
- Bogaty, żywy świat z rzeczami w ruchu (jak pojazdy, hale i obiekty w referencjach). Ten poziom bogactwa był dobry. Pasować ma jednak do tematu mojej apki.

## 5. Czego nie chcę (z dotychczasowych prób)

- Low-poly, prymitywnej geometrii zbudowanej z prostych brył i tanio wyglądającego 3D z kodu.
- Żadnego nocnego świata z górami.
- Składanki: wziąć po trochę z różnych pomysłów i skleić w jedno. Ma być jedna spójna wizja, nie kolaż.
- Cząstek układających się w przypadkowe kształty, które nic nie znaczą i wyglądają śmiesznie (np. każda kryptowaluta jako „choinka” z płaszczyzną na szczycie).
- Efektów, które są ładne, ale nic nie mówią i nie są powiązane z danymi.
- Tematu zupełnie niezwiązanego z apką. Taki poziom tak, taki temat nie.

## 6. Narzędzia — użyj ich

**Model:** Fable 5.2.

**GetLayers (MCP):** Użyj GetLayers do budowy kinowej strony, warstw, scen i przejść.

**Prompts Library:** Korzystaj z Prompts Library jako bazy wzorców kinowych stron, sekcji, animacji i przejść. Dobieraj wzorce pod moją wizję, nie kopiuj ich w ciemno.

**Higgsfield:** Generuj w Higgsfield assety (obrazy, wideo, tekstury, tła, elementy świata), żeby świat wyglądał jak prawdziwa produkcja, a nie jak geometria z kodu. Wszystkie assety mają być spójne stylistycznie, ciemne i premium.

**21st.dev:**
- Używaj prawdziwych komponentów z 21st.dev, nie pisz od zera tego, co tam jest gotowe.
- Instalacja MCP: `npx @21st-dev/cli@latest init --client claude` (klucz API z 21st.dev/mcp).
- Komponenty instaluj zgodnie z instrukcją przy każdym z nich (shadcn).

**HyperFrames (nagrania):**
- Zainstaluj skill: `npx skills add heygen-com/hyperframes`
- Aktualizacja: `npx hyperframes skills update`
- Sprawdzenie: `npx hyperframes check`
- Nagrywaj nim intro, przejścia między zakładkami i przeloty kamery, żebym mógł je obejrzeć przed akceptacją.

## 7. Wydajność i dostępność

- Płynnie, 60 fps na zwykłym laptopie, bez zacinania przy przejściach.
- Szybkie pierwsze wczytanie, assety ładowane z głową (kompresja, lazy loading, preload tego, co potrzebne zaraz).
- Działa na mobile: świat i przejścia dostosowane, a dane dalej w pełni czytelne i używalne.
- Szanuj `prefers-reduced-motion`. Wtedy wersja spokojna, ale dalej premium.
- Obsługa klawiatury, sensowne focusy, kontrast zgodny z WCAG dla tekstu i danych.
- Gdy WebGL lub coś cięższego nie zadziała, apka ma się nie wysypać, tylko pokazać lżejszą wersję z pełnymi danymi.

## 8. Dane i uczciwość

- Wszystko, co pokazuje świat i efekty, ma wynikać z prawdziwych danych z API apki, nie z wymyślonych liczb.
- Zachowaj wszystkie obecne zastrzeżenia (np. że to nie porada inwestycyjna, że metody nie biją bazy itd.), widoczne i czytelne.
- Nie upiększaj złych wyników. Jeśli dane są słabe, ma to być uczciwie widać.

## 9. Sposób pracy

1. Najpierw opisz mi krótko swoją wizję świata i jak powiązałeś ją z apką. Bez budowania. *(Zrobione: `wizja.md`, zaakceptowana 06.12.2026.)*
2. Potem zrób prototyp: intro z kozą z logo i jeden ekran z przejściem cząstkowym do drugiego. Pokaż nagranie z HyperFrames i screenshoty. Czekasz na moje OK, zanim pójdziesz dalej. Nie chcę palić tokenów na coś, co mi się nie spodoba.
3. Po akceptacji buduj etapami, zakładka po zakładce. Po każdym etapie nagranie i screenshoty.
4. Na koniec pełne nagranie przejścia przez całą apkę, desktop i mobile, i potwierdzenie, że wszystkie dotychczasowe funkcje działają.
5. Jeśli coś z moich wymagań się wyklucza albo jest niewykonalne na tym poziomie, powiedz mi to wprost przed budowaniem, zamiast robić tańszą wersję po cichu.
