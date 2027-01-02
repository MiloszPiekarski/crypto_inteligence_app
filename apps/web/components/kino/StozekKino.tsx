"use client";
import { useEffect, useRef, useState } from "react";
import { useJezykFormatu } from "@/components/Strefa";
import { cenaZLiczby } from "@/lib/format";
import { PODPIS_WASKI, STOZEK_WASKI, ukladStozka } from "@/lib/kino/uklad";
import { type NapisyAktywa, wstaw } from "@/lib/napisy";
import { cenyScenariuszy } from "@/lib/ocena";
import type { Quantiles } from "@/lib/typy";

/** Podpisy granic stożka po ludzku (poprawki interfejsu 10.12.2026, punkt 5): zamiast „95%
 * 99,50” mówią, co znaczy granica. Dwie linie: nazwa z ceną i krótkie wyjaśnienie. */
export type NapisyStozka = NapisyAktywa["stozek"];

export function podpisyStozka(n: NapisyStozka): readonly {
  k: keyof Quantiles;
  nazwa: string;
  wyjasnienie: string;
}[] {
  return [
    { k: "q95", nazwa: n.gorna, wyjasnienie: n.gornaOpis },
    { k: "q50", nazwa: n.srodek, wyjasnienie: n.srodekOpis },
    { k: "q05", nazwa: n.dolna, wyjasnienie: n.dolnaOpis },
  ];
}

/**
 * Oś i podpisy stożka scenariuszy. Same scenariusze rysują cząstki (silnik), tutaj tylko
 * liczby: ceny granic na horyzoncie 24 h, cena oceny i oś czasu. Ten sam układ
 * (`ukladStozka`) co cząstki, więc podpis stoi przy swojej mgle. Obszar ma szerokość kolumny
 * i wysokość zależną od okna (`clamp` w kino.css); układ SVG to wymiary w pikselach
 * (`ResizeObserver`), więc napisy mają stały rozmiar na każdym ekranie.
 *
 * Uwaga właściciela 11.12.2026 (telefon: „bardzo kiepski … nie da się tego czytać”): sama mgła
 * cząstek nie wystarcza do odczytu, a podpisy wychodziły poza kadr. Teraz SVG rysuje też
 * wachlarz (pasmo 5–95% i 25–75%, linia środka) i historię ceny w tym samym układzie co
 * cząstki (bez WebGL wykres też jest czytelny), a na wąskim obszarze podpisy są krótkie (sama
 * cena przy granicy; nazwy z wyjaśnieniem są w liście pod wykresem) i nie wychodzą poza kadr.
 * Fala 4 (12.12.2026, „chujowo się rozkłada”): na telefonie podpis to jedna linia z ceną
 * (13 px), horyzont przesunięty w prawo o tyle, ile zajmuje najdłuższa cena (`ukladStozka`),
 * bez podpisu „teraz” nad punktem, który wchodził na linię historii.
 */
export function StozekKino({
  zamkniecia,
  zamkniecie,
  q,
  symbol,
  napisy,
}: {
  zamkniecia: number[];
  zamkniecie: number;
  q: Quantiles;
  symbol: string;
  napisy: NapisyStozka;
}) {
  const PODPISY_STOZKA = podpisyStozka(napisy);
  const ref = useRef<HTMLDivElement>(null);
  const jf = useJezykFormatu();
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
  const waski = W < STOZEK_WASKI;
  const odstep = waski ? 22 : 40;
  const ys = PODPISY_STOZKA.map(({ k }) => u.y(ceny[k]) * H);
  for (let i = 1; i < ys.length; i++) {
    ys[i] = Math.max(ys[i] as number, (ys[i - 1] as number) + odstep);
  }
  const yc = (k: keyof Quantiles) => (u.y(ceny[k]) * H).toFixed(1);
  const pasmo = (gora: keyof Quantiles, dol: keyof Quantiles) =>
    `${x0.toFixed(1)},${y0.toFixed(1)} ${x1.toFixed(1)},${yc(gora)} ${x1.toFixed(1)},${yc(dol)}`;
  // historia: te same położenia co grań cząstek (`historia` w lib/kino/uklad.ts)
  const n = zamkniecia.length;
  const linia =
    n >= 2
      ? zamkniecia
          .map((c, i) => `${((i / (n - 1)) * x0).toFixed(1)},${(u.y(c) * H).toFixed(1)}`)
          .join(" ")
      : null;
  // podpis ceny oceny nad punktem tylko na szerokim obszarze: na telefonie (fala 4) wchodził
  // na linię historii; cenę oceny podaje oś („ocena”) i nagłówek strony aktywa
  const podpisOceny = waski
    ? null
    : wstaw(napisy.cenaPrzyOcenie, { cena: cenaZLiczby(zamkniecie, jf) });
  return (
    <>
      <div
        className={`kino-stozek${waski ? " kino-stozek--waski" : ""}`}
        data-kino-stozek
        ref={ref}
      >
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="kino-stozek__svg"
          role="img"
          aria-label={wstaw(napisy.kinoAria, {
            symbol,
            gorna: cenaZLiczby(ceny.q95, jf),
            srodek: cenaZLiczby(ceny.q50, jf),
            dolna: cenaZLiczby(ceny.q05, jf),
          })}
        >
          <line x1={x0} x2={x0} y1={H * 0.04} y2={H * 0.94} className="kino-stozek__teraz" />
          <line x1={x1} x2={x1} y1={H * 0.04} y2={H * 0.94} className="kino-stozek__horyzont" />
          <polygon points={pasmo("q95", "q05")} className="kino-stozek__pasmo" />
          <polygon
            points={pasmo("q75", "q25")}
            className="kino-stozek__pasmo kino-stozek__pasmo--srodek"
          />
          <line x1={x0} x2={x1} y1={y0} y2={yc("q50")} className="kino-stozek__linia-srodka" />
          {linia ? <polyline points={linia} className="kino-stozek__historia" /> : null}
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
                <text
                  x={x1 + (waski ? PODPIS_WASKI.odstep : 12)}
                  y={yp + (waski ? 5 : 2)}
                  className="kino-stozek__podpis"
                >
                  {waski ? cenaZLiczby(ceny[k], jf) : `${nazwa}: ${cenaZLiczby(ceny[k], jf)}`}
                </text>
                {waski ? null : (
                  <text x={x1 + 12} y={yp + 18} className="kino-stozek__os">
                    {wyjasnienie}
                  </text>
                )}
              </g>
            );
          })}
          <circle cx={x0} cy={y0} r={4} className="kino-stozek__punkt" />
          {podpisOceny ? (
            <text x={x0 - 12} y={y0 - 14} textAnchor="end" className="kino-stozek__podpis">
              {podpisOceny}
            </text>
          ) : null}
          <text x={6} y={H - 4} className="kino-stozek__os">
            {napisy.osTrzyDni}
          </text>
          <text x={x0} y={H - 4} textAnchor="middle" className="kino-stozek__os">
            {napisy.osOcena}
          </text>
          <text x={x1} y={H - 4} textAnchor="middle" className="kino-stozek__os">
            {napisy.osZa24}
          </text>
        </svg>
      </div>
      <dl className="kino-scenariusze liczby">
        {PODPISY_STOZKA.map(({ k, nazwa, wyjasnienie }) => (
          <div key={k}>
            <dt>
              {nazwa} ({wyjasnienie})
            </dt>
            <dd>{cenaZLiczby(ceny[k], jf)} USDT</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
