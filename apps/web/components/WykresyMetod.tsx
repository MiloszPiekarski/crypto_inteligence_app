"use client";
import { useMemo } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { useWykres } from "@/components/useWykres";
import { dzienDanych, liczba, procent } from "@/lib/format";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { BrierPoint, MetricsBlock } from "@/lib/typy";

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
}: {
  koszyki: MetricsBlock["calibration"];
  ece: number | null;
}) {
  const opcje = useMemo(() => {
    const maks = Math.max(1, ...koszyki.map((k) => k.n));
    return {
      aria: { enabled: false },
      textStyle: { fontFamily: RODZINA },
      grid: { left: 16, right: 24, top: 24, bottom: 40, containLabel: true },
      tooltip: {
        trigger: "item",
        formatter: (p: { data: [number, number, number] }) =>
          `przewidywane ${procent(p.data[0], 1)}<br/>wzrosty ${procent(p.data[1], 1)}<br/>prognoz: ${p.data[2]}`,
      },
      xAxis: {
        ...OS(),
        type: "value",
        min: 0,
        max: 1,
        name: "przewidywana szansa wzrostu",
        nameLocation: "middle",
        nameGap: 28,
        axisLabel: { color: kolor("tekst-drugorzedny"), formatter: (v: number) => procent(v, 0) },
      },
      yAxis: {
        ...OS(),
        type: "value",
        min: 0,
        max: 1,
        name: "odsetek wzrostów",
        axisLabel: { color: kolor("tekst-drugorzedny"), formatter: (v: number) => procent(v, 0) },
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
  }, [koszyki]);
  const ref = useWykres(opcje);
  return (
    <div className="stos-maly">
      <div
        ref={ref}
        className="wykres wykres--duzy"
        role="img"
        aria-label="Wykres kalibracji: punkty agenta względem przekątnej idealnej kalibracji. Te same dane są w tabeli koszyków pod wykresem."
        data-testid="wykres-kalibracji"
      />
      <p className="drugorzedny">
        Punkt na przerywanej przekątnej = idealna kalibracja; wielkość punktu = liczba prognoz.
        {ece !== null ? ` ECE (średni błąd kalibracji): ${liczba(ece, 3)}; niżej = lepiej.` : ""}
      </p>
      <details>
        <summary className="przycisk przycisk--maly">Pokaż dane (tabela koszyków)</summary>
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
        <section className="przewijanie" tabIndex={0} aria-label="Koszyki, przewijane">
          <Tabela>
            <thead>
              <tr>
                <th scope="col">Koszyk</th>
                <th scope="col" className="do-prawej">
                  Średnia przewidywana szansa
                </th>
                <th scope="col" className="do-prawej">
                  Odsetek wzrostów
                </th>
                <th scope="col" className="do-prawej">
                  Liczba prognoz
                </th>
              </tr>
            </thead>
            <tbody>
              {koszyki.map((k) => (
                <tr key={k.bin}>
                  <th scope="row">
                    {k.bin * 10}–{k.bin * 10 + 10}%
                  </th>
                  <td className="do-prawej liczby">{procent(k.mean_p, 1)}</td>
                  <td className="do-prawej liczby">{procent(k.freq_up, 1)}</td>
                  <td className="do-prawej liczby">{liczba(k.n, 0, true)}</td>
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
export function WykresBriera({ punkty }: { punkty: BrierPoint[] }) {
  const opcje = useMemo(() => {
    const seria = (
      nazwa: string,
      pole: "brier" | "brier_baseline_50" | "brier_baseline_freq",
      barwa: string,
      typ: string,
    ) => ({
      name: nazwa,
      type: "line",
      data: punkty.map((p) => [dzienDanych(p.day), p[pole]]),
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
        valueFormatter: (v: unknown) => (typeof v === "number" ? liczba(v, 3) : "brak"),
      },
      xAxis: { ...OS(), type: "category", data: punkty.map((p) => dzienDanych(p.day)) },
      yAxis: {
        ...OS(),
        type: "value",
        scale: true,
        name: "Brier (niżej = lepiej)",
        nameLocation: "end",
        nameTextStyle: { align: "left", color: kolor("tekst-drugorzedny") },
        // różnice między dniami są rzędu 0,001: 3 miejsca po przecinku, inaczej etykiety
        // osi powtarzały się (0,26 / 0,26 / 0,25)
        axisLabel: { color: kolor("tekst-drugorzedny"), formatter: (v: number) => liczba(v, 3) },
      },
      series: [
        seria("agent", "brier", kolor("akcent"), "solid"),
        seria("stałe 50%", "brier_baseline_50", kolor("wykres-os"), "dashed"),
        seria("częstość z historii", "brier_baseline_freq", kolor("tekst"), "dotted"),
      ],
    };
  }, [punkty]);
  const ref = useWykres(opcje);
  return (
    <div className="stos-maly">
      <div
        ref={ref}
        className="wykres wykres--duzy"
        role="img"
        aria-label="Wynik Briera agenta dzień po dniu na tle dwóch punktów odniesienia. Te same dane są w tabeli pod wykresem."
        data-testid="wykres-briera"
      />
      <ul className="legenda" aria-label="Legenda wykresu Briera">
        <li>
          <span className="legenda__probka" style={{ color: kolor("akcent") }} />
          agent
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--przerywana"
            style={{ color: kolor("wykres-os") }}
          />
          punkt odniesienia: stałe 50%
        </li>
        <li>
          <span
            className="legenda__probka legenda__probka--kropkowana"
            style={{ color: kolor("tekst") }}
          />
          punkt odniesienia: częstość z historii
        </li>
      </ul>
      <details>
        <summary className="przycisk przycisk--maly">Pokaż dane (Brier dziennie)</summary>
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
        <section className="przewijanie" tabIndex={0} aria-label="Brier dziennie, przewijany">
          <Tabela>
            <thead>
              <tr>
                <th scope="col">Dzień (UTC)</th>
                <th scope="col" className="do-prawej">
                  Prognoz
                </th>
                <th scope="col" className="do-prawej">
                  Brier agenta
                </th>
                <th scope="col" className="do-prawej">
                  Stałe 50%
                </th>
                <th scope="col" className="do-prawej">
                  Częstość z historii
                </th>
              </tr>
            </thead>
            <tbody>
              {punkty.map((p) => (
                <tr key={p.day}>
                  <th scope="row">{dzienDanych(p.day)}</th>
                  <td className="do-prawej liczby">{p.n}</td>
                  <td className="do-prawej liczby">{liczba(p.brier, 3)}</td>
                  <td className="do-prawej liczby">
                    {p.brier_baseline_50 === null ? "brak" : liczba(p.brier_baseline_50, 3)}
                  </td>
                  <td className="do-prawej liczby">
                    {p.brier_baseline_freq === null ? "brak" : liczba(p.brier_baseline_freq, 3)}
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
