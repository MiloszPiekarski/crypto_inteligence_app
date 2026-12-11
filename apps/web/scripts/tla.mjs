// Generator teł zakładek bez fotografii (prośby właściciela 11.12.2026: „na każdej stronie coś,
// ale na każdej inaczej”, potem „odpuść góry, zrób coś innego w tym klimacie”). Klimat jak
// fotografie Panoramy: cienkie, świecące błękitne linie i cząstki na czerni, poświata tylko
// tam, gdzie linie się zagęszczają, reszta kadru ciemna pod tekst. Każde miejsce ma własny
// motyw:
//   start         – wstęga: setki równoległych nici, które skręcają się jak jedwab;
//   laboratorium  – nurty: linie przepływu płynące przez kadr (kolejne przebiegi testu);
//   stacja        – konstelacja: punkty pomiarów połączone cienkimi liniami;
//   rozmowa       – fala głosu: kilka splecionych nici jak przebieg dźwięku;
//   konto         – pył gwiazd nad słabą poświatą horyzontu (najspokojniej: formularze).
// Wszystko z deterministycznego szumu: te same parametry dają ten sam obraz.
//
// Uruchomienie (z katalogu apps/web): node scripts/tla.mjs [nazwa…]
// Wymaga przeglądarki Playwright (jak testy e2e); obrazy trafiają do repo jak fotografie.
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

/** Kadry: proporcje jak panorama.webp (2400 × 1357) i panorama-pion.webp (1080 × 1910), ale
 * mniejsze: obrazy sceny mają razem budżet 1 MB (e2e/kino-zasoby.spec.ts, G12p3). */
const KADRY = {
  poziom: { w: 1600, h: 905 },
  pion: { w: 720, h: 1273 },
};
/** Jakość WebP (budżet 1 MB na wszystkie obrazy sceny). */
const JAKOSC = Number(process.env.JAKOSC ?? 0.55);

/** Miejsca: motyw, barwa (RGB, rodzina błękitu fotografii), środek pasa w kadrze (0 = góra). */
export const MIEJSCA = {
  start: { ziarno: 7, motyw: "wstega", kolor: [96, 176, 230], srodek: 0.28 },
  laboratorium: { ziarno: 11, motyw: "nurty", kolor: [84, 170, 222], srodek: 0.24 },
  stacja: { ziarno: 23, motyw: "konstelacja", kolor: [112, 182, 236], srodek: 0.24 },
  rozmowa: { ziarno: 37, motyw: "glos", kolor: [90, 166, 226], srodek: 0.25 },
  konto: { ziarno: 41, motyw: "gwiazdy", kolor: [100, 170, 220], srodek: 0.26 },
};

