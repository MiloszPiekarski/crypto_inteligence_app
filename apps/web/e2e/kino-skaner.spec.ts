import { mkdirSync } from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import {
  BEZ_LOGOWANIA,
  expect,
  naglowekKina,
  naMiejscu,
  PORADA,
  scenariusz,
  test,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// E18 (rozmowa 11): zakładka „Skaner Solana” w scenie. Przejście z nawigacji, fokus na h1,
// stany: niezalogowany, logowanie wyłączone, bez adresu, zły adres, wynik pełny i niepełny,
// skaner bez klucza RPC, limit dzienny, awaria API. W każdym stanie baner porady; tekst do
// kontroli integralności (przedrostek `kino-`). Z `SKANER_ZRZUTY=1` zrzuty 1440×900
// i 390×844 trafiają do docs/praca/gui/skaner/.

const MINT = "FCXvQNids5C3NPSChsP8xaLVV78uXoHtsciGmdZ28SiW";
const ZRZUTY = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "skaner");

test.beforeEach(async () => scenariusz("dane"));
test.afterAll(async () => scenariusz("dane"));

// Przy błędzie: HTML strony jako załącznik i jedna linia w logu z przodkami każdego
// `wniosek-skanu` (artefakty CI nie są dostępne z sesji asystenta), żeby przy powtórce
// zobaczyć, skąd druga kopia (#506).
test.afterEach(async ({ page }, info) => {
  if (info.status === info.expectedStatus) return;
  await info.attach("strona.html", { body: await page.content(), contentType: "text/html" });
  const przodkowie = await page.evaluate(() =>
    [...document.querySelectorAll('[data-testid="wniosek-skanu"]')].map((el) => {
      const sciezka: string[] = [];
      for (let x: Element | null = el; x && sciezka.length < 10; x = x.parentElement) {
        const ukryty = x.hasAttribute("hidden") || getComputedStyle(x).display === "none";
        sciezka.push(
          `${x.tagName.toLowerCase()}${x.id ? `#${x.id}` : ""}${ukryty ? "[ukryty]" : ""}`,
        );
      }
      return sciezka.join(" < ");
    }),
  );
  console.log(`✘ wniosek-skanu: ${przodkowie.length} × ${przodkowie.join(" || ")}`);
});

// Wynik i wniosek tylko z widocznej treści sceny: raz w CI (#504, 23.12.2026) lokator znalazł
// dwa elementy `wniosek-skanu` (strict mode), czego nie udało się odtworzyć lokalnie (76
// przebiegów, obserwator DOM bez duplikatów); niewidoczna kopia w trakcie przejścia albo
// strumieniowania nie psuje już testu, a dwie widoczne kopie nadal są błędem.
const widoczny = (page: import("@playwright/test").Page, id: string) =>
  page.getByTestId(id).filter({ visible: true });

async function porada(page: import("@playwright/test").Page, nazwa: string) {
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA);
  await zapiszTekst(page, `kino-skaner-${nazwa}`);
}

test("przejście z nawigacji sceny, fokus na h1, bieżąca zakładka", async ({ page }) => {
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Skaner Solana$/ })
    .click();
  await naMiejscu(page, /\/skaner$/, "Skaner tokenów Solana");
  const zakladka = naglowekKina(page).getByRole("link", { name: /Skaner Solana$/ });
  await expect(zakladka).toHaveAttribute("aria-current", "page");
  await expect(
    naglowekKina(page).getByRole("link", { name: /Zapytaj rynek$/ }),
  ).not.toHaveAttribute("aria-current", "page");
});

test("niezalogowany: zaproszenie do logowania", async ({ page }) => {
  await page.goto(`/skaner?mint=${MINT}`);
  await expect(page.locator('[data-stan="niezalogowany"]')).toBeVisible();
  await expect(page.getByTestId("wynik-skanu")).toHaveCount(0);
  await porada(page, "niezalogowany");
});

test("logowanie wyłączone na serwerze", async ({ page }) => {
  await page.goto(`${BEZ_LOGOWANIA}/skaner`);
  await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toBeVisible();
});

