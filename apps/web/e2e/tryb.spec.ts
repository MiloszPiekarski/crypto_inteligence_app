import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { BTC, expect, scenariusz, test } from "./pomoc";

// E12-2 (G12, cel `web-quant-test`): persona quant, tryb zaawansowany strony aktywa. Zwykły
// domyślnie (panel „Surowe liczby” to jedno zdanie i przełącznik), zaawansowany tylko z jawnego
// wyboru: formularz POST do `/tryb` zapisuje ciasteczko `tryb` i wraca 303 na tę samą stronę przy
// panelu (kotwica `#tryb-zaawansowany`); serwer renderuje tabele od razu (bez skryptu, bez
// mignięcia). W trybie zaawansowanym każdy stan danych przechodzi axe (tryb ciemny i jasny), a na
// telefonie 390 px strona nie przewija się w poziomie.

const AKTYWO = `/aktywa/${BTC}`;
const STANY = ["dane", "braki", "pusto", "blad", "ocena-stara"] as const;

test.afterAll(async () => scenariusz("dane"));

async function ciasteczkoTrybu(page: Page): Promise<string | undefined> {
  return (await page.context().cookies()).find((c) => c.name === "tryb")?.value;
}

async function wlacz(page: Page, baseURL: string | undefined, motyw?: "jasny"): Promise<void> {
  await page
    .context()
    .addCookies([
      { name: "tryb", value: "zaawansowany", url: String(baseURL) },
      ...(motyw ? [{ name: "motyw", value: motyw, url: String(baseURL) }] : []),
    ]);
}

test("domyślnie zwykły: bez ciasteczka jedno zdanie i przełącznik, bez tabel i plików", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto(AKTYWO);
  const panel = page.getByTestId("surowe-liczby");
  await expect(panel).toHaveAttribute("data-tryb", "zwykly");
  await expect(panel.getByRole("heading", { level: 2, name: "Surowe liczby" })).toBeVisible();
  await expect(panel.locator("table")).toHaveCount(0);
  await expect(panel.getByTestId("pobierz-csv")).toHaveCount(0);
  await expect(panel.getByTestId("przelacznik-trybu")).toHaveText("Włącz tryb zaawansowany");
  expect(await ciasteczkoTrybu(page)).toBeUndefined();
});

test("bez mignięcia: HTML z serwera ma już tabele trybu zaawansowanego", async ({ request }) => {
  await scenariusz("dane");
  const html = await (
    await request.get(AKTYWO, { headers: { cookie: "tryb=zaawansowany" } })
  ).text();
  expect(html).toContain('data-tryb="zaawansowany"');
  for (const id of ["surowa-ocena", "surowe-kwantyle", "surowe-dowody", "surowe-fakty"]) {
    expect(html, id).toContain(`data-testid="${id}"`);
  }
  // nieznana wartość ciasteczka i brak ciasteczka = zwykły, bez surowych tabel w HTML
  for (const cookie of [undefined, "tryb=zwykly", "tryb=ZAAWANSOWANY"]) {
    const zwykly = await (await request.get(AKTYWO, { headers: cookie ? { cookie } : {} })).text();
    expect(zwykly, String(cookie)).toContain('data-tryb="zwykly"');
    expect(zwykly, String(cookie)).not.toContain('data-testid="surowe-kwantyle"');
  }
});

