import { readdirSync, readFileSync, rmSync } from "node:fs";
import path from "node:path";
import {
  BTC,
  expect,
  OIDC,
  otworzLaboratorium,
  otworzWidok,
  PORADA,
  problemyCzytelnosci,
  scenariusz,
  test,
  udzialTekstuNaZrzucie,
  WIDOKI,
  zapiszTekst,
} from "./pomoc";

test.afterAll(async () => scenariusz("dane"));

const SUROWE_NAZWY =
  /\b(historical|ml_forecaster|baseline_50|baseline_freq|high_volatility|trend_up|trend_down|regime_view|p_up|as_of|data_cutoff|degraded|stale|fs-1p)\b/;

function stronyAplikacji(katalog: string, prefiks = ""): string[] {
  return readdirSync(katalog, { withFileTypes: true }).flatMap((w) => {
    const wzgledna = prefiks ? `${prefiks}/${w.name}` : w.name;
    if (w.isDirectory()) return stronyAplikacji(path.join(katalog, w.name), wzgledna);
    // wszystkie pliki widoków Next.js: strony, 404, błąd aplikacji i ładowanie (drugi audyt
    // E12b, U9: error.tsx i loading.tsx nie były w kontrolach)
    return ["page.tsx", "not-found.tsx", "error.tsx", "loading.tsx"].includes(w.name)
      ? [wzgledna]
      : [];
  });
}

test("lista sprawdzanych widoków = 100% stron aplikacji", () => {
  const strony = stronyAplikacji(path.join(__dirname, "..", "app")).sort();
  expect(strony.length).toBeGreaterThanOrEqual(8);
  expect(Object.keys(WIDOKI).sort()).toEqual(strony);
});

for (const [plik, widok] of Object.entries(WIDOKI)) {
  for (const stan of widok.scenariusze) {
    test(`porada: ${plik} w stanie „${stan}”`, async ({ page }) => {
      await otworzWidok(page, widok, stan);
      const baner = page.getByTestId("baner-porady");
      await expect(baner).toHaveCount(1);
      await expect(baner).toBeVisible();
      await expect(baner).toHaveAttribute("role", "note");
      await expect(baner).toContainText(PORADA);
      // baner jest w układzie strony, nad treścią widoku; zamyka go tylko krzyżyk (prośba
      // właściciela 11.12.2026), a ten sam tekst jest w stopce widoku (test niżej)
      const nadTrescia = await page.evaluate(() => {
        const b = document.querySelector('[data-testid="baner-porady"]');
        const m = document.querySelector("main");
        return !!b && !!m && !!(b.compareDocumentPosition(m) & Node.DOCUMENT_POSITION_FOLLOWING);
      });
      expect(nadTrescia).toBe(true);
      await expect(baner.getByRole("button")).toHaveCount(1);
      await expect(baner.getByRole("button", { name: /Zamknij informację/ })).toBeVisible();
      // F-37: informacja jest też w stopce każdego widoku (zostaje po zamknięciu baneru)
      await expect(page.getByTestId("porada-stopka")).toHaveCount(1);
      await expect(page.getByTestId("porada-stopka")).toContainText(PORADA);
      expect(await problemyCzytelnosci(page, "baner-porady")).toEqual([]);
      // tekst naprawdę narysowany (nie przykryty): co najmniej 3% pikseli to nie tło
      expect(await udzialTekstuNaZrzucie(page, "baner-porady")).toBeGreaterThan(0.03);
      // w widocznym tekście nie ma surowych nazw technicznych z API (audyt E12b, nr 19);
      // opisy techniczne są w zwiniętych sekcjach „Opis techniczny”
      const widoczny = await page.evaluate(
        // biome-ignore lint/performance/useDomNodeTextContent: tylko tekst widoczny (bez zwiniętych sekcji), textContent zawiera też ukryte
        () => document.body.innerText,
      );
      expect(widoczny).not.toMatch(SUROWE_NAZWY);
      const pole = await baner.boundingBox();
      expect(pole?.height ?? 0).toBeGreaterThan(20);
      expect(pole?.y ?? 9999).toBeLessThan(200);
    });
  }
}

test("krzyżyk zwija baner na sesję; tekst zostaje w stopce; nowa sesja zaczyna od baneru", async ({
  browser,
}) => {
  await scenariusz("dane");
  const sesja = await browser.newContext();
  const page = await sesja.newPage();
  await page.goto("/rynek");
  const baner = page.getByTestId("baner-porady");
  await expect(baner).toBeVisible();
  await baner.getByRole("button", { name: /Zamknij informację/ }).click();
  await expect(baner).toHaveCount(0);
  // ciasteczko sesyjne (bez daty ważności): znika z zamknięciem przeglądarki
  const ciasteczko = (await sesja.cookies()).find((c) => c.name === "porada");
  expect(ciasteczko?.value).toBe("zwinieta");
  expect(ciasteczko?.expires).toBe(-1);
  // inne widoki i przeładowanie w tej sesji: bez baneru (serwer go nie rysuje), tekst w stopce
  for (const adres of ["/rynek", `/aktywa/${BTC}`, "/metody"]) {
    await page.goto(adres);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByTestId("baner-porady")).toHaveCount(0);
    const stopka = page.getByTestId("porada-stopka");
    await stopka.scrollIntoViewIfNeeded();
    await expect(stopka).toBeVisible();
    await expect(stopka).toContainText(PORADA);
    expect(await udzialTekstuNaZrzucie(page, "porada-stopka")).toBeGreaterThan(0.03);
  }
  await sesja.close();
  // nowa sesja: baner wraca
  const nowa = await browser.newContext();
  const strona = await nowa.newPage();
  await strona.goto("/rynek");
  await expect(strona.getByTestId("baner-porady")).toBeVisible();
  await nowa.close();
});

