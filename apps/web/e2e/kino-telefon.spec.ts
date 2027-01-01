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
  // stan ustalony: po wyniku testu wykresy i kafle jeszcze się dorysowują (wykres startuje przy
  // zbliżeniu do widoku, components/useBlisko.ts), a pojedynczy pomiar w trakcie dawał 391 px
  // bez winnego elementu; strona szersza od ekranu na stałe nadal nie przejdzie
  await expect
    .poll(
      () =>
        page.evaluate(
          () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
        ),
      {
        timeout: 3000,
      },
    )
    .toBe(true)
    .catch(() => undefined);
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

// Sprawdzamy kadr orbity i rzeczywisty bufor renderowania pomieszczeń.
// Historyczne etykiety OKX i Bybit nie wyznaczają już wysokości sceny.
async function sprawdzKadr(page: Page, plik: string) {
  await expect
    .poll(async () =>
      page.evaluate(async (nazwa) => {
        const start = nazwa === "orbita";
        const zdjecie = document.querySelector(start ? ".gwiazdy .dysk" : "[data-sala]");
        const tytul = document.querySelector(".kino-tytul h1");
        const naglowek = document.querySelector(".kino-naglowek");
        const sala = document.querySelector(start ? ".kino-start__hero" : ".kino-tytul .sala");
        if (!zdjecie || !tytul || !naglowek || !sala) return "Brak elementu";
        const url = getComputedStyle(zdjecie).backgroundImage;
        if (start) {
          if (!url.includes("/kino/" + nazwa + ".webp")) return url;
          const obraz = new Image();
          obraz.src = "/kino/" + nazwa + ".webp";
          await obraz.decode();
          if (obraz.naturalWidth < 800) return "Za mały obraz";
        } else {
          if (url.includes("url(")) return "Wnętrze z pliku: " + url;
          const ekran = zdjecie.querySelector("canvas");
          if (
            !ekran ||
            ekran.hidden ||
            ekran.width < Math.min(window.innerWidth, 800) ||
            ekran.height < 270
          )
            return "Brak kadru 3D";
          if (ekran.getBoundingClientRect().width < document.documentElement.clientWidth - 1)
            return "Za wąski kadr 3D";
        }
        const r = sala.getBoundingClientRect();
        const h = tytul.getBoundingClientRect();
        const nad = r.top - naglowek.getBoundingClientRect().bottom;
        const pod = start ? h.top - r.top : h.top - r.bottom;
        if (nad < -2 || nad > 40 || pod < 0 || pod > (start ? 150 : 96)) return { nad, pod };
        if (
          !start &&
          (Math.abs(r.left) > 1 ||
            Math.abs(r.right - document.documentElement.clientWidth) > 1 ||
            r.height < 270)
        )
          return r.toJSON();
        return "ok";
      }, plik),
    )
    .toBe("ok");
}
for (const [kadr, okno] of [
  ["telefon 390 px", { width: 390, height: 844 }],
  ["komputer 1440 px", { width: 1440, height: 900 }],
] as const) {
  for (const [miejsce, adres] of [
    ["orbita", "/?intro=0"],
    ["rynek", "/rynek"],
    ["laboratorium", "/laboratorium"],
    ["stacja", "/metody"],
    ["rozmowa", "/zapytaj"],
    ["konto", "/konto"],
  ] as const) {
    test(`${kadr}: kadr pod nagłówkiem i odstępy tytułu – ${miejsce}`, async ({ page }) => {
      await page.setViewportSize(okno);
      await page.emulateMedia({ reducedMotion: "reduce" });
      await scenariusz("dane");
      await page.goto(adres);
      await gotowyWidok(page);
      await sprawdzKadr(page, miejsce);
    });
  }
}
test("po zmianie rozmiaru nagłówka pokój i tytuł przylegają do siebie", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await gotowyWidok(page);
  const belka = page.locator(".kino-naglowek");
  await belka.evaluate((el) => (el.style.paddingBottom = "50px"));
  await sprawdzKadr(page, "rynek");
  await belka.evaluate((el) => el.style.removeProperty("padding-bottom"));
  await sprawdzKadr(page, "rynek");
});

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
