/**
 * Silnik cząstek WebGL2 kinowego frontendu. Obraz jest funkcją (kształt A, kształt B, czas,
 * postęp przejścia): bez stanu między klatkami, więc nagranie klatka po klatce daje ten sam
 * obraz co podgląd na żywo.
 *
 * Przejście A → B: każda cząstka leci po krzywej Béziera przez „chmurę” (punkt kontrolny
 * wspólny dla wszystkich, rozrzucony losowo), z opóźnieniem zależnym od cząstki. Widok
 * rozpada się w chmurę, chmura leci, cząstki składają się w nowy widok.
 *
 * Poprawki interfejsu 10.12.2026 (pkt 2): cząstki tła (pył, nurty grani, koza na szczycie)
 * przesuwają się przy przewijaniu wolniej niż treść (`uParalaksa`, ten sam przesuw co
 * fotografia tła w Scena.tsx).
 *
 * Fala 3 (prośba właściciela 11.12.2026: „nie mają tworzyć żadnych okręgów, mają się rozwiać
 * po ekranie … jakby wiatr wiał na wszystkie strony”): wir z fali 2 (`uWir`) usunięty.
 * Przy `uWiatr` = 1 każda cząstka ma własny punkt kontrolny: od środka swojej drogi w losową
 * stronę, daleko (do `uPromien`), więc cząstki rozlatują się po całym ekranie i dopiero potem
 * zbiegają do celu; podmuchy to pole zależne od położenia (smugi, nie obrót wokół środka).
 */

import { type Ksztalt, POLA } from "@/lib/kino/uklad";
import { nazwaRenderera, rendererProgramowy } from "./gpu";

const WIERZCHOLKI = `#version 300 es
precision highp float;
in vec4 aTorA; in vec4 aRuchA; in vec4 aKolorA; in vec4 aCechyA;
in vec4 aTorB; in vec4 aRuchB; in vec4 aKolorB; in vec4 aCechyB;
in vec4 aLos;
uniform vec2 uEkran;
uniform float uCzas;
uniform float uPostep;
uniform vec2 uChmura;
uniform float uPromien;
uniform float uPrzewiniecie;
uniform float uPanelA;
uniform float uPanelB;
uniform float uDpr;
uniform float uSpokoj;
uniform float uTlo;
uniform float uParalaksa;
uniform float uWiatr;
out vec4 vKolor;
out float vBlask;

vec3 polozenie(vec4 tor, vec4 ruch, vec4 cechy, out float krycie) {
  float f = ruch.x > 0.0 ? fract(ruch.y + uCzas * ruch.x) : 0.0;
  vec2 p = ruch.x > 0.0 ? mix(tor.xy, tor.zw, f) : tor.xy;
  krycie = ruch.x > 0.0 ? smoothstep(0.0, 0.08, f) * (1.0 - smoothstep(0.86, 1.0, f)) : 1.0;
  // łuk: wygięcie w bok toru, największe w połowie drogi (dolina zamiast prostej)
  vec2 kierunek = tor.zw - tor.xy;
  float dl = length(kierunek);
  if (cechy.z != 0.0 && dl > 0.0) {
    p += vec2(-kierunek.y, kierunek.x) / dl * cechy.z * sin(3.14159265 * f);
  }
  float d = ruch.z * uSpokoj;
  p += d * vec2(sin(uCzas * 0.9 + aLos.w * 31.0 + aLos.x * 7.0),
                cos(uCzas * 0.7 + aLos.z * 17.0 + aLos.y * 5.0));
  if (cechy.y > 0.5) p.y -= uPrzewiniecie;
  else p.y -= uParalaksa;
  return vec3(p, ruch.w);
}

void main() {
  float ka; float kb;
  vec3 pa = polozenie(aTorA, aRuchA, aCechyA, ka);
  vec3 pb = polozenie(aTorB, aRuchB, aCechyB, kb);
  float e = clamp((uPostep - aLos.x * 0.42) / 0.58, 0.0, 1.0);
  e = e * e * (3.0 - 2.0 * e);
  float kat = aLos.y * 6.2831853;
  vec2 strona = vec2(cos(kat), sin(kat));
  // chmura (intro): wspólny punkt kontrolny z rozrzutem; wiatr: punkt kontrolny każdej
  // cząstki w losowej stronie od środka jej drogi (rozwianie na wszystkie strony)
  vec2 cChmura = uChmura + vec2(strona.x, strona.y * 0.6) * uPromien * sqrt(aLos.z);
  vec2 cWiatr = 0.5 * (pa.xy + pb.xy) + strona * uPromien * (0.3 + 0.9 * aLos.z);
  vec2 c = mix(cChmura, cWiatr, uWiatr);
  float u = 1.0 - e;
  vec2 p = u * u * pa.xy + 2.0 * u * e * c + e * e * pb.xy;
  float s = sin(3.14159265 * e);
  p += s * vec2(sin(uCzas * 2.1 + aLos.w * 40.0), cos(uCzas * 1.7 + aLos.z * 40.0)) * 14.0;
  // podmuchy: pole zależne od położenia i czasu; sąsiednie cząstki niesie w tę samą stronę
  vec2 podmuch = vec2(
    sin(p.y * 0.0061 + uCzas * 1.3 + aLos.w * 2.0) + 0.5 * sin(p.x * 0.013 - uCzas * 2.1),
    cos(p.x * 0.0057 - uCzas * 1.1 + aLos.z * 2.0) + 0.5 * cos(p.y * 0.011 + uCzas * 1.7));
  p += uWiatr * s * podmuch * 48.0;
  // rola tło (pył, wiatr, nurty) przygasa przy zejściu do danych (uTlo), panel znika po złożeniu
  float panelA = aCechyA.y > 0.5 && aCechyA.y < 1.5 ? uPanelA : (aCechyA.y < 0.5 ? uTlo : 1.0);
  float panelB = aCechyB.y > 0.5 && aCechyB.y < 1.5 ? uPanelB : (aCechyB.y < 0.5 ? uTlo : 1.0);
  vec4 kA = vec4(aKolorA.rgb, aKolorA.a * ka * panelA);
  vec4 kB = vec4(aKolorB.rgb, aKolorB.a * kb * panelB);
  vKolor = mix(kA, kB, e);
  // w locie cząstka świeci mocniej: chmura ma być widoczna, a nie przezroczysta
  vKolor.a = min(1.0, vKolor.a * (1.0 + 0.35 * s));
  vBlask = mix(aCechyA.x, aCechyB.x, e);
  gl_PointSize = mix(pa.z, pb.z, e) * uDpr * (1.0 + 0.5 * s);
  vec2 ndc = (p / uEkran) * 2.0 - 1.0;
  gl_Position = vec4(ndc.x, -ndc.y, 0.0, 1.0);
}`;

