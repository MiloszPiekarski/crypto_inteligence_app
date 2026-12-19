import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { AGENCI_Z_PRZEWAGA, szansaAgentaDoPokazania } from "@/lib/sygnaly";

// Recenzja S26, B1 (decyzja S46): panel i backend korzystają z tej samej listy agentów
// z potwierdzoną przewagą kierunku; inaczej strona pokazałaby szansę, której Narrator nie poda.
const ASSESSMENT = resolve(
  __dirname,
  "../../../services/platform/src/goatcash/fusion/_impl/assessment.py",
);

function zPythona(): string[] {
  const kod = readFileSync(ASSESSMENT, "utf-8");
  const m = kod.match(/^DIRECTION_PROVEN: frozenset\[str\] = frozenset\((.*)\)$/m);
  if (!m) throw new Error("nie znaleziono DIRECTION_PROVEN w assessment.py");
  const wnetrze = (m[1] ?? "").trim();
  if (wnetrze === "") return [];
  return [...wnetrze.matchAll(/"([a-z0-9_]+)"/g)].map((x) => x[1] ?? "").sort();
}

describe("agenci z potwierdzoną przewagą (recenzja S26, B1)", () => {
  it("panel ma ten sam zbiór co DIRECTION_PROVEN w fuzji", () => {
    expect([...AGENCI_Z_PRZEWAGA].sort()).toEqual(zPythona());
  });

  it("dziś żaden agent nie dostaje liczby szansy, nawet daleko od 50%", () => {
    for (const a of ["trend", "regime", "historical", "ml_forecaster", "risk"]) {
      expect(szansaAgentaDoPokazania(a, 0.9)).toBe(false);
      expect(szansaAgentaDoPokazania(a, 0.1)).toBe(false);
    }
  });
});
