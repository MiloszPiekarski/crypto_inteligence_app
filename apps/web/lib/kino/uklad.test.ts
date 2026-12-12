import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { cenaZLiczby } from "@/lib/format";
import {
  Budowa,
  kolejnoscGrani,
  koza,
  kwantyl,
  losowe,
  MIN_SLUP,
  naReliefie,
  odczyty,
  odstepPodGrania,
  PODPIS_WASKI,
  pozycjeGrani,
  punktPlyty,
  ROLA,
  relief,
  STOZEK_WASKI,
  silaWiatru,
  slupyGrani,
  stozek,
  szerokoscPodpisow,
  trasaKapitalu,
  ukladReliefu,
  ukladStozka,
  wygladz,
  xOdczytu,
} from "@/lib/kino/uklad";
import { zakresToru } from "@/lib/przewaga";
import type { Backtest, Quantiles } from "@/lib/typy";

// Kwantyle z prawdziwej odpowiedzi API (atrapa e2e, zapis staging z 05.12.2026).
const OCENA = JSON.parse(
  readFileSync(path.join(import.meta.dirname, "../../e2e/fixtures/assessment-BTC.json"), "utf-8"),
) as { quantiles: Quantiles };
const Q = OCENA.quantiles;
const ZAMKNIECIE = 100_000;
const PROST = { x: 0, y: 0, w: 1000, h: 520 };

describe("stożek scenariuszy z cząstek", () => {
  it("funkcja kwantylowa przechodzi przez kwantyle z API", () => {
    expect(kwantyl(Q, 0.05)).toBe(Q.q05);
    expect(kwantyl(Q, 0.25)).toBe(Q.q25);
    expect(kwantyl(Q, 0.5)).toBe(Q.q50);
    expect(kwantyl(Q, 0.75)).toBe(Q.q75);
    expect(kwantyl(Q, 0.95)).toBe(Q.q95);
    // poza pasmem 5–95% API nic nie mówi: przycięte do skrajnych kwantyli
    expect(kwantyl(Q, 0)).toBe(Q.q05);
    expect(kwantyl(Q, 1)).toBe(Q.q95);
  });

  it("gęstość cząstek odpowiada prawdopodobieństwu z kwantyli", () => {
    const n = 20_000;
    const b = new Budowa(n);
    const u = ukladStozka([ZAMKNIECIE * 0.98, ZAMKNIECIE], ZAMKNIECIE, Q);
    const konce = [...stozek(b, ZAMKNIECIE, Q, u, PROST, n, losowe(1))];
    const cena = (k: keyof Quantiles) => ZAMKNIECIE * Math.exp(Q[k]);
    const udzial = (f: (c: number) => boolean) => konce.filter(f).length / n;
    // Cząstki pokrywają tylko pasmo 5–95% (90% masy), poziomy równomiernie, więc wyprowadzenie
    // niezależne od kodu: P(cena ≤ q_p | pasmo) = (p − 0,05) / 0,9.
    const tol = 2 / n;
    expect(udzial((c) => c <= cena("q25"))).toBeCloseTo((0.25 - 0.05) / 0.9, 3);
    expect(Math.abs(udzial((c) => c <= cena("q50")) - (0.5 - 0.05) / 0.9)).toBeLessThan(tol + 1e-3);
    expect(Math.abs(udzial((c) => c <= cena("q75")) - (0.75 - 0.05) / 0.9)).toBeLessThan(
      tol + 1e-3,
    );
    // żadna cząstka poza pasmem z API (bez wymyślonych ogonów)
    expect(Math.min(...konce)).toBeGreaterThanOrEqual(cena("q05") * (1 - 1e-12));
    expect(Math.max(...konce)).toBeLessThanOrEqual(cena("q95") * (1 + 1e-12));
  });

  it("cząstki startują z ceny oceny i kończą na horyzoncie 24 h, w swojej cenie", () => {
    const n = 500;
    const b = new Budowa(n);
    const u = ukladStozka([ZAMKNIECIE], ZAMKNIECIE, Q);
    const konce = stozek(b, ZAMKNIECIE, Q, u, PROST, n, losowe(2));
    for (let i = 0; i < n; i++) {
      const o = i * 4;
      expect(b.tor[o]).toBeCloseTo(u.x0 * PROST.w, 3);
      expect(b.tor[o + 1]).toBeCloseTo(u.y(ZAMKNIECIE) * PROST.h, 3);
      expect(b.tor[o + 2]).toBeCloseTo(u.x1 * PROST.w, 3);
      expect(b.tor[o + 3]).toBeCloseTo(u.y(konce[i] as number) * PROST.h, 3);
      expect(b.cechy[o + 1]).toBe(ROLA.dane);
    }
  });

  it("oś cen: wyższa cena wyżej na ekranie, pasmo mieści się w wykresie", () => {
    const u = ukladStozka([90_000, 110_000], ZAMKNIECIE, Q);
    expect(u.y(110_000)).toBeLessThan(u.y(90_000));
    for (const k of ["q05", "q95"] as const) {
      const y = u.y(ZAMKNIECIE * Math.exp(Q[k]));
      expect(y).toBeGreaterThan(0);
      expect(y).toBeLessThan(1);
    }
  });
});

