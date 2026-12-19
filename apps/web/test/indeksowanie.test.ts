import { describe, expect, it } from "vitest";
import robots from "@/app/robots";

describe("staging bez indeksowania (audyt 19.12.2026, decyzja S46)", () => {
  it("robots.txt zabrania indeksowania całej strony", () => {
    expect(robots()).toEqual({ rules: [{ userAgent: "*", disallow: "/" }] });
  });

  it("metadane układu: noindex, nofollow", async () => {
    const { metadata } = await import("@/app/layout");
    expect(metadata.robots).toEqual({ index: false, follow: false });
  });
});
