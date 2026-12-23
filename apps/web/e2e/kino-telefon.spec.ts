import type { Page } from "@playwright/test";
import {
  BTC,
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
  // Scena przelicza `--tytul-odstep` asynchronicznie (ResizeObserver, `document.fonts.ready`),
  // gdy układ nad tytułem zmieni się po hydratacji; jeden pomiar zaraz po `gotowyWidok` mógł
  // złapać stan sprzed przeliczenia (czerwone G12p3 na macOS, main fba060b, 18.12.2026).
  // Doświadczenie: blok 120 px wstawiony nad tytułem po `gotowyWidok` daje od razu pas 161 px,
  // a po przeliczeniu sceny 33 px. Czekamy na ustalony układ (to widzi użytkownik); próg 60 px
  // bez zmian, a gdy pas się nie domknie, test pada z liczbami w komunikacie.
  const pomiar = () =>
    page.evaluate(() => {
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
  let ostatni = await pomiar();
  await expect
    .poll(
      async () => {
        ostatni = await pomiar();
        const pas = ostatni.gora - ostatni.dolGrani;
        return /^\d+px$/.test(ostatni.odstep) && pas >= 0 && pas <= 60;
      },
      { timeout: 10_000 },
    )
    .toBe(true)
    .catch(() => undefined);
  const { gora, dolGrani, odstep } = ostatni;
  expect(odstep, "scena ustawia odstęp tytułu na telefonie").toMatch(/^\d+px$/);
  expect(gora, `tytuł ${gora} nad dołem grani ${dolGrani}`).toBeGreaterThanOrEqual(dolGrani);
  expect(
    gora - dolGrani,
    `pusty pas między granią a tytułem (${gora} − ${dolGrani})`,
  ).toBeLessThanOrEqual(60);
});

// fala 4 (12.12.2026, prośba właściciela: tła nie „ucięte górą”, „odpowiednie odstępy od góry
// do miejsca, w którym zaczynamy przedstawiać treść”): pas tła każdej zakładki leży pod
// nagłówkiem, a tytuł pod jaśniejszą częścią pasa. Liczone niezależnie od sceny, z samego obrazu
// tła: górny wiersz motywu (ponad 2% pikseli o jasności > 40/255) i koniec jasnego pasma (ostatni
// wiersz o średniej jasności ≥ połowy najjaśniejszego), przeniesione na ekran z obliczonego stylu
// warstwy (background-size w px, background-position-y, skala warstwy).
const PASY_TLA = [
  ["start", "/?intro=0"],
  ["laboratorium", "/laboratorium"],
  ["stacja", "/metody"],
  ["rozmowa", "/zapytaj"],
  ["konto", "/konto"],
] as const;
for (const [kadr, okno] of [
  ["telefon 390 px", { width: 390, height: 844 }],
  ["komputer 1440 px", { width: 1440, height: 900 }],
] as const) {
  for (const [miejsce, adres] of PASY_TLA) {
    test(`${kadr}: pas tła „${miejsce}” pod nagłówkiem, tytuł tuż pod nim`, async ({ page }) => {
      await page.setViewportSize(okno);
      await scenariusz("dane");
      await page.goto(adres);
      await gotowyWidok(page);
      const tytul = page.locator(".kino-tresc .kino-tytul").first();
      await expect(tytul).toBeVisible();
      await expect.poll(() => tytul.evaluate((t) => getComputedStyle(t).paddingTop)).toMatch(/px$/);
      const m = await page.evaluate(async (nazwa) => {
        window.scrollTo(0, 0);
        const warstwa = document.querySelector<HTMLElement>(`.kino-tlo--${nazwa}`);
        if (!warstwa) throw new Error(`brak warstwy ${nazwa}`);
        const st = getComputedStyle(warstwa);
        const adresObrazu = /url\(["']?([^"')]+)["']?\)/.exec(st.backgroundImage)?.[1];
        if (!adresObrazu) throw new Error("brak obrazu tła");
        const img = new Image();
        img.src = adresObrazu;
        await img.decode();
        const c = document.createElement("canvas");
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        const ctx = c.getContext("2d");
        if (!ctx) throw new Error("brak płótna 2D");
        ctx.drawImage(img, 0, 0);
        const d = ctx.getImageData(0, 0, c.width, c.height).data;
        const srednia: number[] = [];
        let gornyWiersz = -1;
        for (let y = 0; y < c.height; y++) {
          let suma = 0;
          let jasne = 0;
          for (let x = 0; x < c.width; x++) {
            const o = (y * c.width + x) * 4;
            const l = 0.299 * (d[o] ?? 0) + 0.587 * (d[o + 1] ?? 0) + 0.114 * (d[o + 2] ?? 0);
            suma += l;
            if (l > 40) jasne++;
          }
          srednia.push(suma / c.width);
          if (gornyWiersz < 0 && jasne > c.width * 0.02) gornyWiersz = y;
        }
        const szczyt = Math.max(...srednia);
        let koniecPasma = 0;
        srednia.forEach((v, y) => {
          if (v >= szczyt / 2) koniecPasma = y + 1;
        });
        // obraz w warstwie: szerokość z background-size (px), wiersz 0 na background-position-y;
        // warstwa przeskalowana wokół środka ekranu (getBoundingClientRect uwzględnia skalę)
        const szer = Number.parseFloat(st.backgroundSize);
        const s = szer / c.width;
        const pozY = Number.parseFloat(st.backgroundPositionY);
        const r = warstwa.getBoundingClientRect();
        const k = r.height / warstwa.offsetHeight;
        const naEkran = (wiersz: number) => r.top + (pozY + wiersz * s) * k;
        const naglowek = document.querySelector<HTMLElement>(".kino-naglowek");
        const t = document.querySelector<HTMLElement>(".kino-tresc .kino-tytul");
        const pt = t ? Number.parseFloat(getComputedStyle(t).paddingTop) : Number.NaN;
        return {
          rozmiar: st.backgroundSize,
          naglowekDol: naglowek?.getBoundingClientRect().bottom ?? Number.NaN,
          gornyMotyw: naEkran(gornyWiersz),
          koniecPasma: naEkran(koniecPasma),
          tytul: t ? t.getBoundingClientRect().top + pt : Number.NaN,
        };
      }, miejsce);
      expect(m.rozmiar, "scena ustawia szerokość pasa w px").toMatch(/^\d+(\.\d+)?px/);
      // motyw nie chowa się pod nagłówkiem („ucięte górą”) i nie odjeżdża daleko w dół
      expect(
        m.gornyMotyw,
        `motyw ${m.gornyMotyw} pod nagłówkiem ${m.naglowekDol}`,
      ).toBeGreaterThanOrEqual(m.naglowekDol - 2);
      expect(m.gornyMotyw - m.naglowekDol, "pusty pas nad motywem").toBeLessThanOrEqual(200);
      // tytuł pod jasnym pasmem (tolerancja 4 px), bez pustego pasa między nimi
      expect(m.tytul, `tytuł ${m.tytul} na jasnym paśmie ${m.koniecPasma}`).toBeGreaterThanOrEqual(
        m.koniecPasma - 4,
      );
      expect(m.tytul - m.koniecPasma, "pusty pas między pasmem a tytułem").toBeLessThanOrEqual(80);
    });
  }
}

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

// Fala 4 (uwaga właściciela 12.12.2026, zrzut z telefonu: wykres „Możliwe ceny za 24 h”
// „chujowo się rozkłada”, podpisy po prawej ściskały wykres, a „teraz” wchodziło na linię):
// podpisy granic to jedna linia z ceną, w kadrze, bez nakładania; wachlarz zajmuje większą
// część szerokości.
test("telefon 390 px: wykres „Możliwe ceny za 24 h” bez ściśniętych i nachodzących podpisów", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}`);
  await gotowyWidok(page);
  const svg = page.locator("[data-kino-stozek] svg");
  await svg.scrollIntoViewIfNeeded();
  const m = await svg.evaluate((s) => {
    const r = s.getBoundingClientRect();
    const pudla = [...s.querySelectorAll("text")].map((t) => {
      const b = t.getBoundingClientRect();
      return { tekst: t.textContent ?? "", l: b.left, p: b.right, g: b.top, d: b.bottom };
    });
    const horyzont = s.querySelector(".kino-stozek__horyzont")?.getBoundingClientRect();
    return { l: r.left, p: r.right, szer: r.width, pudla, horyzont: horyzont?.left ?? 0 };
  });
  for (const b of m.pudla) {
    expect(b.l, `„${b.tekst}” w kadrze z lewej`).toBeGreaterThanOrEqual(m.l - 1);
    expect(b.p, `„${b.tekst}” w kadrze z prawej`).toBeLessThanOrEqual(m.p + 1);
  }
  for (let i = 0; i < m.pudla.length; i++)
    for (let j = i + 1; j < m.pudla.length; j++) {
      const a = m.pudla[i];
      const b = m.pudla[j];
      if (!a || !b) continue;
      const nachodza = a.l < b.p && b.l < a.p && a.g < b.d && b.g < a.d;
      expect(nachodza, `„${a.tekst}” nachodzi na „${b.tekst}”`).toBe(false);
    }
  // bez podpisu „teraz” nad punktem; podpisy granic to same ceny (nazwy w liście pod wykresem)
  expect(m.pudla.map((b) => b.tekst).join(" ")).not.toContain("teraz");
  expect((m.horyzont - m.l) / m.szer, "horyzont 24 h dalej w prawo niż dawne 0,6").toBeGreaterThan(
    0.66,
  );
});

test("menu telefonu, klawiatura i podpisy komórek po filtrowaniu", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/?intro=0");
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await menu.tap();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await menu.tap();
  await page.locator(".kino-nawigacja").getByRole("link", { name: "Przegląd rynku" }).tap();
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  const tabela = page.getByTestId("tabela-przegladu");
  await page.getByLabel("Filtr tabeli").fill("btc");
  const wiersz = tabela.locator("tbody tr").first();
  await expect(wiersz).toContainText("BTC");
  await expect(wiersz.locator("th")).toHaveAttribute("data-kolumna", "Aktywo");
  await expect(wiersz.locator("td").first()).toHaveAttribute("data-kolumna", "Sygnał");
  await bezPrzewijaniaWPoziomie(page, "filtr BTC");
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(tabela).not.toHaveAttribute("data-pion", "");
  await expect(wiersz).toContainText("BTC");
});

for (const width of [390, 1440]) {
  test(`Skróty do sekcji i stanowiska agentów przy ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await scenariusz("dane");
    for (const adres of ["/metody", "/sygnaly", "/mozg", "/prywatnosc", `/aktywa/${BTC}`]) {
      await page.goto(adres);
      const links = page.locator(".spis a, .pracownia a");
      await expect(links.first()).toBeVisible();
      const bledne = await links.evaluateAll((list) =>
        list
          .map((a) => a.getAttribute("href"))
          .filter((href) => !href || document.querySelectorAll(href).length !== 1),
      );
      expect(bledne, adres).toEqual([]);
    }
    const stanowiska = page.locator(".pracownia a");
    await expect(stanowiska).toHaveCount(5);
    await stanowiska.first().click();
    await expect(page.locator(".karta-agenta:target")).toBeInViewport();
  });
}

