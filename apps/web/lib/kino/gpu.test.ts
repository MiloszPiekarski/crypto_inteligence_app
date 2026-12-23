import { describe, expect, it } from "vitest";
import { rendererProgramowy } from "./gpu";

describe("rendererProgramowy (E12-10)", () => {
  it.each([
    "Google SwiftShader",
    "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)",
    "llvmpipe (LLVM 15.0.7, 256 bits)",
    "softpipe",
    "Microsoft Basic Render Driver",
    "Software Rasterizer",
  ])("programowy: %s", (nazwa) => expect(rendererProgramowy(nazwa)).toBe(true));

  it.each([
    "ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)",
    "Adreno (TM) 619",
    "Mali-G52 MC2",
    "Apple GPU",
    "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    "WebKit WebGL",
    "",
    null,
    undefined,
  ])("sprzętowy albo nieznany: %s", (nazwa) => expect(rendererProgramowy(nazwa)).toBe(false));
});