const FRAGMENTY = `#version 300 es
precision highp float;
in vec4 vKolor;
in float vBlask;
out vec4 wynik;
void main() {
  vec2 q = gl_PointCoord * 2.0 - 1.0;
  float r2 = dot(q, q);
  if (r2 > 1.0) discard;
  float ostra = 1.0 - smoothstep(0.55, 1.0, r2);
  float miekka = exp(-r2 * 3.2);
  float m = mix(ostra, miekka, vBlask);
  float a = vKolor.a * m;
  // alfa wstępnie pomnożona i poprawna (rgb ≤ alfa): przeglądarka składa płótno z poprawną
  // alfą przewidywalnie; „blask” daje tylko miękką krawędź
  wynik = vec4(vKolor.rgb * a, a);
}`;

const ATRYBUTY = [
  ["aTorA", "tor", "A"],
  ["aRuchA", "ruch", "A"],
  ["aKolorA", "kolor", "A"],
  ["aCechyA", "cechy", "A"],
  ["aTorB", "tor", "B"],
  ["aRuchB", "ruch", "B"],
  ["aKolorB", "kolor", "B"],
  ["aCechyB", "cechy", "B"],
] as const;

export type Klatka = {
  czas: number;
  postep: number;
  chmura: [number, number];
  promien: number;
  przewiniecie: number;
  panelA: number;
  panelB: number;
  spokoj: number;
  /** Krycie cząstek tła (1 = pełne; Panorama przygasza je przy przewijaniu w dół). */
  tlo?: number;
  /** Przesunięcie cząstek tła w górę przy przewijaniu (px; paralaksa, 0 = bez). */
  paralaksa?: number;
  /** Wiatr w locie (0 = lot przez wspólną chmurę, 1 = rozwianie na wszystkie strony). */
  wiatr?: number;
};

export type Silnik = {
  n: number;
  ustawA(k: Ksztalt): void;
  ustawB(k: Ksztalt): void;
  rozmiar(szer: number, wys: number, dpr: number): void;
  rysuj(k: Klatka): void;
  zniszcz(): void;
};

function shader(gl: WebGL2RenderingContext, typ: number, zrodlo: string): WebGLShader {
  const s = gl.createShader(typ);
  if (!s) throw new Error("WebGL: brak shadera");
  gl.shaderSource(s, zrodlo);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    throw new Error(`WebGL: ${gl.getShaderInfoLog(s) ?? "błąd kompilacji"}`);
  }
  return s;
}

