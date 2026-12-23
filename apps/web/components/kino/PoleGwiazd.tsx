"use client";

import { useEffect, useRef } from "react";

// Pole dekoracyjne. Rysunek grzbietów powstaje przy zmianie rozmiaru.
// W klatce przesuwamy tylko warstwy i iskry w pobliżu wskaźnika.
export function PoleGwiazd() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    const hero = canvas?.closest("header");
    if (!canvas || !ctx || !hero) return;
    let w = 0,
      h = 0,
      raf = 0,
      visible = false,
      last = 0,
      x = 0,
      y = 0,
      toX = 0,
      toY = 0;
    let layers: HTMLCanvasElement[] = [];
    const stars: { u: number; v: number; r: number }[] = [];
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const still = () => reduce.matches || document.documentElement.dataset.animacje === "wyl";
    function paint(time: number) {
      if (!ctx) return;
      last = time;
      const t = still() ? 0 : time / 1000;
      x += (toX - x) * 0.13;
      y += (toY - y) * 0.13;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      for (const [i, l] of layers.entries()) {
        const dx = (x * 7 + Math.sin(t * 0.36 + i) * 3) * (i + 1);
        const dy = (y * 3 + Math.sin(t * 0.55 + i) * 2) * (i + 1);
        ctx.drawImage(l, dx - 36, dy - 18, w + 72, h + 36);
      }
      for (const [i, s] of stars.entries()) {
        const px = s.u * w + x * s.r * 9,
          py = s.v * h + y * s.r * 7;
        const d = Math.hypot(px - (x + 0.5) * w, py - (y + 0.5) * h);
        const r = s.r * (1 + Math.max(0, 1 - d / 100) * 2.8);
        ctx.fillStyle = i % 7 ? "#a3dfff" : "#ffd49b";
        ctx.globalAlpha = 0.56 + 0.39 * Math.sin(1.38 * t + i);
        ctx.fillRect(px, py, r, r);
        if (r > 2) {
          ctx.globalAlpha = 0.28;
          ctx.fillRect(px - r, py + r / 2, r * 3, 0.8);
          ctx.fillRect(px + r / 2, py - r, 0.8, r * 3);
        }
      }
      ctx.globalAlpha = 1;
    }
    function frame(time: number) {
      if (!visible || still()) return;
      if (time - last >= (w < 680 ? 48 : 32)) paint(time);
      raf = requestAnimationFrame(frame);
    }
    function resume() {
      cancelAnimationFrame(raf);
      if (!visible) return;
      if (still()) {
        x = y = toX = toY = 0;
        paint(0);
      } else raf = requestAnimationFrame(frame);
    }
    function resize() {
      if (!canvas || !ctx) return;
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      if (!w || !h) return;
      const scale = Math.min(devicePixelRatio, 1.5, 1920 / w);
      canvas.width = w * scale;
      canvas.height = h * scale;
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      let seed = 113;
      const random = () => {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        return seed / 4294967296;
      };
      stars.length = 0;
      for (let i = 0; i < w * 0.66; i++)
        stars.push({ u: random(), v: random(), r: 0.4 + random() ** 5 * 1.9 });
      layers = Array.from({ length: 3 }, (_, k) => {
        const layer = document.createElement("canvas");
        layer.width = (w + 72) * scale;
        layer.height = (h + 36) * scale;
        const pen = layer.getContext("2d");
        if (!pen) return layer;
        pen.scale(scale, scale);
        const rows = w < 680 ? 26 : 54;
        for (let j = 0; j < rows; j++) {
          const z = j / rows;
          const amber = k === 1;
          pen.fillStyle = amber ? "#ffbb6b" : k === 0 ? "#71b7ff" : "#b3eeff";
          for (let a = 0; a < w + 72; a += 1.7 + z * 2) {
            const u = (a - 36) / w,
              side = Math.abs(u - 0.5) * 2;
            const peak =
              Math.sin(8 * u + 2.4 * z + k) * 0.066 +
              Math.cos(16 * u - 1.4 * z + k) * 0.038 +
              Math.sin(24 * u + 4 * z) * 0.018;
            const v = 0.87 + 0.057 * k + 0.2 * z + (peak - 0.29 * side ** 2) * (w < 680 ? 0.43 : 1);
            const r = 0.5 + random() ** 3 * 1.8;
            pen.globalAlpha = (0.15 + 0.8 * random()) * (1 - z * 0.85);
            pen.fillRect(a, v * h + 18, r, r);
            pen.globalAlpha *= 0.44;
            pen.fillRect(
              a + random() * 4,
              v * h + 18 + (random() - 0.5) * random() * 120,
              r * 0.8,
              r * 0.8,
            );
          }
        }
        return layer;
      });
      paint(0);
      resume();
    }
    const move = (e: PointerEvent) => {
      if (still()) return;
      const b = hero.getBoundingClientRect();
      toX = (e.clientX - b.left) / b.width - 0.5;
      toY = (e.clientY - b.top) / b.height - 0.5;
    };
    const reset = () => {
      toX = toY = 0;
    };
    const size = new ResizeObserver(resize);
    const view = new IntersectionObserver(([entry]) => {
      visible = entry?.isIntersecting ?? false;
      resume();
    });
    const story = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.setAttribute("data-wejscie", "");
          story.unobserve(entry.target);
        }
      },
      { rootMargin: "0px 0px -6%" },
    );
    const chapters = hero.parentElement?.querySelectorAll(
      ".kino-start__produkt, .kino-start__krok, .pokaz, .kino-start__para",
    );
    for (const el of chapters ?? []) story.observe(el);
    const mode = new MutationObserver(resume);
    size.observe(canvas);
    view.observe(canvas);
    mode.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-animacje"],
    });
    reduce.addEventListener("change", resume);
    hero.addEventListener("pointermove", move);
    hero.addEventListener("pointerdown", move);
    hero.addEventListener("pointerleave", reset);
    return () => {
      size.disconnect();
      story.disconnect();
      view.disconnect();
      mode.disconnect();
      cancelAnimationFrame(raf);
      reduce.removeEventListener("change", resume);
      hero.removeEventListener("pointermove", move);
      hero.removeEventListener("pointerdown", move);
      hero.removeEventListener("pointerleave", reset);
    };
  }, []);
  return (
    <div aria-hidden="true" className="gwiazdy">
      <canvas className="horyzont" ref={ref} />
    </div>
  );
}
