// Znak kozy z cząstek nad szczytem grani (fala 4, prośba właściciela 12.12.2026: „wyjeb tę
// kozę [3D] … nie za duża koza, ale nie 3D, tylko tak od przodu narysowana z cząstek, coś jak
// logo … koza agresywna, ale bez jakichś czerwonych oczu … jako symbol kozy”).
//
// Głowa kozy en face jako znak: szerokie rogi zagięte na zewnątrz i w dół (z pierścieniami jak
// u koziorożca), uszy rozłożone na boki, brwi ścięte w „V” ku środkowi (gniew), wąskie oczy-
// szparki w jasnym złocie, grzbiet nosa, nozdrza i spiczasta broda. Wszystko z linii
// (krzywe i odcinki), próbkowanych w punkty co stałą długość łuku; lewa połowa to lustro
// prawej, więc znak jest dokładnie symetryczny. Jednostki: x w prawo, y w górę, czubek brody
// nisko pod zerem, końce rogów około y = 2.
//
// Ruch tylko czasem sceny (stoi przy ograniczonym ruchu): delikatne unoszenie się, oddech
// skali i migotanie punktów. Rysowanie addytywne na płótnie 2D, jak reszta sceny.

export type Czesc = 0 | 1 | 2 | 3;
/** Części znaku: obrys głowy i uszu, rogi, oczy, broda i nos. */
export const CZESC = { glowa: 0, rog: 1, oko: 2, broda: 3 } as const;

type P = readonly [number, number];

/** Punkty znaku: x, y (jednostki znaku), faza migotania; części osobno. */
export type ProbkiZnaku = {
  punkty: Float32Array;
  czesci: Uint8Array;
  liczba: number;
};

/** Punkt do narysowania: ekran (px), jasność 0..1, barwa i rozmiar. */
export type Iskra = { x: number; y: number; a: number; r: number; g: number; b: number; s: number };

/** Barwy części: chłodna biel sceny, złote rogi (akcent), jasne złoto oczu (bez czerwieni). */
export const BARWY: Record<Czesc, readonly [number, number, number]> = {
  0: [0.72, 0.86, 1.0],
  1: [0.98, 0.78, 0.4],
  2: [1.0, 0.9, 0.62],
  3: [0.82, 0.9, 1.0],
};

const bezier = (a: P, b: P, c: P, d: P, t: number): P => {
  const u = 1 - t;
  return [
    u * u * u * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t * t * t * d[0],
    u * u * u * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t * t * t * d[1],
  ];
};

/** Linia jako gęsta łamana (z niej punkty co stałą długość łuku). */
type Linia = { czesc: Czesc; punkty: P[]; gestosc?: number };

const krzywa = (czesc: Czesc, a: P, b: P, c: P, d: P, gestosc?: number): Linia => ({
  czesc,
  punkty: Array.from({ length: 41 }, (_, i) => bezier(a, b, c, d, i / 40)),
  gestosc,
});
const lamana = (czesc: Czesc, punkty: P[], gestosc?: number): Linia => ({
  czesc,
  punkty,
  gestosc,
});

/** Prawa połowa znaku (x ≥ 0 albo przez środek); lewa powstaje z lustra. */
function prawaPolowa(): Linia[] {
  const linie: Linia[] = [];
  // róg: zewnętrzna i wewnętrzna krawędź (zbiegają się w ostrym końcu) i pierścienie w poprzek
  const zew = [
    [0.16, 1.3],
    [0.22, 2.12],
    [1.02, 2.12],
    [0.92, 1.42],
  ] as const;
  const wew = [
    [0.3, 1.28],
    [0.38, 1.88],
    [0.9, 1.9],
    [0.92, 1.42],
  ] as const;
  linie.push(krzywa(CZESC.rog, ...zew, 1.3));
  linie.push(krzywa(CZESC.rog, ...wew, 1.3));
  for (let i = 1; i <= 7; i++) {
    const t = i / 9;
    linie.push(lamana(CZESC.rog, [bezier(...zew, t), bezier(...wew, t)], 1.1));
  }
  // obrys głowy: czoło, skroń, policzek, żuchwa, pysk, podbródek (środek na x = 0)
  linie.push(
    lamana(CZESC.glowa, [
      [0.0, 1.36],
      [0.3, 1.3],
      [0.42, 1.14],
      [0.37, 0.8],
      [0.23, 0.46],
      [0.14, 0.3],
      [0.0, 0.25],
    ]),
  );
  // ucho rozłożone na bok, ostre (górna i dolna krawędź)
  linie.push(
    lamana(CZESC.glowa, [
      [0.42, 1.12],
      [0.66, 1.12],
      [0.9, 1.0],
    ]),
  );
  linie.push(
    lamana(CZESC.glowa, [
      [0.9, 1.0],
      [0.64, 0.96],
      [0.41, 1.0],
    ]),
  );
  // brew: gruba, ścięta w dół ku środkowi (gniew), dwie równoległe kreski
  linie.push(
    lamana(
      CZESC.glowa,
      [
        [0.34, 1.07],
        [0.07, 0.93],
      ],
      1.6,
    ),
  );
  linie.push(
    lamana(
      CZESC.glowa,
      [
        [0.33, 1.03],
        [0.09, 0.9],
      ],
      1.2,
    ),
  );
  // oko: wąska szparka pod brwią, pochylona jak brew
  linie.push(
    lamana(
      CZESC.oko,
      [
        [0.27, 0.95],
        [0.19, 0.905],
        [0.11, 0.875],
      ],
      2.2,
    ),
  );
  // grzbiet nosa i nozdrze
  linie.push(
    lamana(CZESC.broda, [
      [0.06, 0.86],
      [0.08, 0.6],
      [0.1, 0.42],
    ]),
  );
  linie.push(krzywa(CZESC.broda, [0.1, 0.42], [0.13, 0.36], [0.08, 0.32], [0.04, 0.36], 1.3));
  // broda: spiczasta, z pasmami
  linie.push(
    lamana(CZESC.broda, [
      [0.13, 0.31],
      [0.09, 0.0],
      [0.0, -0.3],
    ]),
  );
  linie.push(
    lamana(
      CZESC.broda,
      [
        [0.06, 0.2],
        [0.03, -0.12],
      ],
      0.8,
    ),
  );
  return linie;
}

