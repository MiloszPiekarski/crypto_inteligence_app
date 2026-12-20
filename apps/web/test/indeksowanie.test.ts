import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

describe("staging bez indeksowania (audyt 19.12.2026, decyzja S46)", () => {
  it("metadane układu: noindex, nofollow", async () => {
    const { metadata } = await import("@/app/layout");
    expect(metadata.robots).toEqual({ index: false, follow: false });
  });

  it("bez robots.ts z Disallow: robot musi wejść na stronę, żeby zobaczyć noindex", () => {
    // recenzja S26, D1: `Disallow: /` ukryłby przed robotem `noindex` i `X-Robots-Tag`, więc
    // adresy już zaindeksowane mogłyby zostać w indeksie
    expect(existsSync(join(__dirname, "../app/robots.ts"))).toBe(false);
  });
});
