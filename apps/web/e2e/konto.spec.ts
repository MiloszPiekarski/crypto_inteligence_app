import { createHmac, randomBytes } from "node:crypto";
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Browser, Locator, Page, Request } from "@playwright/test";
import {
  ATRAPA,
  BTC,
  ETH,
  expect,
  gotowyWidok,
  kliknijGoogle,
  OIDC,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// „Moje konto” i rejestracja e-mailem (prośba właściciela 08.12.2026, ADR-0004 „Zmiany”):
// panel z atrapą poczty (`GOATCASH_AUTH_TEST_MAIL`, wiadomości w atrapie API `/__poczta`) i atrapą
// OIDC zamiast Google. Każdy test ma własny adres e-mail i własny adres klienta (nagłówek od
// Caddy), bo limiter prób panelu jest wspólny dla całego przebiegu.

const PANEL = "http://127.0.0.1:3210";
const HASLO = "kozia grań 2026 mgła";

/** Stan widoku konta: tekst do kontroli języka E9 (`scripts/web_text_check.py --ai`) i axe
 * (0 naruszeń critical i serious, NF-06), jak w e2e/ai.spec.ts. */
async function stanWidoku(page: Page, nazwa: string): Promise<void> {
  await page.waitForLoadState("networkidle");
  await zapiszTekst(page, `ai-${nazwa}`);
  const wynik = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const powazne = wynik.violations
    .filter((v) => v.impact === "critical" || v.impact === "serious")
    .map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
  expect(powazne, nazwa).toEqual([]);
}

type Wiadomosc = { do: string; temat: string; tekst: string; html: string };

async function poczta(): Promise<Wiadomosc[]> {
  const odp = await fetch(`${ATRAPA}/__poczta`);
  return (await odp.json()) as Wiadomosc[];
}

/** Ostatnia wiadomość do adresu z danym tematem (wysyłka jest w tle, więc czekamy). */
async function wiadomosc(adres: string, temat: RegExp): Promise<Wiadomosc> {
  let znaleziona: Wiadomosc | undefined;
  await expect
    .poll(
      async () => {
        znaleziona = (await poczta()).filter((w) => w.do === adres && temat.test(w.temat)).at(-1);
        return Boolean(znaleziona);
      },
      { timeout: 10_000 },
    )
    .toBe(true);
  return znaleziona as Wiadomosc;
}

function link(w: Wiadomosc): string {
  const m = w.tekst.match(/http:\/\/127\.0\.0\.1:3210\/konto\?\S+/);
  expect(m, w.tekst).not.toBeNull();
  // ten sam link w treści HTML (z encjami) co w tekście
  expect(w.html).toContain((m?.[0] ?? "").replaceAll("&", "&amp;"));
  return (m?.[0] ?? "").replace(PANEL, "");
}

function nowy() {
  const id = randomBytes(4).toString("hex");
  const ip = `198.51.100.${(Number.parseInt(id.slice(0, 2), 16) % 250) + 1}`;
  return { email: `koza.${id}@example.com`, nazwa: `Koza ${id}`, ip };
}

/** Gość z własnym adresem klienta (Caddy ustawia nagłówek; tu gra go przeglądarka). */
async function gosc(page: Page, ip: string) {
  await page.setExtraHTTPHeaders({ "x-goatcash-client-ip": ip });
}

/** Czeka na hydratację formularza konta (`data-gotowy`). Wysłanie przed nią idzie bez JS
 * przez pełne przeładowanie strony i wynik przy formularzu przychodzi później niż 5 s asercji
 * na wolnym runnerze (G6p2 na macOS, PR #357; odtworzone opóźnieniem skryptów strony). */
async function poHydratacji(formularz: Locator) {
  await expect(formularz).toHaveAttribute("data-gotowy", "tak", { timeout: 20_000 });
}

async function wyslij(
  page: Page,
  formularz: string,
  pola: Record<string, string>,
  przycisk: string,
) {
  const f = page.getByTestId(formularz);
  // strony z `browser.newContext()` nie mają `goto` z `pomoc.ts`: do odsłonięcia treści formularz
  // jest w DOM dwa razy (ukryty fragment strumienia), więc najpierw gotowy widok
  await gotowyWidok(page);
  await poHydratacji(f);
  for (const [etykieta, wartosc] of Object.entries(pola)) {
    await f.getByLabel(etykieta, { exact: true }).fill(wartosc);
  }
  await f.getByRole("button", { name: przycisk }).click();
}

async function zarejestrujIPotwierdz(page: Page, kto: ReturnType<typeof nowy>) {
  await page.goto("/konto?widok=rejestracja");
  // informacja o danych przy rejestracji (audyt końcowy rozszerzenia, K1)
  await expect(
    page.getByTestId("rejestracja").getByRole("link", { name: "polityka prywatności" }),
  ).toHaveAttribute("href", "/prywatnosc");
  await wyslij(
    page,
    "rejestracja",
    {
      "Nazwa (widoczna tylko na koncie)": kto.nazwa,
      "Adres e-mail": kto.email,
      Hasło: HASLO,
      "Hasło jeszcze raz": HASLO,
    },
    "Załóż konto",
  );
  await expect(page.getByTestId("rejestracja").locator('[data-stan="ok"]')).toContainText(
    "link potwierdzający",
  );
  const w = await wiadomosc(kto.email, /potwierdzenie adresu e-mail/);
  await page.goto(link(w));
  // przed odsłonięciem treść jest też w ukrytym fragmencie strumienia (dwa elementy)
  await gotowyWidok(page);
  // strona potwierdzenia pokazuje adres z linku (recenzja R5)
  await expect(page.getByTestId("potwierdzany-adres")).toContainText(kto.email);
  await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
  await expect(page).toHaveURL(/komunikat=adres-potwierdzony/);
  await gotowyWidok(page);
  // potwierdzenie nie loguje (recenzja R5): logowanie hasłem
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible(PO_AKCJI);
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
  return w;
}

async function zalogujEmailem(page: Page, email: string, haslo: string) {
  await page.goto("/konto");
  await wyslij(page, "logowanie-email", { "Adres e-mail": email, Hasło: haslo }, "Zaloguj");
}

/** Stan strony konta po akcji serwera (logowanie, wylogowanie, potwierdzenie adresu): akcja
 * kończy się przekierowaniem i nowym renderem, co na runnerze macOS trwa dłużej niż domyślne
 * 5 s asercji (G6 na `main` 5cfa211, 21.12.2026). Ten sam wymóg stanu, dłuższe czekanie. */
const PO_AKCJI = { timeout: 20_000 };

/** Wylogowanie z „Moje konto” i sprawdzenie, że strona jest w stanie gościa. */
async function wyloguj(page: Page) {
  await gotowyWidok(page);
  await page.getByRole("button", { name: "Wyloguj" }).click();
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible(PO_AKCJI);
  await gotowyWidok(page);
}

// Teksty wysłanych wiadomości do tej samej kontroli języka co widoki (`web_text_check.py
// --ai`): temat i treść bez linków; linia z linkiem to etykieta przycisku (znacznik
// sterowania z e2e/pomoc.ts, bez reguły trybu rozkazującego).
const TEKSTY_POCZTY = path.join(__dirname, ".out", "teksty", "ai-konto-poczta.txt");

test.beforeAll(() => {
  mkdirSync(path.dirname(TEKSTY_POCZTY), { recursive: true });
  writeFileSync(TEKSTY_POCZTY, "", "utf-8");
});

test.beforeEach(async () => {
  await scenariusz("dane");
  await fetch(`${ATRAPA}/__poczta`, { method: "DELETE" });
});

test.afterEach(async () => {
  const linie = (await poczta()).flatMap((w) => [
    w.temat,
    ...w.tekst
      .split("\n")
      .filter((l) => l.trim() !== "")
      .map((l) => (/https?:\/\//.test(l) ? `⟦S⟧ ${l.replace(/:\s*https?:\/\/\S+$/, "")}` : l)),
  ]);
  if (linie.length) appendFileSync(TEKSTY_POCZTY, `${linie.join("\n")}\n`, "utf-8");
});

test("rejestracja e-mailem: link z poczty potwierdza adres, potem logowanie hasłem", async ({
  page,
}) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  await page.goto("/konto");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Moje konto");
  await stanWidoku(page, "konto-logowanie-email");
  // hasło z listy częstych haseł z wycieków (recenzja R6): odrzucone przed wysyłką
  await page.goto("/konto?widok=rejestracja");
  await wyslij(
    page,
    "rejestracja",
    {
      "Nazwa (widoczna tylko na koncie)": kto.nazwa,
      "Adres e-mail": kto.email,
      Hasło: "qwertyuiop",
      "Hasło jeszcze raz": "qwertyuiop",
    },
    "Załóż konto",
  );
  await expect(page.getByTestId("rejestracja").locator('[data-stan="blad"]')).toContainText(
    "zbyt łatwe",
  );
  expect(await poczta()).toHaveLength(0);
  const w = await zarejestrujIPotwierdz(page, kto);
  const profil = page.locator('[data-sekcja="profil"]');
  await expect(profil).toContainText(kto.email);
  await expect(profil).toContainText("(potwierdzony)");
  await expect(profil).toContainText("e-mail i hasło");
  await stanWidoku(page, "konto-profil");
  expect(w.tekst).toContain("ważny przez godzinę");
  // link z wiadomości użyty drugi raz (po wylogowaniu): bez sesji i bez błędu serwera
  await wyloguj(page);
  await page.goto(link(w));
  await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible(PO_AKCJI);
  await expect(page.locator('[data-stan="blad"]')).toHaveCount(0);
});

test("bez potwierdzenia adresu (także po otwarciu linku przez skaner) logowanie się nie udaje", async ({
  page,
}) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  await page.goto("/konto?widok=rejestracja");
  await wyslij(
    page,
    "rejestracja",
    {
      "Nazwa (widoczna tylko na koncie)": kto.nazwa,
      "Adres e-mail": kto.email,
      Hasło: HASLO,
      "Hasło jeszcze raz": HASLO,
    },
    "Załóż konto",
  );
  const w = await wiadomosc(kto.email, /potwierdzenie adresu e-mail/);
  // skaner linków w skrzynce (STRIDE): samo otwarcie linku (GET, bez kliknięcia) niczego nie
  // potwierdza, bo potwierdza dopiero przycisk (POST akcji serwera)
  for (let i = 0; i < 2; i++) expect((await page.request.get(link(w))).status()).toBe(200);
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page.getByTestId("logowanie-email").locator('[data-stan="blad"]')).toContainText(
    "nie jest jeszcze potwierdzony",
  );
  await expect.poll(async () => (await poczta()).filter((x) => x.do === kto.email).length).toBe(2);
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible(PO_AKCJI);
  // kontrola testu: ten sam link potwierdza po kliknięciu przycisku
  await page.goto(link(w));
  await gotowyWidok(page);
  await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
  await expect(page).toHaveURL(/komunikat=adres-potwierdzony/);
});