/** Kod rysujący wykonywany w przeglądarce (bez zależności). */
function rysuj({ w, h, ziarno, motyw, kolor, srodek, pion, jakosc }) {
  // generator liczb pseudolosowych (mulberry32): ten sam obraz przy tym samym ziarnie
  let s = ziarno >>> 0;
  const los = () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const N = 128;
  const siatka = Float32Array.from({ length: N * N }, los);
  const g = (i, j) => siatka[(((j % N) + N) % N) * N + (((i % N) + N) % N)];
  const gl = (t) => t * t * t * (t * (t * 6 - 15) + 10);
  const szum = (x, y) => {
    const i = Math.floor(x);
    const j = Math.floor(y);
    const fx = gl(x - i);
    const fy = gl(y - j);
    const a = g(i, j) + (g(i + 1, j) - g(i, j)) * fx;
    const b = g(i, j + 1) + (g(i + 1, j + 1) - g(i, j + 1)) * fx;
    return a + (b - a) * fy;
  };
  const fbm = (x, y, okt = 4) => {
    let suma = 0;
    let amp = 0.5;
    let f = 1;
    for (let o = 0; o < okt; o++) {
      suma += amp * szum(x * f, y * f);
      amp *= 0.5;
      f *= 2.03;
    }
    return suma;
  };
  const dzwon = (x, s0) => Math.exp(-(x * x) / (2 * s0 * s0));

  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, w, h);
  const [r0, g0, b0] = kolor;
  /** Barwa o jasności 0–1: najjaśniejsze miejsca bieleją ku błękitnej bieli. */
  const barwa = (j, krycie = 1) => {
    const jasn = Math.max(0, Math.min(1, j));
    const bial = Math.max(0, Math.min(1, (jasn - 0.7) * 2.5));
    const cr = Math.round(r0 + (200 - r0) * bial);
    const cg = Math.round(g0 + (242 - g0) * bial);
    const cb = Math.round(b0 + (255 - b0) * bial);
    return `rgba(${cr},${cg},${cb},${((0.06 + 0.94 * jasn) * krycie).toFixed(3)})`;
  };
  const cy = h * srodek;
  const pas = pion ? h * 0.13 : h * 0.17; // połowa wysokości pasa motywu
  const linia = (pkt, jasnosc) => {
    for (let j = 1; j < pkt.length; j++) {
      const jj = jasnosc(j, pkt[j]);
      if (jj < 0.01) continue;
      ctx.strokeStyle = barwa(jj);
      ctx.beginPath();
      ctx.moveTo(pkt[j - 1][0], pkt[j - 1][1]);
      ctx.lineTo(pkt[j][0], pkt[j][1]);
      ctx.stroke();
    }
  };
  // wygaszanie przy krawędziach kadru (motyw nie kończy się ostrym cięciem)
  const brzegi = (x) => Math.min(1, x / (w * 0.08), (w - x) / (w * 0.08));
  ctx.lineWidth = pion ? 1.1 : 1;

  if (motyw === "wstega") {
    // wstęga: środek C(x) faluje, szerokość W(x) zmienia znak (skręt), nici są równoległe
    const nici = pion ? 46 : 64;
    const krok = pion ? 3 : 4;
    for (let i = 0; i < nici; i++) {
      const o = i / (nici - 1) - 0.5;
      const pkt = [];
      for (let x = -10; x <= w + 10; x += krok) {
        const u = x / w;
        const C = cy + pas * 0.55 * Math.sin(u * 5.2 + 0.4) + pas * 0.2 * Math.sin(u * 11 + 2);
        const W = pas * 1.25 * Math.cos(u * 4.1 + 1.1);
        pkt.push([x, C + o * W, Math.abs(W) / (pas * 1.25), u]);
      }
      linia(pkt, (_j, [x, , skret]) => {
        // krawędź skrętu (wstęga widziana z boku) świeci; środek nici jaśniejszy niż brzegi
        const krawedz = 1 - skret;
        return (0.08 + 0.42 * krawedz ** 3 + 0.12 * (1 - Math.abs(o) * 2)) * brzegi(x);
      });
    }
  } else if (motyw === "nurty") {
    // linie przepływu: kąt z szumu, start przy lewej krawędzi w pasie, długość ~ cały kadr
    const linie = pion ? 70 : 120;
    for (let i = 0; i < linie; i++) {
      let x = -20 + los() * w * 0.15;
      let y = cy + (los() * 2 - 1) * pas * 1.1;
      const pkt = [];
      const jasnLinii = 0.35 + 0.65 * los() ** 2;
      for (let k = 0; k < 900 && x < w + 20; k++) {
        const kat = (fbm(x / (w * 0.16), y / (w * 0.09) + 3.7, 3) - 0.5) * 2.6;
        // przyciąganie do środka pasa: nurt nie ucieka w górę ani w dół kadru
        const powrot = ((cy - y) / pas) * 0.08;
        x += Math.cos(kat) * 2.2;
        y += Math.sin(kat + powrot) * 2.2;
        pkt.push([x, y]);
      }
      linia(pkt, (j, [x, y]) => {
        const t = j / pkt.length;
        const wejscie = Math.min(1, t / 0.15, (1 - t) / 0.2);
        return jasnLinii * wejscie * dzwon(y - cy, pas * 0.8) * brzegi(x);
      });
    }
  } else if (motyw === "konstelacja") {
    // punkty pomiarów (gęściej w środku pasa) i cienkie połączenia z najbliższymi
    const n = pion ? 70 : 150;
    const pkt = [];
    for (let i = 0; i < n; i++) {
      const x = los() * w;
      const y = cy + (los() + los() + los() - 1.5) * pas * 0.95;
      pkt.push([x, y, 0.3 + 0.7 * los() ** 3]);
    }
    const zasieg = pion ? w * 0.2 : w * 0.085;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const dx = pkt[i][0] - pkt[j][0];
        const dy = pkt[i][1] - pkt[j][1];
        const d = Math.hypot(dx, dy);
        if (d > zasieg) continue;
        const j0 = (1 - d / zasieg) ** 1.5 * 0.55 * Math.min(brzegi(pkt[i][0]), brzegi(pkt[j][0]));
        ctx.strokeStyle = barwa(j0, 0.9);
        ctx.beginPath();
        ctx.moveTo(pkt[i][0], pkt[i][1]);
        ctx.lineTo(pkt[j][0], pkt[j][1]);
        ctx.stroke();
      }
    }
    for (const [x, y, j] of pkt) {
      ctx.fillStyle = barwa(0.5 + 0.5 * j);
      ctx.beginPath();
      ctx.arc(x, y, (pion ? 1.3 : 1.2) + 1.8 * j, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (motyw === "glos") {
    // fala głosu: nici sinusoid o różnych częstotliwościach pod wspólną obwiednią (środek kadru)
    const nici = pion ? 9 : 12;
    const krok = 2;
    for (let i = 0; i < nici; i++) {
      const f = 7 + 9 * los();
      const faza = los() * 6.28;
      const amp = (0.35 + 0.65 * los()) * pas;
      const pkt = [];
      for (let x = -10; x <= w + 10; x += krok) {
        const u = x / w - 0.5;
        const obw = dzwon(u, 0.2) * (0.8 + 0.2 * Math.sin(u * 9 + i));
        pkt.push([x, cy + amp * obw * Math.sin(u * f * 6.28 * 0.5 + faza), obw]);
      }
      linia(pkt, (_j, [x, , obw]) => (0.12 + 0.85 * obw) * (0.55 + 0.45 * (i / nici)) * brzegi(x));
    }
    // cienka oś (cisza po bokach)
    ctx.strokeStyle = barwa(0.25, 0.6);
    ctx.beginPath();
    ctx.moveTo(0, cy);
    ctx.lineTo(w, cy);
    ctx.stroke();
  } else if (motyw === "gwiazdy") {
    // poświata horyzontu: szeroki, słaby pas światła pod gwiazdami
    const gr = ctx.createLinearGradient(0, cy - pas, 0, cy + pas);
    gr.addColorStop(0, "rgba(0,0,0,0)");
    gr.addColorStop(0.55, `rgba(${r0},${g0},${b0},0.05)`);
    gr.addColorStop(0.62, `rgba(${r0},${g0},${b0},0.1)`);
    gr.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = gr;
    ctx.fillRect(0, cy - pas, w, pas * 2);
    ctx.strokeStyle = barwa(0.3, 0.45);
    ctx.beginPath();
    ctx.moveTo(0, cy + pas * 0.24);
    ctx.lineTo(w, cy + pas * 0.24);
    ctx.stroke();
    const n = pion ? 380 : 900;
    for (let i = 0; i < n; i++) {
      const x = los() * w;
      const y = cy - pas * 2.2 + los() * pas * 2.4;
      const j = los() ** 4;
      ctx.fillStyle = barwa(0.25 + 0.75 * j, 0.9);
      ctx.beginPath();
      ctx.arc(x, y, 0.5 + 1.4 * j, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // poświata: dwie rozmyte kopie dodane na wierzch (jak na fotografiach)
  const kopia = document.createElement("canvas");
  kopia.width = w;
  kopia.height = h;
  const kc = kopia.getContext("2d");
  ctx.globalCompositeOperation = "lighter";
  for (const [blur, krycie] of [
    [pion ? 5 : 7, 0.9],
    [pion ? 16 : 24, 0.6],
  ]) {
    kc.clearRect(0, 0, w, h);
    kc.filter = `blur(${blur}px)`;
    kc.drawImage(c, 0, 0);
    ctx.globalAlpha = krycie;
    ctx.drawImage(kopia, 0, 0);
  }
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = "source-over";
  return c.toDataURL("image/webp", jakosc);
}

async function main() {
  const nazwy = process.argv.slice(2);
  const wybrane = nazwy.length > 0 ? nazwy : Object.keys(MIEJSCA);
  // CHROMIUM: ścieżka do przeglądarki, gdy wersja Playwright z projektu nie ma własnej
  const przegladarka = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
  const strona = await przegladarka.newPage();
  for (const nazwa of wybrane) {
    const m = MIEJSCA[nazwa];
    if (!m) throw new Error(`nieznane miejsce: ${nazwa}`);
    for (const [kadr, wym] of Object.entries(KADRY)) {
      const pion = kadr === "pion";
      const dane = await strona.evaluate(rysuj, { ...m, ...wym, pion, jakosc: JAKOSC });
      const plik = new URL(`../public/kino/${nazwa}${pion ? "-pion" : ""}.webp`, import.meta.url);
      writeFileSync(plik, Buffer.from(dane.split(",")[1], "base64"));
      console.log(fileURLToPath(plik));
    }
  }
  await przegladarka.close();
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
