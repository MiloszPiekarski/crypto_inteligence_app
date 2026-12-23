"use client";
import { useEffect, useRef } from "react";

// Pasma światła biegną między dwiema krzywymi. Zmiana głębokości
// przesuwa ich przecięcia, a wskaźnik ugina lokalnie każde włókno.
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
    const { sin, cos, exp, PI } = Math;
    function pasmo(g: CanvasRenderingContext2D, t: number, tyl: boolean) {
      const n = maly ? 22 : 36;
      const kroki = maly ? 36 : 66;
      const kolor = g.createLinearGradient(0, 0, w, 0);
      const barwy = tyl
        ? ["#615cff", "#9199ff", "#37bffa", "#46fae5", "#3acaff"]
        : ["#72faff", "#42bfff", "#687dff", "#b28cff", "#f2dcff"];
      for (const [i, c] of barwy.entries()) kolor.addColorStop(i / 4, c);
      const faza = t * (tyl ? 0.56 : -0.42) + scroll * (tyl ? 0.00074 : -0.0012);
      const kolumny = Array.from({ length: kroki + 1 }, (_, i) => {
        const u = i / kroki;
        const a = u * PI * 2 + faza;
        return {
          u,
          baza: tyl ? 0.29 + 0.21 * sin(a - 0.44) : 0.68 - 0.24 * cos(a * 0.88 + 0.26),
          skret: 0.255 * cos(1.42 * a + 1.45) + 0.13 * sin(2.1 * a + 0.25 * t),
          fala: 0.105 * sin(a * 0.8 - t * 0.37),
          sila: exp(-24 * (u - x) ** 2),
        };
      });
      g.strokeStyle = kolor;
      for (let i = 0; i < n; i++) {
        const d = i / (n - 1);
        const krzywizna = sin(d * PI);
        g.beginPath();
        for (const { u, baza, skret, fala, sila } of kolumny) {
          const v = baza + d * skret + krzywizna * fala;
          const pole = sila * exp(-8 * (v - y) ** 2);
          g.lineTo(u * w, (v + pole * (y - v) * 0.52) * h);
        }
        g.lineWidth = maly ? 3 : 5;
        g.globalAlpha = 0.042 + 0.052 * krzywizna;
        g.stroke();
        g.lineWidth = i % 9 === 0 ? 1.1 : 0.53;
        g.globalAlpha = (0.13 + 0.31 * (1 - d) ** 4) * (0.74 + 0.26 * sin(i * 2.6 + t));
        g.stroke();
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
      pasmo(ctx, czas, true);
      pasmo(ctx, czas, false);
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
