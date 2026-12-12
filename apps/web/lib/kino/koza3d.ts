/**
 * Koza z cząstek (fala 3, prośba właściciela 11.12.2026: „masz sam zrobić takie zajebiste”;
 * wcześniej: „niech ona będzie z cząstek, agresywna”, „agresywny skurwysyn, jakby chciał cię
 * zajebać”, „nie taki cringe”). Zamiast obrazu logo na szczycie grani: bryła 3D opisana
 * funkcją odległości (SDF: gładko łączone kapsuły i elipsoidy), z długimi rogami koziorożca,
 * głową spuszczoną do szarży i zapartymi nogami. Cząstki leżą na powierzchni bryły; obraz to
 * rzut z lekkim obrotem, z jasnym obrysem (światło od krawędzi) i świecącymi oczami.
 *
 * Czyste funkcje, bez DOM: `probkujKoze` raz losuje punkty powierzchni (ziarno: ten sam
 * kształt przy każdym uruchomieniu), `rzutujKoze` liczy klatkę (obrót, oddech, ruch głowy).
 * Rysuje `components/kino/Scena.tsx` na małym płótnie 2D nad szczytem Przeglądu rynku.
 *
 * Układ: x do przodu (pysk), y w górę, z w bok; kopyta na y = 0, długość ok. 2,4.
 */
import { losowe } from "@/lib/kino/uklad";

type V = [number, number, number];

const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a: V, b: V) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const len = (a: V) => Math.sqrt(dot(a, a));

/** Kapsuła o promieniu zmiennym liniowo od `ra` (w a) do `rb` (w b). */
function kapsula(p: V, a: V, b: V, ra: number, rb: number): number {
  const ab = sub(b, a);
  const t = Math.max(0, Math.min(1, dot(sub(p, a), ab) / dot(ab, ab)));
  const q: V = [a[0] + ab[0] * t - p[0], a[1] + ab[1] * t - p[1], a[2] + ab[2] * t - p[2]];
  return len(q) - (ra + (rb - ra) * t);
}

/** Elipsoida (przybliżona odległość). */
function elipsoida(p: V, c: V, r: V): number {
  const q: V = [(p[0] - c[0]) / r[0], (p[1] - c[1]) / r[1], (p[2] - c[2]) / r[2]];
  const k0 = len(q);
  const q2: V = [q[0] / r[0], q[1] / r[1], q[2] / r[2]];
  const k1 = len(q2);
  return k1 > 0 ? (k0 * (k0 - 1)) / k1 : -Math.min(r[0], r[1], r[2]);
}

/** Gładka suma (polynomial smooth min). */
function gladkie(a: number, b: number, k: number): number {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - (h * h * k) / 4;
}

/** Część bryły, do której należy punkt: od niej zależy barwa i ruch. */
export const CZESC = { cialo: 0, glowa: 1, rog: 2, oko: 3, broda: 4 } as const;
export type Czesc = (typeof CZESC)[keyof typeof CZESC];

/** Środek obrotu głowy (kark): głowa z rogami kiwa się wokół niego. */
export const KARK: V = [0.78, 0.92, 0];

/** Oś rogu: od nasady na czole łuk w górę i w tył nad kark, mocno na zewnątrz (szeroki
 * rozstaw widziany z przodu), czubek zawija się do przodu. */
function osRogu(t: number, strona: number): V {
  const kat = -0.2 + t * 3.0;
  const r = 0.46 * (1 - 0.15 * t);
  return [
    1.0 - Math.sin(kat) * r * 0.9 + 0.12 * t * t * t,
    0.92 + Math.cos(-0.35) * r * 0.75 - Math.cos(kat) * r * 0.75 + 0.18 * t,
    strona * (0.08 + 0.42 * t + 0.06 * t * t),
  ];
}

function rog(p: V, strona: number): number {
  let d = Infinity;
  const N = 16;
  let a = osRogu(0, strona);
  for (let k = 1; k <= N; k++) {
    const t0 = (k - 1) / N;
    const t1 = k / N;
    const b = osRogu(t1, strona);
    // guzy: promień faluje wzdłuż rogu
    const r0 = (0.12 - 0.105 * t0) * (1 + 0.14 * Math.sin(t0 * 50));
    const r1 = (0.12 - 0.105 * t1) * (1 + 0.14 * Math.sin(t1 * 50));
    d = Math.min(d, kapsula(p, a, b, r0, r1));
    a = b;
  }
  return d;
}