test("rejestracja na istniejący adres: ta sama odpowiedź, właściciel adresu dostaje informację", async ({
  page,
}) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await wyloguj(page);
  await page.goto("/konto?widok=rejestracja");
  await wyslij(
    page,
    "rejestracja",
    {
      "Nazwa (widoczna tylko na koncie)": "Ktoś inny",
      "Adres e-mail": kto.email,
      Hasło: "inne hasło 1234567",
      "Hasło jeszcze raz": "inne hasło 1234567",
    },
    "Załóż konto",
  );
  // ten sam komunikat co przy nowym adresie (bez wyliczania kont)
  await expect(page.getByTestId("rejestracja").locator('[data-stan="ok"]')).toContainText(
    "Jeśli adres jest poprawny",
  );
  const w = await wiadomosc(kto.email, /już istnieje/);
  expect(w.tekst).toContain("/konto?widok=reset");
  // stare hasło działa, nowe nie
  await zalogujEmailem(page, kto.email, "inne hasło 1234567");
  await expect(page.locator('[data-stan="blad"]')).toContainText("Nieprawidłowy adres e-mail");
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
});

test("nowe hasło przez e-mail: link jednorazowy, stare hasło przestaje działać", async ({
  page,
}) => {
  // Profilaktycznie (rozmowa 01, 24.12.2026): test z 7–8 krokami nawigacji i logowania, jak
  // te, które przekroczyły 60 s na runnerze macOS; log bramki nie podaje czasów zielonych testów.
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await wyloguj(page);
  await page.goto("/konto?widok=reset");
  await stanWidoku(page, "konto-reset");
  await wyslij(page, "reset-hasla", { "Adres e-mail": kto.email }, "Wyślij link");
  await expect(page.getByTestId("reset-hasla").locator('[data-stan="ok"]')).toContainText(
    "Jeśli konto z tym adresem istnieje",
  );
  // nieistniejący adres: ta sama odpowiedź, bez wiadomości
  await page.goto("/konto?widok=reset");
  await wyslij(page, "reset-hasla", { "Adres e-mail": `nikt.${kto.email}` }, "Wyślij link");
  await expect(page.getByTestId("reset-hasla").locator('[data-stan="ok"]')).toContainText(
    "Jeśli konto z tym adresem istnieje",
  );
  const adres = link(await wiadomosc(kto.email, /nowego hasła/));
  const nowe = "nowe hasło kozy 2027";
  await page.goto(adres);
  await stanWidoku(page, "konto-nowe-haslo");
  await wyslij(
    page,
    "nowe-haslo",
    { "Nowe hasło": nowe, "Nowe hasło jeszcze raz": nowe },
    "Ustaw nowe hasło",
  );
  await expect(page).toHaveURL(/komunikat=haslo-ustawione/);
  // drugi raz ten sam link: odrzucony
  await page.goto(adres);
  await wyslij(
    page,
    "nowe-haslo",
    { "Nowe hasło": "trzecie hasło kozy", "Nowe hasło jeszcze raz": "trzecie hasło kozy" },
    "Ustaw nowe hasło",
  );
  await expect(page.getByTestId("nowe-haslo").locator('[data-stan="blad"]')).toContainText(
    "Link wygasł albo został już użyty",
  );
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page.locator('[data-stan="blad"]')).toContainText("Nieprawidłowy");
  await zalogujEmailem(page, kto.email, nowe);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
});

test("profil: zmiana nazwy i adresu e-mail z potwierdzeniem z obu adresów", async ({ page }) => {
  // Profilaktycznie (rozmowa 01, 24.12.2026): test z 7–8 krokami nawigacji i logowania, jak
  // te, które przekroczyły 60 s na runnerze macOS; log bramki nie podaje czasów zielonych testów.
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  const nazwa = page.getByRole("form", { name: "Zmiana nazwy" });
  await nazwa.getByLabel("Nazwa", { exact: true }).fill("Koza Górska");
  await nazwa.getByRole("button", { name: "Zapisz nazwę" }).click();
  await expect(nazwa.locator('[data-stan="ok"]')).toContainText("Nazwa zapisana");
  await expect(page.locator(".dane-konta")).toContainText("Koza Górska");

  const nowyAdres = `nowa.${kto.email}`;
  await wyslij(page, "zmiana-adresu", { "Nowy adres e-mail": nowyAdres }, "Zmień adres");
  await expect(page.getByTestId("zmiana-adresu").locator('[data-stan="ok"]')).toContainText(
    "obecny adres",
  );
  const w1 = await wiadomosc(kto.email, /potwierdzenie zmiany adresu/);
  expect(w1.tekst).toContain(nowyAdres);
  await page.goto(link(w1));
  await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
  await expect(page).toHaveURL(/komunikat=link-na-nowy-adres/);
  const w2 = await wiadomosc(nowyAdres, /potwierdzenie nowego adresu/);
  // audyt końcowy rozszerzenia, K2: ponowne użycie linku ze starego adresu (także z innym
  // zapisem tego samego podpisu, który weryfikacja JWT przyjmuje: dopisane „=”) nie wysyła
  // kolejnej wiadomości na nowy adres; liczba wiadomości sprawdzona na końcu testu (wysyłka
  // jest w tle)
  const ponownie = link(w1);
  const wariant = ponownie.replace(/(potwierdz=[^&\s]+)/, (t) => `${t}%3D`);
  expect(wariant).not.toBe(ponownie);
  for (const adres of [ponownie, wariant]) {
    await page.goto(adres);
    await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
    await expect(
      page.getByTestId("potwierdzenie-adresu").locator('[data-stan="blad"]'),
    ).toContainText("został już użyty");
  }
  await page.goto(link(w2));
  await page.getByRole("button", { name: "Potwierdź adres e-mail" }).click();
  await expect(page).toHaveURL(/komunikat=adres-zmieniony/);
  await gotowyWidok(page);
  await expect(page.locator(".dane-konta")).toContainText(nowyAdres);
  // logowanie nowym adresem
  await wyloguj(page);
  await zalogujEmailem(page, nowyAdres, HASLO);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
  // K2: na nowy adres poszła dokładnie jedna wiadomość z linkiem potwierdzającym
  const naNowy = (await poczta()).filter(
    (w) => w.do === nowyAdres && /potwierdzenie nowego adresu/.test(w.temat),
  );
  expect(naNowy).toHaveLength(1);
});

async function drugieUrzadzenie(browser: Browser, ip: string, email: string) {
  const kontekst = await browser.newContext({ extraHTTPHeaders: { "x-goatcash-client-ip": ip } });
  await kontekst.addCookies([{ name: "strefa", value: "Europe/Warsaw", url: PANEL }]);
  const druga = await kontekst.newPage();
  await druga.goto(`${PANEL}/konto`);
  await gotowyWidok(druga);
  const f = druga.getByTestId("logowanie-email");
  await poHydratacji(f);
  await f.getByLabel("Adres e-mail", { exact: true }).fill(email);
  await f.getByLabel("Hasło", { exact: true }).fill(HASLO);
  await f.getByRole("button", { name: "Zaloguj" }).click();
  await expect(druga.locator('[data-stan="zalogowany"]')).toBeVisible();
  return { kontekst, druga };
}

