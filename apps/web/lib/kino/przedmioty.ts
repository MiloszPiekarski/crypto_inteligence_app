/**
 * Przedmioty zakładek: w przejściu między zakładkami (prośba właściciela 11.12.2026: „niech
 * to się rozpada w cząstki, ale nie mają tworzyć żadnych okręgów, mają się rozwiać po ekranie
 * i polecieć ładnie, jakby wiatr wiał na wszystkie strony, i potem utworzyć jakiś przedmiot”)
 * cząstki starego widoku i jego tła rozwiewają się i składają w znak zakładki, do której
 * leci użytkownik: świece (Przegląd rynku), wachlarz prognozy (strona aktywa), kolba
 * (Laboratorium), waga (Trafność modeli), dymek (Zapytaj rynek), kłódka (Konto), kryształ
 * (strona główna).
 *
 * Czyste funkcje, bez DOM: rysunek to kreski (łamane) i wypełnienia (wielokąty) w kwadracie
 * [-1, 1] × [-1, 1] (oś y w dół). Znak jest dekoracją, nie danymi: żadna liczba z rysunku nie
 * trafia do użytkownika (świece mają stały, umowny kształt).
 */

import type { Miejsce } from "@/lib/kino/trasy";
import { type Budowa, type Rgba, ROLA } from "@/lib/kino/uklad";

export type Punkt = readonly [number, number];
/** Łamana; `zloto` = akcent (złoto tylko jako akcent, wizja), `waga` = gęstość cząstek. */
export type Kreska = { punkty: Punkt[]; zloto?: boolean; waga?: number };
/** Wielokąt wypełniony rzadkim pyłem; `gestosc` względem kresek tej samej długości obwodu. */
export type Wypelnienie = { wielokat: Punkt[]; zloto?: boolean; gestosc: number };
export type Rysunek = { kreski: Kreska[]; wypelnienia: Wypelnienie[] };

/** Łuk (bez pełnego okręgu, chyba że ktoś poda 2π): środek, promień, kąty w radianach. */
export function luk(
  cx: number,
  cy: number,
  r: number,
  a0: number,
  a1: number,
  kroki = 18,
): Punkt[] {
  const p: Punkt[] = [];
  for (let k = 0; k <= kroki; k++) {
    const a = a0 + ((a1 - a0) * k) / kroki;
    p.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
  }
  return p;
}

/** Prostokąt o zaokrąglonych rogach jako zamknięta łamana (zgodnie ze wskazówkami zegara
 * na ekranie, od środka dolnej krawędzi). */
export function prostokatZaokraglony(
  x0: number,
  y0: number,
  x1: number,
  y1: number,
  r: number,
): Punkt[] {
  const P = Math.PI;
  return [
    [(x0 + x1) / 2, y1],
    ...luk(x0 + r, y1 - r, r, P / 2, P, 6),
    ...luk(x0 + r, y0 + r, r, P, 1.5 * P, 6),
    ...luk(x1 - r, y0 + r, r, 1.5 * P, 2 * P, 6),
    ...luk(x1 - r, y1 - r, r, 0, P / 2, 6),
    [(x0 + x1) / 2, y1],
  ];
}

function swieca(x: number, gora: number, dol: number, knotG: number, knotD: number, zloto = false) {
  const w = 0.085;
  const korpus: Punkt[] = [
    [x - w, gora],
    [x + w, gora],
    [x + w, dol],
    [x - w, dol],
    [x - w, gora],
  ];
  return {
    kreski: [
      { punkty: korpus, zloto },
      { punkty: [[x, knotG] as Punkt, [x, gora] as Punkt], zloto, waga: 0.8 },
      { punkty: [[x, dol] as Punkt, [x, knotD] as Punkt], zloto, waga: 0.8 },
    ],
    wypelnienie: { wielokat: korpus, zloto, gestosc: 0.6 },
  };
}

function swiece(): Rysunek {
  const s = [
    swieca(-0.72, 0.25, 0.55, 0.08, 0.7),
    swieca(-0.36, 0.02, 0.38, -0.12, 0.52),
    swieca(0, 0.12, 0.46, -0.02, 0.6),
    swieca(0.36, -0.32, 0.16, -0.48, 0.3),
    swieca(0.72, -0.66, -0.2, -0.88, 0.02, true),
  ];
  return {
    kreski: [
      ...s.flatMap((x) => x.kreski),
      {
        punkty: [
          [-0.95, 0.85],
          [0.95, 0.85],
        ],
        waga: 0.45,
      },
    ],
    wypelnienia: s.map((x) => x.wypelnienie),
  };
}