describe("pogoda z danych", () => {
  it("wiatr wynika z poziomu ryzyka; bez oceny bezwietrznie", () => {
    expect(silaWiatru(null)).toBe(0);
    expect(silaWiatru("niskie")).toBeLessThan(silaWiatru("podwyższone"));
    expect(silaWiatru("podwyższone")).toBeLessThan(silaWiatru("wysokie"));
  });
});

describe("koza z logo", () => {
  it("kolor cząstki = kolor piksela logo, kształt wpisany w prostokąt z zachowaniem proporcji", () => {
    const probki = {
      szer: 4,
      wys: 2,
      dane: new Float32Array([0.5, 0.5, 1, 0, 0, 1, 3.5, 1.5, 0.2, 0.4, 0.6, 0.8]),
      liczba: 2,
    };
    const b = new Budowa(10);
    koza(b, probki, { x: 0, y: 0, w: 400, h: 400 }, 10);
    expect(b.zajete).toBe(2);
    // skala 100 (szerokość 4 → 400), wysokość 200 wyśrodkowana w 400
    expect([b.tor[0], b.tor[1]]).toEqual([50, 150]);
    expect([...b.kolor.slice(4, 8)].map((v) => Number(v.toFixed(2)))).toEqual([0.2, 0.4, 0.6, 0.8]);
  });
});

describe("punkty fotografii tła na ekranie", () => {
  it("cover bez zapasu i skali: kadr 2:1 na ekranie 2:1 pokrywa się z ekranem", () => {
    expect(punktPlyty([0, 0], 2, 1000, 500, 1, 0)).toEqual([0, 0]);
    expect(punktPlyty([1, 1], 2, 1000, 500, 1, 0)).toEqual([1000, 500]);
  });
  it("kadr kwadratowy na ekranie 2:1: szerokość dopasowana, góra i dół przycięte", () => {
    // obraz 1000×1000, środek w (500, 250): punkt z 1/4 wysokości kadru wypada na górnej krawędzi
    expect(punktPlyty([0.5, 0.25], 1, 1000, 500, 1, 0)).toEqual([500, 0]);
  });
  it("środek kadru zawsze na środku ekranu; skala i zapas rozsuwają punkty od środka", () => {
    expect(punktPlyty([0.5, 0.5], 1.79, 1440, 900)).toEqual([720, 450]);
    const [x] = punktPlyty([0.75, 0.5], 2, 1000, 500, 1.06, 0.04);
    // szerokość warstwy 1080 (zapas 4% z obu stron), skala 1,06: 0,25 · 1080 · 1,06 = 286,2
    expect(x).toBeCloseTo(500 + 286.2, 6);
  });
  it("zdjęcie zsunięte w dół: górna krawędź o przesunięcie · wysokość warstwy niżej", () => {
    // warstwa = ekran 400×800 (bez zapasu i skali), kadr 400×800 od y = 0,1 · 800 = 80
    const [x, y] = punktPlyty([0.5, 0.25], 0.5, 400, 800, 1, 0, 0.1);
    expect(x).toBe(200);
    expect(y).toBeCloseTo(280, 9);
  });
});

