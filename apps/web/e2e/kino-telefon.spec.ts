import type { Page } from "@playwright/test";
import {
  expect,
  gotowyWidok,
  otworzLaboratorium,
  otworzWidok,
  scenariusz,
  test,
  WIDOKI,
  zaloguj,
} from "./pomoc";

// G12p3, `web-kino-telefon`: telefon 390×844 (dotyk): każdy widok w każdym stanie z tabeli
// WIDOKI, wynik testu na historii i zakładki po zalogowaniu bez przewijania w poziomie.
// Tabele mogą przewijać się wewnątrz swojej ramki; strona jako całość nie.

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
test.afterAll(async () => scenariusz("dane"));

async function bezPrzewijaniaWPoziomie(page: Page, nazwa: string): Promise<void> {
  const { szer, okno, winni } = await page.evaluate(() => {
    // szerokość ekranu, nie `innerWidth`: przy `isMobile` Chromium poszerza okno układu do
    // szerokości treści (strona 685 px dawała `innerWidth` 685), więc porównanie z nim
    // przechodziło zawsze (audyt końcowy rozszerzenia, 10.12.2026)
    const okno = document.documentElement.clientWidth;
    const winni = [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((e) => {
        const r = e.getBoundingClientRect();
        if (r.width === 0 || r.right <= okno + 1) return false;
        // element w przewijanej ramce (tabela, pasek zakładek) nie poszerza strony
        for (let p = e.parentElement; p; p = p.parentElement) {
          const s = getComputedStyle(p);
          if (s.overflowX === "auto" || s.overflowX === "scroll" || s.overflowX === "hidden")
            return false;
        }
        return getComputedStyle(e).position !== "fixed";
      })
      .slice(0, 5)
      .map((e) => `${e.tagName.toLowerCase()}.${String(e.className).split(" ")[0]}`);
    return { szer: document.documentElement.scrollWidth, okno, winni };
  });
  expect(
    szer,
    `${nazwa}: szerokość strony ${szer} > ${okno} (${winni.join(", ")})`,
  ).toBeLessThanOrEqual(okno);
}

for (const [plik, widok] of Object.entries(WIDOKI)) {
  for (const stan of widok.scenariusze) {
    test(`telefon 390 px: ${plik} w stanie „${stan}”`, async ({ page }) => {
      await otworzWidok(page, widok, stan);
      await bezPrzewijaniaWPoziomie(page, `${plik} (${stan})`);
    });
  }
}

test("telefon 390 px: wynik testu na historii i zakładki po zalogowaniu", async ({ page }) => {
  await scenariusz("dane");
  await otworzLaboratorium(page);
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu").getByTestId("kafel-metryki")).toHaveCount(8);
  await bezPrzewijaniaWPoziomie(page, "laboratorium z wynikiem");

  await zaloguj(page);
  await bezPrzewijaniaWPoziomie(page, "konto zalogowane");
  await page.goto("/zapytaj");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  await expect(page.getByTestId("wymiana").first()).toHaveAttribute("data-status", "answered");
  await bezPrzewijaniaWPoziomie(page, "czat z odpowiedzią");
  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await bezPrzewijaniaWPoziomie(page, "laboratorium z generatorem");
});

// Uwaga właściciela 11.12.2026 (zrzuty z telefonu: „Laboratorium … rozjechane”): bez
// przewijania w poziomie, a mimo to formularz był ściśnięty do ok. 50 px (przykłady na start
// z `kol-12` w siatce jednej kolumny). Szerokość formularza, pól, kafli i wykresu kapitału.
test("telefon 390 px: Laboratorium na całą szerokość panelu (formularz, kafle, wykres)", async ({
  page,
}) => {
  await scenariusz("dane");
  await otworzLaboratorium(page);
  const szerokosc = (testId: string) =>
    page.getByTestId(testId).evaluate((e) => e.getBoundingClientRect().width);
  expect(await szerokosc("formularz-strategii"), "formularz").toBeGreaterThan(300);
  const od = await page.getByLabel("Okres od").boundingBox();
  const do_ = await page.getByLabel("Okres do").boundingBox();
  expect(od && do_ && od.width > 120 && do_.width > 120, "pola dat").toBe(true);
  // pola dat obok siebie bez nachodzenia
  expect(od && do_ && od.x + od.width <= do_.x + 1, "daty nie nachodzą").toBe(true);
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const kafle = page.getByTestId("wyniki-testu").getByTestId("kafel-metryki");
  await expect(kafle).toHaveCount(8);
  for (const w of await kafle.evaluateAll((k) => k.map((e) => e.getBoundingClientRect().width)))
    expect(w, "kafel metryki").toBeGreaterThan(130);
  expect(await szerokosc("krzywa-kapitalu"), "wykres kapitału").toBeGreaterThan(300);
});

// audyt końcowy 09.12.2026 (F3): sekcje „Moje konto” po zalogowaniu i otwarta lista
// podpowiedzi wyszukiwarki w nagłówku
test("telefon 390 px: sekcje konta i podpowiedzi wyszukiwarki", async ({ page }) => {
  await scenariusz("dane");
  await zaloguj(page);
  for (const sekcja of ["bezpieczenstwo", "dane"]) {
    await page.goto(`/konto?sekcja=${sekcja}`);
    await expect(page.locator(`[data-sekcja="${sekcja}"]`)).toBeVisible();
    await bezPrzewijaniaWPoziomie(page, `konto, sekcja ${sekcja}`);
  }
  await page.goto("/rynek");
  const pole = page.getByRole("combobox", { name: "Szukaj aktywa" });
  await pole.fill("eth");
  const lista = page.getByRole("listbox", { name: "Podpowiedzi aktywów" });
  await expect(lista.getByRole("option")).toHaveText(["ETH Ethereum", "ETC Ethereum Classic"]);
  await bezPrzewijaniaWPoziomie(page, "podpowiedzi wyszukiwarki");
  // lista mieści się w oknie (nie wychodzi poza prawy brzeg)
  const ramka = await lista.boundingBox();
  expect(ramka && ramka.x >= 0 && ramka.x + ramka.width <= 390).toBe(true);
});

// poprawki interfejsu 11.12.2026: na zrzucie 390 px ze stagingu tytuł strony głównej
// i Przeglądu rynku stał ok. 150 px pod granią (pusty pas tła); teraz zaczyna się tuż pod
// etykietami OKX i Bybit (Scena.tsx, odstepPodGrania), a nigdy nad nimi
test("telefon 390 px: tytuł /rynek tuż pod granią, bez pustego pasa", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await gotowyWidok(page);
  const tytul = page.locator(".kino-tytul--scena");
  await expect(tytul).toHaveCSS("padding-top", /px$/);
  const { gora, dolGrani, odstep } = await page.evaluate(() => {
    window.scrollTo(0, 0);
    const t = document.querySelector<HTMLElement>(".kino-tytul--scena");
    const etykiety = [
      ...document.querySelectorAll<HTMLElement>(".kino-etykieta--okx, .kino-etykieta--bybit"),
    ];
    const pt = t ? Number.parseFloat(getComputedStyle(t).paddingTop) : Number.NaN;
    const r = t?.getBoundingClientRect();
    return {
      // górna krawędź tekstu tytułu (pod odstępem)
      gora: r ? r.top + pt : Number.NaN,
      dolGrani: Math.max(...etykiety.map((e) => e.getBoundingClientRect().bottom)),
      odstep: t?.style.getPropertyValue("--tytul-odstep") ?? "",
    };
  });
  expect(odstep, "scena ustawia odstęp tytułu na telefonie").toMatch(/^\d+px$/);
  expect(gora, `tytuł ${gora} nad dołem grani ${dolGrani}`).toBeGreaterThanOrEqual(dolGrani);
  expect(gora - dolGrani, "pusty pas między granią a tytułem").toBeLessThanOrEqual(60);
});