function kolba(): Rysunek {
  const brzeg = (y: number) => 0.14 + (0.7 - 0.14) * ((y + 0.3) / 1.05);
  const powierzchnia: Punkt[] = [];
  for (let k = 0; k <= 24; k++) {
    const x = -brzeg(0.25) + (2 * brzeg(0.25) * k) / 24;
    powierzchnia.push([x, 0.25 + 0.03 * Math.sin(x * 12)]);
  }
  const ciecz: Punkt[] = [...powierzchnia, [0.7, 0.75], [0.6, 0.85], [-0.6, 0.85], [-0.7, 0.75]];
  return {
    kreski: [
      {
        punkty: [
          [-0.24, -0.88],
          [0.24, -0.88],
        ],
      },
      {
        punkty: [
          [-0.14, -0.88],
          [-0.14, -0.3],
          [-0.7, 0.75],
          [-0.6, 0.85],
          [0.6, 0.85],
          [0.7, 0.75],
          [0.14, -0.3],
          [0.14, -0.88],
        ],
      },
      { punkty: powierzchnia, zloto: true },
      { punkty: luk(-0.16, 0.5, 0.045, 0, 2 * Math.PI, 10), zloto: true, waga: 0.6 },
      { punkty: luk(0.12, 0.64, 0.035, 0, 2 * Math.PI, 10), zloto: true, waga: 0.6 },
      { punkty: luk(0.22, 0.42, 0.03, 0, 2 * Math.PI, 10), zloto: true, waga: 0.6 },
    ],
    wypelnienia: [{ wielokat: ciecz, zloto: true, gestosc: 0.35 }],
  };
}

function waga(): Rysunek {
  const szalka = (x0: number, x1: number, y: number): Punkt[] => {
    const p: Punkt[] = [];
    for (let k = 0; k <= 16; k++) {
      const u = k / 16;
      p.push([x0 + (x1 - x0) * u, y + 0.14 * Math.sin(Math.PI * u)]);
    }
    return p;
  };
  const lewy: Punkt = [-0.75, -0.5];
  const prawy: Punkt = [0.75, -0.6];
  return {
    kreski: [
      {
        punkty: [
          [0, -0.55],
          [0, 0.72],
        ],
      },
      {
        punkty: [
          [-0.28, 0.86],
          [0, 0.7],
          [0.28, 0.86],
          [-0.28, 0.86],
        ],
      },
      { punkty: [lewy, prawy] },
      {
        punkty: [
          [-0.06, -0.52],
          [0, -0.64],
          [0.06, -0.56],
          [-0.06, -0.52],
        ],
        zloto: true,
      },
      { punkty: [[-0.98, 0.08], lewy, [-0.52, 0.08]], waga: 0.6 },
      { punkty: [[0.52, -0.02], prawy, [0.98, -0.02]], waga: 0.6 },
      { punkty: szalka(-1, -0.5, 0.08) },
      { punkty: szalka(0.5, 1, -0.02) },
    ],
    wypelnienia: [
      { wielokat: szalka(-1, -0.5, 0.08), zloto: true, gestosc: 0.5 },
      { wielokat: szalka(0.5, 1, -0.02), zloto: true, gestosc: 0.5 },
    ],
  };
}

function dymek(): Rysunek {
  const P = Math.PI;
  const r = 0.2;
  const [x0, y0, x1, y1] = [-0.9, -0.6, 0.9, 0.35];
  const obrys: Punkt[] = [
    [-0.05, y1],
    ...luk(x1 - r, y1 - r, r, P / 2, 0, 6),
    ...luk(x1 - r, y0 + r, r, 0, -P / 2, 6),
    ...luk(x0 + r, y0 + r, r, -P / 2, -P, 6),
    ...luk(x0 + r, y1 - r, r, P, P / 2, 6),
    [-0.35, y1],
    [-0.55, 0.78],
    [-0.05, y1],
  ];
  const kropka = (x: number): Wypelnienie => ({
    wielokat: luk(x, -0.13, 0.075, 0, 2 * P, 12),
    zloto: true,
    gestosc: 6,
  });
  return {
    kreski: [{ punkty: obrys }],
    wypelnienia: [kropka(-0.4), kropka(0), kropka(0.4)],
  };
}

function klodka(): Rysunek {
  const P = Math.PI;
  const dziurka: Punkt[] = [
    ...luk(0, 0.26, 0.1, P * 0.72, P * 2.28, 14),
    [0.06, 0.6],
    [-0.06, 0.6],
  ];
  return {
    kreski: [
      { punkty: prostokatZaokraglony(-0.62, -0.1, 0.62, 0.86, 0.1) },
      {
        punkty: [[-0.42, -0.1], [-0.42, -0.42], ...luk(0, -0.42, 0.42, P, 2 * P, 20), [0.42, -0.1]],
      },
      { punkty: [...dziurka, dziurka[0] as Punkt], zloto: true },
    ],
    wypelnienia: [{ wielokat: dziurka, zloto: true, gestosc: 2.5 }],
  };
}

