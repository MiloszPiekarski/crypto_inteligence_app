"use client";
import { useEffect, useRef } from "react";

export function Swiatlo() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const html = document.documentElement;
    const scena = canvas.closest<HTMLElement>(".kino");
    let ruchDo = 0;
    const system = matchMedia("(prefers-reduced-motion: reduce)");
    const pauza = () => (html.dataset.animacje ? html.dataset.animacje === "wyl" : system.matches);
    let x = 0.52,
      y = 0.46,
      mx = x,
      my = y,
      scroll = 0,
      ostatni = 0,
      czas = 0,
      raf = 0;
    let w = 1,
      h = 1,
      maly = false;
    const { sin, exp } = Math;
    // Pole gwiazd o trzech prędkościach. Powtarzalne pozycje pozwalają
    // wrócić do tej samej części nieba po przewinięciu do góry.
    const punkty = Array.from({ length: 780 }, (_, i) => ({
      u: (i * 0.754877666) % 1,
      v: (i * 0.569840291) % 1,
      z: (1 + (i % 3)) / 3,
    }));
    function niebo(g: CanvasRenderingContext2D, t: number) {
      const n = maly ? 220 : punkty.length;
      g.fillStyle = "#dbf2ff";
      for (let i = 0; i < n; ++i) {
        const p = punkty[i];
        if (!p) continue;
        const a = (p.u * w + (x - 0.5) * 40 * p.z + w + t * 3 * p.z) % w;
        const b = (((p.v * h + ((y - 0.5) * 47 - scroll * 0.22) * p.z) % h) + h) % h;
        const d = (a / w - x) ** 2 + (b / h - y) ** 2;
        const r = p.z * (1.25 + 1.9 * exp(-d * 34));
        g.globalAlpha = 0.24 + 0.2 * sin(i * 8.7 + t * p.z) + 0.23 * p.z;
        g.fillRect(a, b, r, r);
      }
    }
    const kresl = (ms: number) => {
      raf = 0;
      if (document.hidden) return;
      const stop = pauza();
      // Bez akceleracji unikamy ciągłego przerysowywania całego okna.
      const procesor = scena?.dataset.webgl !== "1";
      if (!stop && (!procesor || ms < ruchDo)) raf = requestAnimationFrame(kresl);
      if (!stop && ostatni && ms - ostatni < (procesor ? 110 : maly ? 63 : 48)) return;
      const dt = Math.max(0, Math.min(0.09, (ms - ostatni) / 1000));
      ostatni = ms;
      const k = 1 - exp(-dt * 5.5);
      czas = stop ? 0 : czas + dt;
      x = stop ? 0.52 : x + (mx - x) * k;
      y = stop ? 0.46 : y + (my - y) * k;
      scroll = stop ? 0 : scroll + (window.scrollY - scroll) * k;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      niebo(ctx, czas);
    };
    const wznow = () => {
      cancelAnimationFrame(raf);
      ostatni = 0;
      raf = requestAnimationFrame(kresl);
    };
    const rozmiar = () => {
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      maly = w < 780;
      const dpr = Math.min(devicePixelRatio, maly ? 1.25 : 1, 1050 / Math.max(w, h, 1));
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      wznow();
    };
    const ozyw = () => {
      if (pauza()) return;
      ruchDo = performance.now() + 850;
      if (!raf) wznow();
    };
    const wskaz = (e: PointerEvent) => {
      ozyw();
      mx = e.clientX / innerWidth;
      my = e.clientY / innerHeight;
    };
    const zmiana = new MutationObserver(wznow);
    zmiana.observe(html, { attributeFilter: ["data-animacje"] });
    if (scena) zmiana.observe(scena, { attributeFilter: ["data-webgl"] });
    const rozmiary = new ResizeObserver(rozmiar);
    rozmiary.observe(canvas);
    window.addEventListener("scroll", ozyw, { passive: true });
    window.addEventListener("pointermove", wskaz, { passive: true });
    window.addEventListener("pointerdown", wskaz, { passive: true });
    document.addEventListener("visibilitychange", wznow);
    return () => {
      cancelAnimationFrame(raf);
      zmiana.disconnect();
      rozmiary.disconnect();
      window.removeEventListener("scroll", ozyw);
      window.removeEventListener("pointermove", wskaz);
      window.removeEventListener("pointerdown", wskaz);
      document.removeEventListener("visibilitychange", wznow);
    };
  }, []);
  return <canvas ref={ref} className="swiatlo" />;
}