// fala 3 (11.12.2026): strona główna ma własny kadr (wstęga nici, bez etykiet giełd); dolna
// krawędź wstęgi liczona niezależnie od sceny: najniższy wiersz obrazu tła z jasnym pikselem
// (jasność > 40/255), przeniesiony na ekran jak w CSS (cover, background-position, skala warstwy)
test("telefon 390 px: tytuł strony głównej tuż pod wstęgą, bez pustego pasa", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/?intro=0");
  await gotowyWidok(page);
  const tytul = page.locator(".kino-tytul--scena");
  await expect(tytul).toHaveCSS("padding-top", /px$/);
  const { gora, dolWstegi } = await page.evaluate(async () => {
    window.scrollTo(0, 0);
    const warstwa = document.querySelector<HTMLElement>(".kino-tlo--start");
    if (!warstwa) throw new Error("brak warstwy strony głównej");
    const st = getComputedStyle(warstwa);
    const adres = /url\(["']?([^"')]+)["']?\)/.exec(st.backgroundImage)?.[1];
    if (!adres) throw new Error("brak obrazu tła");
    const img = new Image();
    img.src = adres;
    await img.decode();
    const c = document.createElement("canvas");
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    const ctx = c.getContext("2d");
    if (!ctx) throw new Error("brak płótna 2D");
    ctx.drawImage(img, 0, 0);
    const d = ctx.getImageData(0, 0, c.width, c.height).data;
    let dol = 0;
    for (let y = c.height - 1; y >= 0 && dol === 0; y--) {
      let jasne = 0;
      for (let x = 0; x < c.width; x++) {
        const o = (y * c.width + x) * 4;
        const l = 0.299 * (d[o] ?? 0) + 0.587 * (d[o + 1] ?? 0) + 0.114 * (d[o + 2] ?? 0);
        if (l > 40) jasne++;
      }
      if (jasne > 2) dol = y + 1;
    }
    // cover: skala obrazu w warstwie; pozycja pionowa w px (center top <x>)
    const w = warstwa.offsetWidth;
    const h = warstwa.offsetHeight;
    const s = Math.max(w / c.width, h / c.height);
    const pozY = Number.parseFloat(st.backgroundPositionY);
    const r = warstwa.getBoundingClientRect();
    const k = r.height / h;
    const t = document.querySelector<HTMLElement>(".kino-tytul--scena");
    const pt = t ? Number.parseFloat(getComputedStyle(t).paddingTop) : Number.NaN;
    const rt = t?.getBoundingClientRect();
    return {
      gora: rt ? rt.top + pt : Number.NaN,
      dolWstegi: r.top + (pozY + dol * s) * k,
    };
  });
  expect(dolWstegi, "wstęga w górnej części ekranu").toBeGreaterThan(100);
  expect(dolWstegi).toBeLessThan(600);
  // tytuł nie wchodzi na wstęgę (tolerancja 4 px na zaokrąglenia kadru)
  expect(gora, `tytuł ${gora} nad dołem wstęgi ${dolWstegi}`).toBeGreaterThanOrEqual(dolWstegi - 4);
  expect(gora - dolWstegi, "pusty pas między wstęgą a tytułem").toBeLessThanOrEqual(60);
});