function krysztal(): Rysunek {
  const g = -0.2;
  return {
    kreski: [
      {
        punkty: [
          [-0.45, -0.62],
          [0.45, -0.62],
          [0.95, g],
          [0, 0.9],
          [-0.95, g],
          [-0.45, -0.62],
        ],
      },
      {
        punkty: [
          [-0.95, g],
          [0.95, g],
        ],
        waga: 0.7,
      },
      {
        punkty: [
          [-0.45, -0.62],
          [-0.3, g],
          [-0.15, -0.62],
          [0, g],
          [0.15, -0.62],
          [0.3, g],
          [0.45, -0.62],
        ],
        waga: 0.6,
      },
      ...[-0.6, -0.3, 0, 0.3, 0.6].map((x) => ({
        punkty: [[x, g] as Punkt, [0, 0.9] as Punkt],
        waga: 0.45,
      })),
      // błysk: czteroramienna gwiazdka, złoty akcent
      {
        punkty: [
          [0.78, -0.98],
          [0.78, -0.62],
        ],
        zloto: true,
        waga: 0.7,
      },
      {
        punkty: [
          [0.6, -0.8],
          [0.96, -0.8],
        ],
        zloto: true,
        waga: 0.7,
      },
    ],
    wypelnienia: [
      {
        wielokat: [
          [-0.45, -0.62],
          [0.45, -0.62],
          [0.95, g],
          [-0.95, g],
        ],
        gestosc: 0.25,
      },
    ],
  };
}

function wachlarz(): Rysunek {
  const s: Punkt = [0.1, -0.1];
  const koniec = (y: number): Punkt => [0.95, y];
  return {
    kreski: [
      {
        punkty: [
          [-0.95, 0.3],
          [-0.8, 0.1],
          [-0.65, 0.22],
          [-0.5, -0.05],
          [-0.35, 0.05],
          [-0.2, -0.15],
          [-0.05, -0.02],
          s,
        ],
      },
      { punkty: [s, koniec(-0.7)], waga: 0.7 },
      { punkty: [s, koniec(0.55)], waga: 0.7 },
      { punkty: [s, koniec(-0.4)], waga: 0.5 },
      { punkty: [s, koniec(0.25)], waga: 0.5 },
      { punkty: [s, koniec(-0.08)], zloto: true },
      {
        punkty: [
          [-0.95, 0.78],
          [0.95, 0.78],
        ],
        waga: 0.4,
      },
    ],
    wypelnienia: [{ wielokat: [s, koniec(-0.7), koniec(0.55)], gestosc: 0.3 }],
  };
}

/** Rysunek znaku zakładki (intro: kryształ, jak strona główna). */
export function rysunekMiejsca(m: Miejsce): Rysunek {
  switch (m) {
    case "panorama":
      return swiece();
    case "obserwatorium":
      return wachlarz();
    case "laboratorium":
      return kolba();
    case "stacja":
      return waga();
    case "rozmowa":
      return dymek();
    case "konto":
      return klodka();
    default:
      return krysztal();
  }
}

function dlugosc(p: readonly Punkt[]): number {
  let s = 0;
  for (let k = 1; k < p.length; k++) {
    const a = p[k - 1] as Punkt;
    const b = p[k] as Punkt;
    s += Math.hypot(b[0] - a[0], b[1] - a[1]);
  }
  return s;
}

/** Punkt łamanej w ułamku `u` jej długości. */
function naLamanej(p: readonly Punkt[], u: number, cala: number): Punkt {
  let cel = u * cala;
  for (let k = 1; k < p.length; k++) {
    const a = p[k - 1] as Punkt;
    const b = p[k] as Punkt;
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (cel <= d || k === p.length - 1) {
      const t = d > 0 ? Math.min(1, cel / d) : 0;
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    cel -= d;
  }
  return p[0] as Punkt;
}

/** Czy punkt leży w wielokącie (reguła parzystości). */
export function wWielokacie(x: number, y: number, w: readonly Punkt[]): boolean {
  let wynik = false;
  for (let i = 0, j = w.length - 1; i < w.length; j = i++) {
    const [xi, yi] = w[i] as Punkt;
    const [xj, yj] = w[j] as Punkt;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) wynik = !wynik;
  }
  return wynik;
}

/** Normalny rozkład (Box–Muller) z generatora równomiernego. */
function normalna(los: () => number): number {
  const u = Math.max(1e-9, los());
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * los());
}

const LOD: Rgba = [0.8, 0.92, 1.0, 0.85];
const LOD_POSWIATA: Rgba = [0.5, 0.72, 1.0, 0.22];
const ZLOTO: Rgba = [0.98, 0.78, 0.36, 0.9];
const ZLOTO_POSWIATA: Rgba = [0.95, 0.7, 0.3, 0.24];

