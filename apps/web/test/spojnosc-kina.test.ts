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

// E12-6: tryb jasny. Arkusz `app/jasny.css` powstaje z arkuszy sceny generatorem
// `scripts/motyw-jasny.mjs`; ciemny motyw zostaje nietknięty (każda reguła trybu jasnego działa
// tylko pod `:root[data-motyw="jasny"]`), a każdy kolor z arkuszy sceny ma wariant jasny albo
// jest wspólny (element na obrazie sali, który w obu trybach zostaje ciemny).
type Wezel = { sel?: string; decl?: { wl: string; wart: string }[]; at?: string; dzieci?: Wezel[] };
type Generator = {
  ARKUSZE: string[];
  WYJSCIE: string;
  RECZNE: string;
  KATALOG_PAKIETU: string;
  MODUL_ADRESU: string;
  pakiet: () => { nazwa: string; tresc: string; adres: string; modul: string };
  bezZakresu: (sel: string, korzen: string, granica?: string) => string;
  specyficznosc: (sel: string) => number[];
  PRZEDROSTEK: string;
  KOLOR: RegExp;
  MASKA: RegExp;
  WLASCIWOSC_KOLORU: RegExp;
  ZAKRES: string;
  parsuj: (css: string) => Wezel[];
  podziel: (tekst: string, znak: string) => string[];
  generuj: () => string;
  czyWspolna: (sel: string) => boolean;
  czytajKolor: (k: string) => [number, number, number, number] | null;
  mapuj: (c: [number, number, number, number], rola: string) => string;
};

const WEB = path.resolve(__dirname, "..");
const wczytajGenerator = async (): Promise<Generator> =>
  import(path.join(WEB, "scripts", "motyw-jasny.mjs"));

function reguly(
  wezly: Wezel[],
  at: string[] = [],
): { sel: string; decl: Wezel["decl"]; at: string[] }[] {
  return wezly.flatMap((w) =>
    w.dzieci ? reguly(w.dzieci, [...at, w.at ?? ""]) : [{ sel: w.sel ?? "", decl: w.decl, at }],
  );
}

/** Luminancja względna WCAG 2.x (jak scripts/design_tokens.py). */
function luminancja([r, g, b]: number[]): number {
  const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const [R, G, B] = [r, g, b].map((v) => lin((v ?? 0) / 255));
  return 0.2126 * (R ?? 0) + 0.7152 * (G ?? 0) + 0.0722 * (B ?? 0);
}
const kontrast = (a: number[], b: number[]) => {
  const [x, y] = [luminancja(a), luminancja(b)].sort((p, q) => q - p);
  return ((x ?? 0) + 0.05) / ((y ?? 0) + 0.05);
};

