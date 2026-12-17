import type { Page } from "@playwright/test";
import {
  BEZ_LOGOWANIA,
  expect,
  gotowyWidok,
  KOZA,
  OIDC,
  otworzLaboratorium,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
} from "./pomoc";

const PANEL = "http://127.0.0.1:3210";

// G6p2 `auth-e2e` (F-10): logowanie przez dostawcę OIDC (atrapa „Google” na 127.0.0.1:4020,
// ten sam przepływ Better Auth co z Google: authorize, PKCE, token, userinfo, sesja w
// ciasteczku), wywołanie API z JWT z panelu (atrapa API sprawdza podpis EdDSA z JWKS panelu,
// aud, iss, exp), wylogowanie, usunięcie konta; bez klienta Google przycisk wyłączony.

test.beforeEach(async () => scenariusz("dane"));

test("bez klienta Google: przycisk logowania wyłączony, funkcje AI bez formularzy", async ({
  page,
}) => {
  await page.goto(`${BEZ_LOGOWANIA}/konto`);
  const przycisk = page.getByRole("button", { name: "Zaloguj przez Google" });
  await expect(przycisk).toBeDisabled();
  await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toContainText(
    "Logowanie jest wyłączone",
  );
  await page.goto(`${BEZ_LOGOWANIA}/zapytaj`);
  await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toBeVisible();
  await expect(page.getByTestId("formularz-czatu")).toHaveCount(0);
  await page.goto(`${BEZ_LOGOWANIA}/laboratorium`);
  await expect(
    page.getByTestId("sekcja-generatora").locator('[data-stan="logowanie-wylaczone"]'),
  ).toBeVisible();
  // formularz testu bez konta działa dalej
  await expect(page.getByTestId("formularz-strategii")).toBeVisible();
  const auth = await page.request.get(`${BEZ_LOGOWANIA}/api/auth/get-session`);
  expect(auth.status()).toBe(404);
});

test("logowanie, sesja, wywołanie API z tokenem, wylogowanie", async ({ page, context }) => {
  await page.goto("/zapytaj");
  await expect(page.locator('[data-stan="niezalogowany"]')).toBeVisible();
  await zaloguj(page);
  const ciastka = await context.cookies();
  const sesja = ciastka.find((c) => c.name.endsWith("session_token"));
  expect(sesja?.httpOnly).toBe(true);
  expect(sesja?.sameSite).toBe("Lax");
  expect(ciastka.map((c) => c.name).join(" ")).not.toMatch(/jwt/i);
  // przeglądarka nie dostaje JWT do API ani tokenów Google (recenzja logowania panelu, F1, F8):
  // z trasami Better Auth przez HTTP są tylko powrót od Google i JWKS
  for (const trasa of [
    "token",
    "get-session",
    "get-access-token",
    "list-sessions",
    "list-accounts",
  ]) {
    const odp = await page.request.get(`/api/auth/${trasa}`);
    expect(odp.status(), trasa).toBe(404);
    expect(odp.headers()["set-auth-jwt"], trasa).toBeUndefined();
  }
  for (const trasa of ["sign-out", "sign-in/social", "update-user", "revoke-sessions"]) {
    const odp = await page.request.post(`/api/auth/${trasa}`, { data: {} });
    expect(odp.status(), trasa).toBe(404);
  }
  const jwks = await page.request.get("/api/auth/jwks");
  expect(jwks.status()).toBe(200);
  expect(JSON.stringify(await jwks.json())).not.toMatch(/"d"\s*:/); // bez klucza prywatnego

  await page.goto("/zapytaj");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  await expect(page.getByTestId("wymiana")).toHaveAttribute("data-status", "answered");
  const czat = (await zadaniaApi()).filter((z) => z.sciezka === "/v1/chat");
  expect(czat).toHaveLength(1);
  expect(czat[0]).toMatchObject({
    metoda: "POST",
    token: true,
    cialo: { question: "Jak wygląda ocena BTC?" },
  });

  await page.reload();
  await expect(page.getByTestId("formularz-czatu")).toBeVisible();

  await page.goto("/konto");
  await page.getByRole("button", { name: "Wyloguj" }).click();
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  await page.goto("/zapytaj");
  await expect(page.locator('[data-stan="niezalogowany"]')).toBeVisible();
});

test("adres klienta od Caddy trafia do API przy czacie i backteście (limity per IP)", async ({
  page,
}) => {
  // Caddy nadpisuje nagłówek z CF-Connecting-IP; tu przeglądarka gra rolę Caddy
  await page.setExtraHTTPHeaders({ "x-goatcash-client-ip": "203.0.113.7" });
  await scenariusz("dane");
  await otworzLaboratorium(page);
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  const test = (await zadaniaApi()).find((z) => z.sciezka === "/v1/backtests");
  expect(test).toMatchObject({ metoda: "POST", token: false, ip: "203.0.113.7" });
  await zaloguj(page);
  await page.goto("/zapytaj");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  await expect(page.getByTestId("wymiana")).toBeVisible();
  const czat = (await zadaniaApi()).find((z) => z.sciezka === "/v1/chat");
  expect(czat).toMatchObject({ token: true, ip: "203.0.113.7" });
});

test("API odrzuca wywołanie bez ważnego tokena (401 w atrapie jak w API)", async () => {
  const odp = await fetch("http://127.0.0.1:4010/v1/chat", {
    method: "POST",
    headers: { "content-type": "application/json", authorization: "Bearer a.b.c" },
    body: JSON.stringify({ question: "BTC?" }),
  });
  expect(odp.status).toBe(401);
});

/** Formularz usunięcia konta po hydratacji: wysłanie przed nią idzie bez JS przez pełne
 * przeładowanie strony, a wynik przychodzi później niż 5 s asercji (lekcja z PR #357). */