/**
 * Znak zakładki z cząstek, wpisany w kwadrat o środku `srodek` i połowie boku `polowa` (px
 * ekranu, rola tło: nie przewija się). Zajmuje całą wolną pojemność `b`: na każde wolne
 * miejsce z prawdopodobieństwem `udzial` cząstka znaku, inaczej pył rozwiany po całym ekranie
 * (dryf w losową stronę, bez wiru). Przemieszanie znaku i pyłu po indeksach sprawia, że
 * w przejściu znak składa się z cząstek z każdej części starego widoku i jego tła.
 */
export function przedmiot(
  b: Budowa,
  m: Miejsce,
  srodek: readonly [number, number],
  polowa: number,
  udzial: number,
  szer: number,
  wys: number,
  los: () => number,
): void {
  const r = rysunekMiejsca(m);
  const dl = r.kreski.map((k) => dlugosc(k.punkty) * (k.waga ?? 1));
  const sumaKresek = dl.reduce((s, x) => s + x, 0);
  const obw = r.wypelnienia.map(
    (w) => dlugosc([...w.wielokat, w.wielokat[0] as Punkt]) * w.gestosc,
  );
  const sumaWyp = obw.reduce((s, x) => s + x, 0) * 0.35;
  const suma = sumaKresek + sumaWyp;
  const naEkran = (p: Punkt): [number, number] => [
    srodek[0] + p[0] * polowa,
    srodek[1] + p[1] * polowa,
  ];
  const wybierz = (wagi: number[], cel: number): number => {
    let s = cel;
    for (let k = 0; k < wagi.length; k++) {
      s -= wagi[k] as number;
      if (s <= 0) return k;
    }
    return wagi.length - 1;
  };
  while (b.wolne > 0) {
    if (los() >= udzial) {
      // pył: dryf w losową stronę o 20–90 px (tor powoli przemierzany), słabe światło
      const x = (los() * 1.1 - 0.05) * szer;
      const y = (los() * 1.1 - 0.05) * wys;
      const a = los() * Math.PI * 2;
      const d = 20 + los() * 70;
      b.dodaj(
        [x, y, x + Math.cos(a) * d, y + Math.sin(a) * d],
        [0.03 + los() * 0.05, los(), 4, 0.9 + los() * 1.3],
        [0.7, 0.82, 1.0, 0.1 + los() * 0.14],
        1,
        ROLA.tlo,
      );
      continue;
    }
    const cel = los() * suma;
    let p: Punkt;
    let zloto: boolean;
    let wypelnienie = false;
    if (cel < sumaKresek) {
      const k = r.kreski[wybierz(dl, cel)] as Kreska;
      p = naLamanej(k.punkty, los(), dlugosc(k.punkty));
      zloto = k.zloto === true;
    } else {
      const w = r.wypelnienia[wybierz(obw, (cel - sumaKresek) / 0.35)] as Wypelnienie;
      let xs = 0;
      let ys = 0;
      let x0 = Infinity;
      let x1 = -Infinity;
      let y0 = Infinity;
      let y1 = -Infinity;
      for (const [x, y] of w.wielokat) {
        x0 = Math.min(x0, x);
        x1 = Math.max(x1, x);
        y0 = Math.min(y0, y);
        y1 = Math.max(y1, y);
        xs += x;
        ys += y;
      }
      p = [xs / w.wielokat.length, ys / w.wielokat.length];
      for (let proba = 0; proba < 30; proba++) {
        const x = x0 + los() * (x1 - x0);
        const y = y0 + los() * (y1 - y0);
        if (wWielokacie(x, y, w.wielokat)) {
          p = [x, y];
          break;
        }
      }
      zloto = w.zloto === true;
      wypelnienie = true;
    }
    const poswiata = !wypelnienie && los() < 0.22;
    const sigma = (poswiata ? 0.028 : 0.006) * polowa;
    const [x, y] = naEkran(p);
    const px = x + normalna(los) * sigma;
    const py = y + normalna(los) * sigma;
    let kolor: Rgba;
    if (wypelnienie) kolor = zloto ? [0.95, 0.72, 0.3, 0.22] : [0.6, 0.78, 1.0, 0.14];
    else if (poswiata) kolor = zloto ? ZLOTO_POSWIATA : LOD_POSWIATA;
    else kolor = zloto ? ZLOTO : LOD;
    b.dodaj(
      [px, py, px, py],
      [0, 0, 1.2, poswiata ? 2.2 + los() * 2 : 1.1 + los() * 1.2],
      kolor,
      poswiata ? 1 : 0.55,
      ROLA.tlo,
    );
  }
}
