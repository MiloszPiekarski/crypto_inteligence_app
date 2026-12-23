import { pokoje } from "./pokoje";
import { renderer } from "./wnetrza";

// Jedno płótno dla górnego pasa i planu. Nie przechwytuje przewijania strony.
export function kamera(kino: HTMLElement, poInterakcji = false) {
  const plan = kino.querySelector<HTMLElement>("[data-plan]");
  const dialog = kino.querySelector<HTMLDialogElement>("#plan-biura");
  if (!plan || !dialog) return;
  const canvas = document.createElement("canvas");
  canvas.ariaHidden = "true";
  let gpu = renderer(canvas);
  if (!gpu) return;
  let czas = -1,
    ostatnio = "";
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
  const ozyw = (e: PointerEvent) => {
    if (gpu?.programowy && e.target instanceof Element && e.target.closest(".sala, [data-plan]"))
      ruchDo = performance.now() + 3200;
  };
  kino.addEventListener("pointermove", ozyw);
  kino.addEventListener("pointerdown", ozyw);
  const sala = () => kino.querySelector<HTMLElement>("[data-sala][data-gotowa]");
  return {
    klatka(t: number, spokoj: boolean, mysz: number) {
      if (!gpu || document.hidden) return;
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
      if (gpu.programowy && klucz === ostatnio && (performance.now() > ruchDo || t - czas < 0.1))
        return;
      if (klucz === ostatnio && (spokoj || t - czas < (w < 510 || mapa ? 0.032 : 0.016))) return;
      ostatnio = klucz;
      czas = t;
      const sekundy = spokoj ? 3 : t;
      if (!mapa) {
        const skala = Math.min(w, h * 1.5);
        const rooms = [[nr, w / 2, h / 2, skala]];
        // Boczne stanowiska pozostają w głębi, bieżący pokój zajmuje środek.
        if (w > skala * 1.18) {
          for (const kierunek of [-1, 1]) {
            const id = (nr + kierunek + pokoje.length) % pokoje.length;
            rooms.push([id, w / 2 + kierunek * skala * 0.81, h * 0.5, skala * 0.77]);
          }
        }
        gpu.draw(w, h, sekundy, 0, spokoj ? 0 : mysz, rooms);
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
      gpu.draw(w, h, sekundy, 0.16, 0, rooms);
    },
    koniec() {
      kino.removeEventListener("pointermove", ozyw);
      kino.removeEventListener("pointerdown", ozyw);
      obserwator.disconnect();
      canvas.remove();
      gpu?.destroy();
      canvas.hidden = true;
    },
  };
}