describe("odstęp tytułu pod granią na telefonie", () => {
  it("tytuł zaczyna się margines pod granią", () => {
    // grań kończy się 560 px od góry, tytuł bez odstępu zaczynałby się na 414 px
    expect(odstepPodGrania(560, 414)).toBe(162);
    expect(414 + odstepPodGrania(560, 414)).toBe(560 + 16);
    expect(odstepPodGrania(560, 414, 0)).toBe(146);
  });
  it("nigdy mniej niż minimum, gdy nagłówek sięga poniżej grani", () => {
    expect(odstepPodGrania(300, 600)).toBe(24);
    expect(odstepPodGrania(300, 600, 16, 0)).toBe(0);
  });
  it("właściwość: tytuł nigdy nie zaczyna się nad granią i odstęp jest całkowity", () => {
    for (let dol = 0; dol <= 900; dol += 37) {
      for (let gora = 0; gora <= 900; gora += 41) {
        const o = odstepPodGrania(dol, gora);
        expect(Number.isInteger(o)).toBe(true);
        expect(o).toBeGreaterThanOrEqual(24);
        expect(gora + o).toBeGreaterThanOrEqual(dol + 16 - 0.5);
      }
    }
  });
});

// Wynik testu z atrapy e2e (przecięcie EMA, BTC, 2 lata): strategia kończy pod „kup i trzymaj”.
const TEST = JSON.parse(
  readFileSync(path.join(import.meta.dirname, "../../e2e/fixtures/backtest-ema.json"), "utf-8"),
) as Backtest;
const TEREN = TEST.benchmark.equity.map((p) => p.equity);
const TRASA = TEST.result.equity.map((p) => p.equity);

