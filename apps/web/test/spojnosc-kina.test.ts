import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { miejsceSciezki, trasaKina } from "@/lib/kino/trasy";

// Kontrola spójności frontendu (docs/frontend-kinowy/spojnosc.md, bramka G12p3,
// web-kino-spojnosc): każda strona panelu jest zakładką sceny, zgłasza się scenie i używa jej
// elementów (tytuł, panele), jest w nawigacji sceny, a scena zna jej adres (przejście
// cząstkowe). Nowa strona dodana w innej rozmowie bez zakładki w scenie kładzie ten test.

const APP = path.resolve(__dirname, "..", "app");
const ID = "2aa59170-4043-1bce-2e3f-7dec46717990";

function strony(katalog: string): string[] {
  return readdirSync(katalog, { recursive: true, encoding: "utf8" })
    .filter((p) => p === "page.tsx" || p.endsWith(`${path.sep}page.tsx`))
    .map((p) => path.dirname(p).split(path.sep).join("/"))
    .map((p) => (p === "." ? "" : p));
}

/** Strony panelu (bez tras API), np. "", "aktywa/[id]", "konto". */
const panel = strony(APP).filter((p) => !p.startsWith("api"));
const adres = (p: string) => `/${p.replace("[id]", ID)}`.replace(/\/$/, "") || "/";

describe("spójność frontendu: każda strona panelu jest zakładką sceny", () => {
  it("lista stron nie jest pusta (test widzi katalog app)", () => {
    expect(panel).toContain("");
    expect(panel.length).toBeGreaterThanOrEqual(6);
  });

  it("strony sceny nie wróciły pod /kino (ADR-0010: jedna scena pod adresami głównymi)", () => {
    expect(panel.filter((p) => p.startsWith("kino"))).toEqual([]);
  });

  it.each(panel)("link do „/%s” prowadzi do zakładki sceny", (p) => {
    const cel = trasaKina(adres(p), "https://goatcash.app/");
    expect(cel, "lib/kino/trasy.ts: trasaKina nie zna tej strony").toBe(adres(p));
    expect(miejsceSciezki(cel ?? ""), "lib/kino/trasy.ts: miejsceSciezki").not.toBeNull();
  });
});

describe("spójność frontendu: zakładka używa elementów sceny", () => {
  const scena = readFileSync(path.join(__dirname, "..", "components", "kino", "Scena.tsx"), "utf8");
  const uklad = readFileSync(path.join(APP, "layout.tsx"), "utf8");

  it("główny układ owija każdą stronę sceną", () => {
    expect(uklad).toContain("<Scena");
    expect(uklad).toContain('import "./kino.css"');
  });

  it.each(panel)("app/%s/page.tsx: zgłoszenie sceny, tytuł sceny, panele", (p) => {
    const kod = readFileSync(path.join(APP, p, "page.tsx"), "utf8");
    expect(kod, "zgłoszenie miejsca: <MiejsceSceny …/>").toContain("<MiejsceSceny");
    expect(kod, "tytuł zakładki: kino-kicker").toContain("kino-kicker");
    expect(kod, "tytuł zakładki: kino-h1").toContain("kino-h1");
    expect(kod, "treść w panelach sceny (data-kino-panel)").toContain("data-kino-panel");
  });

  it.each(panel.filter((p) => !p.includes("[")))("zakładka „/%s” jest w nawigacji sceny", (p) => {
    const href = `"${adres(p)}"`;
    expect(scena, `components/kino/Scena.tsx: brak odnośnika ${href}`).toContain(`href=${href}`);
  });
});

/** Animacje komponentów poza sceną: wyjątki od zasady 8 zapisane w `spojnosc.md` (audyt
 * końcowy 09.12.2026, F4). Ruch sceny żyje w `kino.css`. */
const ANIMACJE_KOMPONENTOW = ["lina-wejscie", "rzut", "szkielet"];

describe("spójność frontendu: ruch należy do sceny (zasada 8)", () => {
  it("animacje CSS poza kino.css tylko z listy wyjątków w spojnosc.md", () => {
    const style = readdirSync(APP).filter((p) => p.endsWith(".css") && p !== "kino.css");
    const animacje = style
      .flatMap((p) => [
        ...readFileSync(path.join(APP, p), "utf8").matchAll(/@keyframes\s+([\w-]+)/g),
      ])
      .map((m) => m[1])
      .sort();
    expect(animacje, "nowa animacja komponentu: wpis wyjątku w spojnosc.md, zasada 8").toEqual(
      ANIMACJE_KOMPONENTOW,
    );
    const zasady = readFileSync(
      path.join(__dirname, "..", "..", "..", "docs", "frontend-kinowy", "spojnosc.md"),
      "utf8",
    );
    for (const a of ANIMACJE_KOMPONENTOW) expect(zasady).toContain(`\`${a}\``);
  });
});

describe("spójność frontendu: orbita pod intro (decyzja właściciela 28.12.2026, opcja a)", () => {
  it("krycie orbity przed skryptem (kino.css) równa się temu, które ustawia scena", () => {
    const css = readFileSync(path.join(APP, "kino.css"), "utf8");
    const scena = readFileSync(
      path.join(__dirname, "..", "components", "kino", "Scena.tsx"),
      "utf8",
    );
    const zCss = css.match(
      /\.kino:has\(\.kino-intro\) \.kino-start \{[^}]*--krycie-orbity:\s*([\d.]+)/,
    );
    const zeSceny = scena.match(/const ORBITA_POD_INTRO = ([\d.]+);/);
    expect(zCss?.[1], "kino.css: --krycie-orbity pod intro").toBeDefined();
    expect(zeSceny?.[1], "Scena.tsx: ORBITA_POD_INTRO").toBeDefined();
    expect(Number(zCss?.[1])).toBe(Number(zeSceny?.[1]));
    expect(Number(zeSceny?.[1]), "orbita ma świecić pod intro").toBeGreaterThan(0);
  });
});
