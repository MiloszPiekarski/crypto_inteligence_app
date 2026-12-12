import { describe, expect, it } from "vitest";
import { luk, przedmiot, rysunekMiejsca, wWielokacie } from "@/lib/kino/przedmioty";
import { KOLEJNOSC_MIEJSC, type Miejsce } from "@/lib/kino/trasy";
import { Budowa, losowe, ROLA } from "@/lib/kino/uklad";

const ZAKLADKI = KOLEJNOSC_MIEJSC.filter((m) => m !== "intro");

function zbuduj(m: Miejsce, n = 20000, udzial = 0.4) {
  const b = new Budowa(n);
  przedmiot(b, m, [400, 300], 200, udzial, 800, 600, losowe(11));
  return b;
}

describe("znak zakładki w przejściu (fala 3)", () => {
  it("każda zakładka ma własny rysunek, a rysunek mieści się w kwadracie [-1, 1]", () => {
    const podpisy = new Set<string>();
    for (const m of ZAKLADKI) {
      const r = rysunekMiejsca(m);
      expect(r.kreski.length).toBeGreaterThan(0);
      for (const k of r.kreski)
        for (const [x, y] of k.punkty) {
          expect(Math.abs(x)).toBeLessThanOrEqual(1);
          expect(Math.abs(y)).toBeLessThanOrEqual(1);
        }
      podpisy.add(JSON.stringify(r.kreski.map((k) => k.punkty)));
    }
    expect(podpisy.size).toBe(ZAKLADKI.length);
  });

  it("zajmuje całą pojemność; cząstki znaku w kwadracie znaku, pył na całym ekranie", () => {
    // naruszenia zbierane w pętli i sprawdzane raz na zakładkę: 7 × 20 000 cząstek po kilka
    // `expect` w każdej trwało na CI ponad 5 s (limit testu); warunki bez zmian
    for (const m of ZAKLADKI) {
      const b = zbuduj(m);
      expect(b.wolne).toBe(0);
      let znak = 0;
      const zle: string[] = [];
      for (let i = 0; i < b.n && zle.length < 5; i++) {
        const o = i * 4;
        const x = b.tor[o] as number;
        const y = b.tor[o + 1] as number;
        if (!(Number.isFinite(x) && Number.isFinite(y))) zle.push(`${m} #${i}: tor ${x}, ${y}`);
        if (b.cechy[o + 1] !== ROLA.tlo) zle.push(`${m} #${i}: rola ${b.cechy[o + 1]}`);
        const stoi = b.ruch[o] === 0;
        if (stoi) {
          // znak: kwadrat 400 × 400 wokół (400, 300) z zapasem na poświatę (σ = 0,028 · 200)
          znak++;
          if (!(Math.abs(x - 400) < 200 + 40 && Math.abs(y - 300) < 200 + 40))
            zle.push(`${m} #${i}: znak poza kwadratem (${x}, ${y})`);
        } else {
          // pył: dryf (tor się przesuwa), słabe światło, na ekranie z zapasem 5%
          const a = b.kolor[o + 3] as number;
          if (!(x >= -40 && x <= 840 && a < 0.25)) zle.push(`${m} #${i}: pył (${x}, ${a})`);
        }
      }
      expect(zle).toEqual([]);
      // udział znaku ≈ 0,4 (rozkład dwumianowy, 20 000 prób)
      expect(znak / b.n).toBeGreaterThan(0.37);
      expect(znak / b.n).toBeLessThan(0.43);
    }
  });

  it("złoto tylko jako akcent: mniej niż połowa cząstek znaku", () => {
    for (const m of ZAKLADKI) {
      const b = zbuduj(m);
      let znak = 0;
      let zlote = 0;
      for (let i = 0; i < b.n; i++) {
        if (b.ruch[i * 4] !== 0) continue;
        znak++;
        // złoto: czerwony wyraźnie ponad niebieskim (lód ma niebieski ≥ czerwony)
        if ((b.kolor[i * 4] as number) > (b.kolor[i * 4 + 2] as number) + 0.2) zlote++;
      }
      expect(zlote / znak).toBeLessThan(0.5);
    }
  });

  it("ten sam obraz przy tym samym ziarnie, inny przy innym", () => {
    const a = zbuduj("laboratorium");
    const b = zbuduj("laboratorium");
    expect(a.tor).toEqual(b.tor);
    const c = new Budowa(20000);
    przedmiot(c, "laboratorium", [400, 300], 200, 0.4, 800, 600, losowe(12));
    expect(c.tor).not.toEqual(a.tor);
  });

  it("cząstki znaku leżą przy kreskach rysunku (świece: przy obrysie korpusu albo knocie)", () => {
    const b = zbuduj("panorama", 6000, 1);
    const r = rysunekMiejsca("panorama");
    const odcinki: [number, number, number, number][] = [];
    for (const k of r.kreski)
      for (let i = 1; i < k.punkty.length; i++) {
        const [x0, y0] = k.punkty[i - 1] as [number, number];
        const [x1, y1] = k.punkty[i] as [number, number];
        odcinki.push([400 + x0 * 200, 300 + y0 * 200, 400 + x1 * 200, 300 + y1 * 200]);
      }
    const odleglosc = (x: number, y: number) => {
      let d = Infinity;
      for (const [x0, y0, x1, y1] of odcinki) {
        const dx = x1 - x0;
        const dy = y1 - y0;
        const t = Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)));
        d = Math.min(d, Math.hypot(x - x0 - t * dx, y - y0 - t * dy));
      }
      return d;
    };
    let blisko = 0;
    for (let i = 0; i < b.n; i++)
      if (odleglosc(b.tor[i * 4] as number, b.tor[i * 4 + 1] as number) < 4) blisko++;
    // rdzeń kresek (σ = 1,2 px) ≈ 70% cząstek; reszta to poświata i wypełnienie korpusów
    expect(blisko / b.n).toBeGreaterThan(0.6);
  });
});

describe("geometria pomocnicza", () => {
  it("łuk leży na okręgu o danym promieniu", () => {
    for (const [x, y] of luk(1, 2, 0.5, 0, Math.PI, 12))
      expect(Math.hypot(x - 1, y - 2)).toBeCloseTo(0.5, 12);
  });

  it("punkt w wielokącie (kwadrat i trójkąt)", () => {
    const kw: [number, number][] = [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 1],
    ];
    expect(wWielokacie(0.5, 0.5, kw)).toBe(true);
    expect(wWielokacie(1.5, 0.5, kw)).toBe(false);
    const tr: [number, number][] = [
      [0, 0],
      [2, 0],
      [0, 2],
    ];
    expect(wWielokacie(0.4, 0.4, tr)).toBe(true);
    expect(wWielokacie(1.2, 1.2, tr)).toBe(false);
  });
});