async function usuwaniePoHydratacji(page: Page) {
  await expect(page.getByRole("form", { name: "Usunięcie konta" })).toHaveAttribute(
    "data-gotowy",
    "tak",
    { timeout: 20_000 },
  );
}

test("usunięcie konta: potwierdzenie, DELETE /v1/me z tokenem, wylogowanie", async ({ page }) => {
  await zaloguj(page, { sub: "2002", email: "druga.koza@example.com", name: "Druga Koza" });
  await usuwaniePoHydratacji(page);
  const przycisk = page.getByRole("button", { name: "Usuń konto" });
  // bez zaznaczenia potwierdzenia formularz się nie wysyła
  await przycisk.click();
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
  expect((await zadaniaApi()).filter((z) => z.metoda === "DELETE")).toHaveLength(0);

  await page.getByLabel(/Rozumiem, że usunięcia konta nie da się cofnąć/).check();
  await przycisk.click();
  await expect(page).toHaveURL(/\/konto\?usuniete=1$/);
  await expect(page.locator('[data-stan="usuniete"]')).toBeVisible();
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  const usun = (await zadaniaApi()).filter((z) => z.metoda === "DELETE");
  expect(usun).toEqual([expect.objectContaining({ sciezka: "/v1/me", token: true })]);
});

test("usunięcie konta przy sesji starszej niż doba: komunikat, konto zostaje (403 z API)", async ({
  page,
}) => {
  await zaloguj(page, { sub: "2003", email: "trzecia.koza@example.com", name: "Trzecia Koza" });
  await scenariusz("konto-niesweze");
  await usuwaniePoHydratacji(page);
  await page.getByLabel(/Rozumiem, że usunięcia konta nie da się cofnąć/).check();
  await page.getByRole("button", { name: "Usuń konto" }).click();
  await expect(page.locator('[data-stan="blad"]')).toContainText("Sesja starsza niż doba");
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
  const usun = (await zadaniaApi()).filter((z) => z.metoda === "DELETE");
  expect(usun).toEqual([expect.objectContaining({ sciezka: "/v1/me", token: true })]);
});

test("CSP bez atrapy OIDC: form-action tylko własny adres i Google (F4)", async ({ page }) => {
  const odp = await page.goto(`${BEZ_LOGOWANIA}/konto`);
  const formAction = (odp?.headers()["content-security-policy"] ?? "")
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("form-action"));
  expect(formAction).toBe("form-action 'self' https://accounts.google.com");
});

test("CSP: form-action tylko własny adres, Google i atrapa OIDC (testy)", async ({ page }) => {
  const odp = await page.goto("/konto");
  const csp = odp?.headers()["content-security-policy"] ?? "";
  const formAction = csp
    .split(";")
    .map((d) => d.trim())
    .find((d) => d.startsWith("form-action"));
  expect(formAction).toBe(`form-action 'self' https://accounts.google.com ${OIDC}`);
});

// Audyt końcowy rozszerzenia 09.12.2026 (K3, STRIDE „Przejęcie sesji”): wylogowanie kończy
// sesję w bazie, więc skopiowane wcześniej ciasteczko nie działa w innej przeglądarce
test("wylogowanie unieważnia sesję: skopiowane ciasteczko w innej przeglądarce to gość", async ({
  page,
  context,
  browser,
}) => {
  await zaloguj(page);
  const ciastka = (await context.cookies()).filter((c) => c.name.includes("session"));
  expect(ciastka.length).toBeGreaterThan(0);
  const wInnej = async (): Promise<string | null> => {
    const obca = await browser.newContext();
    await obca.addCookies(ciastka);
    const druga = await obca.newPage();
    await druga.goto(`${PANEL}/konto`);
    await gotowyWidok(druga);
    const stan = await druga
      .locator('[data-stan="zalogowany"], [data-stan="gosc"]')
      .first()
      .getAttribute("data-stan");
    await obca.close();
    return stan;
  };
  // kontrola testu: przed wylogowaniem to samo ciasteczko daje sesję
  expect(await wInnej()).toBe("zalogowany");
  await page.getByRole("button", { name: "Wyloguj" }).click();
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  expect(await wInnej()).toBe("gosc");
});

// K3, STRIDE „Manipulacja przepływem OAuth”: powrót od dostawcy z podmienionym `state` nie
// tworzy sesji i kończy się komunikatem na Koncie (nie na zamkniętej trasie `/api/auth/error`)
test("podmieniony state w powrocie od dostawcy OIDC: bez sesji, komunikat na Koncie", async ({
  page,
  context,
}) => {
  const odp = await fetch(`${OIDC}/__uzytkownik`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(KOZA),
  });
  expect(odp.status).toBe(200);
  // przeglądarka nie przechwytuje żądań po przekierowaniu, więc `state` jest podmieniany
  // w drodze do dostawcy: atrapa OIDC odsyła go niezmieniony do `/callback/google`
  let podmieniony = false;
  await page.route(`${OIDC}/authorize**`, async (route) => {
    const adres = new URL(route.request().url());
    expect(adres.searchParams.get("state")).toBeTruthy();
    adres.searchParams.set("state", "podmieniony-state-napastnika");
    podmieniony = true;
    await route.continue({ url: adres.toString() });
  });
  await page.goto("/konto");
  await page.getByRole("button", { name: "Zaloguj przez Google" }).click();
  await expect(page).toHaveURL(/\/konto\?blad=logowanie/, { timeout: 20_000 });
  expect(podmieniony).toBe(true);
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="blad"]')).toContainText("Logowanie się nie udało");
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  const sesja = (await context.cookies()).filter((c) => c.name.endsWith("session_token"));
  expect(sesja).toEqual([]);
});