test("podglądy na stronie startowej działają dotykiem również przy ograniczeniu ruchu", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/?intro=0");
  for (const typ of ["laboratorium", "stacja", "rozmowa"]) {
    const pokaz = page.locator(`.pokaz--${typ}`);
    const opis = pokaz.locator("p");
    const poczatek = await opis.innerText();
    const wybor = pokaz.getByRole("button").last();
    await wybor.tap();
    await expect(wybor).toHaveAttribute("aria-pressed", "true");
    await expect(opis).not.toHaveText(poczatek);
    await expect(pokaz).toHaveCSS("animation-name", "none");
  }
  await bezPrzewijaniaWPoziomie(page, "pokazy");
});

test("dolny pasek i mapa zmian prowadzą do aktywa bez otwarcia Menu", async ({ page }) => {
  await scenariusz("dane");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/?intro=0");
  const pasek = page.locator(".kino-nawigacja");
  await expect(pasek.getByRole("link")).toHaveCount(4);
  await pasek.getByRole("link", { name: "Przegląd rynku" }).tap();
  const btc = page.locator(".mapa-zmian").getByRole("link", { name: /^Zmiana BTC / });
  await expect(btc).toHaveAttribute("href", `/aktywa/${BTC}`);
  await btc.tap();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("BTC");
  await bezPrzewijaniaWPoziomie(page, "aktywo z mapy");
});