test("bezpieczeństwo: sesje innych urządzeń i zmiana hasła wylogowują pozostałe", async ({
  page,
  browser,
}) => {
  // Test z kilkoma kontami i urządzeniami (osobne konteksty przeglądarki): 13–18 s na 4 rdzeniach,
  // 1,2–1,4 min na 1 rdzeniu; przy domyślnych 60 s padał na wolniejszym runnerze macOS
  // (main 17.12.2026, przebieg 49939374376). test.slow() daje 3 × 60 s; reszta pakietu
  // mieści się w 60 s także na 1 rdzeniu (225 testów, rozmowa koordynacyjna 17.12.2026).
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  const { kontekst, druga } = await drugieUrzadzenie(browser, "203.0.113.9", kto.email);

  await page.goto("/konto?sekcja=bezpieczenstwo");
  const sesje = page.getByTestId("sesje").locator("li");
  await expect(sesje).toHaveCount(2);
  await expect(page.getByTestId("sesje")).toContainText("to urządzenie");
  await expect(page.getByTestId("sesje")).toContainText("203.0.113.9");
  // strona nie zawiera tokenu sesji (tylko identyfikator)
  const ciastko = (await page.context().cookies()).find((c) => c.name.endsWith("session_token"));
  const token = decodeURIComponent(ciastko?.value ?? "").split(".")[0] ?? "";
  expect(token.length).toBeGreaterThan(10);
  expect(await page.content()).not.toContain(token);
  await stanWidoku(page, "konto-bezpieczenstwo");

  // wylogowanie drugiego urządzenia z listy
  await page.getByRole("button", { name: "Wyloguj tę sesję" }).click();
  await expect(sesje).toHaveCount(1);
  await druga.reload();
  await gotowyWidok(druga);
  await expect(druga.locator('[data-stan="gosc"]')).toBeVisible();

  // zmiana hasła: złe obecne hasło odrzucone, dobre zmienia i wylogowuje pozostałe
  const trzecia = await drugieUrzadzenie(browser, "203.0.113.10", kto.email);
  await page.reload();
  const nowe = "zmienione hasło kozy 9";
  await wyslij(
    page,
    "zmiana-hasla",
    { "Obecne hasło": "nie to hasło 123", "Nowe hasło": nowe, "Nowe hasło jeszcze raz": nowe },
    "Zmień hasło",
  );
  await expect(page.getByTestId("zmiana-hasla").locator('[data-stan="blad"]')).toContainText(
    "Obecne hasło jest nieprawidłowe",
  );
  await wyslij(
    page,
    "zmiana-hasla",
    { "Obecne hasło": HASLO, "Nowe hasło": nowe, "Nowe hasło jeszcze raz": nowe },
    "Zmień hasło",
  );
  await expect(page).toHaveURL(/komunikat=haslo-zmienione/);
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="komunikat"]')).toContainText("Hasło zmienione");
  await expect(page.getByTestId("sesje").locator("li")).toHaveCount(1);
  await trzecia.druga.reload();
  await gotowyWidok(trzecia.druga);
  await expect(trzecia.druga.locator('[data-stan="gosc"]')).toBeVisible();
  await page.reload();
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
  await kontekst.close();
  await trzecia.kontekst.close();
});

test("Google: konto e-mailowe łączy się z Google i odłącza; konto Google ustawia hasło", async ({
  page,
}) => {
  // Wiele kroków logowania (e-mail, Google, odłączenie, ustawienie hasła): przy 60 s padł na
  // wolniejszym runnerze macOS (main c9cdcaa, 24.12.2026, przebieg 51573807723, 1,1 min).
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await expect(page.locator('[data-google="brak"]')).toBeVisible();
  // konto Google z innym adresem niż konto GoatCash (połączenie robi zalogowany użytkownik)
  const sub = `g-${randomBytes(4).toString("hex")}`;
  await fetch(`${OIDC}/__uzytkownik`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ sub, email: `google.${kto.email}`, name: "Koza z Google" }),
  });
  // dołączone Google loguje bez TOTP, więc najpierw hasło konta (audyt 19.12.2026, A2):
  // złe hasło nie prowadzi do Google
  const laczenie = page.getByTestId("polaczenie-google");
  await poHydratacji(laczenie);
  await laczenie.getByLabel("Obecne hasło (potwierdzenie)").fill("to nie jest to hasło");
  await laczenie.getByRole("button", { name: "Połącz z Google" }).click();
  await expect(laczenie.locator('[data-stan="blad"]')).toHaveText("Hasło jest niepoprawne.");
  await expect(page).toHaveURL(/sekcja=bezpieczenstwo$/);
  await laczenie.getByLabel("Obecne hasło (potwierdzenie)").fill(HASLO);
  await laczenie.getByRole("button", { name: "Połącz z Google" }).click();
  await expect(page).toHaveURL(/komunikat=google-polaczone/, { timeout: 20_000 });
  await gotowyWidok(page);
  await expect(page.locator('[data-google="polaczone"]')).toBeVisible();
  await expect(page.getByTestId("konta-google").locator("li")).toHaveCount(1);
  // nowy sposób logowania: wiadomość na adres konta (recenzja R2); drugiego Google nie ma jak dodać
  const info = await wiadomosc(kto.email, /nowy sposób logowania/);
  expect(info.tekst).toContain("dodano sposób logowania: Google");
  // kopia danych: identyfikator Google i data połączenia, nic więcej z wiersza konta Google
  // (tokeny Google są w tym wierszu; recenzja K5, R2)
  const kopia = (await (await page.request.get("/konto/eksport")).json()) as {
    konto: { logowanie: { konta_google: Record<string, unknown>[] } };
  };
  expect(kopia.konto.logowanie.konta_google).toHaveLength(1);
  expect(Object.keys(kopia.konto.logowanie.konta_google[0] ?? {}).sort()).toEqual([
    "identyfikator_google",
    "polaczone",
  ]);
  expect(kopia.konto.logowanie.konta_google[0]?.identyfikator_google).toBe(sub);
  await expect(page.getByRole("button", { name: "Połącz z Google" })).toHaveCount(0);
  // sesja z samego hasła na koncie z drugim składnikiem (Google) nie zmienia drugiego
  // składnika (recenzja silnego logowania, R2): ani odłączenie Google, ani włączenie TOTP
  const odlaczenie = page.getByRole("form", { name: "Odłączenie konta Google" });
  await poHydratacji(odlaczenie);
  await odlaczenie.getByRole("button", { name: "Odłącz Google" }).click();
  await expect(odlaczenie.locator('[data-stan="blad"]')).toContainText(
    "wymaga sesji z silnego logowania",
  );
  await expect(page.getByTestId("konta-google").locator("li")).toHaveCount(1);
  // logowanie przez Google prowadzi do tego samego konta
  await wyloguj(page);
  await page.goto("/konto");
  await kliknijGoogle(page);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".dane-konta")).toContainText(kto.email);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await page.getByRole("button", { name: "Odłącz Google" }).click();
  await expect(page.locator('[data-google="brak"]')).toBeVisible();

  // konto założone przez Google: bez hasła, z formularzem ustawienia hasła
  const g = {
    sub: `g-${randomBytes(4).toString("hex")}`,
    email: `g.${kto.email}`,
    name: "G",
    picture: "https://lh3.googleusercontent.com/a/koza-testowa",
  };
  await wyloguj(page);
  await zaloguj(page, g);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await expect(page.getByText("Google to jedyny sposób logowania")).toBeVisible();
  // zdjęcie z profilu Google trafia do kopii danych (audyt K5)
  const kopiaG = (await (await page.request.get("/konto/eksport")).json()) as {
    konto: { zdjecie: string | null };
  };
  expect(kopiaG.konto.zdjecie).toBe(g.picture);
  await wyslij(
    page,
    "ustawienie-hasla",
    { "Nowe hasło": HASLO, "Nowe hasło jeszcze raz": HASLO },
    "Ustaw hasło",
  );
  await expect(page.getByTestId("ustawienie-hasla")).toHaveCount(0);
  await expect(page.getByTestId("zmiana-hasla")).toBeVisible();
  expect((await wiadomosc(g.email, /nowy sposób logowania/)).tekst).toContain("logowania: hasło");
  await wyloguj(page);
  await zalogujEmailem(page, g.email, HASLO);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
});

test("Google na adres niepotwierdzonego konta e-mailowego: bez przejęcia, komunikat", async ({
  page,
}) => {
  // Profilaktycznie (rozmowa 01, 24.12.2026): test z 7–8 krokami nawigacji i logowania, jak
  // te, które przekroczyły 60 s na runnerze macOS; log bramki nie podaje czasów zielonych testów.
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  // ktoś zakłada konto na cudzy adres i go nie potwierdza
  await page.goto("/konto?widok=rejestracja");
  await wyslij(
    page,
    "rejestracja",
    {
      "Nazwa (widoczna tylko na koncie)": "Napastnik",
      "Adres e-mail": kto.email,
      Hasło: HASLO,
      "Hasło jeszcze raz": HASLO,
    },
    "Załóż konto",
  );
  await wiadomosc(kto.email, /potwierdzenie adresu e-mail/);
  // właściciel adresu loguje się przez Google: brak cichego połączenia z kontem napastnika
  const sub = `g-${randomBytes(4).toString("hex")}`;
  await fetch(`${OIDC}/__uzytkownik`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ sub, email: kto.email, name: "Właściciel" }),
  });
  await page.goto("/konto");
  await kliknijGoogle(page);
  await expect(page).toHaveURL(/error=account_not_linked/, { timeout: 20_000 });
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="blad"]')).toContainText("nie jest połączone z Google");
  // właściciel ustawia nowe hasło z linku: adres potwierdzony, hasło napastnika nie działa,
  // a logowanie Google łączy się z kontem
  await page.goto("/konto?widok=reset");
  await wyslij(page, "reset-hasla", { "Adres e-mail": kto.email }, "Wyślij link");
  await page.goto(link(await wiadomosc(kto.email, /nowego hasła/)));
  const nowe = "hasło właściciela 2026";
  await wyslij(
    page,
    "nowe-haslo",
    { "Nowe hasło": nowe, "Nowe hasło jeszcze raz": nowe },
    "Ustaw nowe hasło",
  );
  await expect(page).toHaveURL(/komunikat=haslo-ustawione/);
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page.locator('[data-stan="blad"]')).toContainText("Nieprawidłowy");
  // #230 (pełny E6): logowanie Google nie łączy się z kontem po samym adresie e-mail, także
  // potwierdzonym; właściciel adresu loguje się nowym hasłem i łączy Google w „Moje konto”
  await page.goto("/konto");
  await kliknijGoogle(page);
  await expect(page).toHaveURL(/error=account_not_linked/, { timeout: 20_000 });
  await zalogujEmailem(page, kto.email, nowe);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".dane-konta")).toContainText("(potwierdzony)");
});

