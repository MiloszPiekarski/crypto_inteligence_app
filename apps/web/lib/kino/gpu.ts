/** Renderery WebGL liczone na procesorze (bez karty graficznej): SwiftShader (Chrome bez GPU
 * albo z GPU na czarnej liście), llvmpipe i softpipe (Mesa), Microsoft Basic Render Driver.
 * Na nich cząstki sceny blokują wątek główny na sekundy (pomiar Lighthouse, G12: Przegląd
 * rynku 64 pkt na komputerze, 93–94 bez WebGL), więc scena przechodzi w tryb bez WebGL
 * (CSS, SVG, ECharts; `e2e/kino-bez-webgl.spec.ts`). E12-10, E12-12. */
const PROGRAMOWE = /swiftshader|llvmpipe|softpipe|software|basic render driver/i;

export function rendererProgramowy(nazwa: string | null | undefined): boolean {
  return !!nazwa && PROGRAMOWE.test(nazwa);
}

/** Nazwa renderera z rozszerzenia `WEBGL_debug_renderer_info` (gdy przeglądarka je ukrywa,
 * np. Firefox z ochroną przed odciskiem palca, ogólna `RENDERER`). */
export function nazwaRenderera(gl: WebGL2RenderingContext): string {
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const nazwa = info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  return typeof nazwa === "string" ? nazwa : "";
}