test("orbita reaguje na dotyk i zatrzymuje się po zmianie preferencji", async ({ page }) => {
  await scenariusz("dane");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/?intro=0");
  const pole = page.locator(".gwiazdy");
  const polozenie = () => pole.evaluate((el) => el.style.getPropertyValue("--ox"));
  await expect(page.locator(".kino-plotno")).toBeHidden();
  await expect.poll(polozenie).toBe("0px");
  const hero = page.locator(".kino-start__hero");
  await hero.tap({ position: { x: 48, y: 80 } });
  await expect.poll(polozenie).not.toBe("0px");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(polozenie).toBe("0px");
  await hero.tap({ position: { x: 290, y: 80 } });
  await expect(pole).toHaveCSS("animation-name", "none");
  expect(await polozenie()).toBe("0px");
  await expect(page.locator(".notowania a").first()).toBeVisible();
});

test("biuro modeli: wybór i odnośniki na telefonie z ograniczeniem ruchu", async ({ page }) => {
  await scenariusz("dane");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/?intro=0");
  const menu = page.locator(".biuro-wybor");
  await expect(page.locator(".ponow-lot")).toBeHidden();
  const przyciski = menu.getByRole("button");
  await expect(przyciski).toHaveCount(6);
  for (const [i, nazwa] of ["trend", "risk", "regime", "historical", "ml_forecaster"].entries()) {
    const przycisk = przyciski.nth(i + 1);
    await przycisk.tap();
    await expect(przycisk).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".biuro-opis a")).toHaveAttribute(
      "href",
      `/aktywa/${BTC}#agent-${nazwa}`,
    );
    const ramka = await przycisk.boundingBox();
    expect((ramka?.x ?? 0) + (ramka?.width ?? 0)).toBeLessThanOrEqual(390);
    expect(ramka?.height).toBeGreaterThanOrEqual(44);
  }
  await przyciski.first().tap();
  await expect(page.locator(".biuro-opis a")).toHaveAttribute(
    "href",
    `/aktywa/${BTC}#agenci-tytul`,
  );
  await przyciski.nth(2).tap();
  await page.locator(".biuro-opis a").tap();
  const karta = page.locator("#agent-risk");
  await expect(karta).toBeInViewport({ timeout: 10000 });
  await expect(karta).toBeFocused();
});

test("ponowne wejście uruchamia trzy kolejne akcenty", async ({ page }) => {
  await scenariusz("dane");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/?intro=0");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek");
  const akcenty = await page.locator(".ponow-lot").evaluate((el) => {
    (el as HTMLButtonElement).click();
    return Array.from(
      document.querySelectorAll(".kino-start__hero > :is(h1,.kino-lead,.kino-start__przyciski)"),
    ).map((e) => getComputedStyle(e).animationDelay);
  });
  expect(akcenty).toEqual(["0s", "0.255s", "0.51s"]);
});
