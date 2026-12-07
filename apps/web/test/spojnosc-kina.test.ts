import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { miejsceSciezki, trasaKina } from "@/lib/kino/trasy";

// Kontrola spójności frontendu (docs/frontend-kinowy/spojnosc.md): każda strona panelu ma
// zakładkę w scenie, zakładka zgłasza się scenie i używa jej elementów (tytuł, panele), jest
// w nawigacji sceny, a link do starego adresu prowadzi do niej. Nowa strona dodana w innej
// rozmowie bez odpowiednika w scenie kładzie ten test.

const APP = path.resolve(__dirname, "..", "app");
const KINO = path.join(APP, "kino");
const ID = "2aa59170-4043-1bce-2e3f-7dec46717990";

function strony(katalog: string): string[] {
  return readdirSync(katalog, { recursive: true, encoding: "utf8" })
    .filter((p) => p === "page.tsx" || p.endsWith(`${path.sep}page.tsx`))
    .map((p) => path.dirname(p).split(path.sep).join("/"))
    .map((p) => (p === "." ? "" : p));
}

/** Strony dotychczasowego panelu (bez kina i bez tras API), np. "", "aktywa/[id]", "konto". */
const panel = strony(APP).filter((p) => !p.startsWith("kino") && !p.startsWith("api"));
/** Zakładki sceny względem app/kino. */
const kino = strony(KINO);
const adres = (p: string) => `/${p.replace("[id]", ID)}`.replace(/\/$/, "") || "/";

describe("spójność frontendu: każda strona panelu jest zakładką sceny", () => {
  it("lista stron nie jest pusta (test widzi katalog app)", () => {
    expect(panel).toContain("");
    expect(panel.length).toBeGreaterThanOrEqual(6);
  });

  it.each(panel)("strona „/%s” ma zakładkę w app/kino", (p) => {
    expect(kino, `brak app/kino/${p}/page.tsx: nowa strona bez zakładki w scenie`).toContain(p);
  });

  it.each(panel)("link do „/%s” prowadzi do zakładki sceny", (p) => {
    const cel = trasaKina(adres(p), "https://goatcash.app/kino");
    expect(cel, "lib/kino/trasy.ts: trasaKina nie zna tej strony").toBe(
      p === "" ? "/kino" : `/kino${adres(p)}`,
    );
    expect(miejsceSciezki(cel ?? "")).not.toBeNull();
  });
});

describe("spójność frontendu: zakładka używa elementów sceny", () => {
  const scena = readFileSync(path.join(__dirname, "..", "components", "kino", "Scena.tsx"), "utf8");

  it.each(kino)("app/kino/%s/page.tsx: zgłoszenie sceny, tytuł sceny, panele", (p) => {
    const kod = readFileSync(path.join(KINO, p, "page.tsx"), "utf8");
    expect(kod, "zgłoszenie miejsca: <MiejsceSceny …/>").toContain("<MiejsceSceny");
    expect(kod, "tytuł zakładki: kino-kicker").toContain("kino-kicker");
    expect(kod, "tytuł zakładki: kino-h1").toContain("kino-h1");
    expect(kod, "treść w panelach sceny (data-kino-panel)").toContain("data-kino-panel");
  });

  it.each(kino.filter((p) => !p.includes("[")))(
    "zakładka „/kino/%s” jest w nawigacji sceny",
    (p) => {
      const href = p === "" ? '"/kino"' : `"/kino/${p}"`;
      expect(scena, `components/kino/Scena.tsx: brak odnośnika ${href}`).toContain(`href=${href}`);
    },
  );
});