test("kontrola języka: kopia porady w stopce pominięta tylko przy dokładnej treści", async ({
  page,
}) => {
  // jak obejść wyjątek? dopisać coś pod znacznikiem `data-porada`: wtedy cała kopia wraca do
  // sprawdzania (zapis tekstu zawiera i dopisek, i słowa porady)
  await scenariusz("dane");
  await page.goto("/rynek");
  const kopia = page.locator("[data-porada]");
  await expect(kopia).toHaveCount(1);
  await zapiszTekst(page, "proba-porada-czysta");
  const plik = (n: string) =>
    readFileSync(path.join(__dirname, ".out", "teksty", `${n}.txt`), "utf-8");
  expect(plik("proba-porada-czysta")).not.toContain("porada inwestycyjna");
  await kopia.evaluate((el) => el.append(" Kupuj teraz."));
  await zapiszTekst(page, "proba-porada-dopisek");
  expect(plik("proba-porada-dopisek")).toContain("Kupuj teraz.");
  expect(plik("proba-porada-dopisek")).toContain("porada inwestycyjna");
  // pliki próbne nie trafiają do kontroli języka (`web_text_check.py` czyta cały katalog)
  for (const n of ["proba-porada-czysta", "proba-porada-dopisek"])
    rmSync(path.join(__dirname, ".out", "teksty", `${n}.txt`));
});

test("porada zostaje po wyniku backtestu i przy ładowaniu", async ({ page }) => {
  await scenariusz("dane");
  await otworzLaboratorium(page);
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA);
});

test("nagłówki bezpieczeństwa i CSP z nonce; brak naruszeń CSP na widokach", async ({ page }) => {
  await scenariusz("dane");
  const naruszenia: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") naruszenia.push(m.text());
  });
  page.on("pageerror", (e) => naruszenia.push(String(e)));
  const odp = await page.goto("/rynek");
  const naglowki = odp?.headers() ?? {};
  const csp = naglowki["content-security-policy"] ?? "";
  // cała polityka dyrektywa po dyrektywie (drugi audyt E12b, U7: `toContain("connect-src
  // 'self'")` przepuszczało „connect-src 'self' https://obcy.example”)
  const dyrektywy = Object.fromEntries(
    csp.split(";").map((d) => {
      const [nazwa = "", ...wartosci] = d.trim().split(/\s+/);
      return [nazwa, wartosci.join(" ")];
    }),
  );
  const nonce = /^'self' 'nonce-([A-Za-z0-9+/=]+)' 'strict-dynamic'$/.exec(
    dyrektywy["script-src"] ?? "",
  )?.[1];
  expect(nonce).toBeTruthy();
  expect(dyrektywy).toEqual({
    "default-src": "'self'",
    "script-src": `'self' 'nonce-${nonce}' 'strict-dynamic'`,
    "style-src": `'self' 'nonce-${nonce}'`,
    "style-src-attr": "'unsafe-inline'",
    "img-src": "'self' data: blob:",
    "font-src": "'self'",
    "connect-src": "'self'",
    "worker-src": "'self'",
    "manifest-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'self'",
    // logowanie: strona Google i (tylko w testach) atrapa OIDC na 127.0.0.1 (G12p2)
    "form-action": `'self' https://accounts.google.com ${OIDC}`,
    "frame-ancestors": "'none'",
  });
  expect(naglowki["x-content-type-options"]).toBe("nosniff");
  expect(naglowki["x-frame-options"]).toBe("DENY");
  expect(naglowki["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(naglowki["permissions-policy"]).toBe("camera=(), microphone=(), geolocation=()");
  expect(naglowki["cross-origin-opener-policy"]).toBe("same-origin");
  expect(naglowki["cross-origin-resource-policy"]).toBe("same-origin");
  expect(naglowki["x-powered-by"]).toBeUndefined();
  // staging bez indeksowania: panel testów działa bez GOATCASH_INDEXING (domyślnie `deny`)
  await expect(page.locator('meta[name="robots"]').first()).toHaveAttribute(
    "content",
    "noindex, nofollow",
  );
  const drugi = await page.request.get("/");
  expect(drugi.headers()["content-security-policy"]).not.toBe(csp);
  for (const adres of [`/aktywa/${BTC}`, "/metody", "/laboratorium"]) {
    await page.goto(adres);
    await page.waitForLoadState("networkidle");
  }
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await page.getByTestId("krzywa-kapitalu").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("krzywa-kapitalu").locator("svg")).toBeVisible();
  expect(naruszenia).toEqual([]);
});

test("przeglądarka nie łączy się z niczym poza własnym adresem", async ({ page }) => {
  await scenariusz("dane");
  const obce: string[] = [];
  page.on("request", (z) => {
    const u = new URL(z.url());
    if (u.origin !== "http://127.0.0.1:3210" && u.protocol !== "data:" && u.protocol !== "blob:")
      obce.push(z.url());
  });
  for (const adres of ["/", `/aktywa/${BTC}`, "/metody", "/laboratorium"]) {
    await page.goto(adres);
    await page.waitForLoadState("networkidle");
  }
  expect(obce).toEqual([]);
});
