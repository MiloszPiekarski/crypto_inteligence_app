// Generator teł „góry z linii warstwic” dla zakładek bez fotografii (poprawki interfejsu,
// prośba właściciela 11.12.2026: „na każdej stronie góry, ale na każdej inne”). Styl jak
// fotografie Panoramy i Obserwatorium (świecące linie przekrojów terenu na czerni), ale bez
// płatnego generatora obrazów: teren z deterministycznego szumu, rysowany w Chromium
// (Canvas 2D) i zapisany jako WebP do `public/kino/`. Te same parametry dają ten sam obraz.
//
// Uruchomienie (z katalogu apps/web): node scripts/gory.mjs [nazwa…]
// Wymaga przeglądarki Playwright (jak testy e2e); obrazy trafiają do repo jak fotografie.
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

/** Kadry: proporcje jak panorama.webp (2400 × 1357) i panorama-pion.webp (1080 × 1910), ale
 * mniejsze: tła są przygaszone pod tekstem, a obrazy sceny mają razem budżet 1 MB
 * (e2e/kino-zasoby.spec.ts, G12p3). */
const KADRY = {
  poziom: { w: 1600, h: 905 },
  pion: { w: 720, h: 1273 },
};
/** Jakość WebP (budżet 1 MB na wszystkie obrazy sceny). */
const JAKOSC = Number(process.env.JAKOSC ?? 0.6);

/**
 * Miejsca: każde ma inny teren, kolor i ujęcie (na każdej stronie coś innego).
 * rodzaj: „plaskowyz” (tarasy, stół reliefowy), „turnie” (ostre szczyty), „blizniaki” (dwa
 * łagodne szczyty), „wzgorza” (niskie, szerokie pagórki); jasnosc: mnożnik światła linii
 * (Konto: spokojniej, bo to formularze).
 */
export const MIEJSCA = {
  laboratorium: { ziarno: 11, rodzaj: "plaskowyz", kolor: [72, 214, 200], horyzont: 0.2, wys: 0.5 },
  stacja: { ziarno: 23, rodzaj: "turnie", kolor: [150, 158, 255], horyzont: 0.3, wys: 0.44 },
  rozmowa: { ziarno: 37, rodzaj: "blizniaki", kolor: [96, 150, 255], horyzont: 0.24, wys: 0.46 },
  konto: {
    ziarno: 41,
    rodzaj: "wzgorza",
    kolor: [120, 190, 255],
    horyzont: 0.3,
    wys: 0.34,
    jasnosc: 0.7,
  },
};

