import { cenaZLiczby, liczba, procent } from "../lib/format";
import { ATRAPA, BTC, expect, scenariusz, test, zapiszTekst } from "./pomoc";

// G12p3, `web-kino-dane`: liczby, które rysuje scena, są liczbami z API. Wartości odniesienia
// liczy test sam, z odpowiedzi atrapy API (te same pliki co w testach E12b), bez kodu układu
// sceny (`lib/kino/uklad.ts`); z aplikacji bierze tylko formatowanie liczb (testowane w E12b).

test.beforeEach(async () => scenariusz("dane"));

type Przeglad = { items: { asset: { id: string }; change_24h: number | null }[] };
type Swiece = { items: { ts: string; close: string }[] };
type Ocena = {
  as_of: string;
  quantiles: Record<"q05" | "q25" | "q50" | "q75" | "q95", number>;
};

async function api<T>(sciezka: string): Promise<T> {
  const odp = await fetch(`${ATRAPA}${sciezka}`);
  expect(odp.status, sciezka).toBe(200);
  return (await odp.json()) as T;
}

test("Panorama: słupy grani = zmiany 24 h z przeglądu, w jednej skali", async ({ page }) => {
  const przeglad = await api<Przeglad>("/v1/market/overview");
  const zmiany = new Map(
    przeglad.items.flatMap((i) => (i.change_24h === null ? [] : [[i.asset.id, i.change_24h]])),
  );
  expect(zmiany.size).toBeGreaterThan(5);
  // skala odniesienia: od największego spadku (dół) do największego wzrostu (góra)
  const v = [...zmiany.values()];
  const gora = Math.max(0, ...v);
  const dol = Math.max(0, ...v.map((x) => -x));
  const suma = gora + dol;
  const zero = gora / suma;

  await page.goto("/rynek");
  const lista = page.locator("[data-kino-gran]");
  expect(Number(await lista.evaluate((e) => e.style.getPropertyValue("--zero")))).toBeCloseTo(
    zero,
    9,
  );
  const pary = await lista.locator(".kgran__para").evaluateAll((linki) =>
    linki.map((a) => {
      const tor = a.querySelector<HTMLElement>(".kgran__tor");
      return {
        href: a.getAttribute("href") ?? "",
        a: Number(tor?.style.getPropertyValue("--a")),
        l: Number(tor?.style.getPropertyValue("--l")),
        spadek: tor?.classList.contains("kgran__tor--spadek") ?? false,
      };
    }),
  );
  expect(pary).toHaveLength(zmiany.size);
  let sprawdzone = 0;
  for (const p of pary) {
    const id = p.href.replace("/aktywa/", "");
    const zm = zmiany.get(id);
    expect(zm, p.href).toBeDefined();
    const koniec = (gora - (zm as number)) / suma;
    expect(p.spadek, p.href).toBe((zm as number) < 0);
    if (Math.abs(koniec - zero) >= 0.05) {
      // słup od linii zera do wartości zmiany
      expect(p.a, p.href).toBeCloseTo(Math.min(koniec, zero), 9);
      expect(p.l, p.href).toBeCloseTo(Math.abs(koniec - zero), 9);
      sprawdzone += 1;
    } else {
      // bardzo mała zmiana: słup najmniejszej widocznej długości, przy linii zera
      expect(p.l, p.href).toBeGreaterThanOrEqual(Math.abs(koniec - zero) - 1e-9);
      expect(p.a <= zero + 1e-9 && p.a + p.l >= zero - 1e-9, p.href).toBe(true);
    }
  }
  expect(sprawdzone).toBeGreaterThan(3);
});