describe("spójność frontendu: tryb jasny (E12-6)", () => {
  it("app/jasny.css jest aktualny względem arkuszy sceny i tokenów (node scripts/motyw-jasny.mjs)", async () => {
    const g = await wczytajGenerator();
    expect(readFileSync(g.WYJSCIE, "utf8")).toBe(g.generuj());
  });

  it("pakiet trybu jasnego (public/style) i jego adres są aktualne, jeden plik ze skrótem", async () => {
    const g = await wczytajGenerator();
    const p = g.pakiet();
    expect(readdirSync(g.KATALOG_PAKIETU)).toEqual([p.nazwa]);
    expect(readFileSync(path.join(g.KATALOG_PAKIETU, p.nazwa), "utf8")).toBe(p.tresc);
    expect(readFileSync(g.MODUL_ADRESU, "utf8")).toBe(p.modul);
    // zwarcie bezpieczne: napisy w arkuszach jasnych bez tabulatorów, nowych linii i podwójnych
    // odstępów (`splaszcz` zwija odstępy w selektorach i wartościach do jednej spacji)
    for (const plik of [g.WYJSCIE, g.RECZNE]) {
      const napisy = readFileSync(plik, "utf8").match(/"[^"\n]*"/g) ?? [];
      expect(
        napisy.filter((n) => /[\t\n]|\s\s/.test(n)),
        plik,
      ).toEqual([]);
    }
    // pakiet bez @scope (koszt przeliczania stylów), z tą samą liczbą reguł i deklaracji
    expect(p.tresc).not.toContain("@scope");
    const liczba = (css: string) => {
      const r = reguly(g.parsuj(css));
      return [r.length, r.reduce((n, x) => n + (x.decl?.length ?? 0), 0)];
    };
    const [r1, d1] = liczba(readFileSync(g.WYJSCIE, "utf8"));
    const [r2, d2] = liczba(readFileSync(g.RECZNE, "utf8"));
    expect(liczba(p.tresc)).toEqual([(r1 ?? 0) + (r2 ?? 0), (d1 ?? 0) + (d2 ?? 0)]);
  });

  it("pakiet bez @scope: ta sama specyficzność, korzeń trybu jasnego i granica wysp", async () => {
    const g = await wczytajGenerator();
    const R = g.PRZEDROSTEK;
    const W = ".kino-start__hero, .sala, .kino-etykiety, #plan-biura";
    const granica =
      ":where(:not(.kino-start__hero,.sala,.kino-etykiety,#plan-biura,.kino-start__hero *,.sala *,.kino-etykiety *,#plan-biura *))";
    expect(g.bezZakresu(".kino .x", R, W)).toBe(`:where(${R}) .kino .x${granica}`);
    expect(g.bezZakresu(".a:hover::before", R, W)).toBe(`:where(${R}) .a:hover${granica}::before`);
    expect(g.bezZakresu(".plan-siatka:before", R, W)).toBe(
      `:where(${R}) .plan-siatka${granica}:before`,
    );
    expect(g.bezZakresu(":where(:scope) body", R, undefined)).toBe(`:where(${R}) body`);
    expect(g.bezZakresu(":scope", R, undefined)).toBe(':root:where([data-motyw="jasny"])');
    // specyficzność każdej reguły pakietu = specyficzność reguły w @scope (korzeń i granica
    // w @scope jej nie zmieniają; `:scope` liczy się jak pseudoklasa)
    const rozne: string[] = [];
    for (const plik of [g.WYJSCIE, g.RECZNE]) {
      const zbierz = (wezly: Wezel[], zakres: string | null, granicaW?: string) => {
        for (const w of wezly) {
          if (w.dzieci) {
            const m = w.at?.match(/^@scope\s*\((.*?)\)(?:\s*to\s*\((.*)\))?$/s);
            zbierz(w.dzieci, m ? (m[1] ?? "") : zakres, m ? m[2] : granicaW);
            continue;
          }
          if (!zakres) continue;
          for (const s of g.podziel(w.sel ?? "", ",")) {
            const [a, b] = [g.specyficznosc(s), g.specyficznosc(g.bezZakresu(s, zakres, granicaW))];
            if (String(a) !== String(b)) rozne.push(`${s}: ${a} ≠ ${b}`);
          }
        }
      };
      zbierz(g.parsuj(readFileSync(plik, "utf8")), null);
    }
    expect(rozne).toEqual([]);
  });

  it("układ wczytuje arkusz jasny tylko w trybie jasnym, po arkuszach sceny", async () => {
    const g = await wczytajGenerator();
    const uklad = readFileSync(path.join(APP, "layout.tsx"), "utf8");
    const pozycje = g.ARKUSZE.map((p) => uklad.indexOf(`import "./${p}"`));
    expect(pozycje.every((p) => p >= 0)).toBe(true);
    expect(pozycje).toEqual([...pozycje].sort((a, b) => a - b));
    // arkusz jasny nie jest importowany (trafiłby do CSS każdej strony, także w ciemnym)
    for (const p of ["jasny.css", "jasny-reczne.css"]) expect(uklad).not.toContain(`"./${p}"`);
    expect(uklad).toMatch(
      /motyw === "jasny" \? \(\s*<link rel="stylesheet" href=\{ARKUSZ_JASNY\} precedence="motyw-jasny" \/>/,
    );
    // arkusze ciemne (i tokeny) bez reguł trybu jasnego: ciemny nie pobiera ani bajta jasnego
    for (const p of [...g.ARKUSZE, "tokens.css"])
      expect(readFileSync(path.join(APP, p), "utf8"), p).not.toContain("data-motyw");
    // każdy arkusz z app/ (poza tokenami, importowanymi przez globals.css) jest w generatorze
    const arkusze = readdirSync(APP).filter(
      (p) => p.endsWith(".css") && !["tokens.css", "jasny.css", "jasny-reczne.css"].includes(p),
    );
    expect([...arkusze].sort()).toEqual([...g.ARKUSZE].sort());
  });

  it("każdy kolor w arkuszach sceny ma wariant jasny albo jest wspólny", async () => {
    const g = await wczytajGenerator();
    const jasne = new Set(
      reguly(g.parsuj(readFileSync(g.WYJSCIE, "utf8")))
        .filter((r) => r.at.some((a) => a.startsWith("@scope")))
        .flatMap((r) => g.podziel(r.sel, ",")),
    );
    const bez: string[] = [];
    let kolorow = 0;
    for (const plik of g.ARKUSZE) {
      for (const r of reguly(g.parsuj(readFileSync(path.join(APP, plik), "utf8")))) {
        const zKolorem = (r.decl ?? []).filter(
          (d) =>
            !g.MASKA.test(d.wl) &&
            (g.WLASCIWOSC_KOLORU.test(d.wl) || d.wl.startsWith("--")) &&
            (d.wart.match(g.KOLOR) ?? []).some((k) => g.czytajKolor(k) !== null),
        );
        if (!zKolorem.length) continue;
        kolorow += zKolorem.length;
        const selektory = g
          .podziel(r.sel, ",")
          .map((s) => s.replace(/^(html|:root)(?![\w-])/, ":where(:scope)").replace(/\s+/g, " "));
        const normalne = new Set([...jasne].map((s) => s.replace(/\s+/g, " ")));
        // wspólna (na obrazie sali) może nie mieć kopii: jej kolory są w obu trybach te same
        if (!g.czyWspolna(r.sel) && !selektory.every((s) => normalne.has(s)))
          bez.push(`${plik}: ${r.sel}`);
      }
    }
    expect(kolorow, "test widzi kolory arkuszy").toBeGreaterThan(300);
    expect(bez, "reguła z kolorem bez kopii trybu jasnego").toEqual([]);
  });

  it("kolor wspólny (bez zmiany) tylko w regułach elementów na obrazach sal", async () => {
    const g = await wczytajGenerator();
    const zmienione = (wart: string, rola: string) =>
      wart.replace(g.KOLOR, (k) => {
        const c = g.czytajKolor(k);
        return c ? g.mapuj(c, rola) : k;
      });
    // reguła spoza listy WSPOLNE, której kolor po mapowaniu byłby taki sam: mapowanie nie
    // może zostawiać ciemnego tła ani jasnego tekstu bez zmiany
    expect(zmienione("#0b101b", "tlo")).not.toBe("#0b101b");
    expect(zmienione("#f5f6f8", "tekst")).not.toBe("#f5f6f8");
    expect(g.czyWspolna(".kino .kino-start .kino-start__hero .kino-h1")).toBe(true);
    expect(g.czyWspolna(".kino .kino-panel")).toBe(false);
    // lista mieszana: wspólna tylko, gdy każdy selektor leży na obrazie
    expect(g.czyWspolna(".kino-start__hero .x, .kino-panel")).toBe(false);
  });

  it("ciemny bez zmian: reguły kolorów trybu jasnego działają tylko pod data-motyw=jasny", async () => {
    const g = await wczytajGenerator();
    for (const plik of ["jasny.css", "jasny-reczne.css"]) {
      const css = readFileSync(path.join(APP, plik), "utf8");
      const poza: string[] = [];
      const sprawdz = (wezly: Wezel[], wZakresie: boolean) => {
        for (const w of wezly) {
          if (w.dzieci) {
            const zakres = w.at?.startsWith("@scope");
            // kopie w jasny.css z granicą wysp; poprawki ręczne także w samych wyspach
            if (zakres) expect([g.ZAKRES, `@scope (${g.PRZEDROSTEK})`]).toContain(w.at);
            sprawdz(w.dzieci, wZakresie || Boolean(zakres));
            continue;
          }
          const kolory = (w.decl ?? []).filter(
            (d) => g.WLASCIWOSC_KOLORU.test(d.wl) || d.wl.startsWith("--"),
          );
          if (!kolory.length || wZakresie) continue;
          const sel = g.podziel(w.sel ?? "", ",");
          const ok = sel.every(
            (s) => s.startsWith(g.PRZEDROSTEK) || s.startsWith(`:where(${g.PRZEDROSTEK})`),
          );
          if (!ok) poza.push(w.sel ?? "");
        }
      };
      sprawdz(g.parsuj(css), false);
      expect(poza, `${plik}: reguła koloru bez warunku trybu jasnego`).toEqual([]);
    }
  });

  it("zmienne tokenów mają wariant jasny (bloki :scope i .kino w jasny.css)", async () => {
    const g = await wczytajGenerator();
    const ciemny = readFileSync(path.join(APP, "tokens.css"), "utf8");
    const jasny = readFileSync(g.WYJSCIE, "utf8").match(
      /^\/\* tokeny aplikacji w trybie jasnym[^\n]*\n@scope \([^\n]*\) \{\n {2}:scope \{([\s\S]*?)^ {2}\}/m,
    )?.[1];
    expect(jasny, "jasny.css: blok tokenów aplikacji w @scope").toBeDefined();
    const nazwy = (t = "") => [...t.matchAll(/(--kolor-(?!scena-)[a-z0-9-]+):/g)].map((m) => m[1]);
    expect(nazwy(jasny).sort()).toEqual(nazwy(ciemny).sort());
    const kino = readFileSync(path.join(APP, "kino.css"), "utf8").match(
      /^\.kino \{([\s\S]*?)^\}/m,
    )?.[1];
    const kinoJasny = readFileSync(g.WYJSCIE, "utf8").match(
      /^\/\* tokeny sceny w trybie jasnym[^\n]*\n@scope [^{\n]*\{\n {2}\.kino \{([\s\S]*?)^ {2}\}/m,
    )?.[1];
    expect(kinoJasny, "jasny.css: blok tokenów sceny").toBeDefined();
    const kolorowe = (t = "") =>
      [...t.matchAll(/(--kino-[a-z0-9-]+):\s*(#|rgba?\()/g)].map((m) => m[1]).sort();
    expect(kolorowe(kinoJasny)).toEqual(kolorowe(kino));
  });

  it("mapowanie: jasny tekst i nasycone akcenty mają na bieli kontrast ≥ 4,5:1", async () => {
    const g = await wczytajGenerator();
    const bialy = [255, 255, 255];
    const probki: [number, number, number][] = [];
    for (let r = 0; r <= 255; r += 51)
      for (let gg = 0; gg <= 255; gg += 51)
        for (let b = 0; b <= 255; b += 51) probki.push([r, gg, b]);
    // jasne kolory tekstu ciemnego motywu (luminancja ≥ 0,3, czyli tekst czytelny na ciemnym)
    const jasneProbki = probki.filter((c) => luminancja(c) >= 0.3);
    expect(jasneProbki.length).toBeGreaterThan(50);
    const slabe = jasneProbki.filter((c) => {
      const wynik = g.czytajKolor(g.mapuj([...c, 1], "tekst").replace(/ \/ .*\)/, ")"));
      return kontrast(wynik ?? [255, 255, 255], bialy) < 4.5;
    });
    expect(slabe).toEqual([]);
  });
});