test("dane konta: obserwowane i strategie z API, kopia JSON bez tokenów", async ({
  page,
  browser,
}) => {
  // drugie konto z własną sesją i adresem: jego e-mail, nazwa i adres nie mogą trafić do kopii
  // danych pierwszego (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 30)
  const inny = nowy();
  const kontekstInnego = await browser.newContext();
  const stronaInnego = await kontekstInnego.newPage();
  await gosc(stronaInnego, inny.ip);
  await zarejestrujIPotwierdz(stronaInnego, inny);
  await kontekstInnego.close();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/konto?sekcja=dane");
  await expect(page.getByTestId("obserwowane")).toContainText("BTC (Bitcoin)");
  await expect(page.getByTestId("strategie")).toContainText("EMA 20 i 50 na BTC");
  await expect(
    page.locator('[data-sekcja="dane"]').getByRole("link", { name: "polityka prywatności" }),
  ).toHaveAttribute("href", "/prywatnosc");
  await stanWidoku(page, "konto-dane");
  const wywolania = (await zadaniaApi()).filter((z) => z.sciezka.startsWith("/v1/me/"));
  expect(wywolania.map((z) => z.sciezka).sort()).toEqual(["/v1/me/strategies", "/v1/me/watchlist"]);
  expect(wywolania.every((z) => z.token)).toBe(true);
  const odp = await page.request.get("/konto/eksport");
  expect(odp.status()).toBe(200);
  expect(odp.headers()["content-disposition"]).toContain("attachment");
  expect(odp.headers()["cache-control"]).toContain("no-store");
  const tekst = await odp.text();
  const dane = JSON.parse(tekst) as {
    konto: {
      email: string;
      zdjecie: string | null;
      logowanie: { konta_google: unknown[] };
      sesje: {
        przegladarka: string | null;
        adres: string | null;
        wygasa: string;
        wygasla: boolean;
        biezaca: boolean;
      }[];
    };
    obserwowane: { assets: string[] };
  };
  expect(dane.konto.email).toBe(kto.email);
  // komplet danych (audyt K5): zdjęcie (konto e-mailowe: brak), konta Google, pełny User-Agent
  expect(dane.konto.zdjecie).toBeNull();
  expect(dane.konto.logowanie.konta_google).toEqual([]);
  expect(dane.konto.sesje[0]?.przegladarka).toContain("Mozilla/5.0");
  expect(dane.konto.sesje[0]?.adres).toBe(kto.ip);
  expect(dane.konto.sesje[0]).toMatchObject({ wygasla: false, biezaca: true });
  expect(Date.parse(dane.konto.sesje[0]?.wygasa ?? "")).toBeGreaterThan(Date.now());
  expect(dane.obserwowane.assets).toHaveLength(2);
  // bez kluczy z tokenami i skrótami haseł (sesje i konta Google tylko jako opis)
  expect(tekst).not.toMatch(/"[a-z_]*(token|password|secret)[a-z_]*"\s*:/i);
  expect(tekst).not.toContain("accountId");
  expect(tekst).not.toContain(inny.email);
  expect(tekst).not.toContain(inny.nazwa);
  if (inny.ip !== kto.ip) expect(tekst).not.toContain(`"${inny.ip}"`);
  expect(dane.konto.sesje.every((x) => x.adres === kto.ip)).toBe(true);
  // bez sesji: 401
  await wyloguj(page);
  expect((await page.request.get("/konto/eksport")).status()).toBe(401);
});

test("obserwowanie aktywa i zapis strategii trafiają do „Moje konto” (F1)", async ({ page }) => {
  // Profilaktycznie (rozmowa 01, 24.12.2026): test z 7–8 krokami nawigacji i logowania, jak
  // te, które przekroczyły 60 s na runnerze macOS; log bramki nie podaje czasów zielonych testów.
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  // konto bez zapisu widzi listę z atrapy (BTC i ETH): BTC jest już obserwowane
  await page.goto(`/aktywa/${BTC}`);
  const obserwowanie = page.getByTestId("obserwowanie");
  await obserwowanie.getByRole("button", { name: "Usuń z obserwowanych" }).click();
  await expect(obserwowanie.locator('[data-stan="ok"]')).toContainText("Usunięte z obserwowanych");
  await page.goto("/konto?sekcja=dane");
  await expect(page.getByTestId("obserwowane")).not.toContainText("BTC (Bitcoin)");
  await expect(page.getByTestId("obserwowane")).toContainText("ETH");
  await page.goto(`/aktywa/${BTC}`);
  await obserwowanie.getByRole("button", { name: "Dodaj do obserwowanych" }).click();
  await expect(obserwowanie.locator('[data-stan="ok"]')).toContainText("Dodane do obserwowanych");
  const zapisy = (await zadaniaApi()).filter(
    (z) => z.sciezka === "/v1/me/watchlist" && z.metoda === "PUT",
  );
  expect(zapisy.map((z) => z.cialo)).toEqual([{ assets: [ETH] }, { assets: [ETH, BTC] }]);
  await page.goto("/konto?sekcja=dane");
  await expect(page.getByTestId("obserwowane")).toContainText("BTC (Bitcoin)");

  // Laboratorium: zapis pojawia się dopiero przy wyniku testu
  await page.goto("/laboratorium");
  await expect(page.getByTestId("zapis-strategii")).toHaveCount(0);
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  const zapis = page.getByTestId("zapis-strategii");
  await zapis.getByLabel("Nazwa strategii").fill("Moja EMA z laboratorium");
  await zapis.getByRole("button", { name: "Zapisz strategię na koncie" }).click();
  await expect(zapis.locator('[data-stan="ok"]')).toContainText("Strategia zapisana");
  const wyslane = (await zadaniaApi()).filter(
    (z) => z.sciezka === "/v1/me/strategies" && z.metoda === "POST",
  );
  expect(wyslane).toHaveLength(1);
  expect(wyslane[0]?.cialo).toMatchObject({
    name: "Moja EMA z laboratorium",
    strategy: { type: "ema_cross" },
    costs: {},
  });
  await page.goto("/konto?sekcja=dane");
  await expect(page.getByTestId("strategie")).toContainText("Moja EMA z laboratorium");
  await expect(page.getByTestId("strategie")).toContainText("Przecięcie EMA");

  // usunięcie zapisanej strategii (polityka prywatności: „do usunięcia przez użytkownika”;
  // audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 35)
  const moja = page.getByTestId("strategie").getByRole("listitem").filter({
    hasText: "Moja EMA z laboratorium",
  });
  const usunieciaStrategii = async () =>
    (await zadaniaApi()).filter(
      (z) => z.metoda === "DELETE" && z.sciezka.startsWith("/v1/me/strategies/"),
    );
  // bez potwierdzenia: przeglądarka nie wysyła formularza (pole wymagane) …
  await moja.getByRole("button", { name: "Usuń strategię" }).click();
  await expect(page.getByTestId("strategie")).toContainText("Moja EMA z laboratorium");
  // … a formularz bez `required` odrzuca serwer (zasada 6 w spojnosc.md); żadnego DELETE
  await moja.getByRole("checkbox").evaluate((pole) => pole.removeAttribute("required"));
  await moja.getByRole("button", { name: "Usuń strategię" }).click();
  await expect(moja.getByRole("alert")).toContainText("Zaznacz potwierdzenie");
  expect(await usunieciaStrategii()).toHaveLength(0);
  await moja.getByRole("checkbox", { name: /usunięcia strategii nie da się cofnąć/ }).check();
  await moja.getByRole("button", { name: "Usuń strategię" }).click();
  await expect(page.getByTestId("strategie")).not.toContainText("Moja EMA z laboratorium");
  await expect(page.getByTestId("strategie")).toContainText("EMA 20 i 50 na BTC");
  const usuniecia = await usunieciaStrategii();
  expect(usuniecia).toHaveLength(1);
  // identyfikator zapisanej strategii (z odpowiedzi API), nie strategii z danych atrapy
  expect(usuniecia[0]?.sciezka).toMatch(/^\/v1\/me\/strategies\/[0-9a-f-]{36}$/);
  expect(usuniecia[0]?.sciezka).not.toContain("6f1c2a3b-4d5e-4f60-8a71-92b3c4d5e6f7");
  expect(usuniecia[0]?.token).toBe(true);

  // każde ciasteczko zalogowanej przeglądarki jest opisane w polityce prywatności
  // (recenzja audytu 12.12.2026, „audyt-konto-dane.md”, ust. 2)
  const nazwy = (await page.context().cookies()).map((c) => c.name.replace(/^__Secure-/, ""));
  expect(nazwy).toContain("better-auth.session_token");
  await page.goto("/prywatnosc");
  const opisane = await page.getByTestId("lista-ciasteczek").locator("code").allTextContents();
  for (const nazwa of nazwy) expect(opisane).toContain(nazwa);
});

test("konto papierowe: z wyniku testu w Laboratorium do stanu w „Moje konto” (BA7)", async ({
  page,
}) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/laboratorium");
  await expect(page.getByTestId("konto-papierowe-test")).toHaveCount(0);
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  const formularz = page.getByTestId("konto-papierowe-test");
  await formularz.getByLabel("Nazwa konta papierowego").fill("Pomysł na papier");
  await formularz.getByRole("button", { name: "Włącz na koncie papierowym" }).click();
  await expect(formularz.locator('[data-stan="ok"]')).toContainText("Pieniądze są wirtualne");
  const wyslane = (await zadaniaApi()).filter((z) => z.sciezka === "/v1/me/paper-accounts");
  expect(wyslane).toHaveLength(1);
  // to samo zapytanie, które dało wynik: aktywo, okres i strategia
  expect(wyslane[0]?.cialo).toMatchObject({
    name: "Pomysł na papier",
    request: { strategy: { type: "ema_cross" }, initial_capital: 10000 },
  });

  await page.goto("/konto?sekcja=dane");
  const konto = page.getByTestId("stan-konta-papierowego");
  await expect(konto).toHaveCount(1);
  await expect(konto).toContainText("bez dowodu przewagi");
  // stan liczy API na żądanie, nie przy wejściu na stronę
  const odczyty = async () =>
    (await zadaniaApi()).filter((z) => z.metoda === "GET" && z.sciezka.endsWith("/paper"));
  expect(await odczyty()).toHaveLength(0);
  await konto.getByRole("button", { name: "Pokaż stan konta" }).click();
  await expect(konto.locator('[data-stan="konto-papierowe"]')).toContainText("(+1,2%)");
  await expect(konto).toContainText("Teraz: Sprzedaż: sygnał");
  expect(await odczyty()).toHaveLength(1);
  await expect(page.locator("body")).toHaveJSProperty(
    "scrollWidth",
    await page.evaluate(() => document.documentElement.clientWidth),
  );
});