/** Wszystkie linie znaku: prawa połowa i jej lustro (bez podwajania punktów na osi). */
export function linieZnaku(): Linia[] {
  const prawa = prawaPolowa();
  const lewa = prawa.map((l) => ({
    ...l,
    punkty: l.punkty.map(([x, y]) => [-x, y] as P),
  }));
  return [...prawa, ...lewa];
}

/**
 * Punkty znaku: na każdej linii co `krok / gestosc` jednostek łuku (stały odstęp, więc linie
 * mają równą jasność), z małym rozrzutem w poprzek (cząstki, nie kreska), lustrzanym: punkt
 * prawej połowy i jego odbicie mają ten sam rozrzut. Deterministyczne (ziarno).
 */
export function probkujZnak(krok = 0.012, ziarno = 7): ProbkiZnaku {
  let s = ziarno >>> 0;
  const los = () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const prawa = prawaPolowa();
  const xs: number[] = [];
  const cz: number[] = [];
  for (const l of prawa) {
    const k = krok / (l.gestosc ?? 1);
    let reszta = 0;
    for (let i = 1; i < l.punkty.length; i++) {
      const a = l.punkty[i - 1] as P;
      const b = l.punkty[i] as P;
      const dl = Math.hypot(b[0] - a[0], b[1] - a[1]);
      let t = reszta;
      while (t < dl) {
        const u = t / dl;
        const rx = (los() - 0.5) * 0.014;
        const ry = (los() - 0.5) * 0.014;
        const faza = los() * Math.PI * 2;
        const x0 = a[0] + (b[0] - a[0]) * u + rx;
        // punkt przy samej osi kładziemy na osi (inaczej nie miałby lustra)
        const x = Math.abs(x0) <= 1e-3 ? 0 : x0;
        const y = a[1] + (b[1] - a[1]) * u + ry;
        xs.push(x, y, faza);
        cz.push(l.czesc);
        // lustro (punkty na samej osi zostają pojedyncze)
        if (Math.abs(x) > 1e-3) {
          xs.push(-x, y, faza);
          cz.push(l.czesc);
        }
        t += k;
      }
      reszta = t - dl;
    }
  }
  return { punkty: Float32Array.from(xs), czesci: Uint8Array.from(cz), liczba: cz.length };
}

/** Prostokąt znaku w jednostkach (do dopasowania płótna). */
export const RAMKA_ZNAKU = { xMin: -0.98, xMaks: 0.98, yMin: -0.34, yMaks: 1.98 } as const;

/**
 * Klatka znaku: `czas` sceny (s; przy ograniczonym ruchu stoi), skala px na jednostkę i punkt
 * środka (y = 0 znaku) na ekranie. Unoszenie ±1,5% wysokości, oddech skali ±1%, migotanie
 * każdego punktu własną fazą (rogi i oczy jaśniej).
 */
export function rzutujZnak(
  k: ProbkiZnaku,
  czas: number,
  skala: number,
  srodek: readonly [number, number],
): Iskra[] {
  const sk = skala * (1 + 0.01 * Math.sin(czas * 0.9));
  const dy = 0.03 * Math.sin(czas * 0.7) * skala;
  const wynik: Iskra[] = [];
  for (let i = 0; i < k.liczba; i++) {
    const o = i * 3;
    const czesc = k.czesci[i] as Czesc;
    const faza = k.punkty[o + 2] as number;
    const migot = 0.72 + 0.28 * Math.sin(czas * 2.2 + faza);
    const [r, g, b] = BARWY[czesc];
    const baza = czesc === CZESC.oko ? 1 : czesc === CZESC.rog ? 0.9 : 0.75;
    wynik.push({
      x: srodek[0] + (k.punkty[o] as number) * sk,
      y: srodek[1] - (k.punkty[o + 1] as number) * sk + dy,
      a: baza * migot,
      r,
      g,
      b,
      s: czesc === CZESC.oko ? 1.5 : 1,
    });
  }
  return wynik;
}

/**
 * Rysuje klatkę znaku na płótnie 2D (piksele CSS × `dpr`): punkty składane addytywnie, oczy
 * odrobinę większe. `krycie` 0..1 (znak gaśnie z podpisami kadru przy zejściu w dół strony).
 */
export function rysujZnak(
  ctx: CanvasRenderingContext2D,
  iskry: readonly Iskra[],
  dpr: number,
  krycie: number,
): void {
  ctx.globalCompositeOperation = "lighter";
  for (const s of iskry) {
    const a = s.a * krycie * 0.6;
    if (a < 0.01) continue;
    const bok = 1.4 * s.s * dpr;
    ctx.fillStyle = `rgba(${Math.round(s.r * 255)},${Math.round(s.g * 255)},${Math.round(s.b * 255)},${a.toFixed(3)})`;
    ctx.fillRect(s.x * dpr - bok / 2, s.y * dpr - bok / 2, bok, bok);
  }
  ctx.globalCompositeOperation = "source-over";
}
