import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { expect, type Page } from "@playwright/test";

export const ATRAPA = "http://127.0.0.1:4010";
export const BTC = "2aa59170-4043-1bce-2e3f-7dec46717990";
export const ETH = "5748fec5-6da9-cc4a-d82b-e5065796569c";
export const PORADA =
  "To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.";

export async function scenariusz(nazwa: string): Promise<void> {
  const odp = await fetch(`${ATRAPA}/__scenariusz`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ nazwa }),
  });
  expect(odp.status, `scenariusz ${nazwa}`).toBe(200);
}

export async function zadaniaApi(): Promise<
  { metoda: string; sciezka: string; cialo?: unknown }[]
> {
  return (await fetch(`${ATRAPA}/__zadania`)).json();
}

/** Widoki panelu: adres i scenariusze atrapy, w których widok jest sprawdzany. Lista stron
 * w `app/` jest porównywana z tą tabelą (test „100% widoków”), więc nowa strona bez wpisu
 * tutaj zatrzymuje bramkę. */
export const WIDOKI: Record<string, { adres: string; scenariusze: string[] }> = {
  "page.tsx": { adres: "/", scenariusze: ["dane", "braki", "pusto", "blad", "ocena-stara"] },
  "aktywa/[id]/page.tsx": {
    adres: `/aktywa/${BTC}`,
    scenariusze: ["dane", "braki", "pusto", "blad", "ocena-stara"],
  },
  "laboratorium/page.tsx": { adres: "/laboratorium", scenariusze: ["dane", "blad"] },
  "metody/page.tsx": { adres: "/metody", scenariusze: ["dane", "braki", "pusto", "blad"] },
  "not-found.tsx": { adres: "/nie-ma-takiej-strony", scenariusze: ["dane"] },
};

const TEKSTY = path.join(__dirname, ".out", "teksty");

/** Zapisuje tekst opisowy widoku (bez przycisków, odnośników, etykiet pól i banera porady)
 * do pliku; `scripts/web_text_check.py` sprawdza go tą samą kontrolą języka co komunikaty E9. */
export async function zapiszTekst(page: Page, nazwa: string): Promise<void> {
  const tekst = await page.evaluate(() => {
    const kopia = document.body.cloneNode(true) as HTMLElement;
    const sterowanie =
      "button, a, label, legend, input, select, option, summary, nav, script, style, svg, [data-testid='baner-porady'], .tylko-czytnik";
    for (const el of kopia.querySelectorAll(sterowanie)) el.remove();
    for (const el of kopia.querySelectorAll("p, li, td, th, dt, dd, h1, h2, h3, div, figcaption")) {
      el.append("\n");
    }
    return (kopia.textContent ?? "")
      .split("\n")
      .map((l) => l.replace(/\s+/g, " ").trim())
      .filter((l) => l !== "")
      .join("\n");
  });
  mkdirSync(TEKSTY, { recursive: true });
  writeFileSync(path.join(TEKSTY, `${nazwa}.txt`), `${tekst}\n`, "utf-8");
}