test("konto papierowe: strategia ze stratą w teście dostaje odmowę z powodem", async ({ page }) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/laboratorium");
  await page.getByLabel("Kup i trzymaj").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const formularz = page.getByTestId("konto-papierowe-test");
  await formularz.getByRole("button", { name: "Włącz na koncie papierowym" }).click();
  await expect(formularz.getByRole("alert")).toContainText("strategia straciła w backteście");
});

test("Laboratorium bez logowania: zapis strategii po zalogowaniu", async ({ page }) => {
  await gosc(page, nowy().ip);
  await page.goto("/laboratorium");
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  await expect(page.locator('[data-stan="zapis-niezalogowany"]')).toBeVisible();
  await expect(page.getByTestId("zapis-strategii")).toHaveCount(0);
});

test("limit prób logowania: po 10 pomyłkach na adres kolejna próba czeka", async ({ page }) => {
  const kto = nowy();
  await gosc(page, kto.ip);
  for (let i = 0; i < 10; i++) {
    await zalogujEmailem(page, kto.email, `złe hasło numer ${i}`);
    await expect(page.locator('[data-stan="blad"]')).toContainText("Nieprawidłowy");
  }
  await zalogujEmailem(page, kto.email, "złe hasło numer 11");
  await expect(page.locator('[data-stan="blad"]')).toContainText("Za dużo prób");
});

// Audyt końcowy rozszerzenia 09.12.2026 (K3, STRIDE „CSRF” i „IDOR”): akcja serwera wywołana
// z obcym nagłówkiem `Origin` niczego nie zmienia; formularz wylogowania sesji z podstawionym
// identyfikatorem sesji innego użytkownika nie kończy cudzej sesji
test("akcje konta: obcy Origin odrzucony, cudza sesja nie do wylogowania", async ({
  page,
  browser,
}) => {
  // Test z kilkoma kontami i urządzeniami (osobne konteksty przeglądarki): 13–18 s na 4 rdzeniach,
  // 1,2–1,4 min na 1 rdzeniu; przy domyślnych 60 s padał na wolniejszym runnerze macOS
  // (main 17.12.2026, przebieg 49939374376). test.slow() daje 3 × 60 s; reszta pakietu
  // mieści się w 60 s także na 1 rdzeniu (225 testów, rozmowa koordynacyjna 17.12.2026).
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  const formularz = page.getByRole("form", { name: "Zmiana nazwy" });
  const zmien = async (nazwa: string) => {
    await formularz.getByLabel("Nazwa", { exact: true }).fill(nazwa);
    await formularz.getByRole("button", { name: "Zapisz nazwę" }).click();
  };
  // prawdziwe żądanie akcji serwera (zapis nazwy) jako wzór do odtworzenia
  let wzor: Request | undefined;
  page.on("request", (r) => {
    if (
      r.method() === "POST" &&
      new URL(r.url()).pathname === "/konto" &&
      r.headers()["next-action"]
    ) {
      wzor ??= r;
    }
  });
  await zmien("Pierwsza Koza");
  await expect(formularz.locator('[data-stan="ok"]')).toContainText("Nazwa zapisana");
  expect(wzor).toBeDefined();
  const zadanie = wzor as Request;
  const naglowki = Object.fromEntries(
    Object.entries(await zadanie.allHeaders()).filter(
      ([k]) => !k.startsWith(":") && !["content-length", "origin", "cookie"].includes(k),
    ),
  );
  const tresc = (zadanie.postDataBuffer() ?? Buffer.alloc(0)).toString("utf8");
  expect(tresc).toContain("Pierwsza Koza");
  // to samo żądanie z ciasteczkiem sesji (page.request dzieli je z kartą), inną nazwą i danym
  // Origin; Chromium nie pozwala podmienić Origin w żądaniu karty, więc odtwarzamy je wprost
  const odtworz = (origin: string, nazwa: string) =>
    page.request.post(zadanie.url(), {
      headers: { ...naglowki, origin },
      data: Buffer.from(tresc.replace("Pierwsza Koza", nazwa), "utf8"),
      maxRedirects: 0,
    });
  // obcy Origin: Next.js porównuje Origin z Host i nie wykonuje akcji (CSRF)
  expect((await odtworz("https://napastnik.example", "Obca Koza")).status()).toBe(500);
  await page.goto("/konto");
  await gotowyWidok(page);
  await expect(page.locator(".dane-konta")).toContainText("Pierwsza Koza");
  await expect(page.locator(".dane-konta")).not.toContainText("Obca Koza");
  // kontrola testu: to samo odtworzenie z własnym Origin zmienia nazwę
  expect((await odtworz(PANEL, "Własna Koza")).status()).toBe(200);
  await page.goto("/konto");
  await gotowyWidok(page);
  await expect(page.locator(".dane-konta")).toContainText("Własna Koza");

  // druga osoba z własną sesją na innym urządzeniu
  const obcy = nowy();
  const kontekstB = await browser.newContext({
    baseURL: PANEL,
    extraHTTPHeaders: { "x-goatcash-client-ip": obcy.ip },
  });
  const b = await kontekstB.newPage();
  await zarejestrujIPotwierdz(b, obcy);
  const drugieB = await drugieUrzadzenie(browser, "203.0.113.11", obcy.email);
  await b.goto(`${PANEL}/konto?sekcja=bezpieczenstwo`);
  await gotowyWidok(b);
  const idB = await b
    .getByTestId("sesje")
    .locator('input[name="sesja"]')
    .first()
    .getAttribute("value");
  expect(idB).toBeTruthy();
  // A ma drugie urządzenie (formularz wylogowania), w którym podstawia identyfikator sesji B
  const drugieA = await drugieUrzadzenie(browser, "203.0.113.12", kto.email);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  await page
    .getByTestId("sesje")
    .locator('input[name="sesja"]')
    .first()
    .evaluate((el, id) => {
      (el as HTMLInputElement).value = id;
    }, idB ?? "");
  await page.getByRole("button", { name: "Wyloguj tę sesję" }).first().click();
  await expect(page.getByTestId("sesje").locator('[data-stan="blad"]')).toContainText(
    "Tej sesji już nie ma",
  );
  // sesja B na drugim urządzeniu trwa, sesja drugiego urządzenia A też
  await drugieB.druga.reload();
  await gotowyWidok(drugieB.druga);
  await expect(drugieB.druga.locator('[data-stan="zalogowany"]')).toBeVisible();
  await drugieA.druga.reload();
  await gotowyWidok(drugieA.druga);
  await expect(drugieA.druga.locator('[data-stan="zalogowany"]')).toBeVisible();
  await Promise.all([kontekstB.close(), drugieB.kontekst.close(), drugieA.kontekst.close()]);
});

// --- pełny E6 (rozmowa 02): TOTP i passkeys (E6-1, E6-2, E6-10) ---------------------------

/** Kod TOTP (RFC 6238: SHA-1, 30 s, 6 cyfr) z klucza base32, liczony niezależnie od Better
 * Auth (wartość referencyjna testu). */
function kodTotp(sekret: string, teraz = Date.now()): string {
  const alfabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bity = "";
  for (const z of sekret.replace(/=+$/, "").toUpperCase()) {
    bity += alfabet.indexOf(z).toString(2).padStart(5, "0");
  }
  const bajty = Buffer.from((bity.match(/.{8}/g) ?? []).map((b) => Number.parseInt(b, 2)));
  const licznik = Buffer.alloc(8);
  licznik.writeBigUInt64BE(BigInt(Math.floor(teraz / 1000 / 30)));
  const hmac = createHmac("sha1", bajty).update(licznik).digest();
  const o = (hmac.at(-1) ?? 0) & 0xf;
  const liczba = (hmac.readUInt32BE(o) & 0x7fffffff) % 1_000_000;
  return liczba.toString().padStart(6, "0");
}