/** Głowa w układzie karku (bez obrotu): spuszczona do szarży, czoło do przodu, pysk w dół. */
function glowa(p: V): { d: number; czesc: Czesc } {
  const czaszka = elipsoida(p, [1.0, 0.8, 0], [0.16, 0.16, 0.13]);
  const pysk = kapsula(p, [1.04, 0.72, 0], [1.16, 0.42, 0], 0.11, 0.07);
  let d = gladkie(czaszka, pysk, 0.08);
  // łuki brwiowe: groźne czoło nad oczami
  d = gladkie(
    d,
    Math.min(
      elipsoida(p, [1.1, 0.86, 0.08], [0.06, 0.035, 0.06]),
      elipsoida(p, [1.1, 0.86, -0.08], [0.06, 0.035, 0.06]),
    ),
    0.04,
  );
  const ucho = Math.min(
    elipsoida(p, [0.92, 0.86, 0.19], [0.1, 0.03, 0.05]),
    elipsoida(p, [0.92, 0.86, -0.19], [0.1, 0.03, 0.05]),
  );
  d = gladkie(d, ucho, 0.03);
  const broda = kapsula(p, [1.1, 0.42, 0], [1.02, 0.2, 0], 0.05, 0.012);
  let czesc: Czesc = CZESC.glowa;
  if (broda < d) czesc = CZESC.broda;
  d = gladkie(d, broda, 0.03);
  const rogi = Math.min(rog(p, 1), rog(p, -1));
  if (rogi < d) czesc = CZESC.rog;
  d = Math.min(d, rogi);
  return { d, czesc };
}

/** Odległość od bryły kozy i część, do której należy najbliższy punkt. */
export function sdfKozy(p: V): { d: number; czesc: Czesc } {
  // tułów pochylony do przodu: zad wyżej, masywna pierś i garb nad łopatkami
  let d = elipsoida(p, [-0.05, 0.95, 0], [0.58, 0.3, 0.26]);
  d = gladkie(d, elipsoida(p, [0.36, 0.88, 0], [0.32, 0.36, 0.3]), 0.15);
  d = gladkie(d, elipsoida(p, [0.28, 1.12, 0], [0.3, 0.17, 0.24]), 0.14);
  d = gladkie(d, elipsoida(p, [-0.5, 1.05, 0], [0.25, 0.26, 0.24]), 0.12);
  // gruby kark: z garbu w przód i w dół
  d = gladkie(d, kapsula(p, [0.45, 1.0, 0], KARK, 0.22, 0.17), 0.1);
  // nogi: przednie zaparte do przodu, tylne ze stawem skokowym w tył
  for (const z of [0.15, -0.15]) {
    d = gladkie(d, kapsula(p, [0.42, 0.72, z], [0.6, 0.4, z * 1.25], 0.12, 0.065), 0.06);
    d = gladkie(d, kapsula(p, [0.6, 0.4, z * 1.25], [0.84, 0.03, z * 1.45], 0.065, 0.045), 0.03);
    d = gladkie(d, kapsula(p, [-0.48, 0.88, z], [-0.72, 0.45, z], 0.14, 0.06), 0.06);
    d = gladkie(d, kapsula(p, [-0.72, 0.45, z], [-0.58, 0.03, z * 1.1], 0.055, 0.045), 0.03);
  }
  // ogon: krótki, zadarty
  d = gladkie(d, kapsula(p, [-0.72, 1.18, 0], [-0.84, 1.34, 0], 0.05, 0.025), 0.04);
  const g = glowa(p);
  if (g.d < d) return { d: gladkie(d, g.d, 0.06), czesc: g.czesc };
  return { d: gladkie(d, g.d, 0.06), czesc: CZESC.cialo };
}

/** Oczy (w układzie głowy): pod łukami brwiowymi, z przodu czaszki. */
export const OCZY: V[] = [
  [1.13, 0.8, 0.1],
  [1.13, 0.8, -0.1],
];

export type ProbkiKozy = {
  /** [x, y, z, nx, ny, nz] na punkt */
  punkty: Float32Array;
  czesci: Uint8Array;
  liczba: number;
};

const OKNO = { x: [-1.0, 1.45], y: [-0.02, 1.9], z: [-0.8, 0.8] } as const;

/**
 * Punkty powierzchni bryły (|SDF| < grubość) z normalnymi; ziarno = ten sam kształt.
 * Najpierw zgrubna siatka (krok 0,09) wybiera komórki przy powierzchni, potem losowanie
 * tylko w nich: kilkanaście razy mniej obliczeń niż losowanie w całym oknie.
 */
