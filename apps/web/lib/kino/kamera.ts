import { numerPokoju, pokoje } from "./pokoje";
import { renderer } from "./wnetrza";

function faza(p: number, a: number, b: number) {
  const q = Math.min(1, Math.max(0, (p - a) / (b - a)));
  return q * q * (3 - 2 * q);
}
const mix = (a: number, b: number, f: number) => a + (b - a) * f;

// To samo płótno w nagłówku, oknie planu i na czas lotu. Obliczenia
// podpinamy do osi czasu Sceny, bez drugiego zegara i bez opóźniania routera.
export function kamera(kino: HTMLElement) {
  const lot = kino.querySelector<HTMLElement>(".przelot");
  const scena = kino.querySelector<HTMLElement>("[data-lot]");
  const plan = kino.querySelector<HTMLElement>("[data-plan]");
  const dialog = kino.querySelector<HTMLDialogElement>("#plan-biura");
  if (!lot || !scena || !plan || !dialog) return;
  const canvas = document.createElement("canvas");
  canvas.ariaHidden = "true";
  const opis = lot.querySelector("strong"),
    zrodlo = lot.querySelector("span");
  let gpu = renderer(canvas);
  if (!gpu) return;
  let skad = -1,
    dokad = -1,
    czas = -1,
    ostatnio = "",
    start: DOMRect | undefined;
  let widac = true;
  const obserwator = new IntersectionObserver(([e]) => {
    widac = !!e?.isIntersecting;
  });
  const przenies = (cel: HTMLElement) => {
    if (canvas.parentElement === cel) return;
    obserwator.disconnect();
    widac = true;
    cel.append(canvas);
    obserwator.observe(cel);
    ostatnio = "";
  };
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    gpu = undefined;
    lot.hidden = true;
  });
  canvas.addEventListener("webglcontextrestored", () => {
    gpu = renderer(canvas);
    ostatnio = "";
  });
  const sala = () => kino.querySelector<HTMLElement>("[data-sala][data-gotowa]");
  function ustaw(od: string, doCel: string) {
    skad = numerPokoju(od);
    dokad = numerPokoju(doCel);
    start = sala()?.getBoundingClientRect();
    if (skad === dokad || skad < 0 || dokad < 0) {
      skad = -1;
      return;
    }
    if (zrodlo) zrodlo.textContent = pokoje[skad]?.[1] + "  →";
    if (opis) opis.textContent = pokoje[dokad]?.[1] ?? "";
    for (let i = 0; i < 3; i++) gpu?.load(i);
  }
  return {
    ustaw,
    klatka(t: number, p: number | null, spokoj: boolean, mysz: number) {
      if (!gpu || document.hidden) return;
      if (p === null || spokoj) skad = -1;
      const leci = skad >= 0 && p !== null;
      if (lot.hidden === leci) lot.hidden = !leci;
      const mapa = dialog.open;
      const el = leci ? scena : mapa ? plan : sala();
      if (!el) return;
      przenies(el);
      if (!widac && !leci) return;
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      const nr = Number(el.dataset.sala ?? 0);
      const zestaw = mapa || leci ? [0, 1, 2] : [Math.floor(nr / 4)];
      for (const i of zestaw) gpu.load(i);
      const gotowe = zestaw.every(gpu.ready);
      const klucz = [w, h, nr, spokoj, gotowe].join("/");
      if (!leci && klucz === ostatnio && (spokoj || t - czas < (w < 510 || mapa ? 0.032 : 0.016)))
        return;
      ostatnio = klucz;
      czas = t;
      const sekundy = spokoj ? 3 : t;
      if (!leci && !mapa) {
        gpu.draw(w, h, sekundy, 0, spokoj ? 0 : mysz, [[nr, w / 2, h / 2, w]]);
        return;
      }
      const kolumny = matchMedia("(max-width: 650px)").matches ? 2 : 4;
      const rows = 12 / kolumny;
      const rozstaw = Math.min(w / kolumny, (h * (leci ? 1.22 : 1.5)) / rows);
      const osX = (i: number) => (i % kolumny) + 0.5 - kolumny / 2;
      const osY = (i: number) => (Math.floor(i / kolumny) + 0.5 - rows / 2) / 1.5;
      const progress = p ?? 0.5;
      const oddal = faza(progress, 0.1, 0.4),
        blisko = faza(progress, 0.6, 0.9),
        lotPoPlanie = faza(progress, 0.2, 0.79);
      const dystans = oddal - blisko;
      const cel = blisko > 0 ? sala()?.getBoundingClientRect() : start;
      const wKadrze = cel && cel.bottom > 0 && cel.top < h;
      const lokalny = wKadrze ? cel.width : Math.min(w, h * 1.5);
      const bx = wKadrze ? cel.left + cel.width / 2 : w / 2;
      const by = wKadrze ? cel.top + cel.height / 2 : h / 2;
      // Wyjście z kadru i łagodne osadzenie w nagłówku po przelocie.
      const zblizenie = faza(progress, 0, 0.11) * (1 - faza(progress, 0.88, 1));
      const detal = mix(lokalny, Math.min(w * 0.84, h * 1.14), zblizenie);
      const krok = leci ? mix(detal / 0.934, rozstaw * 0.85, dystans) : rozstaw;
      const x = leci
        ? mix(bx, w / 2, zblizenie) -
          mix(osX(skad), osX(dokad), lotPoPlanie) * krok * (1 - 0.89 * dystans)
        : w / 2;
      const y = leci
        ? mix(by, h / 2, zblizenie) -
          mix(osY(skad), osY(dokad), lotPoPlanie) * krok * (1 - 0.89 * dystans)
        : h / 2;
      const rooms = pokoje.map((_, i) => [i, x + osX(i) * krok, y + osY(i) * krok, krok * 0.934]);
      gpu.draw(w, h, sekundy, leci ? dystans : 0, 0, rooms);
      if (leci) {
        lot.style.opacity = String(faza(progress, 0, 0.12) * (1 - faza(progress, 0.84, 1)));
        const [a, b] = [rooms[skad], rooms[dokad]];
        const X1 = a?.[1] ?? 0,
          Y1 = a?.[2] ?? 0,
          dx = (b?.[1] ?? 0) - X1,
          dy = (b?.[2] ?? 0) - Y1;
        const linia = lot.querySelector<HTMLElement>(".szlak");
        if (linia) {
          linia.style.opacity = String(dystans);
          linia.style.transform =
            "translate(" + X1 + "px," + Y1 + "px) rotate(" + Math.atan2(dy, dx) + "rad)";
          linia.style.width = Math.hypot(dx, dy) * lotPoPlanie + "px";
        }
      }
    },
    koniec() {
      obserwator.disconnect();
      canvas.remove();
      gpu?.destroy();
      lot.hidden = true;
    },
  };
}
