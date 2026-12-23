"use client";

import { useEffect, useRef } from "react";

// Dekoracja. Notowania i działania są odrębnymi elementami HTML.
export function PoleGwiazd() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const pole = ref.current;
    const scena = pole?.closest("header");
    const canvas = pole?.querySelector("canvas");
    const ctx = canvas?.getContext("2d");
    if (!pole || !scena || !canvas || !ctx) return;
    const ruch = matchMedia("(prefers-reduced-motion: reduce)");
    const statyczne = () => ruch.matches || document.documentElement.dataset.animacje === "wyl";
    let w = 0,
      h = 0,
      kadr = 0,
      ostatni = 0,
      x = 0,
      y = 0,
      celX = 0,
      celY = 0,
      widoczne = false;
    let seed = 987;
    const los = () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    const gwiazdy = Array.from({ length: 1500 }, () => ({
      x: los(),
      y: los(),
      z: los() ** 4,
      kat: los() * Math.PI * 2,
    }));
    const pyl = Array.from({ length: 800 }, () => ({
      r: 0.176 + los() ** 1.5 * 0.324,
      kat: los() * Math.PI * 2,
      h: (los() - 0.5) * los() * 0.034,
      blask: los() ** 4,
    }));
    const rysuj = (czas: number) => {
      const t = czas * 0.001;
      x += (celX - x) * 0.095;
      y += (celY - y) * 0.095;
      pole.style.setProperty("--ox", `${x * 13}px`);
      pole.style.setProperty("--oy", `${y * 10}px`);
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "#fff6ee";
      for (let i = 0; i < Math.min(w, gwiazdy.length); i++) {
        const g = gwiazdy[i];
        if (!g) continue;
        const px = g.x * w + x * g.z * 40,
          py = g.y * h + y * g.z * 36;
        const f = Math.max(0, 1 - Math.hypot(px - w * (x + 0.5), py - h * (y + 0.5)) / 125);
        const r = (0.55 + g.z * 1.25) * (1 + f * 1.5);
        ctx.globalAlpha = (0.43 + 0.34 * Math.sin(t * 0.95 + g.kat)) * (0.42 + g.z * 0.58);
        ctx.fillRect(px, py, r, r);
        if (g.z > 0.955 || f > 0.66) {
          ctx.fillRect(px - r * 2, py + r * 0.4, r * 5, 0.55);
          ctx.fillRect(px + r * 0.4, py - r * 2, 0.55, r * 5);
        }
      }
      ctx.save();
      ctx.translate(w * 0.5 + x * 13, h * 0.5 + y * 10);
      ctx.rotate(-Math.PI / 10);
      for (let i = 0; i < Math.min(w, pyl.length); i++) {
        const p = pyl[i];
        if (!p) continue;
        const a = p.kat + (t * 0.057) / p.r;
        const px = p.r * Math.cos(a),
          py = p.r * 0.119 * Math.sin(a) + p.h + 0.0146 + 0.02 / (1 + px * px * 42);
        if (Math.sin(a) < 0 && Math.abs(px) < 0.16) continue;
        ctx.globalAlpha = 0.28 + 0.72 * p.blask;
        ctx.fillStyle = px < 0 ? "#ffe2b2" : "#dfd7ff";
        ctx.fillRect(px * w, py * w, 0.6 + p.blask * 2.6, 0.5 + p.blask * 0.9);
      }
      ctx.restore();
    };
    const klatka = (czas: number) => {
      if (!widoczne || statyczne() || document.hidden) return;
      if (czas - ostatni >= (w < 750 ? 46 : 30)) {
        ostatni = czas;
        rysuj(czas);
      }
      kadr = requestAnimationFrame(klatka);
    };
    const odswiez = () => {
      cancelAnimationFrame(kadr);
      if (!widoczne || document.hidden) return;
      if (statyczne()) {
        celX = celY = x = y = 0;
        rysuj(0);
      } else kadr = requestAnimationFrame(klatka);
    };
    const rozmiar = new ResizeObserver(() => {
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      if (!w || !h) return;
      const skala = Math.min(devicePixelRatio, 1.5, 2000 / w);
      canvas.width = w * skala;
      canvas.height = h * skala;
      ctx.setTransform(skala, 0, 0, skala, 0, 0);
      rysuj(0);
    });
    const obserwator = new IntersectionObserver(([e]) => {
      widoczne = e?.isIntersecting ?? false;
      odswiez();
    });
    const tryb = new MutationObserver(odswiez);
    const rozdzialy = new IntersectionObserver(
      (entries) => {
        for (const e of entries)
          if (e.isIntersecting) {
            e.target.setAttribute("data-wejscie", "");
            rozdzialy.unobserve(e.target);
          }
      },
      { rootMargin: "0px 0px -6%" },
    );
    for (const el of scena.parentElement?.querySelectorAll(
      ".kino-start__produkt, .kino-start__krok, .pokaz, .kino-start__para",
    ) ?? [])
      rozdzialy.observe(el);
    let powrot: number | undefined;
    const przesun = (event: PointerEvent) => {
      if (statyczne()) return;
      window.clearTimeout(powrot);
      const b = canvas.getBoundingClientRect();
      celX = Math.max(-0.8, (event.clientX - b.left) / b.width - 0.5);
      celY = (event.clientY - b.top) / b.height - 0.5;
    };
    const zeruj = () => {
      celX = celY = 0;
    };
    const wyjscie = (event: PointerEvent) => {
      // Na telefonie pointerleave następuje już przy podniesieniu palca.
      // Pozostawiamy chwilę na dojście warstw do wskazanego punktu.
      window.clearTimeout(powrot);
      if (event.pointerType === "touch" && !statyczne()) powrot = window.setTimeout(zeruj, 440);
      else zeruj();
    };
    rozmiar.observe(canvas);
    obserwator.observe(canvas);
    tryb.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-animacje"],
    });
    document.addEventListener("visibilitychange", odswiez);
    ruch.addEventListener("change", odswiez);
    scena.addEventListener("pointermove", przesun);
    scena.addEventListener("pointerdown", przesun);
    scena.addEventListener("pointerleave", wyjscie);
    return () => {
      cancelAnimationFrame(kadr);
      window.clearTimeout(powrot);
      rozmiar.disconnect();
      obserwator.disconnect();
      tryb.disconnect();
      rozdzialy.disconnect();
      document.removeEventListener("visibilitychange", odswiez);
      ruch.removeEventListener("change", odswiez);
      scena.removeEventListener("pointermove", przesun);
      scena.removeEventListener("pointerdown", przesun);
      scena.removeEventListener("pointerleave", wyjscie);
    };
  }, []);
  return (
    <div ref={ref} className="gwiazdy" aria-hidden="true">
      <div className="dysk" />
      <canvas className="horyzont" />
    </div>
  );
}