/** Kod rysujący wykonywany w przeglądarce (bez zależności). */
function rysuj({ w, h, ziarno, rodzaj, kolor, horyzont, wys, pion, jasnosc = 1, jakosc }) {
  // generator liczb pseudolosowych (mulberry32): ten sam obraz przy tym samym ziarnie
  let s = ziarno >>> 0;
  const los = () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  // szum wartości 2D na siatce z wygładzaniem, kilka oktaw
  const N = 64;
  const siatka = Array.from({ length: N * N }, los);
  const g = (i, j) => siatka[(((j % N) + N) % N) * N + (((i % N) + N) % N)];
  const gladz = (t) => t * t * (3 - 2 * t);
  const szum = (x, y) => {
    const i = Math.floor(x);
    const j = Math.floor(y);
    const fx = gladz(x - i);
    const fy = gladz(y - j);
    const a = g(i, j) + (g(i + 1, j) - g(i, j)) * fx;
    const b = g(i, j + 1) + (g(i + 1, j + 1) - g(i, j + 1)) * fx;
    return a + (b - a) * fy;
  };
  const fbm = (x, y, okt = 5) => {
    let v = 0;
    let a = 0.5;
    let f = 1;
    for (let k = 0; k < okt; k++) {
      v += a * szum(x * f, y * f);
      a *= 0.5;
      f *= 2.03;
    }
    return v;
  };
  const grzbiet = (x, y, okt = 5) => {
    let v = 0;
    let a = 0.55;
    let f = 1;
    for (let k = 0; k < okt; k++) {
      v += a * (1 - Math.abs(2 * szum(x * f, y * f) - 1)) ** 2;
      a *= 0.5;
      f *= 2.1;
    }
    return v;
  };
  const dzwon = (u, v, cu, cv, su, sv) => Math.exp(-(((u - cu) / su) ** 2) - ((v - cv) / sv) ** 2);
  // przesunięcie szczytów, żeby w pionie główny szczyt był na środku kadru
  const k = pion ? 0.55 : 1;
  /** wysokość terenu 0..~1 w punkcie (u: −1..1 w poziomie, v: 0 daleko … 1 blisko) */
  const teren = (u, v) => {
    const x = u * 3 + 10;
    const y = v * 3 + 4;
    switch (rodzaj) {
      case "plaskowyz": {
        const baza = 0.75 * dzwon(u, v, -0.1 * k, 0.45, 0.75, 0.38) + 0.35 * fbm(x, y);
        const t = baza * 5;
        // tarasy: wygładzone schodki (stół reliefowy)
        const sch = Math.floor(t) + gladz(Math.min(1, (t % 1) * 1.6));
        return (sch / 5) * 0.9 + 0.08 * fbm(x * 3, y * 3, 3);
      }
      case "turnie":
        return (
          0.85 * dzwon(u, v, 0.12 * k, 0.4, 0.42, 0.3) * (0.55 + grzbiet(x * 1.4, y * 1.4)) +
          0.5 * dzwon(u, v, -0.55 * k, 0.3, 0.3, 0.25) * grzbiet(x * 1.8 + 3, y * 1.8) +
          0.4 * dzwon(u, v, 0.75 * k, 0.32, 0.28, 0.25) * grzbiet(x * 2, y * 2 + 5) +
          0.12 * grzbiet(x * 2.5, y * 2.5)
        );
      case "blizniaki":
        return (
          0.72 * dzwon(u, v, -0.42 * k, 0.38, 0.27, 0.3) +
          0.6 * dzwon(u, v, 0.44 * k, 0.46, 0.25, 0.28) +
          0.22 * fbm(x * 1.2, y * 1.2)
        );
      default:
        // „wzgorza”: długie, niskie fale
        return 0.35 + 0.45 * fbm(x * 0.8, y * 1.6, 4) + 0.15 * Math.sin(u * 4 + v * 3);
    }
  };

  // linie rysowane bez cienia na osobnym płótnie (szybko), poświata z rozmytej kopii całości
  const nowe = () => {
    const p = document.createElement("canvas");
    p.width = w;
    p.height = h;
    return p;
  };
  const l = nowe();
  const ctx = l.getContext("2d");
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, w, h);
  const [r, gg, b] = kolor;
  const linie = pion ? 70 : 84;
  const krok = pion ? 3 : 4;
  const y0 = h * horyzont;
  const glebia = h * (pion ? 0.36 : 0.5);
  const amplituda = h * wys * (pion ? 0.55 : 1);
  ctx.lineWidth = pion ? 1.7 : 1.5;
  for (let i = 0; i < linie; i++) {
    const v = i / (linie - 1);
    const per = 0.35 + 1.25 * v ** 1.4; // perspektywa: bliżej = szerzej
    const baza = y0 + glebia * v ** 1.5;
    const pkt = [];
    for (let x = -krok; x <= w + krok; x += krok) {
      const u = (x - w / 2) / (w / 2) / per;
      const t = teren(u, v);
      pkt.push([x, baza - t * amplituda * (0.45 + 0.55 * per) * 0.6, t]);
    }
    // zasłanianie: teren bliżej zakrywa linie dalej (malowanie od tyłu)
    ctx.beginPath();
    ctx.moveTo(pkt[0][0], h);
    for (const [x, y] of pkt) ctx.lineTo(x, y);
    ctx.lineTo(pkt[pkt.length - 1][0], h);
    ctx.closePath();
    ctx.fillStyle = "#000";
    ctx.fill();
    // jasność jak na fotografiach: najjaśniejsze grzbiety w dalszej i środkowej głębi,
    // bliższe linie gasną (tam są panele z tekstem); najwyższe punkty bieleją
    const glebiaJasn = Math.exp(-(((v - 0.32) / 0.42) ** 2));
    const dol = 1 - Math.max(0, (baza - h * 0.62) / (h * 0.38));
    for (let j = 1; j < pkt.length; j++) {
      const [x1, y1, t1] = pkt[j - 1];
      const [x2, y2] = pkt[j];
      const jasn = Math.max(0, Math.min(1, (0.1 + 1.25 * t1 ** 1.2) * glebiaJasn * dol * jasnosc));
      if (jasn < 0.02) continue;
      const bial = Math.max(0, jasn - 0.6) * 1.6; // domieszka bieli na grzbietach
      const cr = Math.round(r + (255 - r) * bial);
      const cg = Math.round(gg + (255 - gg) * bial);
      const cb = Math.round(b + (255 - b) * bial);
      ctx.strokeStyle = `rgba(${cr},${cg},${cb},${(0.1 + 0.9 * jasn).toFixed(3)})`;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }
  }
  // złożenie: szeroka i wąska poświata (rozmyte kopie, dodawanie światła) i ostre linie
  const c = nowe();
  const k2 = c.getContext("2d");
  k2.fillStyle = "#000";
  k2.fillRect(0, 0, w, h);
  k2.globalCompositeOperation = "lighter";
  k2.filter = `blur(${Math.round(w / 110)}px)`;
  k2.globalAlpha = 0.9;
  k2.drawImage(l, 0, 0);
  k2.filter = `blur(${Math.round(w / 500)}px)`;
  k2.globalAlpha = 0.8;
  k2.drawImage(l, 0, 0);
  k2.filter = "none";
  k2.globalAlpha = 1;
  k2.drawImage(l, 0, 0);
  k2.globalCompositeOperation = "source-over";
  // winieta: dół do czerni, żeby panele z tekstem miały spokojne tło
  const gr = k2.createLinearGradient(0, h * 0.5, 0, h);
  gr.addColorStop(0, "rgba(0,0,0,0)");
  gr.addColorStop(1, "rgba(0,0,0,0.92)");
  k2.fillStyle = gr;
  k2.fillRect(0, 0, w, h);
  return c.toDataURL("image/webp", jakosc);
}

async function main() {
  const nazwy = process.argv.slice(2);
  const wybrane = nazwy.length ? nazwy : Object.keys(MIEJSCA);
  // CHROMIUM: ścieżka przeglądarki, gdy nie ma tej z `playwright install` (np. sesja w chmurze)
  const przegladarka = await chromium.launch(
    process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {},
  );
  const strona = await przegladarka.newPage();
  for (const nazwa of wybrane) {
    const m = MIEJSCA[nazwa];
    if (!m) throw new Error(`nieznane miejsce: ${nazwa}`);
    for (const [kadr, wym] of Object.entries(KADRY)) {
      const pion = kadr === "pion";
      const dane = await strona.evaluate(rysuj, { ...m, ...wym, pion, jakosc: JAKOSC });
      const plik = fileURLToPath(
        new URL(`../public/kino/${nazwa}${pion ? "-pion" : ""}.webp`, import.meta.url),
      );
      writeFileSync(plik, Buffer.from(dane.split(",")[1], "base64"));
      console.log(plik);
    }
  }
  await przegladarka.close();
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
