/**
 * Mapa świata sceny dla przejścia między zakładkami (prośba właściciela 11.12.2026: „przy
 * zmianie zakładek ma się robić wir z tych całych gór, potem coś w stylu, że się oddalamy
 * i przesuwamy jakby po mapie na inne miejsce, i te góry mają być już inne”).
 *
 * Mapa poziomicowa z góry: każde miejsce sceny to szczyt w swoim kolorze (jak jego tło),
 * między nimi niższe pagórki z szumu. Poziomice liczy algorytm marching squares na siatce
 * wysokości; rysunek powstaje raz (przy zmianie rozmiaru okna) na płótnie 2D, a w locie
 * kamera tylko przesuwa i skaluje płótno (CSS transform), więc klatka nic nie rysuje.
 * Bez obrazów: nie zajmuje budżetu 1 MB obrazów sceny.
 */
import type { Miejsce } from "@/lib/kino/trasy";

type Rgb = readonly [number, number, number];
export type MiejsceMapy = Exclude<Miejsce, "intro">;

/** Położenie miejsc na mapie (0..1), kolor szczytu i podpis (nazwy jak w nawigacji). */
export const MIEJSCA_MAPY: Record<
  MiejsceMapy,
  { x: number; y: number; kolor: Rgb; nazwa: string }
> = {
  start: { x: 0.46, y: 0.44, kolor: [242, 184, 75], nazwa: "Strona główna" },
  panorama: { x: 0.58, y: 0.36, kolor: [120, 190, 255], nazwa: "Przegląd rynku" },
  obserwatorium: { x: 0.72, y: 0.55, kolor: [150, 200, 255], nazwa: "Aktywo" },
  laboratorium: { x: 0.3, y: 0.64, kolor: [72, 214, 200], nazwa: "Laboratorium strategii" },
  stacja: { x: 0.24, y: 0.3, kolor: [150, 158, 255], nazwa: "Trafność modeli" },
  rozmowa: { x: 0.6, y: 0.76, kolor: [96, 150, 255], nazwa: "Zapytaj rynek" },
  konto: { x: 0.82, y: 0.26, kolor: [120, 190, 255], nazwa: "Moje konto" },
};

export function punktMiejsca(m: Miejsce): readonly [number, number] {
  const p = MIEJSCA_MAPY[m === "intro" ? "start" : m];
  return [p.x, p.y];
}

/** Generator liczb pseudolosowych (mulberry32): ta sama mapa przy każdym wczytaniu. */
function losowe(ziarno: number): () => number {
  let s = ziarno >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Pole wysokości na siatce nx × ny (wartości w węzłach), proporcja mapy `proporcja` (w / h). */
export function poleWysokosci(nx: number, ny: number, proporcja: number, ziarno = 5): Float32Array {
  const los = losowe(ziarno);
  const N = 32;
  const siatka = Array.from({ length: N * N }, los);
  const g = (i: number, j: number) =>
    siatka[(((j % N) + N) % N) * N + (((i % N) + N) % N)] as number;
  const gl = (t: number) => t * t * (3 - 2 * t);
  const szum = (x: number, y: number) => {
    const i = Math.floor(x);
    const j = Math.floor(y);
    const fx = gl(x - i);
    const fy = gl(y - j);
    const a = g(i, j) + (g(i + 1, j) - g(i, j)) * fx;
    const b = g(i, j + 1) + (g(i + 1, j + 1) - g(i, j + 1)) * fx;
    return a + (b - a) * fy;
  };
  const pole = new Float32Array(nx * ny);
  const szczyty = Object.values(MIEJSCA_MAPY);
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const u = i / (nx - 1);
      const v = j / (ny - 1);
      let h = 0.22 * (szum(u * 6 * proporcja, v * 6) + 0.5 * szum(u * 13 * proporcja, v * 13));
      // zakrzywienie współrzędnych szumem: poziomice szczytów nie są idealnymi okręgami
      const wu = u + 0.035 * (szum(u * 7 * proporcja + 11, v * 7) - 0.5);
      const wv = v + 0.035 * (szum(u * 7 * proporcja, v * 7 + 23) - 0.5);
      for (const s of szczyty) {
        const dx = (wu - s.x) * proporcja;
        const dy = wv - s.y;
        h += 0.85 * Math.exp(-(dx * dx + dy * dy) / (2 * 0.055 * 0.055));
      }
      pole[j * nx + i] = h;
    }
  }
  return pole;
}

/**
 * Poziomica na poziomie `poziom` (marching squares): odcinki [x1, y1, x2, y2] we
 * współrzędnych siatki (0..nx−1, 0..ny−1), z interpolacją liniową na krawędziach komórek.
 */
