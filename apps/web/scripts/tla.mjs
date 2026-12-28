// Generator teł zakładek (fala 4, prośba właściciela 12.12.2026: „dziwne te tła, takie
// rozmazane, niewyraźne … to, co jest na Przeglądzie rynku lub na stronie aktywa, jest wyraźne”).
// Styl jak fotografie Panoramy i aktywa: setki cienkich, ostrych linii powierzchni widzianej
// w perspektywie (rząd za rzędem, bliższe zasłaniają dalsze), jasne grzbiety fal, pył na
// powierzchni; poświata tylko lekka (jedno małe rozmycie), żeby linie zostały ostre. Bez gór:
// każde miejsce ma inną powierzchnię:
//   start         – jedwab: szeroka fala, która przetacza się ukośnie przez kadr;
//   laboratorium  – nurty: powierzchnia płynąca wzdłuż kadru (kolejne przebiegi testu);
//   stacja        – siatka pomiarów: łagodna powierzchnia z siatką i jasnymi punktami pomiarów;
//   rozmowa       – fala głosu: kręgi rozchodzące się od środka kadru;
//   konto         – spokojna toń pod gwiazdami (najspokojniej: formularze).
// Obraz to pas 2200 × 825 (bez osobnego kadru pionowego): scena kładzie go tuż pod nagłówkiem
// i ustawia tytuł pod nim (Scena.tsx, PASY), na telefonie pokazuje środek pasa w powiększeniu.
// Wszystko deterministyczne: te same parametry dają ten sam obraz.
//
// Uruchomienie (z katalogu apps/web): node scripts/tla.mjs [nazwa…]
// Wymaga przeglądarki Playwright (jak testy e2e); wynik trafia do e2e/.out, żeby zachować wnętrza Studio.
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

/** Pas tła: proporcja 8 : 3 (Scena.tsx: PROPORCJA_PASA). Obrazy sceny mają razem budżet
 * 1 MB (e2e/kino-zasoby.spec.ts, G12p3). */
export const PAS = { w: 2200, h: 825 };
/** Jakość WebP (budżet 1 MB na wszystkie obrazy sceny). */
const JAKOSC = Number(process.env.JAKOSC ?? 0.6);

/** Miejsca: powierzchnia i ziarno; barwa z rodziny błękitu fotografii Panoramy. */
export const MIEJSCA = {
  start: { ziarno: 7, motyw: "jedwab" },
  laboratorium: { ziarno: 11, motyw: "nurty" },
  stacja: { ziarno: 23, motyw: "pomiary" },
  rozmowa: { ziarno: 37, motyw: "kregi" },
  konto: { ziarno: 41, motyw: "ton" },
};

