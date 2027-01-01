import { nazwaRenderera, rendererProgramowy } from "./gpu";
import { fragment, geometria, vertex } from "./parkiet";
import { pokoje } from "./pokoje";

// Ten sam model przestrzenny dla planu, przelotu i okna aktualnego działu.
// Na pojedynczej stronie budujemy geometrię tylko jej pokoju.
export function renderer(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext("webgl2", {
    antialias: true,
    alpha: true,
    powerPreference: "low-power",
  });
  if (!gl) return;
  const program = gl.createProgram();
  for (const [typ, kod] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const shader = gl.createShader(typ);
    if (!shader) continue;
    gl.shaderSource(shader, kod);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return;
  }
  // biome-ignore lint/correctness/useHookAtTopLevel: metoda WebGL
  gl.useProgram(program);
  const rzut = gl.getUniformLocation(program, "rzut"),
    czas = gl.getUniformLocation(program, "u"),
    barwa = gl.getUniformLocation(program, "pigment");
  const parametry = gl.getUniformLocation(program, "v");
  gl.enable(gl.DEPTH_TEST);
  const kolory = pokoje.map(([, , hex]) =>
    [1, 3, 5].map((n) => Number.parseInt(hex.slice(n, n + 2), 16) / 255),
  );
  const modele = new Map<number, ReturnType<typeof geometria> & { vao: WebGLVertexArrayObject }>();
  return {
    programowy: rendererProgramowy(nazwaRenderera(gl)),
    draw(
      w: number,
      h: number,
      t: number,
      tilt: number,
      mouse: number,
      rooms: number[][],
      panorama = false,
      pion = 0,
      blask = 0,
    ) {
      const dpr = Math.min(devicePixelRatio, 2, 1660 / w, 1150 / h);
      const width = Math.round(w * dpr),
        height = Math.round(h * dpr);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      gl.viewport(0, 0, width, height);
      if (panorama) {
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      } else gl.disable(gl.BLEND);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const rozstaw = Math.min(1.46, Math.max(1, (w / h) * 0.56));
      gl.uniform4f(
        parametry,
        panorama ? blask : matchMedia("(max-width:650px)").matches ? 2 : 4,
        panorama ? rozstaw : 0,
        0,
        -1,
      );
      gl.uniform4f(czas, t, mouse, pion, tilt);
      for (const [i = 0, x = 0, y = 0, s = 0] of rooms) {
        if (x + s * 0.5 < 0 || y + s * 0.4 < 0 || x - s * 0.5 > w || y - s * 0.4 > h) continue;
        let model = modele.get(i);
        if (!model) {
          const vao = gl.createVertexArray();
          gl.bindVertexArray(vao);
          model = { vao, ...geometria(gl, i) };
          modele.set(i, model);
        }
        gl.bindVertexArray(model.vao);
        const k = panorama ? s : s / (8.66 + 0.24 * tilt);
        gl.uniform4f(
          rzut,
          (x * 2) / w - 1,
          1 - (y * 2) / h - ((panorama ? 0 : 0.52) * k) / h,
          (k * 2) / w,
          (k * 2) / h,
        );
        gl.uniform3fv(barwa, kolory[i] ?? [1, 1, 1]);
        gl.drawArrays(gl.TRIANGLES, 0, model.liczba);
        if (panorama) {
          gl.uniform4f(parametry, 0, rozstaw, i, dpr * Math.min(1.2, Math.max(0.43, k / 106)));
          gl.depthMask(false);
          gl.blendFunc(gl.ONE, gl.ONE);
          gl.drawArrays(gl.POINTS, 0, 1800);
          gl.depthMask(true);
          gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
        }
      }
    },
    destroy() {
      for (const m of modele.values()) {
        gl.deleteVertexArray(m.vao);
        gl.deleteBuffer(m.bufor);
      }
      gl.deleteProgram(program);
    },
  };
}