test("Aktywo: możliwe ceny za 24 h = kwantyle oceny z API od ceny zamknięcia", async ({ page }) => {
  const ocena = await api<Ocena>(`/v1/assets/${BTC}/assessment`);
  const swiece = await api<Swiece>(`/v1/assets/${BTC}/candles?timeframe=1h`);
  // ostatnia świeca godzinowa zamknięta dokładnie w chwili oceny
  const koniec = Date.parse(ocena.as_of);
  const swieca = swiece.items.find((s) => Date.parse(s.ts) + 3_600_000 === koniec);
  expect(swieca, "świeca zamknięta w chwili oceny").toBeDefined();
  const zamkniecie = Number(swieca?.close);
  const q = ocena.quantiles;
  const cena = (k: keyof typeof q) => cenaZLiczby(zamkniecie * Math.exp(q[k]));
  // zapis kontrolny: mediana między skrajnymi scenariuszami
  expect(q.q05).toBeLessThan(q.q50);
  expect(q.q50).toBeLessThan(q.q95);

  await page.goto(`/aktywa/${BTC}`);
  const stozek = page.locator("[data-kino-stozek] svg");
  await expect(stozek).toHaveAttribute(
    "aria-label",
    `Możliwe ceny BTC za 24 h według modelu: górna granica ${cena("q95")}, środek ${cena("q50")}, dolna granica ${cena("q05")} USDT.`,
  );
  // podpisy prostym językiem (poprawki interfejsu 10.12.2026, pkt 5): granice 5% i środek;
  // q25 i q75 to tylko kreski na osi, ich ceny są w opisie pod wykresem
  const podpisy = await stozek.locator(".kino-stozek__podpis").allTextContents();
  for (const [k, nazwa] of [
    ["q05", "dolna granica"],
    ["q50", "środek"],
    ["q95", "górna granica"],
  ] as const) {
    expect(podpisy, k).toContain(`${nazwa}: ${cena(k)}`);
  }
  await expect(page.getByTestId("stozek-opis")).toContainText(
    `w połowie przypadków między ${cena("q25")} a ${cena("q75")} USDT`,
  );
});

type Perspektywa = {
  assessment_id: string;
  range_80: { low: number; high: number } | null;
  drop: { kind: string; p: number } | null;
  rise: { kind: string; p: number } | null;
  volatility: { ratio: number; percentile: number; days: number } | null;
};

test("Aktywo: perspektywa 24 h = liczby z API (/outlook), panel tylko przelicza na ceny", async ({
  page,
}) => {
  // poprawki interfejsu 10.12.2026, pkt 5: zakres, szanse i wahania liczy API (decyzja D5)
  const ocena = await api<Ocena & { assessment_id: string }>(`/v1/assets/${BTC}/assessment`);
  const p = await api<Perspektywa>(`/v1/assets/${BTC}/outlook`);
  const swiece = await api<Swiece>(`/v1/assets/${BTC}/candles?timeframe=1h`);
  expect(p.assessment_id).toBe(ocena.assessment_id);
  const koniec = Date.parse(ocena.as_of);
  const zamkniecie = Number(
    swiece.items.find((s) => Date.parse(s.ts) + 3_600_000 === koniec)?.close,
  );
  expect(
    p.range_80 && p.drop && p.rise && p.volatility,
    "pełna perspektywa w atrapie",
  ).toBeTruthy();
  if (!(p.range_80 && p.drop && p.rise && p.volatility)) return;
  // liczba od 3% do 12,5%, powyżej tylko granica koszyka (recenzja S27d, W1)
  const zapis = (c: { kind: string; p: number }) =>
    c.kind === "value" ? procent(c.p, 0) : `ponad ${procent(c.p, 0)}`;

  await page.goto(`/aktywa/${BTC}`);
  await expect(page.getByTestId("perspektywa-zakres")).toContainText(
    `między ${cenaZLiczby(zamkniecie * Math.exp(p.range_80.low))} a ${cenaZLiczby(zamkniecie * Math.exp(p.range_80.high))} USDT`,
  );
  await expect(page.getByTestId("perspektywa-spadek")).toContainText(zapis(p.drop));
  await expect(page.getByTestId("perspektywa-wzrost")).toContainText(zapis(p.rise));
  const zm = page.getByTestId("perspektywa-zmiennosc");
  await expect(zm).toContainText(
    `${liczba(p.volatility.ratio, 1)} raza większe niż typowo w ostatnich ${p.volatility.days} dniach`,
  );
  await expect(zm).toContainText(
    `większe niż w ${procent(p.volatility.percentile, 0)} okresów 30-dniowych z ostatnich ${p.volatility.days} dni`,
  );
});

// E12-4 (rozmowa 07): Pogoda rynkowa i najnowsze wiadomości na Przeglądzie rynku. Grupy stanów,
// liczby i odnośniki test liczy sam z odpowiedzi atrapy (bez lib/pogoda.ts).
type PozycjaPogody = {
  asset: { id: string; symbol: string };
  assessment: { regime: string | null; direction: string | null } | null;
};
type Wiadomosci = {
  news_recent: {
    title: string;
    url: string | null;
    published_at: string | null;
    received_at: string;
  }[];
};

