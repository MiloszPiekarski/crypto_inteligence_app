"use client";
import { useMemo } from "react";
import { useStrefa } from "@/components/Strefa";
import { useWykres } from "@/components/useWykres";
import { cenaZLiczby, czas, etykietaOsi } from "@/lib/format";
import { cenyScenariuszy } from "@/lib/ocena";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { Quantiles } from "@/lib/typy";
import type { Swieca } from "@/lib/wykresy";

const DOBA_MS = 24 * 3_600_000;

/** Stożek słowami: pasma 5–95% i 25–75% oraz mediana ceny za 24 h. W scenie (E12d) stoi pod
 * stożkiem z cząstek zawsze, także gdy wykres ECharts jest ukrytym zapasem bez WebGL. */
export function OpisStozka({ ceny }: { ceny: Record<keyof Quantiles, number> }) {
  return (
    <p data-testid="stozek-opis">
      Za 24 h cena w 9 na 10 przypadków mieściłaby się między{" "}
      <span className="liczby">{cenaZLiczby(ceny.q05)}</span> a{" "}
      <span className="liczby">{cenaZLiczby(ceny.q95)}</span> USDT, a w połowie przypadków między{" "}
      <span className="liczby">{cenaZLiczby(ceny.q25)}</span> a{" "}
      <span className="liczby">{cenaZLiczby(ceny.q75)}</span> USDT; mediana{" "}
      <span className="liczby">{cenaZLiczby(ceny.q50)}</span> USDT (model, nie pewność).
    </p>
  );
}

/** Stożek scenariuszy na 24 h: ostatnie 72 h ceny i pasma kwantyli od chwili oceny. */
export function StozekScenariuszy({
  historia,
  kwantyle,
  asOf,
  opis = true,
}: {
  historia: Swieca[];
  kwantyle: Quantiles;
  asOf: string;
  /** `false`: opis słowami stoi poza wykresem (scena, `OpisStozka`) */
  opis?: boolean;
}) {
  const strefa = useStrefa();
  const ostatnia = historia.at(-1) as Swieca;
  const ceny = useMemo(() => cenyScenariuszy(ostatnia.close, kwantyle), [ostatnia.close, kwantyle]);
  const opcje = useMemo(() => {
    const t0 = ostatnia.ts + 3_600_000;
    const t1 = t0 + DOBA_MS;
    const pasmo = (dol: number, gora: number, barwa: string, stos: string) => [
      {
        type: "line",
        stack: stos,
        data: [
          [t0, ostatnia.close],
          [t1, dol],
        ],
        lineStyle: { opacity: 0 },
        symbol: "none",
        silent: true,
        tooltip: { show: false },
      },
      {
        type: "line",
        stack: stos,
        data: [
          [t0, 0],
          [t1, gora - dol],
        ],
        lineStyle: { opacity: 0 },
        areaStyle: { color: barwa, opacity: 1 },
        symbol: "none",
        silent: true,
        tooltip: { show: false },
      },
    ];
    const granica = (nazwa: string, wartosc: number, przerywana: boolean) => ({
      type: "line",
      name: nazwa,
      data: [
        [t0, ostatnia.close],
        [t1, wartosc],
      ],
      symbol: "none",
      lineStyle: {
        color: kolor("stozek-mediana"),
        width: 2,
        type: przerywana ? "dashed" : "solid",
      },
      endLabel: {
        show: true,
        formatter: `${nazwa}: ${cenaZLiczby(wartosc)}`,
        color: kolor("tekst"),
        fontFamily: RODZINA,
        fontSize: 12,
      },
    });
    return {
      aria: { enabled: false },
      grid: { left: 16, right: 150, top: 16, bottom: 32, containLabel: true },
      textStyle: { fontFamily: RODZINA, color: kolor("tekst-drugorzedny") },
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: unknown) => (typeof v === "number" ? `${cenaZLiczby(v)} USDT` : ""),
        axisPointer: {
          label: {
            formatter: (p: { value: number }) => czas(new Date(p.value).toISOString(), strefa),
          },
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: kolor("wykres-os") } },
        axisLabel: {
          formatter: (v: number) => etykietaOsi(v, strefa),
          hideOverlap: true,
        },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLabel: { formatter: (v: number) => cenaZLiczby(v) },
        splitLine: { lineStyle: { color: kolor("obramowanie") } },
      },
      series: [
        ...pasmo(ceny.q05, ceny.q95, kolor("stozek-pasmo"), "zewnetrzne"),
        ...pasmo(ceny.q25, ceny.q75, kolor("stozek-pasmo-wewnetrzne"), "wewnetrzne"),
        {
          type: "line",
          name: "cena",
          data: [...historia.map((s) => [s.ts + 3_600_000, s.close])],
          symbol: "none",
          lineStyle: { color: kolor("tekst"), width: 2 },
        },
        granica("q95", ceny.q95, true),
        granica("mediana", ceny.q50, false),
        granica("q05", ceny.q05, true),
      ],
    };
  }, [historia, ostatnia, ceny, strefa]);
  const ref = useWykres(opcje);
  return (
    <div className="stos">
      <div
        ref={ref}
        className="wykres"
        style={{ height: 340 }}
        role="img"
        aria-label={`Cena z ostatnich 72 godzin i stożek scenariuszy na 24 godziny od ${czas(asOf, strefa)}. Wartości graniczne są opisane pod wykresem.`}
        data-testid="stozek"
      />
      {opis ? <OpisStozka ceny={ceny} /> : null}
      <ul className="legenda" aria-label="Legenda stożka">
        <li>
          <span className="legenda__probka" style={{ color: kolor("tekst") }} />
          cena z ostatnich 72 h
        </li>
        <li>
          <span className="legenda__probka" style={{ color: kolor("stozek-mediana") }} />
          mediana (q50)
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--przerywana"
            style={{ color: kolor("stozek-mediana") }}
          />
          granice q05 i q95 (pasmo jasne), pasmo ciemniejsze: q25–q75
        </li>
      </ul>
    </div>
  );
}