describe("stół reliefowy z danych", () => {
  it("wspólna skala obejmuje teren i trasę; wyższa wartość wyżej na stole", () => {
    const u = ukladReliefu(TEREN, TRASA);
    for (const v of [...TEREN, ...TRASA]) {
      expect(u.y(v)).toBeGreaterThan(0);
      expect(u.y(v)).toBeLessThan(1);
    }
    expect(u.y(Math.max(...TEREN))).toBeLessThan(u.y(Math.min(...TEREN)));
    // stała seria nie dzieli przez zero
    const plaska = ukladReliefu([5, 5, 5], null);
    expect(Number.isFinite(plaska.y(5))).toBe(true);
  });

  it("przednia grań leży dokładnie na danych (bez wygładzania), w prostokącie panelu", () => {
    const u = ukladReliefu(TEREN, null);
    const n = 6000;
    const b = new Budowa(n);
    relief(b, TEREN, u, PROST, n, losowe(3));
    const nPrzod = Math.round(n * 0.34);
    const k = TEREN.length;
    for (let i = 0; i < nPrzod; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      // odwrócenie wzoru x z naReliefie dla d = 0
      const s = (x / PROST.w - 0.03) / 0.94;
      const pos = s * (k - 1);
      const j = Math.min(k - 2, Math.floor(pos));
      const t = pos - j;
      const v = (TEREN[j] as number) * (1 - t) + (TEREN[j + 1] as number) * t;
      expect(y).toBeCloseTo(PROST.h * (naReliefie(s, v, 0, u)[1] as number), 2);
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.dane);
    }
    for (let i = 0; i < b.zajete; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(PROST.w);
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(PROST.h);
    }
  });

  it("głębia: tylne warstwy wyżej, węższe i ciemniejsze", () => {
    const u = ukladReliefu(TEREN, null);
    const v = TEREN[0] as number;
    const [xp, yp] = naReliefie(0, v, 0, u);
    const [xt, yt] = naReliefie(0, v, 1, u);
    expect(yt).toBeLessThan(yp);
    expect(xt).toBeGreaterThan(xp);
  });

  it("trasa strategii: wartości z krzywej kapitału, złota, pod terenem tam, gdzie wynik gorszy", () => {
    const u = ukladReliefu(TEREN, TRASA);
    const n = 3000;
    const b = new Budowa(n);
    const w = trasaKapitalu(b, TRASA, u, PROST, n, losowe(5));
    const lo = Math.min(...TRASA);
    const hi = Math.max(...TRASA);
    for (const v of w) {
      expect(v).toBeGreaterThanOrEqual(lo - 1e-6);
      expect(v).toBeLessThanOrEqual(hi + 1e-6);
    }
    for (let i = 0; i < n; i++) expect(b.kolor[i * 4]).toBeGreaterThan(0.9);
    // koniec testu: strategia 4315 < „kup i trzymaj” 4601, więc trasa niżej na stole
    const koniecTrasy = naReliefie(1, TRASA.at(-1) as number, 0, u)[1];
    const koniecTerenu = naReliefie(1, TEREN.at(-1) as number, 0, u)[1];
    expect(TEST.result.final_capital).toBeLessThan(TEST.benchmark.final_capital);
    expect(koniecTrasy).toBeGreaterThan(koniecTerenu);
  });

  it("wygładzanie: stała seria bez zmian, okno 0 = dane, ten sam obraz przy tym samym ziarnie", () => {
    expect(wygladz([2, 2, 2, 2], 3)).toEqual([2, 2, 2, 2]);
    expect(wygladz([1, 5, 2], 0)).toEqual([1, 5, 2]);
    expect(wygladz([0, 3, 0], 1)).toEqual([1.5, 1, 1.5]);
    const u = ukladReliefu(TEREN, TRASA);
    const a = new Budowa(500);
    const c = new Budowa(500);
    relief(a, TEREN, u, PROST, 500, losowe(9));
    relief(c, TEREN, u, PROST, 500, losowe(9));
    expect(a.tor).toEqual(c.tor);
  });
});

describe("stacja kalibracji z metryk agentów", () => {
  // przewagi Briera nad częstością z historii (test historyczny w atrapie: nikt nie jest lepszy)
  const przewagi = [-0.0009, null, -0.0001, -0.028, 0.012];
  const zakres = zakresToru(przewagi.filter((p): p is number => p !== null));
  const tory = przewagi.map((przewaga, i) => ({
    prost: { x: 200, y: 100 + i * 42, w: 600, h: 34 },
    przewaga,
  }));

  it("odczyt w tej samej skali co wyścig (50% = punkt odniesienia)", () => {
    expect(zakres).toBe(0.03);
    expect(xOdczytu(tory[0] as (typeof tory)[number], zakres)).toBeCloseTo(
      200 + 600 * (0.5 - 0.0009 / 0.03 / 2),
      6,
    );
    expect(xOdczytu(tory[1] as (typeof tory)[number], zakres)).toBeNull();
    const b = new Budowa(4000);
    const x = odczyty(b, tory, zakres, 4000, losowe(11));
    expect(x[1]).toBeNull();
    for (const [i, t] of tory.entries()) {
      if (t.przewaga === null) continue;
      expect(x[i]).toBeGreaterThanOrEqual(t.prost.x);
      expect(x[i]).toBeLessThanOrEqual(t.prost.x + t.prost.w);
      // gorszy na lewo od punktu odniesienia, lepszy na prawo
      expect(Math.sign((x[i] as number) - 500)).toBe(Math.sign(t.przewaga));
    }
  });

  it("złoto tylko u agenta lepszego od punktu odniesienia; strumień od południka do odczytu", () => {
    const b = new Budowa(4000);
    odczyty(b, tory, zakres, 4000, losowe(12));
    for (let i = 0; i < b.zajete; i++) {
      const x0 = b.tor[i * 4] as number;
      const y0 = b.tor[i * 4 + 1] as number;
      const x1 = b.tor[i * 4 + 2] as number;
      const zloty = (b.kolor[i * 4] as number) > 0.9 && (b.kolor[i * 4 + 2] as number) < 0.5;
      const tor = Math.min(4, Math.max(0, Math.floor((y0 - 96) / 42)));
      if (zloty) expect(tor).toBe(4);
      if (x0 !== x1) {
        // strumień zaczyna się na południku i kończy w odczycie swojego toru
        expect(x0).toBe(500);
        expect(x1).toBeCloseTo(xOdczytu(tory[tor] as (typeof tory)[number], zakres) as number, 6);
      }
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.dane);
    }
  });
});

