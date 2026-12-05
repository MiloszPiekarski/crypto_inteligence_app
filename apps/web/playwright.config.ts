import { defineConfig, devices } from "@playwright/test";

const PORT = 3210;
const ATRAPA = 4010;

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
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    locale: "pl-PL",
    timezoneId: "America/Los_Angeles", // czasy mają być w UTC niezależnie od strefy przeglądarki
    viewport: { width: 1440, height: 900 },
    trace: "off",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
  webServer: [
    {
      command: "node e2e/atrapa.mjs",
      url: `http://127.0.0.1:${ATRAPA}/v1/health`,
      env: { ATRAPA_PORT: String(ATRAPA) },
      reuseExistingServer: !process.env.CI,
    },
    {
      command: "pnpm build && pnpm start",
      url: `http://127.0.0.1:${PORT}/`,
      env: {
        PORT: String(PORT),
        HOSTNAME: "127.0.0.1",
        API_BASE_URL: `http://127.0.0.1:${ATRAPA}`,
        NEXT_TELEMETRY_DISABLED: "1",
      },
      timeout: 240_000,
      reuseExistingServer: !process.env.CI,
    },
  ],
});