test("TOTP: włączenie z kodem z aplikacji, logowanie hasłem wymaga kodu, kod zapasowy działa raz", async ({
  page,
}) => {
  // Rejestracja, włączenie TOTP i pięć logowań z wylogowaniem w jednym teście: przy domyślnych
  // 60 s padł na wolniejszym runnerze macOS (main ded9dc5, 24.12.2026, przebieg 51552589484,
  // „Test timeout of 60000ms exceeded” po 1,1 min). Jak test sesji wyżej: test.slow() (3 × 60 s).
  test.slow();
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  const wlacz = page.getByTestId("totp-wlacz");
  await poHydratacji(wlacz);
  await wlacz.getByLabel("Hasło", { exact: true }).fill("złe hasło 2026 xx");
  await wlacz.getByRole("button", { name: "Włącz weryfikację dwuetapową" }).click();
  await expect(wlacz.locator('[data-stan="blad"]')).toContainText("Hasło jest niepoprawne");
  await wlacz.getByLabel("Hasło", { exact: true }).fill(HASLO);
  await wlacz.getByRole("button", { name: "Włącz weryfikację dwuetapową" }).click();
  const sekret = (await page.getByTestId("totp-sekret").textContent())?.trim() ?? "";
  expect(sekret).toMatch(/^[A-Z2-7]{16,}$/);
  const zapasowe = await page.getByTestId("totp-kody").locator("code").allTextContents();
  expect(zapasowe.length).toBeGreaterThanOrEqual(5);
  const potwierdz = page.getByTestId("totp-potwierdz");
  await potwierdz
    .getByLabel("Kod z aplikacji (6 cyfr)")
    .fill("000000" === kodTotp(sekret) ? "111111" : "000000");
  await potwierdz.getByRole("button", { name: "Potwierdź i włącz" }).click();
  await expect(potwierdz.locator('[data-stan="blad"]')).toBeVisible();
  await potwierdz.getByLabel("Kod z aplikacji (6 cyfr)").fill(kodTotp(sekret));
  await potwierdz.getByRole("button", { name: "Potwierdź i włącz" }).click();
  // po potwierdzeniu strona odświeża stan konta: sekcja pokazuje włączony drugi składnik
  await expect(page.getByTestId("totp-wlaczone")).toBeVisible();
  await stanWidoku(page, "konto-totp-wlaczone");

  // logowanie hasłem: bez kodu nie ma sesji
  await page.goto("/konto");
  await wyloguj(page);
  await zalogujEmailem(page, kto.email, HASLO);
  await expect(page).toHaveURL(/widok=kod/);
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible(PO_AKCJI);
  await stanWidoku(page, "konto-kod-logowania");
  await wyslij(
    page,
    "logowanie-kod",
    { "Kod z aplikacji (6 cyfr) albo kod zapasowy": "123" },
    "Potwierdź kod",
  );
  await expect(page.getByTestId("logowanie-kod").locator('[data-stan="blad"]')).toBeVisible();
  await wyslij(
    page,
    "logowanie-kod",
    { "Kod z aplikacji (6 cyfr) albo kod zapasowy": kodTotp(sekret) },
    "Potwierdź kod",
  );
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);

  // kod zapasowy: działa raz
  for (const proba of [0, 1]) {
    await page.goto("/konto");
    await wyloguj(page);
    await zalogujEmailem(page, kto.email, HASLO);
    await expect(page).toHaveURL(/widok=kod/);
    await wyslij(
      page,
      "logowanie-kod",
      { "Kod z aplikacji (6 cyfr) albo kod zapasowy": zapasowe[0] ?? "" },
      "Potwierdź kod",
    );
    if (proba === 0) {
      await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
    } else {
      await expect(page.getByTestId("logowanie-kod").locator('[data-stan="blad"]')).toBeVisible();
    }
  }

  // wyłączenie: konto z hasłem musi je podać (recenzja 02 C, R2)
  await wyslij(
    page,
    "logowanie-kod",
    { "Kod z aplikacji (6 cyfr) albo kod zapasowy": kodTotp(sekret) },
    "Potwierdź kod",
  );
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible(PO_AKCJI);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  const wylacz = page.getByRole("form", { name: "Wyłączenie weryfikacji dwuetapowej" });
  await poHydratacji(wylacz);
  await wylacz.getByLabel("Hasło", { exact: true }).fill("złe hasło 2026 xx");
  await wylacz.getByRole("button", { name: "Wyłącz weryfikację dwuetapową" }).click();
  await expect(wylacz.locator('[data-stan="blad"]')).toContainText("Hasło jest niepoprawne");
  await wylacz.getByLabel("Hasło", { exact: true }).fill(HASLO);
  await wylacz.getByRole("button", { name: "Wyłącz weryfikację dwuetapową" }).click();
  await expect(page.getByTestId("totp-wlacz")).toBeVisible();
  // powiadomienie e-mail o włączeniu drugiego składnika (recenzja 02 C, R3)
  await wiadomosc(kto.email, /nowy sposób logowania/);
  // i o jego wyłączeniu (E6): link do strony konta, bez tokenu
  const wylaczenie = await wiadomosc(kto.email, /wyłączono weryfikację dwuetapową/);
  expect(wylaczenie.tekst).toContain("wyłączono weryfikację dwuetapową (TOTP)");
  expect(link(wylaczenie)).toBe("/konto?sekcja=bezpieczenstwo");
});

test("passkey: dodanie kluczem wirtualnym, logowanie bez hasła, usunięcie", async ({ browser }) => {
  // WebAuthn nie działa na adresie IP: panel w trybie testowym przyjmuje passkeys na localhost
  const kontekst = await browser.newContext({ baseURL: PANEL.replace("127.0.0.1", "localhost") });
  const page = await kontekst.newPage();
  const kto = nowy();
  await gosc(page, kto.ip);
  const cdp = await kontekst.newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  const { authenticatorId } = await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
    },
  });
  await zarejestrujIPotwierdz(page, kto);
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  const dodaj = page.getByTestId("passkey-dodaj");
  await poHydratacji(dodaj);
  await dodaj.getByLabel("Nazwa klucza (np. „Laptop”)").fill("Wirtualny");
  // ponowne potwierdzenie hasłem (recenzja 02 C, R3): złe hasło zatrzymuje przed WebAuthn,
  // klucz wirtualny nie dostaje żadnego żądania
  await dodaj.getByLabel("Hasło", { exact: true }).fill("złe hasło 2026 xx");
  await dodaj.getByRole("button", { name: "Dodaj klucz (passkey)" }).click();
  await expect(dodaj.locator('[data-stan="blad"]')).toContainText("Hasło jest niepoprawne");
  const { credentials } = await cdp.send("WebAuthn.getCredentials", { authenticatorId });
  expect(credentials).toHaveLength(0);
  await expect(page.getByTestId("passkeys").locator("li")).toHaveCount(0);
  await dodaj.getByLabel("Hasło", { exact: true }).fill(HASLO);
  await dodaj.getByRole("button", { name: "Dodaj klucz (passkey)" }).click();
  await expect(dodaj.locator('[data-stan="ok"]')).toContainText("Klucz dodany");
  expect((await cdp.send("WebAuthn.getCredentials", { authenticatorId })).credentials).toHaveLength(
    1,
  );
  await page.reload();
  await gotowyWidok(page);
  await expect(page.getByTestId("passkeys")).toContainText("Wirtualny");
  await wiadomosc(kto.email, /nowy sposób logowania/);

  await wyloguj(page);
  await gotowyWidok(page);
  const logowanie = page.getByTestId("passkey-logowanie");
  await poHydratacji(logowanie);
  await logowanie.getByRole("button", { name: "Zaloguj kluczem (passkey)" }).click();
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible({ timeout: 20_000 });

  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  await page.getByRole("button", { name: "Usuń klucz" }).click();
  await expect(page.getByTestId("passkeys").locator("li")).toHaveCount(0);
  await kontekst.close();
});

test("passkey na koncie Google z TOTP: potwierdzenie kodem z aplikacji (recenzja 02 C, R3)", async ({
  page,
}) => {
  await nowaKoza(page);
  // klucz wirtualny: przeglądarka nie pokaże okna systemowego, gdy ceremonia jednak ruszy
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  const { authenticatorId } = await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
    },
  });
  await page.goto("/konto?sekcja=bezpieczenstwo");
  await gotowyWidok(page);
  const wlacz = page.getByTestId("totp-wlacz");
  await poHydratacji(wlacz);
  // konto bez hasła: TOTP bez pola hasła (allowPasswordless, świeża sesja)
  await expect(wlacz.getByLabel("Hasło", { exact: true })).toHaveCount(0);
  await wlacz.getByRole("button", { name: "Włącz weryfikację dwuetapową" }).click();
  const sekret = (await page.getByTestId("totp-sekret").textContent())?.trim() ?? "";
  const potwierdz = page.getByTestId("totp-potwierdz");
  await potwierdz.getByLabel("Kod z aplikacji (6 cyfr)").fill(kodTotp(sekret));
  await potwierdz.getByRole("button", { name: "Potwierdź i włącz" }).click();
  await expect(page.getByTestId("totp-wlaczone")).toBeVisible();

  const dodaj = page.getByTestId("passkey-dodaj");
  await poHydratacji(dodaj);
  await expect(dodaj.getByLabel("Hasło", { exact: true })).toHaveCount(0);
  const kod = dodaj.getByLabel("Kod z aplikacji (6 cyfr)");
  await kod.fill(kodTotp(sekret) === "000000" ? "111111" : "000000");
  await dodaj.getByRole("button", { name: "Dodaj klucz (passkey)" }).click();
  await expect(dodaj.locator('[data-stan="blad"]')).toContainText("Kod jest niepoprawny");
  expect((await cdp.send("WebAuthn.getCredentials", { authenticatorId })).credentials).toHaveLength(
    0,
  );
  // dobry kod przechodzi potwierdzenie; dalej ceremonia WebAuthn, która na adresie IP nie
  // ruszy (passkeys w trybie testowym tylko na localhost, test wyżej), więc klucza nie ma
  await kod.fill(kodTotp(sekret));
  await dodaj.getByRole("button", { name: "Dodaj klucz (passkey)" }).click();
  await expect(dodaj.locator('[data-stan="blad"]')).toContainText(
    "Dodanie klucza przerwane albo nieobsługiwane",
  );
  expect((await cdp.send("WebAuthn.getCredentials", { authenticatorId })).credentials).toHaveLength(
    0,
  );
  // przerwana ceremonia nie zostawia wyzwania rejestracji (recenzja audytu panelu, R2)
  await expect
    .poll(async () =>
      (await page.context().cookies()).filter((c) => c.name.endsWith("better-auth-passkey")),
    )
    .toEqual([]);
  // wyłączenie TOTP na koncie bez hasła wymaga kodu: sama świeża sesja omijałaby potwierdzenie
  // przy dodaniu passkey (recenzja audytu panelu, R1)
  const wylacz = page.getByRole("form", { name: "Wyłączenie weryfikacji dwuetapowej" });
  await poHydratacji(page.getByTestId("totp-wlaczone").locator("[data-gotowy]").first());
  // bez kodu: serwer odrzuca (pole `required` zdjęte, żeby sprawdzić serwer, nie przeglądarkę)
  await wylacz
    .getByLabel("Kod z aplikacji (6 cyfr)")
    .evaluate((e) => e.removeAttribute("required"));
  await wylacz.getByRole("button", { name: "Wyłącz weryfikację dwuetapową" }).click();
  await expect(wylacz.locator('[data-stan="blad"]')).toContainText("Kod ma 6 cyfr.");
  await expect(page.getByTestId("totp-wlaczone")).toBeVisible();
  await wylacz.getByLabel("Kod z aplikacji (6 cyfr)").fill(kodTotp(sekret));
  await wylacz.getByRole("button", { name: "Wyłącz weryfikację dwuetapową" }).click();
  await expect(page.getByTestId("totp-wlacz")).toBeVisible();
});

