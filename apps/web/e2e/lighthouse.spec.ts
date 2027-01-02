import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";
import lighthouse from "lighthouse";
import { BTC, scenariusz, test } from "./pomoc";

// E12-10 (bramka G12, cel `web-lighthouse-test`): Lighthouse ≥ 90 w kategoriach wydajność,
// dostępność, dobre praktyki i SEO na każdej zakładce, na telefonie (domyślny profil
// Lighthouse: Moto G Power, symulowane wolne 4G i 4× wolniejszy procesor) i na komputerze.
// Wersja produkcyjna z atrapą API (jak pozostałe testy e2e). Wyniki w
// `e2e/.out/lighthouse/` (artefakt bramki) i w raporcie G12.
//
// Wyjątek SEO (decyzja asystenta, zgoda ogólna właściciela 16.12.2026; raport G12): audyt
// `is-crawlable` pominięty, bo staging celowo ma `noindex` (decyzja S46, ADR-0011: tylko dla
// właściciela); pozostałe audyty SEO liczą się normalnie.
//
// E12-6: każda zakładka także w trybie jasnym (ciasteczko `motyw=jasny`, ten sam próg).

const PROG = 90;
const KATEGORIE = ["performance", "accessibility", "best-practices", "seo"] as const;
const ZAKLADKI = [
  ["start", "/"],
  ["rynek", "/rynek"],
  ["aktywo", `/aktywa/${BTC}`],
  ["laboratorium", "/laboratorium"],
  ["metody", "/metody"],
  ["zapytaj", "/zapytaj"],
  ["konto", "/konto"],
] as const;
const KATALOG = path.join(__dirname, ".out", "lighthouse");
const PORT = 9333;
const STREFA = "Europe/Warsaw";

test.setTimeout(240_000);
test.beforeAll(async () => scenariusz("dane"));

for (const motyw of ["ciemny", "jasny"] as const) {
  for (const profil of ["telefon", "komputer"] as const) {
    for (const [nazwa, adres] of ZAKLADKI) {
      const tryb = motyw === "jasny" ? ", tryb jasny" : "";
      test(`Lighthouse ≥ ${PROG}: ${nazwa} (${profil}${tryb})`, async ({ baseURL }) => {
        // Strefa przeglądarki = strefa z ciasteczka (TZ procesu Chromium). Przy różnych strefach
        // `StrefaCzasu` zapisuje ciasteczko i woła `router.refresh()`; odświeżenie idzie już bez
        // nagłówka `extraHeaders`, więc bez `motyw=jasny` i pomiar trybu jasnego w połowie
        // przechodził na ciemny (ustalenie przy #619, 07.md pkt 17d).
        const przegladarka = await chromium.launch({
          args: [`--remote-debugging-port=${PORT}`],
          env: { ...process.env, TZ: STREFA },
        });
        try {
          const wynik = await lighthouse(
            new URL(adres, baseURL).toString(),
            { port: PORT, output: "json", logLevel: "error", onlyCategories: [...KATEGORIE] },
            {
              extends: "lighthouse:default",
              settings: {
                skipAudits: ["is-crawlable"],
                // strefa jak u powracającego użytkownika (pierwsza wizyta odświeża widok)
                extraHeaders: {
                  Cookie: `strefa=${STREFA}${motyw === "jasny" ? "; motyw=jasny" : ""}`,
                },
                ...(profil === "komputer"
                  ? {
                      formFactor: "desktop",
                      screenEmulation: {
                        mobile: false,
                        width: 1350,
                        height: 940,
                        deviceScaleFactor: 1,
                        disabled: false,
                      },
                      throttling: {
                        rttMs: 40,
                        throughputKbps: 10_240,
                        cpuSlowdownMultiplier: 1,
                        requestLatencyMs: 0,
                        downloadThroughputKbps: 0,
                        uploadThroughputKbps: 0,
                      },
                    }
                  : {}),
              },
            },
          );
          if (!wynik) throw new Error("Lighthouse nie zwrócił wyniku");
          const lhr = wynik.lhr;
          mkdirSync(KATALOG, { recursive: true });
          const plik = `${nazwa}-${profil}${motyw === "jasny" ? "-jasny" : ""}.json`;
          writeFileSync(path.join(KATALOG, plik), JSON.stringify(lhr));
          const punkty = Object.fromEntries(
            KATEGORIE.map((k) => [k, Math.round((lhr.categories[k]?.score ?? 0) * 100)]),
          );
          console.log(`lighthouse ${nazwa} ${profil}${tryb}: ${JSON.stringify(punkty)}`);
          const slabe = KATEGORIE.filter((k) => (punkty[k] ?? 0) < PROG).map((k) => {
            const audyty = (lhr.categories[k]?.auditRefs ?? [])
              .filter((a) => a.weight > 0 && (lhr.audits[a.id]?.score ?? 1) < 0.9)
              .map((a) => `${a.id}=${lhr.audits[a.id]?.displayValue ?? lhr.audits[a.id]?.score}`);
            return `${k} ${punkty[k]} (${audyty.join(", ")})`;
          });
          // jeden wiersz z wynikami i najsłabszymi audytami (trafia do raportu bramki w CI)
          if (slabe.length > 0) {
            throw new Error(
              `Lighthouse ${nazwa} ${profil}${tryb}: ${JSON.stringify(punkty)}; ${slabe.join("; ")}`,
            );
          }
        } finally {
          await przegladarka.close();
        }
      });
    }
  }
}
