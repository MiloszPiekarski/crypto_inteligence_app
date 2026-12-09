import { describe, expect, it } from "vitest";
import { poprawnaStrefa } from "@/lib/strefa";

// Ciasteczko `strefa` ustawia przeglądarka, więc jego wartość jest niezaufana: do formatu
// trafia tylko strefa IANA znana środowisku, wszystko inne to UTC.
describe("poprawnaStrefa", () => {
  it("przepuszcza strefy IANA", () => {
    expect(poprawnaStrefa("Europe/Warsaw")).toBe("Europe/Warsaw");
    expect(poprawnaStrefa("America/New_York")).toBe("America/New_York");
    expect(poprawnaStrefa("UTC")).toBe("UTC");
  });
  it("jest stała po drugim przejściu (bez tego klient odświeżałby widok w kółko)", () => {
    // środowisko może zamienić alias na nazwę kanoniczną (Buenos_Aires); ważne, że klient
    // i serwer dostają tę samą nazwę
    for (const s of ["America/Argentina/Buenos_Aires", "Asia/Calcutta", "Europe/Kiev", "UTC"]) {
      const raz = poprawnaStrefa(s);
      expect(poprawnaStrefa(raz)).toBe(raz);
    }
  });
  it("odrzuca brak, śmieci, zbyt długie i nieznane wartości", () => {
    for (const zla of [
      undefined,
      "",
      "Mars/Olympus",
      "Europe/Warsaw; Secure",
      "<script>",
      "../../etc/passwd",
      `Europe/${"a".repeat(80)}`,
    ]) {
      expect(poprawnaStrefa(zla)).toBe("UTC");
    }
  });
});