// --- Pełny E6 (rozmowa 02): profil z API, zgody, konto zablokowane, panel administratora ----

/** Nowe konto Google (atrapa OIDC) zalogowane w scenariuszu „dane”. */
async function nowaKoza(page: Page) {
  const kto = nowy();
  await gosc(page, kto.ip);
  await zaloguj(page, { sub: `e6-${kto.email}`, email: kto.email, name: kto.nazwa });
  return kto;
}

const sekcjeKonta = (page: Page) => page.getByRole("navigation", { name: "Sekcje konta" });

test("profil z API: zmiana ustawień, tylko zmienione pola, bez sekcji administratora", async ({
  page,
}) => {
  await nowaKoza(page);
  const ustawienia = page.getByTestId("ustawienia-profilu");
  await expect(ustawienia).toContainText("polski");
  await expect(ustawienia).toContainText("Europe/Warsaw");
  await expect(ustawienia).toContainText("nie wybrano");
  await expect(ustawienia).toContainText("użytkownik");
  const f = page.getByTestId("profil-api");
  await poHydratacji(f);
  await f.getByLabel("Nazwa wyświetlana (opcjonalna)").fill("  Koza z grani  ");
  await f.getByLabel("Język").selectOption({ label: "angielski" });
  await f.getByLabel("Strefa czasowa").selectOption("America/New_York");
  await f.getByLabel("Profil ryzyka").selectOption({ label: "zrównoważony" });
  await f.getByRole("button", { name: "Zapisz profil" }).click();
  await expect(f.locator('[data-stan="ok"]')).toHaveText("Profil zapisany.");
  await expect(ustawienia).toContainText("Koza z grani");
  await expect(ustawienia).toContainText("angielski");
  await expect(ustawienia).toContainText("America/New_York");
  await expect(ustawienia).toContainText("zrównoważony");
  // pola formularza po zapisie pokazują zapisane wartości (nie wartości sprzed zapisu)
  await expect(f.getByLabel("Język")).toHaveValue("en");
  await expect(f.getByLabel("Strefa czasowa")).toHaveValue("America/New_York");
  await expect(f.getByLabel("Profil ryzyka")).toHaveValue("zrownowazony");
  await expect(f.getByLabel("Nazwa wyświetlana (opcjonalna)")).toHaveValue("Koza z grani");
  const patch = (await zadaniaApi()).filter((z) => z.metoda === "PATCH");
  expect(patch).toHaveLength(1);
  expect(patch[0]).toMatchObject({
    sciezka: "/v1/me",
    token: true,
    cialo: {
      display_name: "Koza z grani",
      language: "en",
      timezone: "America/New_York",
      risk_profile: "zrownowazony",
    },
  });
  // to samo jeszcze raz: bez zapytania zmieniającego; potem tylko jedno pole
  await f.getByRole("button", { name: "Zapisz profil" }).click();
  await expect(f.locator('[data-stan="ok"]')).toContainText("Bez zmian");
  await f.getByLabel("Nazwa wyświetlana (opcjonalna)").fill("");
  await f.getByRole("button", { name: "Zapisz profil" }).click();
  await expect(f.locator('[data-stan="ok"]')).toHaveText("Profil zapisany.");
  await expect(ustawienia).toContainText("brak (używana jest nazwa konta)");
  const zmiany = (await zadaniaApi()).filter((z) => z.metoda === "PATCH").map((z) => z.cialo);
  expect(zmiany).toEqual([expect.anything(), { display_name: null }]);
  await stanWidoku(page, "konto-profil-api");
  // zwykły użytkownik: bez sekcji administratora, także pod jej adresem
  await expect(sekcjeKonta(page).getByRole("link")).toHaveText([
    "Profil",
    "Bezpieczeństwo",
    "Zgody",
    "Dane",
  ]);
  await page.goto("/konto?sekcja=admin");
  await expect(page.locator("#tytul-sekcji")).toHaveText("Profil");
  await expect(page.locator('[data-sekcja="admin"]')).toHaveCount(0);
  expect((await zadaniaApi()).some((z) => z.sciezka.startsWith("/v1/admin/"))).toBe(false);
});

test("zgody: udzielenie i wycofanie z wersją tekstu, nieaktualna wersja (409), kopia danych", async ({
  page,
}) => {
  await nowaKoza(page);
  await sekcjeKonta(page).getByRole("link", { name: "Zgody" }).click();
  await expect(page).toHaveURL(/sekcja=zgody/);
  const zgody = page.getByTestId("zgody");
  await expect(zgody.locator("[data-zgoda]")).toHaveCount(2);
  await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText("brak odpowiedzi");
  await expect(zgody).toContainText("Wersja tekstu: 2026-12-17");
  const prywatnosc = page.getByTestId("zgoda-prywatnosc");
  await poHydratacji(prywatnosc);
  await prywatnosc.getByRole("button", { name: "Udziel zgody" }).click();
  await expect(prywatnosc.locator('[data-stan="ok"]')).toHaveText("Zgoda udzielona.");
  await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText("Stan: udzielona");
  await stanWidoku(page, "konto-zgody");
  await prywatnosc.getByRole("button", { name: "Wycofaj zgodę" }).click();
  await expect(prywatnosc.locator('[data-stan="ok"]')).toHaveText("Zgoda wycofana.");
  await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText("Stan: wycofana");
  const put = (await zadaniaApi()).filter((z) => z.metoda === "PUT");
  expect(put.map((z) => [z.sciezka, z.cialo, z.token])).toEqual([
    ["/v1/me/consents/prywatnosc", { granted: true, version: "2026-12-17" }, true],
    ["/v1/me/consents/prywatnosc", { granted: false, version: "2026-12-17" }, true],
  ]);
  // tekst zgody zmienił się po otwarciu strony (wersja z formularza nieaktualna): 409
  const powiadomienia = page.getByTestId("zgoda-powiadomienia");
  await powiadomienia
    .locator('input[name="wersja"]')
    .evaluate((e) => e.setAttribute("value", "2026-01-01"));
  await powiadomienia.getByRole("button", { name: "Udziel zgody" }).click();
  await expect(powiadomienia.locator('[data-stan="blad"]')).toContainText(
    "Tekst zgody zmienił się",
  );
  await expect(page.getByTestId("stan-zgody-powiadomienia")).toContainText("brak odpowiedzi");
  const kopia = (await (await page.request.get("/konto/eksport")).json()) as {
    zgody: { items: { kind: string; granted: boolean; at: string | null }[] };
  };
  expect(kopia.zgody.items.map((z) => [z.kind, z.granted, z.at !== null])).toEqual([
    ["prywatnosc", false, true],
    ["powiadomienia", false, false],
  ]);
});

test("konto zablokowane: komunikat, tylko wycofanie zgody, profil bez zmian", async ({ page }) => {
  await nowaKoza(page);
  await page.goto("/konto?sekcja=zgody");
  const prywatnosc = page.getByTestId("zgoda-prywatnosc");
  await poHydratacji(prywatnosc);
  await prywatnosc.getByRole("button", { name: "Udziel zgody" }).click();
  await expect(prywatnosc.locator('[data-stan="ok"]')).toHaveText("Zgoda udzielona.");
  await scenariusz("konto-zablokowane");
  try {
    await page.goto("/konto");
    const komunikat = page.locator('[data-stan="zablokowane"]');
    await expect(komunikat).toContainText("Konto zablokowane przez administratora");
    await expect(komunikat).toContainText("wycofanie zgód, kopia danych");
    await expect(page.getByTestId("profil-api")).toHaveCount(0);
    await expect(page.locator('[data-sekcja="profil"]')).toContainText(
      "Zmiana profilu jest niedostępna przy zablokowanym koncie.",
    );
    // usunięcie konta zostaje dostępne
    await expect(page.getByRole("button", { name: /Usuń konto/ })).toBeVisible();
    await stanWidoku(page, "konto-zablokowane");
    await page.goto("/konto?sekcja=zgody");
    await expect(komunikat).toBeVisible();
    await expect(page.getByTestId("zgoda-powiadomienia")).toHaveCount(0);
    await expect(page.locator('[data-zgoda="powiadomienia"]')).toContainText(
      "Udzielenie zgody jest niedostępne przy zablokowanym koncie.",
    );
    const wycofanie = page.getByTestId("zgoda-prywatnosc");
    await poHydratacji(wycofanie);
    await wycofanie.getByRole("button", { name: "Wycofaj zgodę" }).click();
    // po wycofaniu zablokowane konto nie ma już czynności przy tej zgodzie (tylko opis)
    await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText("Stan: wycofana");
    await expect(wycofanie).toHaveCount(0);
    await expect(page.locator('[data-zgoda="prywatnosc"]')).toContainText(
      "Udzielenie zgody jest niedostępne przy zablokowanym koncie.",
    );
    expect((await zadaniaApi()).filter((z) => z.metoda === "PUT").map((z) => z.cialo)).toEqual([
      { granted: false, version: "2026-12-17" },
    ]);
    // obserwowane i strategie: odczyt działa (RODO: podgląd i kopia danych), bez stanu błędu
    await page.goto("/konto?sekcja=dane");
    await expect(page.locator('[data-sekcja="dane"]')).toBeVisible();
    await expect(page.locator('[data-sekcja="dane"] [data-stan="blad"]')).toHaveCount(0);
    // bez usuwania pojedynczych strategii (API: 403; recenzja panelu, R3)
    await expect(page.getByTestId("strategie")).toBeVisible();
    await expect(page.getByRole("button", { name: "Usuń strategię" })).toHaveCount(0);
    expect(
      (await zadaniaApi()).filter(
        (z) => z.metoda === "GET" && z.sciezka.startsWith("/v1/me/watchlist"),
      ).length,
    ).toBeGreaterThan(0);
  } finally {
    await scenariusz("dane");
  }
});

