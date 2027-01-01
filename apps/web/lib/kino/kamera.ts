import { pokoje } from "./pokoje";
import type { renderer as Render } from "./wnetrza";

// Jedno płótno dla górnego pasa i planu. Nie przechwytuje przewijania strony.
export function kamera(kino: HTMLElement, poInterakcji: boolean, renderer: typeof Render) {
  const plan = kino.querySelector<HTMLElement>("[data-plan]");
  const dialog = kino.querySelector<HTMLDialogElement>("#plan-biura");
  if (!plan || !dialog) return;
  const canvas = document.createElement("canvas");
  canvas.ariaHidden = "true";
  let gpu = renderer(canvas);
  let zyje = true;
  if (!gpu)
    void import("./rzut")
      .then(({ rzut }) => {
        if (zyje) gpu = rzut(canvas);
      })
      .catch(() => {});
  let czas = -1,
    ostatnio = "";
  let widac = true;
  let poprzedni = -1,
    start = 0,
    kierunek = 1;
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
    canvas.hidden = true;
  });
  canvas.addEventListener("webglcontextrestored", () => {
    gpu = renderer(canvas);
    canvas.hidden = !gpu;
    ostatnio = "";
  });
  // Przy renderowaniu 3D na procesorze nie zajmujemy wątku stale.
  // Wznawiamy ruch podczas oglądania pokoju lub planu.
  let ruchDo = poInterakcji ? performance.now() + 3200 : 0;
  let x = 0,
    y = 0,
    dx = 0,
    dy = 0,
    nacisk = 0,
    aktywny = 0,
    od = 0,
    przeciagniecie = false;
  const zdarzenia = new AbortController();
  const obsluz = (e: PointerEvent) => {
    const okno = e.target instanceof Element && e.target.closest(".sala-okno, .plan-siatka");
    if (e.type === "pointerdown") {
      od = e.clientX;
      przeciagniecie = false;
    }
    if (!okno || e.type === "pointercancel") {
      x = y = aktywny = 0;
      return;
    }
    if (e.buttons && Math.abs(e.clientX - od) > 9) przeciagniecie = true;
    const r = okno.getBoundingClientRect();
    x = Math.max(-1, Math.min(1, (2 * (e.clientX - r.left)) / r.width - 1));
    y = Math.max(-1, Math.min(1, (2 * (e.clientY - r.top)) / r.height - 1));
    aktywny = 1;
    ruchDo = performance.now() + 3200;
  };
  const { signal } = zdarzenia;
  for (const typ of ["pointerdown", "pointermove", "pointercancel"] as const)
    kino.addEventListener(typ, obsluz, { signal });
  kino.addEventListener(
    "pointerleave",
    () => {
      x = y = aktywny = 0;
    },
    { signal },
  );
  kino.addEventListener(
    "click",
    (e) => {
      if (
        przeciagniecie &&
        e.detail &&
        e.target instanceof Element &&
        e.target.closest(".sala-okno")
      ) {
        e.stopPropagation();
        przeciagniecie = false;
      }
    },
    { capture: true, signal },
  );
  // Słaby GPU lub konkurencja o czas klatki: najpierw nawigacja.
  // Nie opieramy się tylko na nazwie urządzenia. Po ustabilizowaniu
  // częstotliwości zegara wracamy do pełnej animacji.
  let ostatniTakt = -1,
    wolne = 0,
    plynne = 0;
  const sala = () => kino.querySelector<HTMLElement>("[data-sala][data-gotowa]");
  return {
    klatka(t: number, spokoj: boolean) {
      if (!gpu || document.hidden) return;
      const dt = t - ostatniTakt;
      ostatniTakt = t;
      if (dt > 0.055 && dt < 1) {
        wolne = Math.min(4, wolne + 1);
        plynne = 0;
      } else if (dt > 0 && dt < 0.038 && ++plynne > 120) wolne = 0;
      const oszczednie = gpu.programowy || wolne >= 3;
      const mapa = dialog.open;
      const el = mapa ? plan : sala();
      if (!el) return;
      przenies(el);
      if (!widac) return;
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      const nr = Number(el.dataset.sala ?? 0);
      const klucz = [w, h, nr, spokoj].join("/");
      if (
        oszczednie &&
        klucz === ostatnio &&
        (gpu.programowy || czas >= start + 0.66) &&
        (performance.now() > ruchDo || t - czas < (gpu.programowy ? 0.1 : 0.14))
      )
        return;
      if (klucz === ostatnio && (spokoj || t - czas < (w < 510 || mapa ? 0.032 : 0.016))) return;
      ostatnio = klucz;
      const k = 1 - Math.exp(-Math.min(0.15, t - czas) * 8);
      dx += (x - dx) * k;
      dy += (y - dy) * k;
      nacisk += (aktywny - nacisk) * k;
      czas = t;
      const sekundy = spokoj ? 3 : t;
      if (!mapa) {
        // Kamera cofa się przy zmianie działu i osiada w pojedynczym pokoju.
        if (nr !== poprzedni) {
          kierunek = poprzedni < 0 || nr > poprzedni ? 1 : -1;
          poprzedni = nr;
          x = y = dx = dy = aktywny = nacisk = 0;
          start = t;
        }
        const faza = spokoj || oszczednie ? 1 : Math.min(1, Math.max(0, (t - start) / 0.66));
        const dolot = (1 - faza) ** 3;
        if (nr === 0) {
          gpu.draw(w, h, sekundy, 0, 0, [[nr, w / 2, h / 2, Math.min(w * 1.06, h * 1.57)]]);
        } else {
          // Zachowaj cały obrys pokoju przy obrocie i zostaw miejsce na przyciski.
          const skala =
            Math.min(
              h / ((w / h < 1.6 ? 8.36 : 7.5) + (spokoj ? 0 : Math.abs(dx) * 0.68)),
              w / 8.48,
            ) *
            (1 - 0.21 * dolot);
          gpu.draw(
            w,
            h,
            sekundy,
            dolot,
            spokoj ? 0 : dx,
            [[nr, w * (0.5 + kierunek * dolot * 0.09), h * (w / h < 1.6 ? 0.67 : 0.652), skala]],
            true,
            spokoj ? 0 : dy,
            spokoj ? 0 : nacisk,
          );
        }
        return;
      }
      const kolumny = matchMedia("(max-width: 650px)").matches ? 2 : 4;
      const rozstaw = Math.min(w / kolumny, (h * 1.5 * kolumny) / pokoje.length);
      const rooms = pokoje.map((_, i) => [
        i,
        w / 2 + ((i % kolumny) + 0.5 - kolumny / 2) * rozstaw,
        h / 2 + ((Math.floor(i / kolumny) + 0.5 - pokoje.length / kolumny / 2) * rozstaw) / 1.5,
        rozstaw * 0.934,
      ]);
      gpu.draw(w, h, sekundy, 0.16, spokoj ? 0 : dx * 0.6, rooms);
    },
    koniec() {
      zyje = false;
      zdarzenia.abort();
      obserwator.disconnect();
      canvas.remove();
      gpu?.destroy();
      canvas.hidden = true;
    },
  };
}
