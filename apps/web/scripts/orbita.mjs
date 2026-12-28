// Odtworzenie ilustracji startu z katalogu apps/web przez node scripts/orbita.mjs.
// Plik WebP jest statyczny. Generowanie pikseli nie trafia do aplikacji.
// Używamy kodera, z którym Next optymalizuje obrazy w tym projekcie.
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const sharp = createRequire(import.meta.resolve("next"))("sharp");
const plik = fileURLToPath(new URL("../public/kino/orbita.webp", import.meta.url));
const { cos, sin, sqrt, PI, pow, exp, abs, max, min, atan2, floor, hypot } = Math;
const W = 1880,
  H = 1340,
  pixels = Buffer.alloc(W * H * 3);
let seed = 3809;
const rnd = () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};
// Pole szumu o stałym ziarnie daje powtarzalny układ pyłu.
const N = Float32Array.from({ length: 512 * 512 }, () => rnd());
function noise(x, y) {
  const i = floor(x),
    j = floor(y),
    a = x - i,
    b = y - j;
  const k = (i & 511) + ((j & 511) << 9),
    l = ((i + 1) & 511) + ((j & 511) << 9);
  return (
    (N[k] * (1 - a) + N[l] * a) * (1 - b) +
    (N[(k + 512) & 262143] * (1 - a) + N[(l + 512) & 262143] * a) * b
  );
}
function fract(x, y, n = 6) {
  let f = 0,
    m = 0.55;
  for (let i = 0; i < n; i++) {
    f += m * noise(x, y);
    m *= 0.56;
    x = x * 2.05 + 1.3;
    y = y * 2.1;
  }
  return f;
}
const g = (a, t) => exp(-abs(a) / t),
  sat = (t) => min(max(t, 0), 1);
for (let j = 0; j < H; j++)
  for (let i = 0; i < W; i++) {
    // Przechylenie układu o 18 stopni, tak samo jak na płótnie PoleGwiazd.
    const X = (i - W / 2) / 291,
      Y = (j - H / 2) / 291;
    const x = X * 0.95106 - Y * 0.309017,
      y = X * 0.309017 + Y * 0.95106,
      r = sqrt(x * x + y * y),
      t = atan2(y, x) + PI;
    const a = atan2(x, -y),
      d = r - 1;
    const core = sat(d * 100 + 0.4);
    const edge =
      (g(d, 0.004) * 3 + g(d, 0.024) * 0.92 + g(d, 0.128) * 0.37 + g(d, 0.43) * 0.25) *
      (0.5 + 0.21 * cos(a - 0.8));
    const z = fract(X * 1.8, Y * 1.8, 5);
    const clouds = pow(fract(X * 1.6 + z * 3, Y * 3 + z * 0.8, 7), 4);
    const v = 0.4 * clouds * g(d, 0.84);
    const u = (d + 0.011) * (0.84 + 0.53 * cos(t - 1.3));
    const ray = fract(17 * t + 3 * u, 67 * u, 5);
    const halo = core * (0.21 + pow(ray, 3) * 3.1) * g(u, 0.15);
    // Ściśnięty dysk ze światłem zakrzywionym przy środku.
    const bend = 0.094 + 0.133 / (1 + x * x);
    const slope = y - bend;
    const disk = hypot(x, slope / 0.119);
    const rr = atan2(x, slope / 0.119);
    const front = sat(slope * 9 + 0.09);
    const chaos = fract(rr * 3 + disk * 3, disk * 14, 5);
    const offset = disk + chaos * 0.08;
    const tendril = fract(rr * 5 + 5 * offset, 45 * offset, 5);
    const intensity =
      sat((disk - 1.075) * 8) *
      g(disk - 1.22, 1.12) *
      (0.16 + pow(tendril, 3) * 6.2 + pow(fract(rr * 7, offset * 7), 4) * 2.1);
    const light = (1.14 - 0.56 * sin(rr)) * (0.9 + 0.18 * cos(x * 2));
    const band =
      light *
      (front * intensity + 0.6 * g(slope, 0.021) * g(x, 2.8) + 0.38 * g(slope, 0.22) * g(x, 2));
    let R = 0,
      G = 0,
      B = 0;
    function add(b, s) {
      R += b * (1.2 - 0.84 * s);
      G += b * (0.48 - 0.26 * s);
      B += b * (0.2 + 1.32 * s);
    }
    const blue = sat(0.48 + 0.4 * x + 0.18 * y);
    add(halo + edge, sat(0.46 + 0.46 * sin(t + 0.7) + 0.26 * cos(t)));
    add(band, blue);
    add(0.1 * g(slope, 0.28) * clouds + v * core + 0.065 * core * g(d, 0.81), 0.85);
    const photon = g(d - 0.012, 0.006) * (0.5 + 0.9 * core);
    R += photon;
    G += photon * 0.75;
    B += photon * 0.65;
    const bloom =
      0.57 * g(hypot(x + 1.024, y - 0.21), 0.26) + 0.29 * g(hypot(x - 1.04, y - 0.2), 0.23);
    add(bloom * 1.55, blue);
    const flare1 = hypot(x + 1.04, y - 0.223);
    const flare2 = hypot(x - 0.97, y - 0.158);
    add(g(flare1, 0.042) * 4 + g(flare2, 0.046) * 2, blue);
    add((g(y - 0.216, 0.005) * g(x + 1, 0.35) + g(y - 0.151, 0.003) * g(x - 1, 0.4)) * 2, blue);

    const grains = (rnd() - 0.5) * 0.12;
    const speck = rnd() > 0.979 ? rnd() ** 5 * 0.62 : 0;
    let k = (j * W + i) * 3;
    for (const l of [R, G, B])
      pixels[k++] = 255 * sat(1 - exp(-l * (1 + grains)) + speck * (band + edge + v));
  }
const im = sharp(pixels, { raw: { width: W, height: H, channels: 3 } });
await im.webp({ quality: 86 }).toFile(plik);