describe("grań rynku ze zmian 24 h", () => {
  it("kolejność: od największego wzrostu do największego spadku, bez par bez danych", () => {
    const pary = [
      { s: "A", zmiana: -0.5 },
      { s: "B", zmiana: null },
      { s: "C", zmiana: 3 },
      { s: "D", zmiana: 0 },
    ];
    expect(kolejnoscGrani(pary).map((p) => p.s)).toEqual(["C", "D", "A"]);
  });

  it("jedna skala dla wzrostów i spadków (wartości liczone ręcznie)", () => {
    // największy wzrost 2, największy spadek 1: linia zera na 2/3 osi od końca dodatniego
    const { zero, slupy } = pozycjeGrani([2, -1, 0.5]);
    expect(zero).toBeCloseTo(2 / 3, 12);
    expect(slupy[0]?.a).toBeCloseTo(0, 12);
    expect(slupy[0]?.l).toBeCloseTo(2 / 3, 12);
    expect(slupy[1]?.a).toBeCloseTo(2 / 3, 12);
    expect(slupy[1]?.l).toBeCloseTo(1 / 3, 12);
    expect(slupy[2]?.a).toBeCloseTo(0.5, 12);
    expect(slupy[2]?.l).toBeCloseTo(1 / 6, 12);
  });

  it("same spadki: linia zera na końcu dodatnim, najdłuższy słup = największy spadek", () => {
    const { zero, slupy } = pozycjeGrani([-1, -3]);
    expect(zero).toBe(0);
    expect(slupy[0]).toEqual({ a: 0, l: 1 / 3 });
    expect(slupy[1]).toEqual({ a: 0, l: 1 });
  });

  it("brak zmian: słupy najkrótsze, widoczne na linii zera", () => {
    const { zero, slupy } = pozycjeGrani([0, 0]);
    expect(zero).toBe(0.5);
    for (const s of slupy) expect(s).toEqual({ a: 0.5 - MIN_SLUP, l: MIN_SLUP });
  });

  it("właściwość: długość słupa proporcjonalna do |zmiany|, słupy w osi [0, 1]", () => {
    const los = losowe(21);
    for (let proba = 0; proba < 50; proba++) {
      const zmiany = Array.from({ length: 20 }, () => (los() - 0.6) * 30);
      const { slupy } = pozycjeGrani(zmiany);
      const maks = Math.max(...zmiany.map(Math.abs));
      for (const [i, s] of slupy.entries()) {
        expect(s.a).toBeGreaterThanOrEqual(0);
        expect(s.a + s.l).toBeLessThanOrEqual(1 + 1e-12);
        const v = Math.abs(zmiany[i] as number);
        const oczekiwana = (v / maks) * slupy.reduce((m, x) => Math.max(m, x.l), 0);
        if (oczekiwana > MIN_SLUP) expect(s.l).toBeCloseTo(oczekiwana, 9);
      }
    }
  });

  it("słupy pionowe: wzrost w górę od linii zera, spadek w dół, cząstki w torze", () => {
    const tory = [0, 1, 2].map((i) => ({ x: 100 + i * 50, y: 200, w: 40, h: 300 }));
    const b = new Budowa(3000);
    const konce = slupyGrani(b, tory, [2, -1, 0.5], 3000, losowe(31));
    expect(konce[0]).toBeCloseTo(200, 9);
    expect(konce[1]).toBeCloseTo(500, 9);
    expect(konce[2]).toBeCloseTo(350, 9);
    for (let i = 0; i < b.zajete; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      const t = Math.floor((x - 100) / 50);
      const r = tory[t] as (typeof tory)[number];
      expect(x).toBeGreaterThanOrEqual(r.x);
      expect(x).toBeLessThanOrEqual(r.x + r.w);
      // linia zera na 200 + 2/3 · 300 = 400
      if (t === 1) expect(y).toBeGreaterThanOrEqual(400 - 1e-9);
      else expect(y).toBeLessThanOrEqual(400 + 1e-9);
      expect(y).toBeGreaterThanOrEqual(konce[0] as number);
      expect(y).toBeLessThanOrEqual(konce[1] as number);
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.dane);
      // złota tu nie ma (akcent wybranej pary rysuje CSS)
      expect(b.kolor[i * 4 + 2]).toBeGreaterThan(0.8);
    }
  });

  it("słupy poziome (telefon): wzrost w prawo, spadek w lewo", () => {
    const tory = [0, 1].map((i) => ({ x: 100, y: 50 + i * 30, w: 300, h: 20 }));
    const b = new Budowa(1000);
    const konce = slupyGrani(b, tory, [1, -3], 1000, losowe(32));
    // linia zera na 1/4 osi od prawej: x = 100 + 3/4 · 300 = 325
    expect(konce[0]).toBeCloseTo(400, 9);
    expect(konce[1]).toBeCloseTo(100, 9);
    for (let i = 0; i < b.zajete; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      if (y < 75) expect(x).toBeGreaterThanOrEqual(325 - 1e-9);
      else expect(x).toBeLessThanOrEqual(325 + 1e-9);
    }
  });
});