test("zgoda na poprzednią wersję tekstu: ponowne udzielenie i wycofanie (RODO art. 7 ust. 3)", async ({
  page,
}) => {
  await nowaKoza(page);
  await scenariusz("zgoda-stara");
  try {
    await page.goto("/konto?sekcja=zgody");
    await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText(
      "udzielona na poprzednią wersję tekstu",
    );
    await expect(
      page.getByTestId("zgoda-prywatnosc").getByRole("button", { name: "Udziel zgody" }),
    ).toBeVisible();
    const wycofanie = page.getByTestId("zgoda-prywatnosc-wycofanie");
    await poHydratacji(wycofanie);
    await wycofanie.getByRole("button", { name: "Wycofaj zgodę" }).click();
    await expect(page.getByTestId("stan-zgody-prywatnosc")).toContainText("Stan: wycofana");
    await expect(page.getByTestId("zgoda-prywatnosc-wycofanie")).toHaveCount(0);
    expect((await zadaniaApi()).filter((z) => z.metoda === "PUT").map((z) => z.cialo)).toEqual([
      { granted: false, version: "2026-12-17" },
    ]);
  } finally {
    await scenariusz("dane");
  }
});

test("magazyn kont niedostępny: stany błędu profilu i zgód, bez sekcji administratora", async ({
  page,
}) => {
  await nowaKoza(page);
  await scenariusz("konto-awaria");
  try {
    await page.goto("/konto");
    await expect(page.locator('[data-sekcja="profil"] [data-stan="blad"]')).toContainText(
      "Ustawienia profilu: Usługa chwilowo niedostępna",
    );
    await expect(sekcjeKonta(page).getByRole("link", { name: "Administrator" })).toHaveCount(0);
    await stanWidoku(page, "konto-awaria");
    await page.goto("/konto?sekcja=zgody");
    await expect(page.locator('[data-sekcja="zgody"] [data-stan="blad"]')).toContainText(
      "Dane kont nie są skonfigurowane.",
    );
  } finally {
    await scenariusz("dane");
  }
});

test("administrator po logowaniu samym hasłem: bez panelu, prośba o silne logowanie", async ({
  page,
}) => {
  // ADR-0004 pkt 6 (audyt 19.12.2026, A1): rola z API to administrator, ale sesja powstała
  // z hasła (link potwierdzający i logowanie hasłem bez TOTP), więc panel nie woła
  // `/v1/admin/*`, a atrapa (jak API) odpowiada 403 na token takiej sesji
  const kto = nowy();
  await gosc(page, kto.ip);
  await zarejestrujIPotwierdz(page, kto);
  await scenariusz("konto-admin");
  try {
    await page.goto("/konto?sekcja=admin");
    await expect(page.locator("#tytul-sekcji")).toHaveText("Administrator");
    const prosba = page.locator('[data-stan="silne-logowanie"]');
    await expect(prosba).toContainText("Panel administratora wymaga silnego logowania");
    await expect(prosba).toContainText("najpierw włącz weryfikację dwuetapową");
    await expect(page.locator('[data-sekcja="admin"]')).toHaveCount(0);
    expect((await zadaniaApi()).some((z) => z.sciezka.startsWith("/v1/admin/"))).toBe(false);
    await stanWidoku(page, "konto-admin-silne-logowanie");
  } finally {
    await scenariusz("dane");
  }
});

test("panel administratora: konta ze stronami, rola, blokada, dziennik audytu, 404 i 409", async ({
  page,
}) => {
  await nowaKoza(page);
  await scenariusz("konto-admin");
  try {
    await page.goto("/konto");
    await expect(page.getByTestId("ustawienia-profilu")).toContainText("administrator");
    await sekcjeKonta(page).getByRole("link", { name: "Administrator" }).click();
    await expect(page).toHaveURL(/sekcja=admin/);
    await expect(page.locator("#tytul-sekcji")).toHaveText("Administrator");
    const konta = page.getByTestId("konta-admin").locator("[data-konto]");
    await expect(konta).toHaveCount(20);
    const pierwsze = page.locator('[data-konto="uzytkownik.01@example.com"]');
    await expect(pierwsze).toContainText("Rola: użytkownik · aktywne");
    await expect(page.locator('[data-konto="uzytkownik.03@example.com"]')).toContainText(
      "zablokowane",
    );
    await stanWidoku(page, "konto-admin");
    // zmiana roli
    const rola = pierwsze.getByTestId("zmiana-roli");
    await poHydratacji(rola);
    await rola.getByLabel("Rola").selectOption({ label: "tester Pro" });
    await rola.getByRole("button", { name: "Zapisz rolę" }).click();
    await expect(rola.locator('[data-stan="ok"]')).toHaveText("Rola zapisana.");
    await expect(pierwsze).toContainText("Rola: tester Pro");
    await expect(rola.getByLabel("Rola")).toHaveValue("pro_tester");
    // panel nie oferuje roli administratora
    await expect(rola.getByLabel("Rola").locator("option")).toHaveText([
      "użytkownik",
      "tester Pro",
    ]);
    // blokada i odblokowanie
    const blokada = pierwsze.getByTestId("blokada");
    await blokada.getByRole("button", { name: "Zablokuj konto" }).click();
    await expect(blokada.locator('[data-stan="ok"]')).toHaveText("Konto zablokowane.");
    await expect(pierwsze).toContainText("Rola: tester Pro · zablokowane");
    await blokada.getByRole("button", { name: "Odblokuj konto" }).click();
    await expect(blokada.locator('[data-stan="ok"]')).toHaveText("Konto odblokowane.");
    await expect(pierwsze).toContainText("· aktywne");
    const zapisy = (await zadaniaApi()).filter((z) => z.metoda === "PUT");
    expect(zapisy.map((z) => [z.sciezka, z.cialo])).toEqual([
      ["/v1/admin/users/a0000000-0000-4000-8000-000000000001/role", { role: "pro_tester" }],
      ["/v1/admin/users/a0000000-0000-4000-8000-000000000001/block", { blocked: true }],
      ["/v1/admin/users/a0000000-0000-4000-8000-000000000001/block", { blocked: false }],
    ]);
    // jakość danych (karta E6 pkt 9): najgorsze najpierw, podsumowanie według stanu
    const dq = page.getByTestId("dq").locator("tbody tr");
    await expect(dq).toHaveCount(4);
    await expect(dq.nth(0)).toContainText("brak danych");
    await expect(dq.nth(0)).toContainText("ETH/USDT");
    await expect(dq.nth(2)).toContainText("97%");
    await expect(page.getByTestId("dq-podsumowanie")).toContainText("Brak danych: 1");
    // dziennik audytu: najnowsze najpierw, własne wpisy oznaczone
    const audyt = page.getByTestId("audyt").locator("tbody tr");
    await expect(audyt).toHaveCount(6);
    await expect(audyt.nth(0)).toContainText("Konto odblokowane");
    await expect(audyt.nth(0)).toContainText("(to konto)");
    await expect(audyt.nth(2)).toContainText("Zmiana roli: z „użytkownik” na „tester Pro”");
    await expect(audyt.nth(5)).toContainText("Zmiana roli");
    // konta we wpisach: bieżący e-mail zamiast identyfikatora (identyfikator w podpowiedzi);
    // konto usunięte: sam identyfikator (zrzut właściciela 20.12.2026)
    await expect(audyt.nth(0)).toContainText("uzytkownik.01@example.com");
    await expect(audyt.nth(4)).toContainText("admin@example.com");
    await expect(audyt.nth(4)).toContainText("uzytkownik.03@example.com");
    await expect(audyt.nth(4).getByTitle("a0000000-0000-4000-8000-000000000003")).toHaveText(
      "uzytkownik.03@example.com",
    );
    await expect(audyt.nth(3)).toContainText("a0000000-0000-4000-8000-000000000093");
    await expect(page.getByTestId("audyt")).toContainText("Zmiana profilu: język, strefa czasowa");
    // konto administratora bez formularzy
    const admin = page.locator('[data-konto="admin@example.com"]');
    await page.getByRole("link", { name: "Następne konta" }).click();
    await expect(page).toHaveURL(/po=a0000000-0000-4000-8000-000000000020/);
    await expect(konta).toHaveCount(8);
    await expect(admin).toContainText("rolę i blokadę zmienia tylko właściciel w bazie");
    await expect(admin.locator("form")).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Następne konta" })).toHaveCount(0);
    await stanWidoku(page, "konto-admin-strona-2");
    // konto awansowane równolegle na administratora: 409; usunięte równolegle: 404
    const awans = page.locator('[data-konto="awans.rownolegly@example.com"]');
    const awansRola = awans.getByTestId("zmiana-roli");
    await poHydratacji(awansRola);
    await awansRola.getByRole("button", { name: "Zapisz rolę" }).click();
    await expect(awansRola.locator('[data-stan="blad"]')).toContainText(
      "To konto jest teraz kontem administratora",
    );
    const usuniete = page.locator('[data-konto="usuniete.rownolegle@example.com"]');
    await usuniete.getByRole("button", { name: "Zablokuj konto" }).click();
    await expect(usuniete.getByTestId("blokada").locator('[data-stan="blad"]')).toContainText(
      "Tego konta już nie ma",
    );
    await page.getByRole("link", { name: "Pierwsza strona kont" }).click();
    await expect(konta).toHaveCount(20);
  } finally {
    await scenariusz("dane");
  }
});
