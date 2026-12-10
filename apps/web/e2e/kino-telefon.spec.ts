import type { Page } from "@playwright/test";
import {
  expect,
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
  await page.goto("/?intro=0");
  const pole = page.getByRole("combobox", { name: "Szukaj aktywa" });
  await pole.fill("eth");
  const lista = page.getByRole("listbox", { name: "Podpowiedzi aktywów" });
  await expect(lista.getByRole("option")).toHaveText(["ETH Ethereum", "ETC Ethereum Classic"]);
  await bezPrzewijaniaWPoziomie(page, "podpowiedzi wyszukiwarki");
  // lista mieści się w oknie (nie wychodzi poza prawy brzeg)
  const ramka = await lista.boundingBox();
  expect(ramka && ramka.x >= 0 && ramka.x + ramka.width <= 390).toBe(true);
});
