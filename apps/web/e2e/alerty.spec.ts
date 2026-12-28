import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import {
  BEZ_LOGOWANIA,
  BTC,
  expect,
  gotowyWidok,
  naglowekKina,
  naMiejscu,
  PORADA,
  PRZEJSCIE,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// Widok „Alerty” (E13, rozmowa 08 ścieżki produktu) na atrapie API: zakładka w scenie,
// skrzynka ze stronami, reguły, kanały (e-mail, Web Push, kod Telegrama), ustawienia,
// wypisanie z e-maili bez logowania (U5) i odświeżenie kanału e-mail (U6), stany konta
// (puste, zablokowane, alerty niedostępne), telefon 390 px i axe bez naruszeń.

const REGULA = "c0000000-0000-4000-8000-000000000001";
const REGULA_2 = "c0000000-0000-4000-8000-000000000002";
const KANAL_TELEGRAM = "d0000000-0000-4000-8000-000000000002";

test.afterEach(async () => scenariusz("dane"));

/** axe (WCAG 2.2 A i AA): zero naruszeń krytycznych i poważnych; tekst do kontroli języka. */
async function stanWidoku(page: Page, nazwa: string): Promise<void> {
  await page.waitForLoadState("networkidle");
  await zapiszTekst(page, `kino-alerty-${nazwa}`);
  const wynik = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const powazne = wynik.violations
    .filter((v) => v.impact === "critical" || v.impact === "serious")
    .map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
  expect(powazne, nazwa).toEqual([]);
  // informacja o braku porady w stopce w każdym stanie widoku
  await expect(page.getByTestId("porada-stopka")).toContainText(PORADA);
}

async function bezPrzewijania(page: Page, nazwa: string): Promise<void> {
  const { szer, okno } = await page.evaluate(() => ({
    szer: document.documentElement.scrollWidth,
    okno: window.innerWidth,
  }));
  expect(szer, `${nazwa}: szerokość strony ${szer} > ${okno}`).toBeLessThanOrEqual(okno);
}

async function poHydratacji(f: Locator): Promise<void> {
  await expect(f).toHaveAttribute("data-gotowy", "tak", { timeout: 20_000 });
}

async function sekcja(page: Page, adres: string): Promise<void> {
  await page.goto(adres);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
}

async function zapytania(metoda: string, sciezka: RegExp) {
  return (await zadaniaApi()).filter((z) => z.metoda === metoda && sciezka.test(z.sciezka));
}

test("alerty: zakładka w scenie, gość widzi prośbę o logowanie", async ({ page }) => {
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Alerty$/ })
    .click();
  await naMiejscu(page, /\/alerty$/, "Alerty");
  await expect(naglowekKina(page).getByRole("link", { name: /Alerty$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );
  // tło Konta, ale bieżąca zakładka to Alerty, nie „Moje konto”
  await expect(page.locator('[data-kino-miejsce="konto"]')).toHaveCount(1);
  await expect(page.locator(".kino-konto")).not.toHaveAttribute("aria-current", "page");
  const gosc = page.locator('[data-stan="gosc"]');
  await expect(gosc).toContainText("Reguły, kanały i skrzynka alertów są zapisane na koncie");
  await expect(gosc.getByRole("link", { name: "Zaloguj się w „Moje konto”" })).toHaveAttribute(
    "href",
    "/konto",
  );
  expect(await zapytania("GET", /^\/v1\/alerts\//)).toEqual([]);
  await stanWidoku(page, "gosc");
});

test("alerty: logowanie wyłączone na serwerze", async ({ page }) => {
  await page.goto(`${BEZ_LOGOWANIA}/alerty`);
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toContainText(
    "logowanie jest wyłączone",
  );
  await stanWidoku(page, "logowanie-wylaczone");
});

test("alerty: skrzynka od najnowszego, nieprzeczytane, oznaczenie, strony", async ({ page }) => {
  await scenariusz("dane");
  await zaloguj(page);
  await sekcja(page, "/alerty");
  const lista = page.getByTestId("skrzynka").locator("li");
  await expect(lista).toHaveCount(20);
  await expect(page.getByTestId("nieprzeczytane")).toHaveText(
    "2 nieprzeczytane alerty na tej stronie.",
  );
  await expect(lista.first()).toHaveAttribute("data-alert", "123");
  await expect(lista.first()).toHaveAttribute("data-przeczytany", "nie");
  await expect(lista.first()).toContainText("To nie jest porada inwestycyjna.");
  // odnośnik tylko do strony panelu (alert prowadzący do /alerty bez odnośnika)
  await expect(lista.first().getByRole("link", { name: "Szczegóły" })).toHaveAttribute(
    "href",
    `/aktywa/${BTC}`,
  );
  await expect(lista.nth(1).getByRole("link")).toHaveCount(0);
  await stanWidoku(page, "skrzynka");

  const oznacz = page.getByTestId("oznacz-wszystkie");
  await poHydratacji(oznacz);
  await oznacz.getByRole("button", { name: "Oznacz wszystkie jako przeczytane" }).click();
  await expect(page.getByTestId("nieprzeczytane")).toHaveText(
    "Wszystkie alerty na tej stronie są przeczytane.",
  );
  expect((await zapytania("POST", /^\/v1\/alerts\/inbox\/read$/))[0]?.cialo).toEqual({
    all: true,
  });

  await page.getByRole("link", { name: "Starsze alerty" }).click();
  await expect(page).toHaveURL(/\/alerty\?przed=104$/, PRZEJSCIE);
  await expect(page.getByTestId("skrzynka").locator("li")).toHaveCount(3);
  await expect(page.getByRole("link", { name: "Starsze alerty" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Najnowsze alerty" })).toBeVisible();
  const strony = await zapytania("GET", /^\/v1\/alerts\/inbox/);
  expect(strony.map((z) => z.sciezka)).toContain("/v1/alerts/inbox?limit=20&before=104");
  expect(strony.every((z) => z.token)).toBe(true);
});

test("alerty: reguły (lista, wyłączenie, nowa reguła zależna od rodzaju, usunięcie)", async ({
  page,
}) => {
  await scenariusz("dane");
  await zaloguj(page);
  await sekcja(page, "/alerty?sekcja=reguly");
  const reguly = page.getByTestId("reguly");
  await expect(reguly.locator("li")).toHaveCount(2);
  await expect(reguly.locator(`[data-regula="${REGULA}"]`)).toContainText("BTC: cena powyżej");
  // stany rynku słowami panelu, bez kodów z API (`crisis`)
  await expect(reguly.locator(`[data-regula="${REGULA_2}"]`)).toContainText(
    "ETH: stan rynku zmienia się na „skrajne wahania”",
  );
  await expect(reguly).not.toContainText("crisis");
  await expect(page.getByTestId("rodzaje-niedostepne")).toContainText(
    "Wsparcie i opór i Indeks Gotowości",
  );
  await stanWidoku(page, "reguly");

  const przelacz = reguly.locator(`[data-regula="${REGULA}"]`).getByTestId("przelacz-regule");
  await poHydratacji(przelacz);
  await przelacz.getByRole("button", { name: "Wyłącz" }).click();
  await expect(przelacz.locator('[data-stan="ok"]')).toHaveText("Alert wyłączony.");
  await expect(reguly.locator(`[data-regula="${REGULA}"]`)).toContainText("Wyłączony");
  expect((await zapytania("PATCH", new RegExp(`/rules/${REGULA}$`)))[0]?.cialo).toEqual({
    active: false,
  });

  const nowa = page.getByTestId("nowa-regula");
  await poHydratacji(nowa);
  await nowa.getByLabel("Rodzaj alertu").selectOption("regime");
  await expect(nowa.getByLabel("Próg ceny (USDT)")).toHaveCount(0);
  await nowa.getByLabel("Rodzaj alertu").selectOption("price");
  await nowa.getByLabel("Aktywo").selectOption("ETH");
  await nowa.getByLabel("Kiedy").selectOption("below");
  await nowa.getByLabel("Próg ceny (USDT)").fill("2 500,5");
  await nowa.getByLabel("Przerwa po alercie").selectOption("14400");
  await nowa.getByRole("button", { name: "Dodaj alert" }).click();
  await expect(nowa.locator('[data-stan="ok"]')).toHaveText("Alert dodany.");
  await expect(reguly.locator("li")).toHaveCount(3);
  await expect(reguly).toContainText("ETH: cena poniżej");
  expect((await zapytania("POST", /^\/v1\/alerts\/rules$/))[0]?.cialo).toEqual({
    asset: "ETH",
    condition: { type: "price", op: "below", value: 2500.5 },
    cooldown_s: 14400,
    active: true,
  });

  // błąd formularza: bez progu nic nie idzie do API
  const przed = (await zadaniaApi()).length;
  await nowa.getByLabel("Próg ceny (USDT)").fill("abc");
  await nowa.getByRole("button", { name: "Dodaj alert" }).click();
  await expect(nowa.locator('[data-stan="blad"]')).toContainText("Próg ceny");
  expect((await zadaniaApi()).slice(przed).filter((z) => z.sciezka === "/v1/alerts/rules")).toEqual(
    [],
  );
  await stanWidoku(page, "reguly-blad");

  const usun = reguly.locator(`[data-regula="${REGULA_2}"]`).getByTestId("usun-regule");
  await usun.getByLabel("Rozumiem, że usunięcia alertu nie da się cofnąć").check();
  await usun.getByRole("button", { name: "Usuń alert" }).click();
  await expect(reguly.locator(`[data-regula="${REGULA_2}"]`)).toHaveCount(0);
  expect(await zapytania("DELETE", new RegExp(`/rules/${REGULA_2}$`))).toHaveLength(1);
});

test("alerty: kanały (stan, włącz ponownie, odśwież e-mail, Web Push, kod Telegrama)", async ({
  page,
}) => {
  await scenariusz("dane");
  // przeglądarka z workerem i Push API (atrapa: `public/sw.js` z obsługą push dopisuje
  // osobny PR); zgoda na powiadomienia udzielona
  await page.addInitScript(() => {
    const sub = { endpoint: "https://fcm.googleapis.com/fcm/send/e2e-koza" };
    const reg = {
      pushManager: {
        getSubscription: async () => null,
        subscribe: async (opcje: { applicationServerKey: Uint8Array }) => {
          (window as unknown as { __kluczPush: number }).__kluczPush =
            opcje.applicationServerKey.length;
          return sub;
        },
      },
    };
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      // RejestracjaSW wywołuje register już przy wejściu do panelu logowania.
      value: { register: async () => reg, getRegistration: async () => reg },
    });
    if (!("PushManager" in window))
      Object.defineProperty(window, "PushManager", { value: () => undefined });
    Object.defineProperty(Notification, "requestPermission", {
      configurable: true,
      value: async () => "granted",
    });
  });
  await zaloguj(page);
  await sekcja(page, "/alerty?sekcja=kanaly");
  const kanaly = page.getByTestId("kanaly");
  await expect(kanaly.locator("li")).toHaveCount(3);
  const email = kanaly.locator('[data-kanal="email"]');
  await expect(email).toContainText("k•••@example.com");
  await expect(email.getByTestId("stan-kanalu")).toHaveText("Włączony.");
  await expect(email.getByRole("button", { name: "Włącz ponownie" })).toHaveCount(0);
  const telegram = kanaly.locator('[data-kanal="telegram"]');
  await expect(telegram.getByTestId("stan-kanalu")).toContainText("/stop");
  await expect(kanaly.locator('[data-kanal="web_push"]').getByTestId("stan-kanalu")).toHaveText(
    "Wyłączony: kanał już nie istnieje (HTTP 410).",
  );
  await stanWidoku(page, "kanaly");

  const wlacz = telegram.getByTestId("wlacz-kanal");
  await poHydratacji(wlacz);
  await wlacz.getByRole("button", { name: "Włącz ponownie" }).click();
  await expect(telegram.getByTestId("stan-kanalu")).toHaveText("Włączony.");
  expect(await zapytania("POST", new RegExp(`/channels/${KANAL_TELEGRAM}/enable$`))).toHaveLength(
    1,
  );

  // U6: odświeżenie adresu kanału e-mail ponownym zapisem kanału (upsert w API)
  const odswiez = page.getByTestId("kanal-email");
  await poHydratacji(odswiez);
  await odswiez.getByRole("button", { name: "Odśwież adres" }).click();
  await expect(odswiez.locator('[data-stan="ok"]')).toHaveText(
    "Kanał e-mail odświeżony z adresem konta.",
  );
  expect((await zapytania("POST", /^\/v1\/alerts\/channels$/))[0]?.cialo).toEqual({
    kind: "email",
    language: "pl",
  });

  const push = page.getByTestId("wlacz-push");
  await poHydratacji(push);
  await push.getByRole("button", { name: "Włącz powiadomienia w tej przeglądarce" }).click();
  await expect(push.locator('[data-stan="ok"]')).toHaveText(
    "Powiadomienia w tej przeglądarce włączone.",
  );
  expect(
    await page.evaluate(() => (window as unknown as { __kluczPush: number }).__kluczPush),
  ).toBe(65);
  expect(await zapytania("GET", /^\/v1\/alerts\/push-key$/)).not.toHaveLength(0);
  expect((await zapytania("POST", /^\/v1\/alerts\/channels$/)).at(-1)?.cialo).toEqual({
    kind: "web_push",
    endpoint: "https://fcm.googleapis.com/fcm/send/e2e-koza",
    language: "pl",
  });
  await expect(kanaly.locator('[data-kanal="web_push"]')).toHaveCount(2);

  const kod = page.getByTestId("kod-telegramu");
  await poHydratacji(kod);
  await kod.getByRole("button", { name: "Pokaż kod powiązania" }).click();
  await expect(kod.getByTestId("kod")).toHaveText("KOZA2345");
  await expect(
    kod.getByRole("link", { name: "Otwórz bota GoatCash w Telegramie" }),
  ).toHaveAttribute("href", "https://t.me/goatcash_bot?start=KOZA2345");
  await expect(kod).toContainText("Kod jest jednorazowy i ważny do");
  await expect(kod).not.toContainText("UTC");
  await stanWidoku(page, "kanaly-kod");

  const usun = kanaly.locator('[data-kanal="telegram"]').getByTestId("usun-kanal");
  await usun.getByLabel("Rozumiem, że usunięcia kanału nie da się cofnąć").check();
  await usun.getByRole("button", { name: "Usuń kanał" }).click();
  await expect(kanaly.locator('[data-kanal="telegram"]')).toHaveCount(0);
});

test("alerty: ustawienia (ciche godziny, limit, podsumowanie) i błąd formularza", async ({
  page,
}) => {
  await scenariusz("dane");
  await zaloguj(page);
  await sekcja(page, "/alerty?sekcja=ustawienia");
  const teraz = page.getByTestId("ustawienia-teraz");
  await expect(teraz).toContainText("22:00–07:00");
  await expect(teraz).toContainText("najwyżej 10 na godzinę");
  await stanWidoku(page, "ustawienia");

  const f = page.getByTestId("ustawienia-alertow");
  await poHydratacji(f);
  await f.getByLabel("Ciche godziny do").selectOption("");
  await f.getByRole("button", { name: "Zapisz ustawienia" }).click();
  await expect(f.locator('[data-stan="blad"]')).toContainText("obie godziny");
  expect(await zapytania("PUT", /^\/v1\/alerts\/settings$/)).toEqual([]);

  // po akcji formularza React przywraca wartości domyślne pól (jak w „Moje konto”)
  await f.getByLabel("Ciche godziny od").selectOption("");
  await f.getByLabel("Ciche godziny do").selectOption("");
  await f.getByLabel("Najwyżej alertów na godzinę (1–60)").fill("5");
  await f.getByLabel("Podsumowanie dzienne").check();
  await f.getByLabel("Godzina podsumowania").selectOption("8");
  await f.getByRole("button", { name: "Zapisz ustawienia" }).click();
  await expect(f.locator('[data-stan="ok"]')).toHaveText("Ustawienia zapisane.");
  await expect(teraz).toContainText("wyłączone");
  await expect(teraz).toContainText("najwyżej 5 na godzinę");
  await expect(teraz).toContainText("o 08:00");
  expect((await zapytania("PUT", /^\/v1\/alerts\/settings$/))[0]?.cialo).toEqual({
    timezone: "Europe/Warsaw",
    quiet_from: null,
    quiet_to: null,
    hourly_limit: 5,
    digest: true,
    digest_hour: 8,
  });
});

test("alerty: wypisanie z e-maili bez logowania (link, sprawdzenie, przycisk)", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto("/alerty/wypisz?token=atrapa-wypisz");
  await expect(page).toHaveURL(/\/alerty\?wypisz=atrapa-wypisz$/);
  const panel = page.getByTestId("wypisanie");
  await expect(panel).toContainText("wyłącza wysyłanie alertów na adres e-mail z tego linku");
  // otwarcie linku niczego nie zmienia (skanery linków w poczcie): tylko GET
  expect(await zapytania("POST", /^\/v1\/alerts\/unsubscribe/)).toEqual([]);
  expect(await zapytania("GET", /^\/v1\/alerts\/unsubscribe\?token=atrapa-wypisz$/)).toHaveLength(
    1,
  );
  await stanWidoku(page, "wypisanie");
  const f = page.getByTestId("wypisz");
  await poHydratacji(f);
  await f.getByRole("button", { name: "Wypisz z alertów e-mail" }).click();
  await expect(f.locator('[data-stan="ok"]')).toContainText("Wypisano");
  const post = await zapytania("POST", /^\/v1\/alerts\/unsubscribe\?token=atrapa-wypisz$/);
  expect(post).toHaveLength(1);
  expect(post[0]?.token).toBe(false);
  await page.reload();
  await expect(panel.locator('[data-stan="wypisany"]')).toContainText("już wypisany");

  await page.goto("/alerty/wypisz?token=atrapa-podrobiony");
  await expect(panel.locator('[data-stan="blad-wypisania"]')).toContainText("nieważny");
  await page.goto("/alerty/wypisz?token=%3Cscript%3E");
  await expect(panel.locator('[data-stan="zly-link"]')).toBeVisible();
  await stanWidoku(page, "wypisanie-zly-link");
});

test("alerty: konto bez reguł, kanałów i alertów (stany pustych list)", async ({ page }) => {
  await scenariusz("konto-puste");
  await zaloguj(page);
  await sekcja(page, "/alerty");
  await expect(page.locator('[data-stan="pusty"]')).toContainText("Skrzynka jest pusta");
  await sekcja(page, "/alerty?sekcja=reguly");
  await expect(page.locator('[data-stan="pusty"]')).toContainText("Brak reguł");
  await sekcja(page, "/alerty?sekcja=kanaly");
  await expect(page.locator('[data-stan="pusty"]')).toContainText("Brak kanałów");
  await expect(page.getByTestId("kanal-email").getByRole("button")).toHaveText(
    "Dodaj e-mail konta",
  );
  await stanWidoku(page, "puste");
});

test("alerty: konto zablokowane i alerty niedostępne (błąd API)", async ({ page }) => {
  await scenariusz("konto-zablokowane");
  await zaloguj(page);
  await sekcja(page, "/alerty?sekcja=reguly");
  await expect(page.locator('[data-stan="zablokowane"]').last()).toContainText(
    "Alerty są niedostępne",
  );
  await stanWidoku(page, "zablokowane");

  // ta sama sesja panelu; atrapa API odpowiada teraz 503 (magazyn alertów nieskonfigurowany)
  await scenariusz("konto-awaria");
  await sekcja(page, "/alerty");
  await expect(page.locator('[data-stan="blad"]')).toContainText("Skrzynka alertów");
  await stanWidoku(page, "awaria");
});

test.describe("telefon 390 px", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("alerty: każda sekcja bez przewijania w poziomie", async ({ page }) => {
    await scenariusz("dane");
    await page.goto("/alerty");
    await bezPrzewijania(page, "gość");
    await zaloguj(page);
    for (const s of ["", "?sekcja=reguly", "?sekcja=kanaly", "?sekcja=ustawienia"]) {
      await sekcja(page, `/alerty${s}`);
      await bezPrzewijania(page, `alerty${s}`);
    }
    await stanWidoku(page, "telefon-ustawienia");
    await page.goto("/alerty/wypisz?token=atrapa-wypisz");
    await bezPrzewijania(page, "wypisanie");
  });
});
