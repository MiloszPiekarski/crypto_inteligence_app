import type { ComponentProps, ReactNode } from "react";
import { Ikona } from "./Ikona";

type SymbolKarty = ComponentProps<typeof Ikona>["nazwa"];

export function Karta({
  ikona,
  tytul,
  miary,
  children,
}: {
  ikona: SymbolKarty;
  tytul: string;
  miary?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="wynik-karta">
      <strong>
        <Ikona nazwa={ikona} />
        {tytul}
      </strong>
      {miary}
      {children && <div>{children}</div>}
    </div>
  );
}

// Każdy rysunek ma obok odpowiednik tekstowy, również bez JS.
export function Pierscien({ ile, razem }: { ile: number; razem: number }) {
  if (razem <= 0) return null;
  return (
    <svg className="wynik-kolo" aria-hidden="true" viewBox="0 0 44 44">
      <circle cx="22" cy="22" r="18" />
      <circle
        cx="22"
        cy="22"
        r="18"
        pathLength="100"
        strokeDasharray={`${(100 * ile) / razem} 100`}
      />
    </svg>
  );
}

export function Udzial({ ile, razem }: { ile: number; razem: number }) {
  if (razem <= 0) return null;
  return (
    <span aria-hidden="true" className="wynik-pas">
      <span style={{ width: `${(100 * ile) / razem}%` }} />
    </span>
  );
}

export function LiniaCen({ ceny }: { ceny: number[] }) {
  if (ceny.length < 2 || !ceny.every(Number.isFinite)) return null;
  const min = Math.min(...ceny);
  const zakres = Math.max(...ceny) - min;
  const punkty = ceny
    .map(
      (y, i) =>
        `${((i * 240) / (ceny.length - 1)).toFixed(2)},${zakres ? (44 - (40 * (y - min)) / zakres).toFixed(2) : 24}`,
    )
    .join(" ");
  return (
    <svg className="wynik-linia" aria-hidden="true" viewBox="0 0 240 48" preserveAspectRatio="none">
      <polygon points={`0,48 ${punkty} 240,48`} fill="currentColor" opacity=".09" />
      <polyline
        points={punkty}
        pathLength="1"
        stroke="currentColor"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
        strokeLinejoin="round"
        fill="none"
      />
    </svg>
  );
}

export function Porownanie({
  wiersze,
}: {
  wiersze: { nazwa: string; liczba: number; tekst: string }[];
}) {
  const skala = Math.max(...wiersze.map((w) => Math.abs(w.liczba)));
  const dwustronne = wiersze.some((w) => w.liczba < 0);
  return (
    <dl className="wynik-belki">
      {wiersze.map((w) => {
        const szerokosc = skala ? (Math.abs(w.liczba) / skala) * (dwustronne ? 50 : 100) : 0;
        return (
          <div key={w.nazwa}>
            <dt>{w.nazwa}</dt>
            <dd className="liczby">{w.tekst}</dd>
            <dd aria-hidden="true" className="wynik-pas" data-zero={dwustronne ? "srodek" : "lewo"}>
              <span
                style={{
                  width: `${szerokosc}%`,
                  marginLeft: `${(dwustronne ? 50 : 0) - (w.liczba < 0 ? szerokosc : 0)}%`,
                  background: w.liczba < 0 ? "var(--kolor-spadek)" : undefined,
                }}
              />
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
