import { describe, expect, it } from "vitest";
import { kwotaDymka, obsuniecieDymka, opcjeKrzywejKapitalu } from "@/components/KrzywaKapitalu";
import type { BacktestRun } from "@/lib/typy";
import pl from "@/messages/pl.json";

// separator tysięcy jak w lib/format.ts (grupuj)
const SEP = " ";
const MINUS = "\u2212";

const przebieg = (kapital: number[]): BacktestRun =>
  ({
    equity: kapital.map((equity, i) => ({
      ts: new Date(Date.UTC(2026, 10, 16 + i)).toISOString(),
      equity,
      drawdown: equity / Math.max(...kapital.slice(0, i + 1)) - 1,
    })),
  }) as unknown as BacktestRun;

describe("dymek krzywej kapitału", () => {
  it("kwota po polsku z jednostką zamiast surowej liczby", () => {
    expect(kwotaDymka(4451.087987510435)).toBe(`4${SEP}451,09 USDT`);
    expect(kwotaDymka(6375.2594271232665)).toBe(`6${SEP}375,26 USDT`);
    expect(kwotaDymka(undefined)).toBe("");
  });

  it("obsunięcie jako procent z minusem", () => {
    expect(obsuniecieDymka(-0.5794)).toBe(`${MINUS}57,9%`);
    expect(obsuniecieDymka("x")).toBe("");
  });

  it("opcje wykresu: formatery dymka podpięte, data w strefie użytkownika", () => {
    const o = opcjeKrzywejKapitalu(
      przebieg([10000, 9000]),
      przebieg([10000, 9500]),
      "Europe/Warsaw",
      pl.laboratorium.wyniki.krzywa,
    );
    expect(o.tooltip.valueFormatter(4451.087987510435)).toBe(`4${SEP}451,09 USDT`);
    expect(o.tooltip.axisPointer.label.formatter({ value: Date.UTC(2026, 10, 17) })).toBe(
      "17.11.2026",
    );
    const obs = o.series.find((s) => s.name === "obsunięcie strategii");
    expect(obs?.tooltip?.valueFormatter(-0.1)).toBe(`${MINUS}10,0%`);
  });
});
