"use client";
import { useMemo } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { useJezykFormatu } from "@/components/Strefa";
import { useWykres } from "@/components/useWykres";
import { dzienDanych, liczba, procent } from "@/lib/format";
import { wstaw } from "@/lib/napisy";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { BrierPoint, MetricsBlock } from "@/lib/typy";
import type pl from "@/messages/pl.json";

/** Napisy wykresów „Trafność modeli” w języku interfejsu (gotowe teksty od strony, E12, EN
 * część 4). */
export type NapisyWykresowMetod = (typeof pl)["metody"]["wykresy"];

const OS = () => ({
  axisLine: { lineStyle: { color: kolor("wykres-os") } },
  axisLabel: { color: kolor("tekst-drugorzedny") },
  splitLine: { lineStyle: { color: kolor("obramowanie") } },
  nameTextStyle: { color: kolor("tekst-drugorzedny") },
});

/** Kalibracja: przewidywane prawdopodobieństwo (koszyki co 10%) i odsetek wzrostów. */
export function WykresKalibracji({
  koszyki,
  ece,
  napisy: t,
}: {
  koszyki: MetricsBlock["calibration"];
  ece: number | null;
  napisy: NapisyWykresowMetod;
}) {
  const jf = useJezykFormatu();
  const opcje = useMemo(() => {
    const maks = Math.max(1, ...koszyki.map((k) => k.n));
    return {
      aria: { enabled: false },
      textStyle: { fontFamily: RODZINA },
      grid: { left: 16, right: 24, top: 24, bottom: 40, containLabel: true },
      tooltip: {
        trigger: "item",
        formatter: (p: { data: [number, number, number] }) =>
          wstaw(t.dymek, {
            p: procent(p.data[0], 1, jf),
            w: procent(p.data[1], 1, jf),
            n: String(p.data[2]),
          }),
      },
      xAxis: {
        ...OS(),
        type: "value",
        min: 0,
        max: 1,
        name: t.osX,
        nameLocation: "middle",
        nameGap: 28,
        axisLabel: {
          color: kolor("tekst-drugorzedny"),
          formatter: (v: number) => procent(v, 0, jf),
        },
      },
      yAxis: {
        ...OS(),
        type: "value",
        min: 0,
        max: 1,
        name: t.osY,
        axisLabel: {
          color: kolor("tekst-drugorzedny"),
          formatter: (v: number) => procent(v, 0, jf),
        },
      },
      series: [
        {
          type: "line",
          data: [
            [0, 0],
            [1, 1],
          ],
          symbol: "none",
          silent: true,
          lineStyle: { color: kolor("kalibracja-idealna"), type: "dashed", width: 2 },
        },
        {
          type: "scatter",
          data: koszyki.map((k) => [k.mean_p, k.freq_up, k.n]),
          symbolSize: (d: number[]) => 10 + 22 * Math.sqrt((d[2] ?? 0) / maks),
          itemStyle: { color: kolor("akcent"), borderColor: kolor("tlo"), borderWidth: 1 },
        },
      ],
    };
  }, [koszyki, t, jf]);
  const ref = useWykres(opcje);
  return (
    <div className="stos-maly">
      <div
        ref={ref}
        className="wykres wykres--duzy"
        role="img"
        aria-label={t.ariaKalibracji}
        data-testid="wykres-kalibracji"
      />
      <p className="drugorzedny">
        {t.opisKalibracji}
        {ece !== null ? wstaw(t.ece, { ece: liczba(ece, 3, false, jf) }) : ""}
      </p>
      <details>
        <summary className="przycisk przycisk--maly">{t.pokazKoszyki}</summary>
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
        <section className="przewijanie" tabIndex={0} aria-label={t.koszykiPrzewijane}>
          <Tabela>
            <thead>
              <tr>
                <th scope="col">{t.koszyk}</th>
                <th scope="col" className="do-prawej">
                  {t.srednia}
                </th>
                <th scope="col" className="do-prawej">
                  {t.odsetek}
                </th>
                <th scope="col" className="do-prawej">
                  {t.liczba}
                </th>
              </tr>
            </thead>
            <tbody>
              {koszyki.map((k) => (
                <tr key={k.bin}>
                  <th scope="row">
                    {k.bin * 10}–{k.bin * 10 + 10}%
                  </th>
                  <td className="do-prawej liczby">{procent(k.mean_p, 1, jf)}</td>
                  <td className="do-prawej liczby">{procent(k.freq_up, 1, jf)}</td>
                  <td className="do-prawej liczby">{liczba(k.n, 0, true, jf)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      </details>
    </div>
  );
}

/** Brier w czasie (dziennie, z Ledgera) na tle dwóch punktów odniesienia. */
export function WykresBriera({
  punkty,
  napisy: t,
}: {
  punkty: BrierPoint[];
  napisy: NapisyWykresowMetod;
}) {
  const jf = useJezykFormatu();
  const opcje = useMemo(() => {
    const seria = (
      nazwa: string,
      pole: "brier" | "brier_baseline_50" | "brier_baseline_freq",
      barwa: string,
      typ: string,
    ) => ({
      name: nazwa,
      type: "line",
      data: punkty.map((p) => [dzienDanych(p.day, jf), p[pole]]),
      symbolSize: 7,
      lineStyle: { color: barwa, width: 2, type: typ },
      itemStyle: { color: barwa },
    });
    return {
      aria: { enabled: false },
      textStyle: { fontFamily: RODZINA },
      // nazwa osi nad wykresem, z marginesem, żeby jej nie ucinało (audyt E12b, nr 9)
      grid: { left: 16, right: 24, top: 40, bottom: 24, containLabel: true },
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: unknown) => (typeof v === "number" ? liczba(v, 3, false, jf) : t.brak),
      },
      xAxis: { ...OS(), type: "category", data: punkty.map((p) => dzienDanych(p.day, jf)) },
      yAxis: {
        ...OS(),
        type: "value",
        scale: true,
        name: t.osBriera,
        nameLocation: "end",
        nameTextStyle: { align: "left", color: kolor("tekst-drugorzedny") },
        // różnice między dniami są rzędu 0,001: 3 miejsca po przecinku, inaczej etykiety
        // osi powtarzały się (0,26 / 0,26 / 0,25)
        axisLabel: {
          color: kolor("tekst-drugorzedny"),
          formatter: (v: number) => liczba(v, 3, false, jf),
        },
      },
      series: [
        seria(t.agent, "brier", kolor("akcent"), "solid"),
        seria(t.stale50, "brier_baseline_50", kolor("wykres-os"), "dashed"),
        seria(t.czestosc, "brier_baseline_freq", kolor("tekst"), "dotted"),
      ],
    };
  }, [punkty, t, jf]);
  const ref = useWykres(opcje);
  return (
    <div className="stos-maly">
      <div
        ref={ref}
        className="wykres wykres--duzy"
        role="img"
        aria-label={t.ariaBriera}
        data-testid="wykres-briera"
      />
      <ul className="legenda" aria-label={t.legenda}>
        <li>
          <span className="legenda__probka" style={{ color: kolor("akcent") }} />
          {t.agent}
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--przerywana"
            style={{ color: kolor("wykres-os") }}
          />
          {t.legenda50}
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--kropkowana"
            style={{ color: kolor("tekst") }}
          />
          {t.legendaCzestosc}
        </li>
      </ul>
      <details>
        <summary className="przycisk przycisk--maly">{t.pokazBrier}</summary>
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
        <section className="przewijanie" tabIndex={0} aria-label={t.brierPrzewijany}>
          <Tabela>
            <thead>
              <tr>
                <th scope="col">{t.dzien}</th>
                <th scope="col" className="do-prawej">
                  {t.prognoz}
                </th>
                <th scope="col" className="do-prawej">
                  {t.brierAgenta}
                </th>
                <th scope="col" className="do-prawej">
                  {t.kol50}
                </th>
                <th scope="col" className="do-prawej">
                  {t.kolCzestosc}
                </th>
              </tr>
            </thead>
            <tbody>
              {punkty.map((p) => (
                <tr key={p.day}>
                  <th scope="row">{dzienDanych(p.day, jf)}</th>
                  <td className="do-prawej liczby">{p.n}</td>
                  <td className="do-prawej liczby">{liczba(p.brier, 3, false, jf)}</td>
                  <td className="do-prawej liczby">
                    {p.brier_baseline_50 === null
                      ? t.brak
                      : liczba(p.brier_baseline_50, 3, false, jf)}
                  </td>
                  <td className="do-prawej liczby">
                    {p.brier_baseline_freq === null
                      ? t.brak
                      : liczba(p.brier_baseline_freq, 3, false, jf)}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      </details>
    </div>
  );
}
