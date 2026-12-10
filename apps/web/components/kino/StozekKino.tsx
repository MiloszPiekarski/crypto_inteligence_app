"use client";
import { useEffect, useRef, useState } from "react";
import { cenaZLiczby } from "@/lib/format";
import { ukladStozka } from "@/lib/kino/uklad";
import { cenyScenariuszy } from "@/lib/ocena";
import type { Quantiles } from "@/lib/typy";

/** Podpisy granic stożka po ludzku (poprawki interfejsu 10.12.2026, punkt 5): zamiast „95%
 * 99,50” mówią, co znaczy granica. Dwie linie: nazwa z ceną i krótkie wyjaśnienie. */
export const PODPISY_STOZKA: readonly {
  k: keyof Quantiles;
  nazwa: string;
  wyjasnienie: string;
}[] = [
  { k: "q95", nazwa: "górna granica", wyjasnienie: "tylko 5% szans na wyżej" },
  { k: "q50", nazwa: "środek", wyjasnienie: "tyle samo szans na wyżej i niżej" },
  { k: "q05", nazwa: "dolna granica", wyjasnienie: "tylko 5% szans na niżej" },
];

/**
 * Oś i podpisy stożka scenariuszy. Same scenariusze rysują cząstki (silnik), tutaj tylko
 * liczby: ceny granic na horyzoncie 24 h, cena oceny i oś czasu. Ten sam układ
 * (`ukladStozka`) co cząstki, więc podpis stoi przy swojej mgle. Obszar ma szerokość kolumny
 * i wysokość zależną od okna (`clamp` w kino.css); układ SVG to wymiary w pikselach
 * (`ResizeObserver`), więc napisy mają stały rozmiar na każdym ekranie.
 */
export function StozekKino({
  zamkniecia,
  zamkniecie,
  q,
  symbol,
}: {
  zamkniecia: number[];
  zamkniecie: number;
  q: Quantiles;
  symbol: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [wym, setWym] = useState<{ w: number; h: number }>({ w: 1000, h: 520 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ustaw = () => {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) setWym({ w: Math.round(r.width), h: Math.round(r.height) });
    };
    ustaw();
    const obs = new ResizeObserver(ustaw);
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  const { w: W, h: H } = wym;
  const u = ukladStozka(zamkniecia, zamkniecie, q, W);
  const ceny = cenyScenariuszy(zamkniecie, q);
  const x0 = u.x0 * W;
  const x1 = u.x1 * W;
  const y0 = u.y(zamkniecie) * H;
  // podpisy granic bez nakładania: co najmniej 40 px odstępu w pionie
  const ys = PODPISY_STOZKA.map(({ k }) => u.y(ceny[k]) * H);
  for (let i = 1; i < ys.length; i++) {
    ys[i] = Math.max(ys[i] as number, (ys[i - 1] as number) + 40);
  }
  return (
    <>
      <div className="kino-stozek" data-kino-stozek ref={ref}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="kino-stozek__svg"
          role="img"
          aria-label={`Możliwe ceny ${symbol} za 24 h według modelu: górna granica ${cenaZLiczby(ceny.q95)}, środek ${cenaZLiczby(ceny.q50)}, dolna granica ${cenaZLiczby(ceny.q05)} USDT.`}
        >
          <line x1={x0} x2={x0} y1={H * 0.04} y2={H * 0.94} className="kino-stozek__teraz" />
          <line x1={x1} x2={x1} y1={H * 0.04} y2={H * 0.94} className="kino-stozek__horyzont" />
          {(["q25", "q75"] as const).map((k) => {
            const y = u.y(ceny[k]) * H;
            return (
              <line key={k} x1={x1 - 6} x2={x1} y1={y} y2={y} className="kino-stozek__kreska" />
            );
          })}
          {PODPISY_STOZKA.map(({ k, nazwa, wyjasnienie }, i) => {
            const y = u.y(ceny[k]) * H;
            const yp = ys[i] as number;
            return (
              <g key={k} className={k === "q50" ? "kino-stozek__mediana" : undefined}>
                <line x1={x1 - 10} x2={x1} y1={y} y2={y} className="kino-stozek__kreska" />
                <text x={x1 + 12} y={yp + 2} className="kino-stozek__podpis">
                  {nazwa}: {cenaZLiczby(ceny[k])}
                </text>
                <text x={x1 + 12} y={yp + 20} className="kino-stozek__os">
                  {wyjasnienie}
                </text>
              </g>
            );
          })}
          <circle cx={x0} cy={y0} r={4} className="kino-stozek__punkt" />
          <text x={x0 - 12} y={y0 - 14} textAnchor="end" className="kino-stozek__podpis">
            cena przy ocenie {cenaZLiczby(zamkniecie)}
          </text>
          <text x={6} y={H - 4} className="kino-stozek__os">
            3 dni temu
          </text>
          <text x={x0} y={H - 4} textAnchor="middle" className="kino-stozek__os">
            ocena
          </text>
          <text x={x1} y={H - 4} textAnchor="middle" className="kino-stozek__os">
            za 24 h
          </text>
        </svg>
      </div>
      <dl className="kino-scenariusze liczby">
        {PODPISY_STOZKA.map(({ k, nazwa, wyjasnienie }) => (
          <div key={k}>
            <dt>
              {nazwa} ({wyjasnienie})
            </dt>
            <dd>{cenaZLiczby(ceny[k])} USDT</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