/** Tworzy silnik albo zwraca `null`, gdy WebGL2 jest niedostępny (wtedy widok bez cząstek). */
export function utworzSilnik(plotno: HTMLCanvasElement, n: number, ziarno: number): Silnik | null {
  const gl = plotno.getContext("webgl2", {
    alpha: true,
    premultipliedAlpha: true,
    antialias: false,
    preserveDrawingBuffer: false,
    powerPreference: "high-performance",
    // Firefox przy WebGL liczonym na procesorze zwraca wtedy null (tryb bez WebGL); w CI
    // Firefox z cząstkami na procesorze ulegał awarii strony Laboratorium (G12). Nazwy
    // renderera niżej nie zawsze zdradzają renderer programowy (Firefox ją ogólnikuje)
    failIfMajorPerformanceCaveat: true,
  });
  if (!gl) return null;
  // renderer programowy (bez GPU): tryb bez WebGL zamiast cząstek na procesorze (lib/kino/gpu.ts)
  if (rendererProgramowy(nazwaRenderera(gl))) {
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return null;
  }
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl, gl.VERTEX_SHADER, WIERZCHOLKI));
  gl.attachShader(program, shader(gl, gl.FRAGMENT_SHADER, FRAGMENTY));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    throw new Error(`WebGL: ${gl.getProgramInfoLog(program) ?? "błąd łączenia"}`);
  }
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);

  const bufory = new Map<string, WebGLBuffer>();
  for (const [nazwa] of ATRYBUTY) {
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, n * POLA * 4, gl.DYNAMIC_DRAW);
    const loc = gl.getAttribLocation(program, nazwa);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, POLA, gl.FLOAT, false, 0, 0);
    bufory.set(nazwa, b);
  }
  // losowe liczby cząstki: stałe przez całe życie silnika (ten sam rozrzut w każdym przejściu)
  const los = new Float32Array(n * POLA);
  let a = ziarno >>> 0;
  for (let i = 0; i < los.length; i++) {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    los[i] = ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  const bLos = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, bLos);
  gl.bufferData(gl.ARRAY_BUFFER, los, gl.STATIC_DRAW);
  const locLos = gl.getAttribLocation(program, "aLos");
  gl.enableVertexAttribArray(locLos);
  gl.vertexAttribPointer(locLos, POLA, gl.FLOAT, false, 0, 0);

  const u = (nazwa: string) => gl.getUniformLocation(program, nazwa);
  const U = {
    ekran: u("uEkran"),
    czas: u("uCzas"),
    postep: u("uPostep"),
    chmura: u("uChmura"),
    promien: u("uPromien"),
    przewiniecie: u("uPrzewiniecie"),
    panelA: u("uPanelA"),
    panelB: u("uPanelB"),
    tlo: u("uTlo"),
    dpr: u("uDpr"),
    spokoj: u("uSpokoj"),
    paralaksa: u("uParalaksa"),
    wiatr: u("uWiatr"),
  };
  let szer = 1;
  let wys = 1;
  let dpr = 1;

  const wgraj = (k: Ksztalt, strona: "A" | "B") => {
    if (k.n !== n) throw new Error(`kształt ma ${k.n} cząstek, silnik ${n}`);
    for (const [nazwa, pole, s] of ATRYBUTY) {
      if (s !== strona) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, bufory.get(nazwa) as WebGLBuffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, k[pole]);
    }
  };

  return {
    n,
    ustawA: (k) => wgraj(k, "A"),
    ustawB: (k) => wgraj(k, "B"),
    rozmiar(s, w, d) {
      szer = s;
      wys = w;
      dpr = d;
      plotno.width = Math.round(s * d);
      plotno.height = Math.round(w * d);
      gl.viewport(0, 0, plotno.width, plotno.height);
    },
    rysuj(k) {
      // biome-ignore lint/correctness/useHookAtTopLevel: to metoda WebGL2RenderingContext, nie hook Reacta (Biome w CI rozpoznaje ją po przedrostku „use”)
      gl.useProgram(program);
      gl.bindVertexArray(vao);
      gl.uniform2f(U.ekran, szer, wys);
      gl.uniform1f(U.czas, k.czas);
      gl.uniform1f(U.postep, k.postep);
      gl.uniform2f(U.chmura, k.chmura[0], k.chmura[1]);
      gl.uniform1f(U.promien, k.promien);
      gl.uniform1f(U.przewiniecie, k.przewiniecie);
      gl.uniform1f(U.panelA, k.panelA);
      gl.uniform1f(U.panelB, k.panelB);
      gl.uniform1f(U.dpr, dpr);
      gl.uniform1f(U.spokoj, k.spokoj);
      gl.uniform1f(U.tlo, k.tlo ?? 1);
      gl.uniform1f(U.paralaksa, k.paralaksa ?? 0);
      gl.uniform1f(U.wiatr, k.wiatr ?? 0);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.drawArrays(gl.POINTS, 0, n);
    },
    zniszcz() {
      // bez gubienia kontekstu: to samo płótno może dostać nowy silnik (React w trybie
      // deweloperskim uruchamia efekt dwa razy)
      for (const b of bufory.values()) gl.deleteBuffer(b);
      gl.deleteBuffer(bLos);
      gl.deleteVertexArray(vao);
      gl.deleteProgram(program);
    },
  };
}
