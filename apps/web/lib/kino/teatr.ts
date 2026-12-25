import { fala } from "./galaktyka";
import { nazwaRenderera, rendererProgramowy } from "./gpu";

export type Dekoracja = {
  vertex: string;
  fragment: string;
  geometria?: (gl: WebGL2RenderingContext) => { liczba: number; bufor: WebGLBuffer };
};

// Jeden cykl życia dla obu scen. Obliczenia na klatkę nie powodują renderowania Reacta.
export function uruchom(ekran: HTMLCanvasElement, grafika: Dekoracja = fala) {
  const biuro = !!grafika.geometria;
  const obszar = ekran.parentElement;
  const pole = obszar?.parentElement;
  if (!obszar || !pole) return;
  const iskry = obszar.querySelector<HTMLCanvasElement>(".iskry")?.getContext("2d");
  const kino = ekran.closest<HTMLElement>(".kino");
  const ruch = matchMedia("(prefers-reduced-motion: reduce)");
  const pauza = () =>
    document.documentElement.dataset.animacje
      ? document.documentElement.dataset.animacje === "wyl"
      : ruch.matches;
  let raf = 0,
    powrot = 0,
    ostatni = 0,
    czas = 0,
    impuls = -10;
  let x = 0,
    y = 0,
    mx = 0,
    my = 0,
    scroll = 0,
    aktywny = -1,
    wybor = -1;
  let widac = false,
    gotowy = false,
    zniszcz = false,
    // brak sprzętowego WebGL: zostaje obraz zapasowy (WebP dysku, opis biura), bez ponawiania
    bezWebgl = false;
  // Po utrzymującym się spadku płynności zmniejszamy rozdzielczość i liczbę
  // punktów do końca życia danej sceny. Bez skakania jakości przy przewijaniu.
  let wolne = 0;
  let oszczednie = false;
  let program: WebGLProgram | null = null,
    bufor: WebGLBuffer | null = null;
  let gl: WebGL2RenderingContext | null = null;
  let kx = 0,
    kz = 0,
    zoom = 0,
    kamera: WebGLUniformLocation | null = null;
  let liczba = 0,
    u: WebGLUniformLocation | null = null,
    v: WebGLUniformLocation | null = null;
  function start() {
    const g = ekran.getContext("webgl2", {
      alpha: true,
      antialias: biuro,
      depth: biuro,
      premultipliedAlpha: true,
      powerPreference: "low-power",
      // WebGL liczony na procesorze (SwiftShader, llvmpipe; Firefox zwraca wtedy null) blokował
      // wątek główny na sekundy (Lighthouse startu 68 pkt na telefonie) i jest podejrzany
      // o awarię strony Laboratorium w Firefoksie w CI (G12); jak w lib/kino/silnik.ts
      failIfMajorPerformanceCaveat: true,
    });
    if (!g || rendererProgramowy(nazwaRenderera(g))) {
      g?.getExtension("WEBGL_lose_context")?.loseContext();
      bezWebgl = true;
      return;
    }
    gl = g;
    const p = g.createProgram();
    if (!p) return;
    for (const [typ, kod] of [
      [g.VERTEX_SHADER, grafika.vertex],
      [g.FRAGMENT_SHADER, grafika.fragment],
    ] as const) {
      const shader = g.createShader(typ);
      if (!shader) {
        g.deleteProgram(p);
        return;
      }
      g.shaderSource(shader, kod);
      g.compileShader(shader);
      g.attachShader(p, shader);
      g.deleteShader(shader);
    }
    g.linkProgram(p);
    if (!g.getProgramParameter(p, g.LINK_STATUS)) {
      g.deleteProgram(p);
      return;
    }
    program = p;
    // biome-ignore lint/correctness/useHookAtTopLevel: useProgram to metoda WebGL.
    g.useProgram(p);
    u = g.getUniformLocation(p, "u");
    v = g.getUniformLocation(p, "v");
    if (grafika.geometria) {
      kamera = g.getUniformLocation(p, "kamera");
      g.enable(g.DEPTH_TEST);
      const model = grafika.geometria(g);
      liczba = model.liczba;
      bufor = model.bufor;
    } else {
      g.enable(g.BLEND);
      g.blendFuncSeparate(g.ONE, g.ONE, g.ZERO, g.ONE);
    }
    gotowy = true;
  }
  function kadr(ms: number) {
    if (!widac || document.hidden || zniszcz) return;
    const spokoj = pauza();
    const w = ekran.clientWidth,
      h = ekran.clientHeight;
    if (!w || !h) return;
    const telefon = w <= 860;
    const dt = Math.min((ms - ostatni) * 0.001, 0.066);
    if (!spokoj && (gotowy || iskry || Math.abs(mx - x) + Math.abs(my - y) > 0.001))
      raf = requestAnimationFrame(kadr);
    if (!spokoj && ostatni && ms - ostatni < (telefon || !gotowy ? 31 : 15)) return;
    if (!spokoj && !oszczednie && ostatni) {
      wolne = Math.max(0, wolne + (ms - ostatni > 46 ? 1 : -1));
      if (wolne >= 10) oszczednie = true;
    }
    ostatni = ms;
    const krok = 1 - Math.exp(-dt * 8);
    x = spokoj ? 0 : x + (mx - x) * krok;
    y = spokoj ? 0 : y + (my - y) * krok;
    if (!biuro) {
      if (Math.abs(x) < 0.0001) x = 0;
      if (Math.abs(y) < 0.0001) y = 0;
      obszar?.style.setProperty("--ox", `${x * 22}px`);
      obszar?.style.setProperty("--oy", `${y * 18}px`);
      if (!gotowy) {
        obszar?.style.setProperty("--swiatlo-x", `${(x + 0.5) * 100}%`);
        obszar?.style.setProperty("--swiatlo-y", `${(y + 0.5) * 100}%`);
        obszar?.style.setProperty("--swiatlo", String(Math.min(1, Math.hypot(x, y) * 12)));
      }
    }
    if (!gotowy || !gl) {
      if (iskry) {
        if (!spokoj) czas += dt;
        rysujIskry(iskry, w, h, czas, x, y, spokoj);
      }
      return;
    }
    if (!biuro && !spokoj && kino && kino.dataset.kinoEtap !== "spoczynek") return;
    const cel = Math.max(-0.2, Math.min(1, -ekran.getBoundingClientRect().top / h));
    scroll = spokoj ? 0 : scroll + (cel - scroll) * krok;
    if (spokoj) czas = 5;
    else czas += dt;
    if (wybor !== aktywny) aktywny = wybor;
    const skala =
      oszczednie && !spokoj
        ? Math.min(telefon ? 1 : 0.78, 960 / w)
        : Math.min(devicePixelRatio, telefon ? 1.6 : 1.4, 2000 / w);
    const szer = Math.round(w * skala),
      wys = Math.round(h * skala);
    if (ekran.width !== szer || ekran.height !== wys) {
      ekran.width = szer;
      ekran.height = wys;
    }
    gl.viewport(0, 0, szer, wys);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform4f(u, czas, x, y, scroll);
    const n = oszczednie && !spokoj ? (telefon ? 152 : 252) : telefon ? 166 : 310;
    gl.uniform4f(v, w / h, skala, spokoj ? 10 : Math.max(0, czas - impuls), biuro ? aktywny : n);
    if (biuro) {
      const a = spokoj ? 1 : krok;
      const docX = aktywny < 0 ? 0 : aktywny < 3 ? aktywny - 1 : aktywny === 3 ? -1 : 1;
      kx += (docX * 6.25 - kx) * a;
      kz += ((aktywny < 0 ? 0 : aktywny < 3 ? -2.75 : 2.75) - kz) * a;
      zoom += ((aktywny < 0 ? 0 : 1) - zoom) * a;
      gl.uniform3f(kamera, kx, kz, zoom);
      gl.drawArrays(gl.TRIANGLES, 0, liczba);
    } else {
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.drawArrays(gl.POINTS, 3, Math.ceil(n * n * 0.31) + n * 20);
    }
    if (!obszar?.hasAttribute("data-gpu")) obszar?.setAttribute("data-gpu", "1");
  }
  function wznow() {
    cancelAnimationFrame(raf);
    ostatni = 0;
    if (!widac || document.hidden || zniszcz) return;
    if (!gl && !bezWebgl) {
      try {
        start();
      } catch {
        gotowy = false;
      }
    }
    if (pauza()) {
      impuls = -10;
      mx = my = 0;
    }
    raf = requestAnimationFrame(kadr);
  }
  const wskaz = (e: PointerEvent) => {
    if (pauza()) return;
    const b = ekran.getBoundingClientRect();
    mx = Math.max(-0.5, Math.min(0.5, (e.clientX - b.left) / b.width - 0.5));
    my = Math.max(-0.5, Math.min(0.5, (e.clientY - b.top) / b.height - 0.5));
    if (e.type === "pointerdown") impuls = czas;
    if (!gotowy) wznow();
    window.clearTimeout(powrot);
  };
  const wroc = (e: PointerEvent) => {
    window.clearTimeout(powrot);
    powrot = window.setTimeout(
      () => {
        mx = my = 0;
        if (!gotowy) wznow();
      },
      e.pointerType === "touch" ? 850 : 0,
    );
  };
  const utrata = (e: Event) => {
    e.preventDefault();
    gotowy = false;
    obszar.removeAttribute("data-gpu");
    cancelAnimationFrame(raf);
    wznow();
  };
  const przywroc = () => {
    gl = null;
    wznow();
  };
  const rozmiar = new ResizeObserver(wznow);
  const obserwator = new IntersectionObserver(([e]) => {
    widac = !!e?.isIntersecting;
    wznow();
  });
  const tryb = new MutationObserver(wznow);
  tryb.observe(document.documentElement, { attributes: true, attributeFilter: ["data-animacje"] });
  rozmiar.observe(ekran);
  obserwator.observe(ekran);
  ruch.addEventListener("change", wznow);
  document.addEventListener("visibilitychange", wznow);
  pole.addEventListener("pointermove", wskaz);
  pole.addEventListener("pointerdown", wskaz);
  pole.addEventListener("pointerleave", wroc);
  pole.addEventListener("pointercancel", wroc);
  ekran.addEventListener("webglcontextlost", utrata);
  ekran.addEventListener("webglcontextrestored", przywroc);
  return {
    // Rzut środków pomieszczeń w tym samym układzie kamery, co w shaderze.
    trafienie(e: MouseEvent) {
      if (!gotowy || !biuro) return;
      if (wybor >= 0) return -1;
      const b = ekran.getBoundingClientRect();
      const px = ((e.clientX - b.left) / b.width) * 2 - 1;
      const py = 1 - ((e.clientY - b.top) / b.height) * 2;
      const proporcja = b.width / b.height;
      const skala = 12.2 * Math.max(1, 0.6 * proporcja);
      const kat = 0.17 + 0.32 * x + 0.07 * Math.sin(czas * 0.53) + 0.24 * Math.exp(-czas * 2);
      const pochylenie = 0.51 + y * 0.21 + scroll * 0.08;
      let najblizej = 0.29;
      let wyborPokoju: number | undefined;
      for (let i = 0; i < 5; i++) {
        const dx = 6.25 * (i < 3 ? i - 1 : i === 3 ? -1 : 1),
          dz = i < 3 ? -2.75 : 2.75;
        const dy = (i < 3 ? 2.4 : 0) + 1.28 - 2.23;
        const sx = dx * Math.cos(kat) - dz * Math.sin(kat),
          sz = dx * Math.sin(kat) + dz * Math.cos(kat);
        const sy = dy * Math.cos(pochylenie) - sz * Math.sin(pochylenie);
        const d = 1 - 0.009 * (dy * Math.sin(pochylenie) + sz * Math.cos(pochylenie));
        const odleglosc = Math.hypot(sx / (skala * d) - px, sy / (skala * d) - py / proporcja);
        if (odleglosc < najblizej) {
          najblizej = odleglosc;
          wyborPokoju = i;
        }
      }
      return wyborPokoju;
    },
    zaznacz(n: number) {
      wybor = n;
      if (pauza()) wznow();
    },
    powtorz() {
      czas = 0;
      impuls = -10;
      wznow();
    },
    koniec() {
      zniszcz = true;
      window.clearTimeout(powrot);
      cancelAnimationFrame(raf);
      rozmiar.disconnect();
      obserwator.disconnect();
      tryb.disconnect();
      ruch.removeEventListener("change", wznow);
      document.removeEventListener("visibilitychange", wznow);
      pole.removeEventListener("pointermove", wskaz);
      pole.removeEventListener("pointerdown", wskaz);
      pole.removeEventListener("pointerleave", wroc);
      pole.removeEventListener("pointercancel", wroc);
      ekran.removeEventListener("webglcontextlost", utrata);
      ekran.removeEventListener("webglcontextrestored", przywroc);
      if (bufor) gl?.deleteBuffer(bufor);
      if (program) gl?.deleteProgram(program);
    },
  };
}