describe("stożek na telefonie (fala 4)", () => {
  // szerokości obszaru wykresu od małego telefonu do granicy wąskiego układu
  const SZER = [280, 314, 350, 420, 520, STOZEK_WASKI - 1];
  const CENY = [0.0412, 2.55, 1_399.58, 44_119.6, 100_000];

  it("najdłuższy podpis ceny mieści się między horyzontem a prawą krawędzią", () => {
    for (const w of SZER)
      for (const c of CENY) {
        const u = ukladStozka([c * 0.97, c], c, Q, w);
        const dl = Math.max(
          ...(["q05", "q50", "q95"] as const).map((k) => cenaZLiczby(c * Math.exp(Q[k])).length),
        );
        const prawa = u.x1 * w + PODPIS_WASKI.odstep + dl * PODPIS_WASKI.znak;
        // przy bardzo wąskim obszarze horyzont nie schodzi poniżej 0,6 szerokości
        if (u.x1 > 0.6 + 1e-9) expect(prawa, `${w} px, cena ${c}`).toBeLessThanOrEqual(w);
        expect(u.x1).toBeGreaterThanOrEqual(0.6);
        expect(u.x1).toBeLessThanOrEqual(0.86);
        expect(u.x0).toBeLessThan(u.x1);
        expect(szerokoscPodpisow(c, Q)).toBe(dl * PODPIS_WASKI.znak);
      }
  });

  it("wykres na telefonie szerszy niż dawny stały układ (horyzont 0,6), gdy ceny są krótkie", () => {
    const u = ukladStozka([2.5, 2.55], 2.55, Q, 350);
    expect(u.x1).toBeGreaterThan(0.75);
  });

  it("szeroki obszar bez zmian (0,5 i 0,78)", () => {
    const u = ukladStozka([2.5, 2.55], 2.55, Q, 1000);
    expect([u.x0, u.x1]).toEqual([0.5, 0.78]);
  });
});