/** Kod rysujący wykonywany w przeglądarce (bez zależności). */
function rysuj({ w, h, ziarno, motyw, jakosc }) {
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
  const fbm = (x, y, okt = 3) => {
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

  // powierzchnia: wysokość H(x, z) (x w poprzek, z = odległość od kamery)
  const H = {
    jedwab: (x, z) => {
      const grzbiet = z - 3.4 - 0.42 * x - 0.25 * Math.sin(0.55 * x);
      return (
        0.62 * Math.exp(-(grzbiet * grzbiet) / 0.9) * (0.75 + 0.25 * Math.sin(0.6 * x + 1.3)) +
        0.07 * Math.sin(1.7 * x + 2.3 * z) +
        0.12 * (fbm(x * 0.25 + 9, z * 0.35) - 0.5)
      );
    },
    nurty: (x, z) =>
      0.22 * Math.sin(0.55 * x + 0.9 * Math.sin(0.7 * z) + 1.2 * fbm(x * 0.18, z * 0.6)) +
      0.1 * Math.sin(2.1 * z + 0.3 * x) +
      0.08 * (fbm(x * 0.6 + 3, z * 0.9) - 0.5),
    pomiary: (x, z) =>
      0.16 * Math.sin(0.45 * x + 0.6) * Math.cos(0.5 * (z - 3)) +
      0.06 * Math.sin(1.3 * x - 0.8 * z),
    kregi: (x, z) => {
      const d = Math.hypot(x, (z - 3.6) * 1.15);
      return 0.2 * Math.cos(d * 4.6 - 0.4) * Math.exp(-d * 0.42) + 0.03 * Math.sin(0.9 * x);
    },
    ton: (x, z) =>
      0.07 * Math.sin(0.9 * x + 1.1 * z) +
      0.05 * Math.sin(0.45 * x - 1.9 * z + 1) +
      0.03 * Math.sin(2.4 * x + 0.3 * z),
  }[motyw];

  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, w, h);

  // kamera: horyzont w górnej części pasa, ogniskowa tak, by najbliższy rząd sięgał dołu
  const horyzont = h * (motyw === "ton" ? 0.36 : 0.2);
  const kamera = 1.0;
  const f = w * 0.42;
  const zBlisko = 1.25;
  const zDaleko = 9;
  const rzedy = motyw === "ton" ? 70 : 95;
  const krokX = 3; // px ekranu między punktami rzędu
  const naEkran = (x, z, y) => [w / 2 + (f * x) / z, horyzont + (f * (kamera - y)) / z];

  // barwa: błękit fotografii, grzbiety bieleją
  const barwa = (j) => {
    const jj = Math.max(0, Math.min(1, j));
    const b = Math.max(0, (jj - 0.62) * 2.6);
    const r = Math.round(70 + (215 - 70) * Math.min(1, b));
    const gg = Math.round(150 + (240 - 150) * Math.min(1, b));
    const bb = Math.round(215 + (255 - 215) * Math.min(1, b));
    return `rgba(${r},${gg},${bb},${(0.04 + 0.96 * jj).toFixed(3)})`;
  };

  if (motyw === "ton") {
    // gwiazdy nad horyzontem (ostre, różnej jasności)
    for (let i = 0; i < 1400; i++) {
      const x = los() * w;
      const y = los() ** 1.6 * horyzont * 0.98;
      const j = los() ** 5;
      ctx.fillStyle = `rgba(${200 + 55 * j},${225 + 30 * j},255,${(0.25 + 0.75 * j).toFixed(3)})`;
      const r = 0.6 + 1.6 * j;
      ctx.fillRect(x - r / 2, y - r / 2, r, r);
    }
  }

  const pyl = [];
  for (let k = 0; k < rzedy; k++) {
    // od najdalszego do najbliższego (bliższe zasłaniają dalsze); gęściej w oddali
    const t = k / (rzedy - 1);
    const z = zDaleko * (zBlisko / zDaleko) ** t;
    const xZasieg = ((w / 2 + 40) * z) / f;
    const pkt = [];
    for (let sx = -40; sx <= w + 40; sx += krokX) {
      const x = ((sx - w / 2) * z) / f;
      const y = H(x, z);
      const p = naEkran(x, z, y);
      // jasność: grzbiet (nachylenie ku kamerze i wysokość), mgła w oddali
      const dz = (H(x, z + 0.06) - y) / 0.06;
      const grzbiet = Math.max(0, -dz) * 2.4 + Math.max(0, y) * 1.4;
      const mgla = Math.min(1, (zDaleko - z) / (zDaleko * 0.45)) ** 0.8;
      const brzeg = Math.min(1, (xZasieg - Math.abs(x)) / (xZasieg * 0.12));
      // najbliższe rzędy przygasają (pod pasem treść), dalekie toną we mgle
      const blisko = Math.min(1, 0.35 + (z - zBlisko) / 1.2);
      p.push(Math.max(0, (0.42 + 1.5 * grzbiet) * mgla * brzeg * blisko));
      pkt.push(p);
    }
    // zasłonięcie: pod linią rzędu czarno
    ctx.fillStyle = "#000";
    ctx.beginPath();
    ctx.moveTo(pkt[0][0], h + 10);
    for (const [x, y] of pkt) ctx.lineTo(x, y);
    ctx.lineTo(pkt[pkt.length - 1][0], h + 10);
    ctx.closePath();
    ctx.fill();
    // linia rzędu: odcinki z własną jasnością
    ctx.lineWidth = 1.15;
    for (let i = 1; i < pkt.length; i++) {
      const j = (pkt[i][2] + pkt[i - 1][2]) / 2;
      if (j < 0.02) continue;
      ctx.strokeStyle = barwa(Math.min(1, j) ** 0.85 * (0.6 + 0.4 * t));
      ctx.beginPath();
      ctx.moveTo(pkt[i - 1][0], pkt[i - 1][1]);
      ctx.lineTo(pkt[i][0], pkt[i][1]);
      ctx.stroke();
    }
    // pył na powierzchni (jaśniejszy na grzbietach)
    for (let n = 0; n < 6; n++) {
      const i = Math.floor(los() * pkt.length);
      if (los() < pkt[i][2] * 0.8) pyl.push([pkt[i][0], pkt[i][1] - los() * 2, pkt[i][2]]);
    }
    // siatka pomiarów: co kilka rzędów punkty na stałych x
    if (motyw === "pomiary" && k % 12 === 0) {
      for (let xi = -14; xi <= 14; xi++) {
        const x = xi * 0.55;
        const p = naEkran(x, z, H(x, z));
        if (p[0] < 0 || p[0] > w) continue;
        const j = 0.45 + 0.55 * los() ** 2;
        ctx.fillStyle = `rgba(225,242,255,${(j * Math.min(1, t * 1.6 + 0.2)).toFixed(3)})`;
        const r = 1.4 + 2.6 * j * t;
        ctx.beginPath();
        ctx.arc(p[0], p[1], r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
  // siatka pomiarów: linie wzdłuż głębi na stałych x (po wszystkich rzędach, cienko)
  if (motyw === "pomiary") {
    ctx.lineWidth = 1;
    for (let xi = -14; xi <= 14; xi++) {
      const x = xi * 0.55;
      ctx.beginPath();
      let pierwszy = true;
      for (let z = zDaleko; z >= zBlisko; z -= 0.05) {
        const p = naEkran(x, z, H(x, z));
        if (pierwszy) ctx.moveTo(p[0], p[1]);
        else ctx.lineTo(p[0], p[1]);
        pierwszy = false;
      }
      ctx.strokeStyle = "rgba(120,180,230,0.16)";
      ctx.stroke();
    }
  }
  for (const [x, y, j] of pyl) {
    const a = Math.min(1, 0.15 + j * 0.9);
    ctx.fillStyle = `rgba(200,232,255,${a.toFixed(3)})`;
    const r = 0.8 + 1.2 * Math.min(1, j);
    ctx.fillRect(x, y, r, r);
  }

  // lekka poświata: jedno małe rozmycie dodane na wierzch (linie zostają ostre)
  const kopia = document.createElement("canvas");
  kopia.width = w;
  kopia.height = h;
  const kc = kopia.getContext("2d");
  kc.filter = "blur(4px)";
  kc.drawImage(c, 0, 0);
  ctx.globalCompositeOperation = "lighter";
  ctx.globalAlpha = 0.8;
  ctx.drawImage(kopia, 0, 0);
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = "source-over";

  // dół pasa gaśnie do czerni (pod nim treść zakładki), boki lekko
  // (fala 4: gaśnie wyraźnie już od połowy pasa, żeby tytuł pod pasem nie leżał na jasnych
  // bliskich liniach; czerń od 0,86 wysokości)
  const dol = ctx.createLinearGradient(0, h * 0.5, 0, h * 0.86);
  dol.addColorStop(0, "rgba(0,0,0,0)");
  dol.addColorStop(0.45, "rgba(0,0,0,0.7)");
  dol.addColorStop(1, "rgba(0,0,0,1)");
  ctx.fillStyle = dol;
  ctx.fillRect(0, h * 0.5, w, h * 0.5);
  for (const [x0, x1] of [
    [0, w * 0.06],
    [w, w * 0.94],
  ]) {
    const b = ctx.createLinearGradient(x0, 0, x1, 0);
    b.addColorStop(0, "rgba(0,0,0,1)");
    b.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = b;
    ctx.fillRect(Math.min(x0, x1), 0, Math.abs(x1 - x0), h);
  }
  return c.toDataURL("image/webp", jakosc);
}

async function main() {
  const katalog = new URL("../e2e/.out/tla/", import.meta.url);
  mkdirSync(katalog, { recursive: true });
  const nazwy = process.argv.slice(2);
  const wybrane = nazwy.length > 0 ? nazwy : Object.keys(MIEJSCA);
  // CHROMIUM: ścieżka do przeglądarki, gdy wersja Playwright z projektu nie ma własnej
  const przegladarka = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
  const strona = await przegladarka.newPage();
  for (const nazwa of wybrane) {
    const m = MIEJSCA[nazwa];
    if (!m) throw new Error(`nieznane miejsce: ${nazwa}`);
    const dane = await strona.evaluate(rysuj, { ...m, ...PAS, jakosc: JAKOSC });
    const plik = new URL(`${nazwa}.webp`, katalog);
    writeFileSync(plik, Buffer.from(dane.split(",")[1], "base64"));
    console.log(fileURLToPath(plik));
  }
  await przegladarka.close();
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
