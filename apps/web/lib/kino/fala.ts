/**
 * Falowanie grani (poprawki interfejsu 10.12.2026, pkt 2): fotografia grani rysowana w WebGL2
 * z łagodnym, pionowym przesunięciem pikseli o kilka px, wędrującym wzdłuż grzbietu z okresem
 * kilku sekund. Płótno leży w warstwie tła strony głównej i Przeglądu rynku, dokładnie na tym
 * samym kadrze co tło CSS (`background-size: cover`, kadr zsunięty o `przesuniecie` wysokości
 * ekranu, jak w kino.css), więc bez płótna (brak WebGL2, telefon, ograniczony ruch) zostaje
 * ten sam, nieruchomy obraz z CSS.
 *
 * Fala jest funkcją czasu `t` (jak cała scena): w trybie nagrania i przy zatrzymanym ruchu
 * obraz się nie zmienia.
 */

const WIERZCHOLKI = `#version 300 es
in vec2 aPoz;
void main() { gl_Position = vec4(aPoz, 0.0, 1.0); }`;

const FRAGMENTY = `#version 300 es
precision highp float;
uniform sampler2D uObraz;
uniform vec2 uPlotno;     // rozmiar płótna w px CSS
uniform vec2 uObrazPx;    // rozmiar obrazu po przeskalowaniu (cover), px CSS
uniform vec2 uStart;      // lewy górny róg obrazu na płótnie, px CSS
uniform float uDpr;
uniform float uCzas;
uniform float uAmplituda; // px CSS
out vec4 wynik;
void main() {
  vec2 px = vec2(gl_FragCoord.x, uPlotno.y * uDpr - gl_FragCoord.y) / uDpr;
  vec2 uv = (px - uStart) / uObrazPx;
  // grzbiet w górnej części kadru: tam fala najsilniejsza, niżej (doliny) słabnie
  float maska = smoothstep(0.02, 0.12, uv.y) * (1.0 - 0.75 * smoothstep(0.3, 0.75, uv.y));
  float fala = sin(px.x / 160.0 + uCzas * 0.9) * 0.65 + sin(px.x / 71.0 - uCzas * 1.3) * 0.35;
  uv.y -= fala * maska * uAmplituda / uObrazPx.y;
  if (uv.y < 0.0 || uv.y > 1.0 || uv.x < 0.0 || uv.x > 1.0) {
    wynik = vec4(0.0, 0.0, 0.0, 1.0);
    return;
  }
  wynik = vec4(texture(uObraz, uv).rgb, 1.0);
}`;

/** Kadr tła: plik i zsunięcie kadru w dół (ułamek wysokości ekranu), jak w kino.css. */
export type KadrFali = { adres: string; przesuniecie: number };

export type Fala = {
  /** Rysuje klatkę; `aktywna` = warstwa widoczna (poza nią bez rysowania). */
  rysuj(czas: number, aktywna: boolean): void;
  rozmiar(): void;
  zniszcz(): void;
};

/** Amplituda fali w px CSS (kilka px: grań „oddycha”, nie faluje jak woda). */
export const AMPLITUDA_FALI = 3;

function shader(gl: WebGL2RenderingContext, typ: number, zrodlo: string): WebGLShader {
  const s = gl.createShader(typ);
  if (!s) throw new Error("WebGL: brak shadera");
  gl.shaderSource(s, zrodlo);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
    throw new Error(`WebGL: ${gl.getShaderInfoLog(s) ?? "błąd kompilacji"}`);
  return s;
}

/**
 * Płótno fali w elemencie tła. Zwraca `null`, gdy WebGL2 jest niedostępny (zostaje tło CSS).
 * `kadr()` wybiera kadr przy każdej zmianie rozmiaru (telefon w pionie ma pionowy kadr).
 */
export function utworzFale(plotno: HTMLCanvasElement, kadr: () => KadrFali): Fala | null {
  const gl = plotno.getContext("webgl2", {
    alpha: false,
    antialias: false,
    premultipliedAlpha: false,
    preserveDrawingBuffer: false,
  });
  if (!gl) return null;
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl, gl.VERTEX_SHADER, WIERZCHOLKI));
  gl.attachShader(program, shader(gl, gl.FRAGMENT_SHADER, FRAGMENTY));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS))
    throw new Error(`WebGL: ${gl.getProgramInfoLog(program) ?? "błąd łączenia"}`);
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const bufor = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, bufor);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(program, "aPoz");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const tekstura = gl.createTexture();
  const u = (n: string) => gl.getUniformLocation(program, n);
  const U = {
    plotno: u("uPlotno"),
    obrazPx: u("uObrazPx"),
    start: u("uStart"),
    dpr: u("uDpr"),
    czas: u("uCzas"),
    amplituda: u("uAmplituda"),
  };

  let obraz: { adres: string; szer: number; wys: number } | null = null;
  let wczytywany = "";
  let szer = 1;
  let wys = 1;
  // gęstość pikseli niższa niż płótna cząstek: obraz tła i tak jest miękki (mgła, poświata)
  const dpr = Math.min(1.5, window.devicePixelRatio || 1);
  let zyje = true;

  const wczytaj = (adres: string) => {
    if (wczytywany === adres) return;
    wczytywany = adres;
    const img = new Image();
    img.decoding = "async";
    img.src = adres;
    img
      .decode()
      .then(() => {
        if (!zyje || wczytywany !== adres) return;
        gl.bindTexture(gl.TEXTURE_2D, tekstura);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        obraz = { adres, szer: img.naturalWidth, wys: img.naturalHeight };
      })
      .catch(() => {
        // bez obrazu płótno nie rysuje; zostaje tło CSS
        if (wczytywany === adres) wczytywany = "";
      });
  };

  const fala: Fala = {
    rozmiar() {
      szer = plotno.clientWidth || 1;
      wys = plotno.clientHeight || 1;
      plotno.width = Math.round(szer * dpr);
      plotno.height = Math.round(wys * dpr);
      gl.viewport(0, 0, plotno.width, plotno.height);
      wczytaj(kadr().adres);
    },
    rysuj(czas, aktywna) {
      const o = obraz;
      // płótno widoczne dopiero z obrazem: wcześniej (i poza warstwą) widać tło CSS
      plotno.style.visibility = aktywna && o && o.adres === wczytywany ? "visible" : "hidden";
      if (!aktywna || !o || o.adres !== wczytywany) return;
      // background-size: cover względem elementu; kadr zsunięty o ułamek wysokości ekranu
      const skala = Math.max(szer / o.szer, wys / o.wys);
      const w = o.szer * skala;
      const h = o.wys * skala;
      // biome-ignore lint/correctness/useHookAtTopLevel: metoda WebGL2RenderingContext, nie hook Reacta
      gl.useProgram(program);
      gl.bindVertexArray(vao);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, tekstura);
      gl.uniform2f(U.plotno, szer, wys);
      gl.uniform2f(U.obrazPx, w, h);
      gl.uniform2f(U.start, (szer - w) / 2, kadr().przesuniecie * window.innerHeight);
      gl.uniform1f(U.dpr, dpr);
      gl.uniform1f(U.czas, czas);
      gl.uniform1f(U.amplituda, AMPLITUDA_FALI);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    zniszcz() {
      zyje = false;
      gl.deleteTexture(tekstura);
      gl.deleteBuffer(bufor);
      gl.deleteVertexArray(vao);
      gl.deleteProgram(program);
    },
  };
  fala.rozmiar();
  return fala;
}
