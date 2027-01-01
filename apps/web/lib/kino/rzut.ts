import { siatka } from "./parkiet";
import { pokoje } from "./pokoje";
import type { renderer } from "./wnetrza";

// Rzut równoległy tej samej siatki w przeglądarkach bez WebGL.
// Widoczne ściany rysujemy od najdalszych, bez shaderów i cząstek.
export function rzut(canvas: HTMLCanvasElement): ReturnType<typeof renderer> {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const modele = new Map<number, Float32Array>();
  return {
    programowy: true,
    destroy() {
      modele.clear();
    },
    draw(w, h, t, tilt, mouse, rooms, duzy = false, pion = 0) {
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      ctx.clearRect(0, 0, w, h);
      const yaw = 0.21 - 0.34 * mouse + 0.32 * tilt,
        pitch = 0.56 - 0.12 * pion + 0.15 * tilt;
      const c = Math.cos(yaw),
        s = Math.sin(yaw),
        a = Math.sin(pitch),
        b = Math.cos(pitch);
      for (const [nr = 0, cx = 0, cy = 0, skala = 0] of rooms) {
        const k = duzy ? skala : skala / 9.9;
        const szer = duzy ? Math.min(1.46, Math.max(1, (w / h) * 0.56)) : 1;
        const akcent = pokoje[nr]?.[2] ?? "#98ebff";
        let m = modele.get(nr);
        if (!m) {
          m = siatka(nr);
          modele.set(nr, m);
        }
        const sciany: { z: number; p: Path2D; barwa: string; ekran: boolean }[] = [];
        // Wierzchołek ma 14 składowych, a ściana 2 trójkąty (6 wierzchołków).
        for (let j = 0; j < m.length; j += 84) {
          const mat = m[j + 12] ?? 0;
          if (mat >= 10) continue;
          const nx = m[j + 3] ?? 0,
            ny = m[j + 4] ?? 0,
            nz = m[j + 5] ?? 0;
          if ((s * nx + c * nz) * b + a * ny <= 0) continue;
          const cz = m[j + 13] ?? 0,
            nrAgenta = Math.floor(cz / 10),
            czesc = cz % 10;
          const faza = t * 0.78 + nr * 1.7;
          const krok = Math.sin(10 * faza) * (czesc % 2 ? 1 : -1);
          const dx = cz
            ? (nrAgenta === 0 ? 1.49 * Math.sin(faza) : nrAgenta === 1 ? -1.02 : 1.02) * szer
            : 0;
          const dz = cz ? (nrAgenta === 0 ? 1.25 + 0.18 * Math.cos(faza) : -0.18) : 0;
          let depth = 0;
          const p = new Path2D();
          for (const i of [0, 1, 5, 2]) {
            const o = j + i * 14;
            const x = (m[o] ?? 0) * (cz ? 1 : szer) + dx;
            const y = (m[o + 1] ?? 0) - (duzy ? 0 : 1.15);
            let z = (m[o + 2] ?? 0) + dz;
            if (czesc >= 2 && czesc <= 5) z += krok * (nrAgenta === 0 ? 0.12 : 0.026);
            p.lineTo(cx + (c * x - s * z) * k, cy - (b * y - a * (s * x + c * z)) * k);
            depth += b * (s * x + c * z) + a * y;
          }
          p.closePath();
          const l = mat === 1 ? 310 : ny > 0 ? 255 : nz > 0 ? 209 : 143;
          const barwa =
            mat === 5
              ? akcent
              : mat === 3
                ? "#203248"
                : mat === 2
                  ? "#081928"
                  : "rgb(" +
                    [6, 7, 8].map((i) => Math.round((m?.[j + i] ?? 0) * l)).join(" ") +
                    ")";
          sciany.push({ p, z: mat === 3 ? -100 : depth, barwa, ekran: mat === 2 && nz > 0 });
        }
        sciany.sort((l, r) => l.z - r.z);
        for (const f of sciany) {
          ctx.fillStyle = f.barwa;
          ctx.fill(f.p);
          if (f.ekran) {
            ctx.save();
            ctx.clip(f.p);
            ctx.strokeStyle = akcent;
            ctx.lineWidth = Math.max(1, k * 0.022);
            ctx.beginPath();
            for (let n = 0; n < 12; n++) {
              for (let i = -48; i <= 48; i++) {
                const y =
                  cy +
                  k *
                    (n * 0.33 -
                      4.4 +
                      0.105 * Math.sin(i * 0.43 + t + n) +
                      0.04 * Math.cos(i * 1.41 + t));
                if (i === -48) ctx.moveTo(cx + i * k * 0.08, y);
                else ctx.lineTo(cx + i * k * 0.08, y);
              }
            }
            ctx.stroke();
            ctx.restore();
          }
        }
      }
    },
  };
}