export function probkujKoze(n: number, ziarno = 7): ProbkiKozy {
  const los = losowe(ziarno);
  const krok = 0.09;
  const nx = Math.ceil((OKNO.x[1] - OKNO.x[0]) / krok);
  const ny = Math.ceil((OKNO.y[1] - OKNO.y[0]) / krok);
  const nz = Math.ceil((OKNO.z[1] - OKNO.z[0]) / krok);
  const komorki: number[] = [];
  const zasieg = krok * 0.9;
  for (let a = 0; a < nx; a++)
    for (let b = 0; b < ny; b++)
      for (let c = 0; c < nz; c++) {
        const x = OKNO.x[0] + (a + 0.5) * krok;
        const y = OKNO.y[0] + (b + 0.5) * krok;
        const z = OKNO.z[0] + (c + 0.5) * krok;
        if (Math.abs(sdfKozy([x, y, z]).d) < zasieg) komorki.push(x, y, z);
      }
  const punkty = new Float32Array(n * 6);
  const czesci = new Uint8Array(n);
  const ileKomorek = komorki.length / 3;
  let i = 0;
  const grubosc = 0.012;
  const e = 0.004;
  let proby = 0;
  while (i < n && ileKomorek > 0 && proby < n * 200) {
    proby++;
    const k = Math.floor(los() * ileKomorek) * 3;
    const p: V = [
      (komorki[k] as number) + (los() - 0.5) * krok,
      (komorki[k + 1] as number) + (los() - 0.5) * krok,
      (komorki[k + 2] as number) + (los() - 0.5) * krok,
    ];
    const s = sdfKozy(p);
    if (Math.abs(s.d) > grubosc) continue;
    const gx = sdfKozy([p[0] + e, p[1], p[2]]).d - sdfKozy([p[0] - e, p[1], p[2]]).d;
    const gy = sdfKozy([p[0], p[1] + e, p[2]]).d - sdfKozy([p[0], p[1] - e, p[2]]).d;
    const gz = sdfKozy([p[0], p[1], p[2] + e]).d - sdfKozy([p[0], p[1], p[2] - e]).d;
    const gl = Math.hypot(gx, gy, gz) || 1;
    punkty.set([p[0], p[1], p[2], gx / gl, gy / gl, gz / gl], i * 6);
    czesci[i] = s.czesc;
    i++;
  }
  return { punkty, czesci, liczba: i };
}

/** Punkt do narysowania: ekran (px), jasność 0..1, barwa i rozmiar. */
export type Iskra = {
  x: number;
  y: number;
  z: number;
  a: number;
  r: number;
  g: number;
  b: number;
  s: number;
};

/**
 * Klatka kozy: obrót wokół osi pionowej (`odchylenie`, rad; widok trzy czwarte), oddech
 * (tułów ±1,5%), kiwnięcie głową (rad, w dół = groźniej), skala px na jednostkę i punkt
 * kopyt na ekranie. Jasność: światło od krawędzi (obrys sylwetki) i słabe światło z góry;
 * rogi złote (akcent), oczy czerwono-złote.
 */