test("przełącznik: ten sam adres przy panelu, tabele, po przeładowaniu i z powrotem zwykły", async ({
  page,
}) => {
  await scenariusz("dane");
  const bledy: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") bledy.push(m.text());
  });
  await page.goto(`${AKTYWO}?interwal=4h`);
  await page.getByTestId("przelacznik-trybu").click();
  await expect(page).toHaveURL(new RegExp(`${AKTYWO}\\?interwal=4h#tryb-zaawansowany$`));
  expect(await ciasteczkoTrybu(page)).toBe("zaawansowany");
  const panel = page.getByTestId("surowe-liczby");
  await expect(panel).toHaveAttribute("data-tryb", "zaawansowany");
  // strona otwiera się przy panelu, a nie na górze długiej strony aktywa
  await expect(panel.getByRole("heading", { level: 2 })).toBeInViewport();
  await expect(panel.getByTestId("surowe-kwantyle")).toBeVisible();
  // szansa 51,9% bez liczby także tutaj (ADR-0011 pkt 2)
  const pUp = panel.getByTestId("surowa-ocena").getByRole("row").filter({ hasText: /^p_up/ });
  await expect(pUp).toContainText("ukryte: brak przewagi");
  await expect(panel.getByTestId("przelacznik-trybu")).toHaveText("Wyłącz tryb zaawansowany");

  await page.reload();
  await expect(panel).toHaveAttribute("data-tryb", "zaawansowany");

  await panel.getByTestId("przelacznik-trybu").click();
  await expect(panel).toHaveAttribute("data-tryb", "zwykly");
  await expect(page).toHaveURL(new RegExp(`${AKTYWO}\\?interwal=4h#tryb-zaawansowany$`));
  expect(await ciasteczkoTrybu(page)).toBe("zwykly");
  await expect(panel.locator("table")).toHaveCount(0);
  // pliki `data:` i formularz nie łamią CSP (bez błędów w konsoli)
  expect(bledy.filter((b) => /Content Security Policy|Refused/.test(b))).toEqual([]);
});

test("działa bez JavaScriptu (zwykły formularz)", async ({ browser, baseURL }) => {
  await scenariusz("dane");
  const kontekst = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await kontekst.newPage();
  await page.goto(AKTYWO);
  await page.getByTestId("przelacznik-trybu").click();
  await expect(page).toHaveURL(new RegExp(`${AKTYWO}#tryb-zaawansowany$`));
  await expect(page.getByTestId("surowe-liczby")).toHaveAttribute("data-tryb", "zaawansowany");
  await expect(page.getByTestId("surowe-fakty")).toBeVisible();
  await kontekst.close();
});

test("formularz z obcej strony nie zmienia trybu; powrót tylko na ten sam host", async ({
  request,
}) => {
  const obce: Record<string, string>[] = [
    { origin: "https://obca.example", "sec-fetch-site": "cross-site" },
    { "sec-fetch-site": "same-site" },
    { origin: "https://obca.example" },
  ];
  for (const headers of obce) {
    const obcy = await request.post("/tryb", {
      form: { tryb: "zaawansowany" },
      headers,
      maxRedirects: 0,
    });
    expect(obcy.status(), JSON.stringify(headers)).toBe(403);
    expect(obcy.headers()["set-cookie"]).toBeUndefined();
  }
  const zObcymPowrotem = await request.post("/tryb", {
    form: { tryb: "zaawansowany" },
    headers: { referer: "https://obca.example/phishing" },
    maxRedirects: 0,
  });
  expect(zObcymPowrotem.status()).toBe(303);
  expect(zObcymPowrotem.headers().location).toBe("/#tryb-zaawansowany");
  const ciasteczko = zObcymPowrotem.headers()["set-cookie"] ?? "";
  expect(ciasteczko).toContain("tryb=zaawansowany");
  expect(ciasteczko).toMatch(/HttpOnly/i);
  expect(ciasteczko).toMatch(/SameSite=Lax/i);
  expect(ciasteczko).toContain("Path=/");
  // nieznana wartość z formularza = zwykły
  const zla = await request.post("/tryb", { form: { tryb: "root" }, maxRedirects: 0 });
  expect(zla.headers()["set-cookie"]).toContain("tryb=zwykly");
});

