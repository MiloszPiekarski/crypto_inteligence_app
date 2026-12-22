import { existsSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";

describe("staging bez indeksowania (audyt 19.12.2026, decyzja S46)", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("metadane układu: noindex, nofollow bez zmiennej GOATCASH_INDEXING (staging)", async () => {
    vi.stubEnv("GOATCASH_INDEXING", undefined);
    const { generateMetadata } = await import("@/app/layout");
    expect((await generateMetadata()).robots).toEqual({ index: false, follow: false });
  });

  // uzgodnienie rozmów 07 i 10 (21.12.2026): indeksowanie tylko przy dokładnie `allow`
  it.each([
    ["deny", false],
    ["", false],
    ["ALLOW", false],
    ["allow ", false],
    ["true", false],
    ["allow", true],
  ])("GOATCASH_INDEXING=%j → indeksowanie %s", async (wartosc, tak) => {
    vi.stubEnv("GOATCASH_INDEXING", wartosc);
    const { generateMetadata } = await import("@/app/layout");
    expect((await generateMetadata()).robots).toEqual({ index: tak, follow: tak });
  });

  it("bez robots.ts z Disallow: robot musi wejść na stronę, żeby zobaczyć noindex", () => {
    // recenzja S26, D1: `Disallow: /` ukryłby przed robotem `noindex` i `X-Robots-Tag`, więc
    // adresy już zaindeksowane mogłyby zostać w indeksie
    expect(existsSync(join(__dirname, "../app/robots.ts"))).toBe(false);
  });
});