test.describe("zalogowany", () => {
  test.beforeEach(async ({ page }) => zaloguj(page));

  test("bez adresu: instrukcja; zły adres: komunikat bez wywołania API", async ({ page }) => {
    await page.goto("/skaner");
    await expect(page.locator('[data-stan="pusty"]')).toContainText("Wpisz adres tokenu");
    await porada(page, "bez-adresu");
    await page.goto("/skaner?mint=0OIl");
    await expect(page.locator('[data-stan="zly-adres"]')).toBeVisible();
  });

  test("wynik pełny: wniosek, fakty, grupy ze spadkiem ceny, posiadacze, bez „kup”", async ({
    page,
  }) => {
    await page.goto("/skaner");
    await page.getByLabel("Adres tokenu (mint)").fill(MINT);
    await page.getByRole("button", { name: "Sprawdź token" }).click();
    await expect(page).toHaveURL(new RegExp(`/skaner\\?mint=${MINT}$`));
    const wynik = widoczny(page, "wynik-skanu");
    await expect(wynik).toHaveAttribute("data-przedzial", "średnie");
    await expect(widoczny(page, "wniosek-skanu")).toHaveText(
      "Ocena ryzyka tego tokenu: 35/100, ryzyko średnie.",
    );
    await expect(wynik).toContainText("nieskalibrowane");
    await expect(page.getByTestId("fakty-skanu").locator("li")).toHaveCount(5);
    await expect(page.getByTestId("grupy-portfeli")).toContainText("▼ 17,4%");
    await expect(page.getByTestId("tabela-posiadaczy").locator("tbody tr")).toHaveCount(9);
    await expect(page.getByRole("button", { name: /kup/i })).toHaveCount(0);
    await expect(page.locator("main")).not.toContainText("pewnoś");
    await porada(page, "wynik");
    // axe na stanie z wynikiem (tabela, grupy, szczegóły): 0 naruszeń krytycznych i poważnych
    const axe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
      .analyze();
    const powazne = axe.violations
      .filter((v) => v.impact === "critical" || v.impact === "serious")
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
    expect(powazne, powazne.join(" ; ")).toEqual([]);
    if (process.env.SKANER_ZRZUTY) {
      mkdirSync(ZRZUTY, { recursive: true });
      await page.screenshot({
        path: path.join(ZRZUTY, "wynik-1440.jpg"),
        fullPage: true,
        type: "jpeg",
        quality: 70,
        animations: "disabled",
      });
      await page.setViewportSize({ width: 390, height: 844 });
      // telefon: bez przewijania w poziomie także w stanie z wynikiem (zasada 9)
      const szerokosc = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(szerokosc).toBeLessThanOrEqual(390);
      await page.screenshot({
        path: path.join(ZRZUTY, "wynik-390.jpg"),
        fullPage: true,
        type: "jpeg",
        quality: 70,
        animations: "disabled",
      });
    }
  });

  test("skan niepełny: „co najmniej”, nigdy niskie ryzyko, powody w szczegółach", async ({
    page,
  }) => {
    await scenariusz("skaner-niepelny");
    await page.goto(`/skaner?mint=${MINT}`);
    await expect(widoczny(page, "wynik-skanu")).toHaveAttribute("data-przedzial", "niepełny");
    await expect(widoczny(page, "wniosek-skanu")).toContainText("Skan niepełny");
    await expect(widoczny(page, "wniosek-skanu")).not.toContainText("niskie");
    await page.getByText("Szczegóły dla zaawansowanych").click();
    await expect(page.getByTestId("powody-niepelnego").locator("li")).toHaveCount(5);
    await porada(page, "niepelny");
  });

  test("skaner bez klucza RPC, limit dzienny i awaria API", async ({ page }) => {
    await scenariusz("skaner-brak-klucza");
    await page.goto(`/skaner?mint=${MINT}`);
    await expect(page.locator('[data-stan="brak-klucza"]')).toContainText("jeszcze wyłączony");
    await porada(page, "brak-klucza");
    await scenariusz("ai-limit");
    await page.goto(`/skaner?mint=${MINT}`);
    await expect(page.locator('[data-stan="limit"]')).toContainText("za 1 h");
    await scenariusz("blad");
    await page.goto(`/skaner?mint=${MINT}`);
    await expect(page.locator('[data-stan="blad"]')).toBeVisible();
  });
});
