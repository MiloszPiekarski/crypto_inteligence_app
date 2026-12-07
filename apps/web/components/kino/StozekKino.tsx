import { cenaZLiczby } from "@/lib/format";
import { ukladStozka, WEZLY } from "@/lib/kino/uklad";
import { cenyScenariuszy } from "@/lib/ocena";
import type { Quantiles } from "@/lib/typy";

/** Wymiary układu SVG; obszar cząstek ma te same proporcje (CSS `aspect-ratio`). */
export const SZER = 1000;
export const WYS = 520;

const PODPIS: Record<keyof Quantiles, string> = {
  q05: "5%",
  q25: "25%",
  q50: "mediana",
  q75: "75%",
  q95: "95%",
};

/**
 * Oś i podpisy stożka scenariuszy. Same scenariusze rysują cząstki (silnik), tutaj tylko
 * liczby: ceny kwantyli na horyzoncie 24 h, cena oceny i oś czasu. Ten sam układ
 * (`ukladStozka`) co cząstki, więc podpis stoi dokładnie przy swojej mgle.
 */
export function StozekKino({
  zamkniecia,
  zamkniecie,
  q,
}: {
  zamkniecia: number[];
  zamkniecie: number;
  q: Quantiles;
}) {
  const u = ukladStozka(zamkniecia, zamkniecie, q);
  const ceny = cenyScenariuszy(zamkniecie, q);
  const x0 = u.x0 * SZER;
  const x1 = u.x1 * SZER;
  const y0 = u.y(zamkniecie) * WYS;
  return (
    <>
      <div className="kino-stozek" data-kino-stozek>
        <svg
          viewBox={`0 0 ${SZER} ${WYS}`}
          className="kino-stozek__svg"
          role="img"
          aria-label={`Stożek scenariuszy ceny BTC na 24 h: od ${cenaZLiczby(ceny.q05)} (5%) do ${cenaZLiczby(ceny.q95)} (95%), mediana ${cenaZLiczby(ceny.q50)} USDT.`}
        >
          <line x1={x0} x2={x0} y1={WYS * 0.04} y2={WYS * 0.94} className="kino-stozek__teraz" />
          <line x1={x1} x2={x1} y1={WYS * 0.04} y2={WYS * 0.94} className="kino-stozek__horyzont" />
          {WEZLY.map(([, k]) => {
            const y = u.y(ceny[k]) * WYS;
            return (
              <g key={k} className={k === "q50" ? "kino-stozek__mediana" : undefined}>
                <line x1={x1 - 10} x2={x1} y1={y} y2={y} className="kino-stozek__kreska" />
                <text x={x1 + 12} y={y + 5} className="kino-stozek__podpis">
                  {PODPIS[k]} {cenaZLiczby(ceny[k])}
                </text>
              </g>
            );
          })}
          <circle cx={x0} cy={y0} r={4} className="kino-stozek__punkt" />
          <text x={x0 - 12} y={y0 - 14} textAnchor="end" className="kino-stozek__podpis">
            cena oceny {cenaZLiczby(zamkniecie)}
          </text>
          <text x={6} y={WYS - 4} className="kino-stozek__os">
            −72 h
          </text>
          <text x={x0} y={WYS - 4} textAnchor="middle" className="kino-stozek__os">
            chwila oceny
          </text>
          <text x={x1} y={WYS - 4} textAnchor="middle" className="kino-stozek__os">
            +24 h
          </text>
        </svg>
      </div>
      <dl className="kino-scenariusze liczby">
        {WEZLY.map(([, k]) => (
          <div key={k}>
            <dt>{PODPIS[k]}</dt>
            <dd>{cenaZLiczby(ceny[k])}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