// układ nad tytułem zmienia się po wyliczeniu odstępu, bez zmiany okna (nagłówek po
// hydratacji, zegar z datą łamiący się w dwie linie): scena przelicza odstęp sama; bez tego
// G12p3 na macOS dało pusty pas na main 33cfe47 (audyt końcowy 12.12.2026)
test("telefon 390 px: po zmianie układu nad tytułem odstęp pod granią przeliczony", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await gotowyWidok(page);
  // wstawka nad tytułem, odstęp liczony z nią (zdarzenie `resize`, odstęp maleje o wysokość
  // wstawki), potem wstawka znika bez zmiany okna: tytuł podjeżdża pod grań, a odstęp musi
  // urosnąć z powrotem (bez przeliczenia tytuł stałby 50 px nad dołem grani)
  const przed = Number.parseFloat((await polozenieTytulu(page)).odstep);
  await page.evaluate(() => {
    const t = document.querySelector<HTMLElement>(".kino-tytul--scena");
    const d = document.createElement("div");
    d.id = "wstawka-nad-tytulem";
    d.style.height = "50px";
    t?.before(d);
    window.dispatchEvent(new Event("resize"));
  });
  await expect
    .poll(async () => Number.parseFloat((await polozenieTytulu(page)).odstep), "odstęp z wstawką")
    .toBeLessThanOrEqual(przed - 49);
  await page.evaluate(() => document.getElementById("wstawka-nad-tytulem")?.remove());
  await expect
    .poll(async () => {
      const { gora, dolGrani } = await polozenieTytulu(page);
      return gora >= dolGrani && gora - dolGrani <= 60;
    }, "po zniknięciu wstawki tytuł nadal tuż pod granią")
    .toBe(true);
});

async function polozenieTytulu(
  page: Page,
): Promise<{ gora: number; dolGrani: number; odstep: string }> {
  return page.evaluate(() => {
    window.scrollTo(0, 0);
    const t = document.querySelector<HTMLElement>(".kino-tytul--scena");
    const etykiety = [
      ...document.querySelectorAll<HTMLElement>(".kino-etykieta--okx, .kino-etykieta--bybit"),
    ];
    const pt = t ? Number.parseFloat(getComputedStyle(t).paddingTop) : Number.NaN;
    const r = t?.getBoundingClientRect();
    return {
      // górna krawędź tekstu tytułu (pod odstępem)
      gora: r ? r.top + pt : Number.NaN,
      dolGrani: Math.max(...etykiety.map((e) => e.getBoundingClientRect().bottom)),
      odstep: t?.style.getPropertyValue("--tytul-odstep") ?? "",
    };
  });
}