export function izolinia(
  pole: ArrayLike<number>,
  nx: number,
  ny: number,
  poziom: number,
): number[] {
  const odc: number[] = [];
  const w = (i: number, j: number) => pole[j * nx + i] as number;
  const t = (a: number, b: number) => (poziom - a) / (b - a || 1e-9);
  for (let j = 0; j < ny - 1; j++) {
    for (let i = 0; i < nx - 1; i++) {
      const a = w(i, j);
      const b = w(i + 1, j);
      const c = w(i + 1, j + 1);
      const d = w(i, j + 1);
      const k =
        (a > poziom ? 8 : 0) | (b > poziom ? 4 : 0) | (c > poziom ? 2 : 0) | (d > poziom ? 1 : 0);
      if (k === 0 || k === 15) continue;
      // punkty przecięcia krawędzi: góra, prawo, dół, lewo
      const G = [i + t(a, b), j] as const;
      const P = [i + 1, j + t(b, c)] as const;
      const D = [i + t(d, c), j + 1] as const;
      const L = [i, j + t(a, d)] as const;
      const pary: (readonly [readonly [number, number], readonly [number, number]])[] = {
        1: [[L, D]],
        2: [[D, P]],
        3: [[L, P]],
        4: [[G, P]],
        5: [
          [L, G],
          [D, P],
        ],
        6: [[G, D]],
        7: [[L, G]],
        8: [[L, G]],
        9: [[G, D]],
        10: [
          [G, P],
          [L, D],
        ],
        11: [[G, P]],
        12: [[L, P]],
        13: [[D, P]],
        14: [[L, D]],
      }[k] as never;
      for (const [p, q] of pary) odc.push(p[0], p[1], q[0], q[1]);
    }
  }
  return odc;
}

/** Rysuje mapę na płótnie o rozmiarze w × h px (dpr już w rozmiarze). */
export function rysujMape(plotno: HTMLCanvasElement, w: number, h: number, skalaTekstu = 1): void {
  plotno.width = Math.round(w);
  plotno.height = Math.round(h);
  const ctx = plotno.getContext("2d");
  if (!ctx) return;
  ctx.fillStyle = "#04060b";
  ctx.fillRect(0, 0, w, h);
  const nx = 220;
  const ny = Math.max(40, Math.round((nx * h) / w));
  const pole = poleWysokosci(nx, ny, w / h);
  const sx = w / (nx - 1);
  const sy = h / (ny - 1);
  const szczyty = Object.values(MIEJSCA_MAPY);
  // kolor linii: kolor najbliższego szczytu, jaśniej blisko niego; odcinki grupowane
  // w ścieżki (szczyt × 4 stopnie jasności), żeby rysunek był jednym przebiegiem na grupę
  const grupa = (x: number, y: number): number => {
    let best = 0;
    let bd = Number.POSITIVE_INFINITY;
    szczyty.forEach((s, i) => {
      const d = ((x / w - s.x) * w) / h;
      const e = y / h - s.y;
      const dd = d * d + e * e;
      if (dd < bd) {
        bd = dd;
        best = i;
      }
    });
    return best * 4 + Math.min(3, Math.floor(Math.exp(-bd / 0.02) * 4));
  };
  ctx.lineWidth = Math.max(1, w / 1400);
  for (let poz = 0.14; poz < 1.05; poz += 0.045) {
    const odc = izolinia(pole, nx, ny, poz);
    const glowna = Math.round(poz / 0.045) % 5 === 0;
    const sciezki = new Map<number, Path2D>();
    for (let k = 0; k < odc.length; k += 4) {
      const x1 = (odc[k] as number) * sx;
      const y1 = (odc[k + 1] as number) * sy;
      const g = grupa(x1, y1);
      let sc = sciezki.get(g);
      if (!sc) {
        sc = new Path2D();
        sciezki.set(g, sc);
      }
      sc.moveTo(x1, y1);
      sc.lineTo((odc[k + 2] as number) * sx, (odc[k + 3] as number) * sy);
    }
    for (const [g, sc] of sciezki) {
      const [r, gr, b] = (szczyty[Math.floor(g / 4)] as (typeof szczyty)[number]).kolor;
      const blisko = ((g % 4) + 0.5) / 4;
      const a = (glowna ? 0.55 : 0.28) * (0.35 + 0.65 * blisko) * (0.5 + 0.6 * poz);
      ctx.strokeStyle = `rgba(${r},${gr},${b},${Math.min(0.9, a).toFixed(3)})`;
      ctx.stroke(sc);
    }
  }
  // znaczniki miejsc: punkt z poświatą i podpis
  const rozmiar = Math.round(Math.max(11, Math.min(16, w / 140)) * skalaTekstu);
  ctx.font = `500 ${rozmiar}px Inter, system-ui, sans-serif`;
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  for (const s of szczyty) {
    const x = s.x * w;
    const y = s.y * h;
    const [r, g, b] = s.kolor;
    const poswiata = ctx.createRadialGradient(x, y, 0, x, y, rozmiar * 2.2);
    poswiata.addColorStop(0, `rgba(${r},${g},${b},0.55)`);
    poswiata.addColorStop(1, `rgba(${r},${g},${b},0)`);
    ctx.fillStyle = poswiata;
    ctx.fillRect(x - rozmiar * 2.2, y - rozmiar * 2.2, rozmiar * 4.4, rozmiar * 4.4);
    ctx.fillStyle = `rgb(${r},${g},${b})`;
    ctx.beginPath();
    ctx.arc(x, y, rozmiar * 0.28, 0, Math.PI * 2);
    ctx.fill();
    // podpis pod znacznikiem, wyśrodkowany: kamera celuje w punkt, więc podpis zostaje
    // w kadrze także na wąskim ekranie
    ctx.fillStyle = "rgba(243,245,249,0.9)";
    ctx.fillText(s.nazwa, x, y + rozmiar * 1.4);
  }
}