for (const stan of ["dane", "werdykt", "braki"] as const) {
  test(`Pogoda rynkowa (${stan}): stany i przewaga = oceny z przeglądu API`, async ({ page }) => {
    await scenariusz(stan);
    const { items } = await api<{ items: PozycjaPogody[] }>("/v1/market/overview");
    const zOcena = items.filter((i) => i.assessment !== null);
    const grupy = new Map<string, string[]>();
    for (const i of zOcena) {
      const r = i.assessment?.regime ?? "brak";
      grupy.set(r, [...(grupy.get(r) ?? []), i.asset.id]);
    }
    const przewaga = zOcena.filter((i) => ["up", "down"].includes(i.assessment?.direction ?? ""));

    await page.goto("/rynek");
    const panel = page.getByTestId("pogoda-rynkowa");
    await expect(panel.getByRole("heading", { level: 2, name: "Pogoda rynkowa" })).toBeVisible();
    const karty = panel.locator("[data-rezim]");
    await expect(karty).toHaveCount(grupy.size);
    for (const [rezim, ids] of grupy) {
      const karta = panel.locator(`[data-rezim="${rezim}"]`);
      await expect(karta).toContainText(`${ids.length} z ${zOcena.length} par`);
      const hrefs = await karta
        .getByRole("link")
        .evaluateAll((a) => a.map((x) => x.getAttribute("href")));
      expect(hrefs).toEqual(ids.map((id) => `/aktywa/${id}`));
    }
    if (przewaga.length === 0) {
      await expect(panel.getByTestId("pogoda-przewaga")).toHaveCount(0);
      await expect(page.getByTestId("pogoda-zdanie")).toContainText("brak przewagi");
    } else {
      const karta = panel.getByTestId("pogoda-przewaga");
      await expect(karta).toContainText(`${przewaga.length} z ${zOcena.length} par`);
      for (const i of przewaga) {
        const znak = i.assessment?.direction === "up" ? "▲" : "▼";
        await expect(
          karta.getByRole("link", { name: new RegExp(`^${i.asset.symbol}: ${znak}`) }),
        ).toHaveAttribute("href", `/aktywa/${i.asset.id}`);
      }
    }
    const bez = items.length - zOcena.length;
    if (bez > 0) await expect(panel).toContainText(`Bez aktualnej oceny: ${bez}.`);
    if (stan === "dane") await zapiszTekst(page, "kino-pogoda");
  });
}

test("Najnowsze wiadomości: nagłówki z API, odnośnik tylko https, link do Mózgu AI", async ({
  page,
}) => {
  const dane = await api<Wiadomosci>("/v1/brain/data-status");
  await page.goto("/rynek");
  const lista = page.getByTestId("lista-wiadomosci");
  await expect(lista.locator("li")).toHaveCount(Math.min(5, dane.news_recent.length));
  for (const n of dane.news_recent.slice(0, 5)) {
    const tekst = n.title.replace(/\s+/g, " ").trim();
    await expect(lista).toContainText(tekst.slice(0, 30));
    if (n.url?.startsWith("https://"))
      await expect(lista.getByRole("link", { name: tekst })).toHaveAttribute("href", n.url);
  }
  await expect(lista.locator("a:not([href^='https://'])")).toHaveCount(0);
  await expect(page.locator("script:not([src])", { hasText: "alert(1)" })).toHaveCount(0);
  await page
    .getByTestId("wiadomosci")
    .getByRole("link", { name: /zakładka Mózg AI$/ })
    .click();
  await expect(page).toHaveURL(/\/mozg$/);
});

test("Przegląd rynku: awaria API = jeden komunikat błędu, bez pustych paneli", async ({ page }) => {
  await scenariusz("blad");
  await page.goto("/rynek");
  await expect(page.locator('[data-stan="blad"]')).toHaveCount(1);
  await expect(page.getByTestId("pogoda-rynkowa")).toHaveCount(0);
  await expect(page.getByTestId("wiadomosci")).toHaveCount(0);
  await scenariusz("pusto");
  await page.goto("/rynek");
  // brak par: panel rynku „brak danych”, wiadomości z własnym stanem (proces bez stanu)
  await expect(page.getByTestId("wiadomosci").locator('[data-stan="brak-danych"]')).toBeVisible();
});