// Ścieżka 2D na wypadek braku WebGL, błędu shadera lub utraty kontekstu.
function rysujIskry(
  g: CanvasRenderingContext2D,
  w: number,
  h: number,
  t: number,
  x: number,
  y: number,
  pauza: boolean,
) {
  const k = Math.min(1, 1400 / w);
  if (g.canvas.width !== Math.round(w * k) || g.canvas.height !== Math.round(h * k)) {
    g.canvas.width = Math.round(w * k);
    g.canvas.height = Math.round(h * k);
  }
  g.setTransform(k, 0, 0, k, 0, 0);
  g.clearRect(0, 0, w, h);
  if (pauza) return;
  const cx = w * 0.5,
    cy = h * 0.5;
  const r = Math.min(w * 0.25, h * 0.365);
  g.globalCompositeOperation = "lighter";
  for (let i = 0; i < (w <= 860 ? 320 : 700); i++) {
    const z = (i * 0.618034 + t * 0.048) % 1;
    const a = i * 2.401 + t * 0.38 + z * z * 5;
    const d = r * (1.06 + 2.15 * (1 - z) ** 2);
    const vx = Math.cos(a) * d,
      vy = Math.sin(a) * d * 0.225;
    if (vy < 0 && vx * vx + vy * vy < r * r) continue;
    const px = cx + vx * 0.982 + vy * 0.19,
      py = cy + vy * 0.982 - vx * 0.19;
    const dx = px - w * (0.5 + x),
      dy = py - h * (0.5 + y);
    const pole = Math.exp(-(dx * dx + dy * dy) / (h * h * 0.052));
    g.globalAlpha = Math.min(1, Math.sin(Math.PI * z) * (0.52 + pole));
    g.fillStyle = i % 3 ? "#ffb056" : "#ffffdb";
    g.fillRect(px - dx * pole * 0.28, py - dy * pole * 0.28, 1 + (i % 4) + pole * 4, 1 + pole);
  }
}
