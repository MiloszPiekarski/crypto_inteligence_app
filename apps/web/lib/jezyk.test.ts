import { describe, expect, it } from "vitest";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";
import { jezykZCiasteczka } from "./jezyk";
import { TEKST_PORADY } from "./porada";

function klucze(o: object, p = ""): string[] {
  return Object.entries(o).flatMap(([k, v]) =>
    v && typeof v === "object" ? klucze(v, `${p}${k}.`) : [`${p}${k}`],
  );
}

describe("język interfejsu (E12-5)", () => {
  it.each([
    ["en", "en"],
    ["pl", "pl"],
    [undefined, "pl"],
    ["", "pl"],
    ["EN", "pl"],
    ["de", "pl"],
    ["en; Path=/", "pl"],
  ])("ciasteczko %j → %s", (w, oczekiwany) => expect(jezykZCiasteczka(w)).toBe(oczekiwany));

  it("słowniki PL i EN mają te same klucze i niepuste teksty", () => {
    expect(klucze(en).sort()).toEqual(klucze(pl).sort());
    for (const k of klucze(en)) {
      const w = k.split(".").reduce<unknown>((o, c) => (o as Record<string, unknown>)[c], en);
      expect(String(w).trim(), k).not.toBe("");
    }
  });

  it("porada po polsku = TEKST_PORADY (F-37; testy i API używają tego tekstu)", () => {
    expect(pl.porada.tekst).toBe(TEKST_PORADY);
  });
});
