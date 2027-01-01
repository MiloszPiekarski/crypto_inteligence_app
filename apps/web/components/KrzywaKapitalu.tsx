"use client";
import { useMemo } from "react";
import { useJezykFormatu, useStrefa } from "@/components/Strefa";
import { useWykres } from "@/components/useWykres";
import { cenaZLiczby, data, type JezykFormatu, procent } from "@/lib/format";
import type { NapisyWynikow } from "@/lib/napisy";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { BacktestRun } from "@/lib/typy";

/** Kwota kapitału w dymku: „4 451,09 USDT” (jak oś i kafle), nie surowa liczba. */
export function kwotaDymka(v: unknown, jf: JezykFormatu = "pl"): string {
  return typeof v === "number" ? `${cenaZLiczby(v, jf)} USDT` : "";
}

/** Obsunięcie w dymku: „−57,9%”. */
export function obsuniecieDymka(v: unknown, jf: JezykFormatu = "pl"): string {
  return typeof v === "number" ? procent(v, 1, jf) : "";
}

/** Opcje wykresu ECharts (osobno od komponentu, żeby dymek dało się sprawdzić testem). */
type NapisyKrzywej = NapisyWynikow["wyniki"]["krzywa"];

export function opcjeKrzywejKapitalu(
  wynik: BacktestRun,
  odniesienie: BacktestRun,
  strefa: string,
  n: NapisyKrzywej,
  jf: JezykFormatu = "pl",
) {
  const os = (indeks: number, pokazEtykiety: boolean) => ({
    type: "time",
    gridIndex: indeks,
    axisLine: { lineStyle: { color: kolor("wykres-os") } },
    axisLabel: {
      show: pokazEtykiety,
      color: kolor("tekst-drugorzedny"),
      formatter: (v: number) => data(new Date(v).toISOString(), strefa, jf),
      hideOverlap: true,
    },
  });
  const y = (indeks: number, format: (v: number) => string) => ({
    type: "value",
    gridIndex: indeks,
    scale: true,
    axisLabel: { color: kolor("tekst-drugorzedny"), formatter: format },
    splitLine: { lineStyle: { color: kolor("obramowanie") } },
  });
  return {
    aria: { enabled: false },
    textStyle: { fontFamily: RODZINA },
    grid: [
      // proporcje zamiast pikseli: wykres rośnie z wysokością ekranu (--wykres-wysokosc)
      { left: 16, right: 24, top: 16, bottom: "31%", containLabel: true },
      { left: 16, right: 24, top: "75%", bottom: 8, containLabel: true },
    ],
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis",
      valueFormatter: (v: unknown) => kwotaDymka(v, jf),
      // nagłówek dymka: data w strefie użytkownika, jak etykiety osi (nie „2026-11-17”)
      axisPointer: {
        label: {
          formatter: (p: { value: number }) => data(new Date(p.value).toISOString(), strefa, jf),
        },
      },
    },
    xAxis: [os(0, false), os(1, true)],
    yAxis: [y(0, (v) => cenaZLiczby(v, jf)), y(1, (v) => procent(v, 0, jf))],
    series: [
      {
        name: n.seriaStrategia,
        type: "line",
        symbol: "none",
        data: wynik.equity.map((p) => [new Date(p.ts).getTime(), p.equity]),
        lineStyle: { color: kolor("akcent"), width: 2 },
        itemStyle: { color: kolor("akcent") },
      },
      {
        name: n.seriaKup,
        type: "line",
        symbol: "none",
        data: odniesienie.equity.map((p) => [new Date(p.ts).getTime(), p.equity]),
        lineStyle: { color: kolor("wykres-os"), width: 2, type: "dashed" },
        itemStyle: { color: kolor("wykres-os") },
      },
      {
        name: n.seriaObsuniecie,
        type: "line",
        symbol: "none",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: wynik.equity.map((p) => [new Date(p.ts).getTime(), p.drawdown]),
        lineStyle: { color: kolor("spadek"), width: 1 },
        itemStyle: { color: kolor("spadek") },
        areaStyle: { color: kolor("spadek"), opacity: 0.35 },
        tooltip: { valueFormatter: (v: unknown) => obsuniecieDymka(v, jf) },
      },
    ],
  };
}

/** Krzywa kapitału strategii i punktu odniesienia („kup i trzymaj”), pod spodem obsunięcia. */
export function KrzywaKapitalu({
  wynik,
  odniesienie,
  napisy: n,
}: {
  wynik: BacktestRun;
  odniesienie: BacktestRun;
  napisy: NapisyKrzywej;
}) {
  const strefa = useStrefa();
  const jf = useJezykFormatu();
  const opcje = useMemo(
    () => opcjeKrzywejKapitalu(wynik, odniesienie, strefa, n, jf),
    [wynik, odniesienie, strefa, n, jf],
  );
  const ref = useWykres(opcje);
  return (
    <div className="stos-maly">
      <div
        ref={ref}
        className="wykres wykres--duzy"
        role="img"
        aria-label={n.opis}
        data-testid="krzywa-kapitalu"
      />
      <ul className="legenda" aria-label={n.legenda}>
        <li>
          <span className="legenda__probka" style={{ color: kolor("akcent") }} />
          {n.strategia}
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--przerywana"
            style={{ color: kolor("wykres-os") }}
          />
          {n.kup}
        </li>
        <li>
          <span className="legenda__probka" style={{ color: kolor("spadek") }} />
          {n.obsuniecie}
        </li>
      </ul>
    </div>
  );
}
