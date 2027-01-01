import type { Page } from "@playwright/test";
import { BTC, expect, scenariusz, test } from "./pomoc";

// E12-9 (bramka G12, cel `web-visual-test`): regresja wizualna. Pierwszy ekran głównych zakładek
// na komputerze 1440×900 i na telefonie 390×844 porównany z wzorcem w
// `e2e/wizualne.spec.ts-snapshots/` (dane z atrapy API, bez WebGL i przy „ogranicz ruch”, więc
// obraz nie zależy od cząstek ani chwili zrzutu; godziny danych zamaskowane). Wzorce są dla
// Linuksa (runner CI i sesja asystenta); na innym systemie test jest pomijany, bo rasteryzacja
// czcionek się różni (raport G12). Zmiana wyglądu = świadoma aktualizacja wzorców:
// `make web-visual-update` i zrzuty w opisie PR.
test.skip(process.platform !== "linux", "wzorce zrzutów tylko dla Linuksa");
test.use({ reducedMotion: "reduce" });

test.beforeEach(async ({ page }) => {
  await scenariusz("dane");
  await page.addInitScript(() => {
    const proto = HTMLCanvasElement.prototype;
    const oryginal = proto.getContext;
    Object.defineProperty(proto, "getContext", {
      value: function (this: HTMLCanvasElement, typ: string, ...reszta: unknown[]) {
        if (typ.startsWith("webgl") || typ === "experimental-webgl") return null;
        return Reflect.apply(oryginal, this, [typ, ...reszta]);
      },
    });
  });
});

const ZAKLADKI = [
  ["rynek", "/rynek"],
  ["aktywo", `/aktywa/${BTC}`],
  ["laboratorium", "/laboratorium"],
  ["metody", "/metody"],
  ["zapytaj", "/zapytaj"],
  ["konto", "/konto"],
] as const;

const EKRANY = [
  ["komputer", { width: 1440, height: 900 }],
  ["telefon", { width: 390, height: 844 }],
] as const;

async function porownaj(page: Page, nazwa: string): Promise<void> {
  // czcionki i obrazy tła wczytane, zanim powstanie zrzut
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(
      [...document.images].map((i) => (i.complete ? null : i.decode().catch(() => null))),
    );
  });
  const opcje = {
    animations: "disabled" as const,
    caret: "hide" as const,
    // Atrapa przesuwa dane na bieżącą godzinę (liczby stałe, chwile nie), więc maskujemy
    // wszystko, co pokazuje datę albo godzinę: teksty z datą lub godziną, `time` i wykresy
    // z osią czasu (lightweight-charts, ECharts); płótno sceny bez WebGL jest puste
    mask: [
      page.getByTestId("czas-danych"),
      page.locator("time"),
      page.getByText(/\d{2}\.\d{2}\.\d{4}|\b\d{1,2}:\d{2}\b/),
      page.locator(".tv-lightweight-charts"),
      page.locator("[_echarts_instance_]"),
      // panele ścieżki sygnałów (E19, inna rozmowa): ich wygląd pilnują testy tej ścieżki
      page.getByTestId("plan-transakcji"),
      page.getByTestId("przyszlosc"),
      page.getByTestId("prognoza-wahan"),
    ],
    maxDiffPixelRatio: 0.01,
  };
  try {
    await expect(page).toHaveScreenshot(`${nazwa}.png`, opcje);
  } catch (blad) {
    // W CI wzorce muszą pochodzić z tej samej wersji Chromium (różnica wersji: 2–4% pikseli),
    // a artefakty CI nie są dostępne z sesji asystenta: aktualny zrzut idzie do raportu
    // bramki jednym wierszem („✘ wzorzec <plik> <base64>”), skąd można odtworzyć wzorzec.
    if (process.env.CI) {
      const { maxDiffPixelRatio: _, ...zrzut } = opcje;
      const png = await page.screenshot(zrzut);
      console.log(`✘ wzorzec ${nazwa}.png ${png.toString("base64")}`);
    }
    throw blad;
  }
}

for (const [ekran, rozmiar] of EKRANY) {
  for (const [nazwa, adres] of ZAKLADKI) {
    test(`wygląd: ${nazwa} (${ekran})`, async ({ page }) => {
      await page.setViewportSize(rozmiar);
      await page.goto(adres);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator("[data-sala] canvas")).toBeVisible();
      await porownaj(page, `${nazwa}-${ekran}`);
    });
  }
}
