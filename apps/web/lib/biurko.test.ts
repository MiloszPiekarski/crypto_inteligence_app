import { describe, expect, it } from "vitest";
import dane from "@/e2e/fixtures/brain-desk.json";
import {
  komunikatProsby,
  kwota,
  nazwaAgenta,
  nazwaStrategii,
  podzialGlosow,
  rodzajProsby,
  stanProsby,
  wierszLimitu,
} from "@/lib/biurko";
import type { BrainDesk } from "@/lib/typy";

const D = dane as BrainDesk;

describe("biurko Mózgu AI", () => {
  it("każdy agent, strategia i limit z API ma polską nazwę", () => {
    for (const t of D.team)
      for (const a of [...t.readings, ...t.missing])
        expect(nazwaAgenta(a.agent), a.agent).not.toBe(a.agent);
    expect(D.team[0]?.readings).toHaveLength(15);
    for (const l of D.limits) expect(wierszLimitu(l).nazwa, l.name).not.toBe(l.name);
    expect(nazwaStrategii("breakout/1h")).toBe("wybicie, 1 h");
    expect(nazwaStrategii("mean_reversion")).toBe("powrót do średniej");
  });

  it("limit: zajęte i granica w tej samej jednostce, pasek najwyżej pełny", () => {
    expect(wierszLimitu({ name: "daily_loss", used: 0.005, cap: 0.02 })).toEqual({
      nazwa: "Strata od początku dnia",
      zajete: "0,5%",
      limit: "2,0%",
      udzial: 0.25,
    });
    expect(wierszLimitu({ name: "max_positions", used: 2, cap: 5 }).zajete).toBe("2");
    expect(wierszLimitu({ name: "leverage", used: 3, cap: 2 }).udzial).toBe(1);
    expect(wierszLimitu({ name: "leverage", used: 0, cap: 0 }).udzial).toBe(1);
  });

  it("żaden głos nie ginie w podziale", () => {
    for (const c of D.chances) {
      if (!c.votes) continue;
      const { za, przeciw, obok } = podzialGlosow(c.votes);
      expect(za.length + przeciw.length + obok.length).toBe(c.votes.votes.length);
      expect(przeciw.length).toBe(c.votes.skeptic.against);
    }
  });

  it("prośba wysłana to jeszcze nie wykonana", () => {
    const p = { kind: "stop", at_ms: 1, done_ms: null, outcome: null } as const;
    expect(stanProsby(p, true)).toBe("czeka");
    expect(stanProsby(p, false)).toBe("czeka, mózg nie działa");
    expect(stanProsby({ ...p, outcome: "done" }, false)).toBe("wykonana");
    expect(stanProsby({ ...p, outcome: "expired" }, true)).toBe("wygasła");
  });

  it("tylko trzy znane prośby, bez wznowienia", () => {
    expect(rodzajProsby("stop_flatten")).toBe("stop_flatten");
    expect(rodzajProsby("restart")).toBeNull();
    expect(rodzajProsby("toString")).toBeNull();
    expect(rodzajProsby(null)).toBeNull();
  });

  it("błąd zapisu mówi wprost, że mózg prośby nie dostał", () => {
    const b = (status: number, detail: string | null = null) =>
      komunikatProsby({ status, title: "x", detail });
    expect(b(409, "Taka prośba już czeka na wykonanie.")).toContain("już czeka");
    for (const s of [0, 401, 403, 500, 503]) expect(b(s)).toContain("nie została zapisana");
  });

  it("kwota z grupami", () => expect(kwota(10056)).toBe("10 056,00 USD"));
});
