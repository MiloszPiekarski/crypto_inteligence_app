import type { Locator, Page } from "@playwright/test";
import { BTC, expect, scenariusz, test } from "./pomoc";

// „Co mówią agenci” (poprawki interfejsu 10.12.2026, pkt 7; od 11.12.2026 wiersz na model):
// kropki agentów, znacznik oceny łącznej, podpisy skali, nazwy i liczby wierszy nie nachodzą
// na siebie, ani na komputerze, ani na telefonie. Sprawdzenie geometryczne na prostokątach z przeglądarki (z tolerancją
// 0,5 px na zaokrąglenia), nie na zrzucie ekranu.

type Prostokat = { x: number; y: number; width: number; height: number; nazwa: string };

const TOLERANCJA = 0.5;

function nachodza(a: Prostokat, b: Prostokat): boolean {
  return (
    a.x + a.width - TOLERANCJA > b.x &&
    b.x + b.width - TOLERANCJA > a.x &&
    a.y + a.height - TOLERANCJA > b.y &&
    b.y + b.height - TOLERANCJA > a.y
  );
}

async function prostokaty(lokator: Locator, nazwa: string): Promise<Prostokat[]> {
  const wynik: Prostokat[] = [];
  for (const [i, el] of (await lokator.all()).entries()) {
    const r = await el.boundingBox();
    expect(r, `${nazwa} ${i + 1} ma wymiary`).not.toBeNull();
    if (r) wynik.push({ ...r, nazwa: `${nazwa} ${i + 1}` });
  }
  return wynik;
}

async function sprawdzLine(page: Page): Promise<void> {
  // scenariusz z oceną łączną ze stroną (61,2%): oś z rombem oceny łącznej; agenci bez
  // potwierdzonej przewagi (recenzja S26, B1: dziś wszyscy) bez kropek, wymienieni pod osią
  await scenariusz("werdykt");
  await page.goto(`/aktywa/${BTC}`);
  const lina = page.getByTestId("lina-agentow");
  await lina.scrollIntoViewIfNeeded();
  const laczne = await lina.locator(".lina__wiersz--laczna").count();
  const agenci = (await page.getByTestId("lina-legenda").getByRole("listitem").count()) - laczne;
  expect(laczne).toBe(1);
  expect(agenci).toBe(0);
  await expect(lina.getByTestId("lina-bez-przewagi")).toContainText("Trend");
  await expect(lina.getByTestId("lina-bez-przewagi")).toContainText("Historyczny");
  await expect(lina.locator(".lina__kropka")).toHaveCount(agenci);
  // animacja wejścia znaczników (lina-wejscie) musi się skończyć, zanim zmierzymy położenia
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) =>
          a.playState !== "running" ||
          !String((a as CSSAnimation).animationName).startsWith("lina"),
      ),
  );
  const elementy = [
    ...(await prostokaty(lina.locator(".lina__kropka"), "agent")),
    ...(await prostokaty(lina.locator(".lina__laczna-znak"), "ocena łączna")),
    ...(await prostokaty(lina.locator(".lina__skala"), "podpis skali")),
    ...(await prostokaty(lina.locator(".lina__nazwa"), "nazwa")),
    ...(await prostokaty(lina.locator(".lina__wartosc"), "liczba")),
  ];
  expect(elementy.length).toBe(agenci + laczne + 3 + 2 * (agenci + laczne));
  const kolizje: string[] = [];
  for (let i = 0; i < elementy.length; i++) {
    for (let j = i + 1; j < elementy.length; j++) {
      const a = elementy[i] as Prostokat;
      const b = elementy[j] as Prostokat;
      if (nachodza(a, b)) kolizje.push(`${a.nazwa} × ${b.nazwa}`);
    }
  }
  expect(kolizje).toEqual([]);
}

test.afterAll(async () => scenariusz("dane"));

test("agenci na osi szansy bez nakładania: komputer 1440 px", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await sprawdzLine(page);
});

test("agenci na osi szansy bez nakładania: telefon 390 px", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await sprawdzLine(page);
});
