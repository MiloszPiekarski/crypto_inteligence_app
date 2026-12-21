import { randomBytes } from "node:crypto";
import { defineConfig, devices } from "@playwright/test";

const PORT = 3210;
const PORT_BEZ_LOGOWANIA = 3211;
const PORT_BEZ_POCZTY = 3212;
// port atrapy API: zmienna tylko do lokalnego przebiegu obok zajętego portu (CI: 4010)
const ATRAPA = Number(process.env.E2E_ATRAPA_PORT ?? 4010);
const ATRAPA_OIDC = Number(process.env.E2E_ATRAPA_OIDC_PORT ?? 4020);
const PANEL = `http://127.0.0.1:${PORT}`;
// Sekret sesji tylko na czas przebiegu testów (losowy, nigdzie niezapisany); sesje są
// w pamięci procesu panelu (tryb atrapy OIDC, lib/auth.ts).
const SEKRET_TESTOWY = randomBytes(32).toString("hex");
const WSPOLNE = {
  HOSTNAME: "127.0.0.1",
  API_BASE_URL: `http://127.0.0.1:${ATRAPA}`,
  NEXT_TELEMETRY_DISABLED: "1",
};

// E12-8 (bramka G12): zadania kluczowe, dostępność i PWA także w Firefox, WebKit i na
// telefonach (emulacja Pixel 7 w Chromium i iPhone 15 w WebKit). Projekty dodatkowe tylko
// z `E2E_PRZEGLADARKI=1` (cel `make web-browsers-e2e-test`): pozostałe cele uruchamiają
// pliki testów bez `--project`, a runner bramek pracy ma zainstalowany tylko Chromium.
const PRZEGLADARKI = process.env.E2E_PRZEGLADARKI === "1";
const ZESTAW_PRZEGLADAREK = /(zadania|dostepnosc|pwa)\.spec\.ts$/;
const DODATKOWE = [
  {
    name: "firefox",
    use: { ...devices["Desktop Firefox"], viewport: { width: 1440, height: 900 } },
  },
  { name: "webkit", use: { ...devices["Desktop Safari"], viewport: { width: 1440, height: 900 } } },
  { name: "telefon-chromium", use: { ...devices["Pixel 7"] } },
  { name: "telefon-webkit", use: { ...devices["iPhone 15"] } },
].map((p) => ({ ...p, testMatch: ZESTAW_PRZEGLADAREK }));

// Testy E2E panelu (G12p): produkcyjna wersja aplikacji (samodzielny serwer, CSP jak na
// staging) i atrapa API z prawdziwymi odpowiedziami. Jeden proces testów, bo scenariusz
// atrapy jest wspólny.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/.out/wyniki",
  // pliki robocze (zrzuty, skrypty pomocnicze) w e2e/.out nie są testami
  testIgnore: "**/.out/**",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  timeout: 60_000,
  // `raport-bledow`: jedna linia z przyczyną każdego błędu do raportu bramki (G12)
  reporter: [["list"], ["./e2e/raport-bledow.ts"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    locale: "pl-PL",
    // czasy w strefie przeglądarki (decyzja właściciela 08.12.2026); strefa inna niż UTC
    // i niż strefa maszyny CI, więc test łapie formatowanie w złej strefie
    timezoneId: "America/Los_Angeles",
    viewport: { width: 1440, height: 900 },
    trace: "off",
    // zrzut ekranu przy błędzie (do artefaktu bramki w CI razem z error-context.md)
    screenshot: "only-on-failure",
    // service worker PWA (E12-7) tylko w `e2e/pwa.spec.ts`; w pozostałych testach bez niego,
    // żeby pamięć workera nie zmieniała wyników
    // (`E2E_SW=1`: wszystkie testy z workerem, sprawdzenie logowania i konta, recenzja PWA)
    serviceWorkers: process.env.E2E_SW === "1" ? "allow" : "block",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    ...(PRZEGLADARKI ? DODATKOWE : []),
  ],
  webServer: [
    {
      command: "node e2e/atrapa.mjs",
      url: `http://127.0.0.1:${ATRAPA}/v1/health`,
      env: {
        ATRAPA_PORT: String(ATRAPA),
        ATRAPA_JWKS: `${PANEL}/api/auth/jwks`,
        ATRAPA_ISSUER: PANEL,
      },
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "node e2e/atrapa-oidc.mjs",
      url: `http://127.0.0.1:${ATRAPA_OIDC}/.well-known/openid-configuration`,
      env: {
        ATRAPA_OIDC_PORT: String(ATRAPA_OIDC),
        ATRAPA_OIDC_POWROT: `${PANEL}/api/auth/callback/google`,
      },
      reuseExistingServer: !process.env.CI,
    },
    // panel z logowaniem (atrapa OIDC zamiast Google, G6p2) na tej samej wersji produkcyjnej
    {
      command: "pnpm build && pnpm start",
      url: `${PANEL}/`,
      env: {
        ...WSPOLNE,
        PORT: String(PORT),
        BETTER_AUTH_URL: PANEL,
        BETTER_AUTH_SECRET: SEKRET_TESTOWY,
        GOATCASH_AUTH_TEST_OIDC: `http://127.0.0.1:${ATRAPA_OIDC}`,
        // atrapa poczty w atrapie API (rejestracja e-mailem; wiadomości w `/__poczta`)
        GOATCASH_AUTH_TEST_MAIL: `http://127.0.0.1:${ATRAPA}`,
      },
      timeout: 240_000,
      reuseExistingServer: !process.env.CI,
    },
    // ten sam build bez konfiguracji logowania: stan „logowanie wyłączone” (brak klienta Google)
    {
      command: "pnpm start",
      url: `http://127.0.0.1:${PORT_BEZ_LOGOWANIA}/`,
      env: { ...WSPOLNE, PORT: String(PORT_BEZ_LOGOWANIA) },
      timeout: 60_000,
      reuseExistingServer: !process.env.CI,
    },
    // ten sam build z logowaniem Google bez poczty: stan „rejestracja e-mailem wyłączona”
    // (audyt końcowy 09.12.2026, F3)
    {
      command: "pnpm start",
      url: `http://127.0.0.1:${PORT_BEZ_POCZTY}/`,
      env: {
        ...WSPOLNE,
        PORT: String(PORT_BEZ_POCZTY),
        BETTER_AUTH_URL: `http://127.0.0.1:${PORT_BEZ_POCZTY}`,
        BETTER_AUTH_SECRET: SEKRET_TESTOWY,
        GOATCASH_AUTH_TEST_OIDC: `http://127.0.0.1:${ATRAPA_OIDC}`,
      },
      timeout: 60_000,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