export function rzutujKoze(
  k: ProbkiKozy,
  odchylenie: number,
  oddech: number,
  kiwniecie: number,
  skala: number,
  podstawa: readonly [number, number],
): Iskra[] {
  const cy = Math.cos(odchylenie);
  const sy = Math.sin(odchylenie);
  const ck = Math.cos(kiwniecie);
  const sk = Math.sin(kiwniecie);
  const pochyl = 0.22;
  const cp = Math.cos(pochyl);
  const sp = Math.sin(pochyl);
  const wynik: Iskra[] = [];
  const obroc = (p: V, n: V, czesc: number): [V, V] => {
    let q = p;
    let m = n;
    if (
      czesc === CZESC.glowa ||
      czesc === CZESC.rog ||
      czesc === CZESC.broda ||
      czesc === CZESC.oko
    ) {
      // głowa kiwa się wokół karku (obrót wokół osi z)
      const dx = q[0] - KARK[0];
      const dy = q[1] - KARK[1];
      q = [KARK[0] + dx * ck + dy * sk, KARK[1] - dx * sk + dy * ck, q[2]];
      m = [m[0] * ck + m[1] * sk, -m[0] * sk + m[1] * ck, m[2]];
    } else {
      // oddech: tułów rośnie wokół środka piersi
      const syy = 1 + oddech;
      q = [q[0] * (1 + oddech * 0.4), 0.95 + (q[1] - 0.95) * syy, q[2] * (1 + oddech)];
    }
    // obrót wokół osi pionowej i lekkie spojrzenie z góry
    const x1 = q[0] * cy - q[2] * sy;
    const z1 = q[0] * sy + q[2] * cy;
    const nx1 = m[0] * cy - m[2] * sy;
    const nz1 = m[0] * sy + m[2] * cy;
    const y2 = q[1] * cp - z1 * sp;
    const z2 = q[1] * sp + z1 * cp;
    const ny2 = m[1] * cp - nz1 * sp;
    const nz2 = m[1] * sp + nz1 * cp;
    return [
      [x1, y2, z2],
      [nx1, ny2, nz2],
    ];
  };
  for (let i = 0; i < k.liczba; i++) {
    const o = i * 6;
    const czesc = k.czesci[i] as number;
    const [q, m] = obroc(
      [k.punkty[o] as number, k.punkty[o + 1] as number, k.punkty[o + 2] as number],
      [k.punkty[o + 3] as number, k.punkty[o + 4] as number, k.punkty[o + 5] as number],
      czesc,
    );
    // widz patrzy wzdłuż −z: obrys tam, gdzie normalna jest prostopadła do widoku
    const brzeg = 1 - Math.abs(m[2]);
    const zGory = Math.max(0, m[1]) * 0.35;
    const tyl = m[2] < -0.2 ? 0.45 : 1;
    let a = (0.05 + 0.95 * brzeg ** 2.4 + zGory) * tyl;
    let [r, g, b] = [0.7, 0.86, 1.0];
    let s = 1;
    if (czesc === CZESC.rog) {
      [r, g, b] = [0.98, 0.76, 0.36];
      a = Math.min(1, a * 1.25 + 0.1);
    } else if (czesc === CZESC.broda) {
      [r, g, b] = [0.86, 0.92, 1.0];
    }
    if (a < 0.05) continue;
    wynik.push({
      x: podstawa[0] + q[0] * skala,
      y: podstawa[1] - q[1] * skala,
      z: q[2],
      a: Math.min(1, a),
      r,
      g,
      b,
      s,
    });
    s = 1;
  }
  for (const p of OCZY) {
    const [q] = obroc(p, [0, 0, 1], CZESC.oko);
    wynik.push({
      x: podstawa[0] + q[0] * skala,
      y: podstawa[1] - q[1] * skala,
      z: q[2],
      a: 1,
      r: 1,
      g: 0.42,
      b: 0.16,
      s: 3,
    });
  }
  return wynik;
}

/**
 * Rysuje klatkę kozy na płótnie 2D (piksele CSS × `dpr`): punkty składane addytywnie
 * (świecą, gdzie jest ich gęsto: obrys i rogi), oczy jako miękka poświata. `krycie` 0..1
 * (koza gaśnie razem z podpisami kadru przy zejściu w dół strony).
 */
export function rysujKoze(
  ctx: CanvasRenderingContext2D,
  iskry: readonly Iskra[],
  dpr: number,
  krycie: number,
  blaskOczu: number,
): void {
  ctx.globalCompositeOperation = "lighter";
  const bok = 1.3 * dpr;
  for (const s of iskry) {
    if (s.s > 1) continue;
    const a = s.a * krycie * 0.55;
    if (a < 0.01) continue;
    ctx.fillStyle = `rgba(${Math.round(s.r * 255)},${Math.round(s.g * 255)},${Math.round(s.b * 255)},${a.toFixed(3)})`;
    ctx.fillRect(s.x * dpr - bok / 2, s.y * dpr - bok / 2, bok, bok);
  }
  for (const s of iskry) {
    if (s.s <= 1) continue;
    // małe, ostre żarzenie: przy wysokości kozy ok. 80 px większe oczy zlewały się w jedną
    // plamę (wyglądało jak płonący nos)
    const r = s.s * 1.05 * dpr;
    const g = ctx.createRadialGradient(s.x * dpr, s.y * dpr, 0, s.x * dpr, s.y * dpr, r);
    const a = krycie * blaskOczu;
    g.addColorStop(0, `rgba(255,236,200,${a.toFixed(3)})`);
    g.addColorStop(
      0.35,
      `rgba(255,${Math.round(s.g * 255)},${Math.round(s.b * 255)},${(a * 0.95).toFixed(3)})`,
    );
    g.addColorStop(1, "rgba(255,40,10,0)");
    ctx.fillStyle = g;
    ctx.fillRect(s.x * dpr - r, s.y * dpr - r, 2 * r, 2 * r);
  }
  ctx.globalCompositeOperation = "source-over";
}
