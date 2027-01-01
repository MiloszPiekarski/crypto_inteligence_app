"use client";
import { useMemo } from "react";
import type { NapisyStozka } from "@/components/kino/StozekKino";
import { useJezykFormatu, useStrefa } from "@/components/Strefa";
import { useWykres } from "@/components/useWykres";
import { cenaZLiczby, czas, etykietaOsi } from "@/lib/format";
import { wstaw, wstawElementy } from "@/lib/napisy";
import { cenyScenariuszy } from "@/lib/ocena";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { Quantiles } from "@/lib/typy";
import type { Swieca } from "@/lib/wykresy";

const DOBA_MS = 24 * 3_600_000;

/** Stożek słowami: pasma 5–95% i 25–75% oraz mediana ceny za 24 h. W scenie (E12d) stoi pod
 * stożkiem z cząstek zawsze, także gdy wykres ECharts jest ukrytym zapasem bez WebGL. */
export function OpisStozka({
  ceny,
  napisy,
}: {
  ceny: Record<keyof Quantiles, number>;
  napisy: NapisyStozka;
}) {
  const jf = useJezykFormatu();
  const liczba = (x: number) => <span className="liczby">{cenaZLiczby(x, jf)}</span>;
  return (
    <p data-testid="stozek-opis">
      {wstawElementy(napisy.opis, {
        q05: liczba(ceny.q05),
        q95: liczba(ceny.q95),
        q25: liczba(ceny.q25),
        q75: liczba(ceny.q75),
      })}
    </p>
  );
}

/** Stożek scenariuszy na 24 h: ostatnie 72 h ceny i pasma kwantyli od chwili oceny. */
export function StozekScenariuszy({
  historia,
  kwantyle,
  asOf,
  opis = true,
  napisy,
}: {
  historia: Swieca[];
  kwantyle: Quantiles;
  asOf: string;
  /** `false`: opis słowami stoi poza wykresem (scena, `OpisStozka`) */
  opis?: boolean;
  napisy: NapisyStozka;
}) {
  const strefa = useStrefa();
  const jf = useJezykFormatu();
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
        formatter: `${nazwa}: ${cenaZLiczby(wartosc, jf)}`,
        color: kolor("tekst"),
        fontFamily: RODZINA,
        fontSize: 12,
      },
    });
    return {
      aria: { enabled: false },
      grid: { left: 16, right: 190, top: 16, bottom: 32, containLabel: true },
      textStyle: { fontFamily: RODZINA, color: kolor("tekst-drugorzedny") },
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: unknown) => (typeof v === "number" ? `${cenaZLiczby(v, jf)} USDT` : ""),
        axisPointer: {
          label: {
            formatter: (p: { value: number }) => czas(new Date(p.value).toISOString(), strefa, jf),
          },
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: kolor("wykres-os") } },
        axisLabel: {
          formatter: (v: number) => etykietaOsi(v, strefa, jf),
          hideOverlap: true,
        },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLabel: { formatter: (v: number) => cenaZLiczby(v, jf) },
        splitLine: { lineStyle: { color: kolor("obramowanie") } },
      },
      series: [
        ...pasmo(ceny.q05, ceny.q95, kolor("stozek-pasmo"), "zewnetrzne"),
        ...pasmo(ceny.q25, ceny.q75, kolor("stozek-pasmo-wewnetrzne"), "wewnetrzne"),
        {
          type: "line",
          name: napisy.cena,
          data: [...historia.map((s) => [s.ts + 3_600_000, s.close])],
          symbol: "none",
          lineStyle: { color: kolor("tekst"), width: 2 },
        },
        granica(napisy.gorna, ceny.q95, true),
        granica(napisy.srodek, ceny.q50, false),
        granica(napisy.dolna, ceny.q05, true),
      ],
    };
  }, [historia, ostatnia, ceny, strefa, napisy, jf]);
  const ref = useWykres(opcje);
  return (
    <div className="stos">
      <div
        ref={ref}
        className="wykres"
        style={{ height: "clamp(320px, 55vh, 720px)" }}
        role="img"
        aria-label={wstaw(napisy.wykresAria, { czas: czas(asOf, strefa, jf) })}
        data-testid="stozek"
      />
      {opis ? <OpisStozka ceny={ceny} napisy={napisy} /> : null}
      <ul className="legenda" aria-label={napisy.legenda}>
        <li>
          <span className="legenda__probka" style={{ color: kolor("tekst") }} />
          {napisy.legendaCena}
        </li>
        <li>
          <span className="legenda__probka" style={{ color: kolor("stozek-mediana") }} />
          {napisy.legendaSrodek}
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--przerywana"
            style={{ color: kolor("stozek-mediana") }}
          />
          {napisy.legendaGranice}
        </li>
      </ul>
    </div>
  );
}