test("pliki CSV i JSON do pobrania, ze zastrzeżeniem i bez ukrytych liczb", async ({
  page,
  baseURL,
}) => {
  await scenariusz("dane");
  await wlacz(page, baseURL);
  await page.goto(AKTYWO);
  for (const [id, nazwa] of [
    ["pobierz-csv", /^goatcash-BTC-\d{12}\.csv$/],
    ["pobierz-json", /^goatcash-BTC-\d{12}\.json$/],
  ] as const) {
    const [plik] = await Promise.all([page.waitForEvent("download"), page.getByTestId(id).click()]);
    expect(plik.suggestedFilename()).toMatch(nazwa);
    const tresc = readFileSync(await plik.path(), "utf8");
    expect(tresc).toContain("To nie jest porada inwestycyjna");
    if (id === "pobierz-csv") {
      expect(tresc.split("\r\n")[0]).toBe(
        "source,agent_version,id,as_of,data_cutoff,field,value,note",
      );
      expect(tresc).toContain("assessment,,");
      expect(tresc).toMatch(/,p_up,,hidden:no_edge\r\n/);
    } else {
      const j = JSON.parse(tresc);
      expect(j.assessment.p_up).toBeNull();
      expect(j.evidence.length).toBeGreaterThan(0);
    }
  }
});

test("po angielsku: napisy panelu z messages/en.json", async ({ page, baseURL }) => {
  await scenariusz("dane");
  await page.context().addCookies([{ name: "jezyk", value: "en", url: String(baseURL) }]);
  await page.goto(AKTYWO);
  const panel = page.getByTestId("surowe-liczby");
  await expect(panel.getByRole("heading", { level: 2, name: "Raw numbers" })).toBeVisible();
  await panel.getByTestId("przelacznik-trybu").click();
  await expect(panel).toHaveAttribute("data-tryb", "zaawansowany");
  await expect(panel.getByTestId("przelacznik-trybu")).toHaveText("Turn off advanced mode");
  await expect(panel.getByTestId("surowa-ocena")).toContainText("hidden: no edge");
});

for (const motyw of [undefined, "jasny"] as const) {
  for (const stan of STANY) {
    test(`axe w trybie zaawansowanym: aktywo w stanie „${stan}”${motyw ? ", tryb jasny" : ""}`, async ({
      page,
      baseURL,
    }) => {
      await scenariusz(stan);
      await wlacz(page, baseURL, motyw);
      await page.goto(AKTYWO);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      const panel = page.getByTestId("surowe-liczby");
      if ((await panel.count()) > 0) {
        await expect(panel).toHaveAttribute("data-tryb", "zaawansowany");
        // każdy stan ma treść: tabele, stan braku danych albo błąd (bez pustego panelu)
        await expect(panel.locator("table, [data-stan]").first()).toBeVisible();
      }
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      const wynik = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
        .analyze();
      const powazne = wynik.violations
        .filter((v) => v.impact === "critical" || v.impact === "serious")
        .map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
      expect(powazne, `${stan} ${motyw ?? "ciemny"}`).toEqual([]);
    });
  }
}

for (const stan of STANY) {
  test(`telefon 390 px w trybie zaawansowanym: aktywo „${stan}” bez przewijania w poziomie`, async ({
    page,
    baseURL,
  }) => {
    await scenariusz(stan);
    await wlacz(page, baseURL);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(AKTYWO);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const panel = page.getByTestId("surowe-liczby");
    if ((await panel.count()) > 0) await panel.scrollIntoViewIfNeeded();
    await expect
      .poll(() =>
        page.evaluate(
          () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
        ),
      )
      .toBe(true);
    // szerokie tabele przewijają się we własnym obszarze, osiągalnym z klawiatury
    for (const obszar of await panel.locator("section.przewijanie").all()) {
      await expect(obszar).toHaveAttribute("tabindex", "0");
      const { szer, okno } = await obszar.evaluate((e) => ({
        szer: e.getBoundingClientRect().right,
        okno: document.documentElement.clientWidth,
      }));
      expect(szer).toBeLessThanOrEqual(okno);
    }
  });
}
