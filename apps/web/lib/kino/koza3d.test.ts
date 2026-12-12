import { describe, expect, it } from "vitest";
import { CZESC, KARK, OCZY, probkujKoze, rzutujKoze, sdfKozy } from "@/lib/kino/koza3d";

const K = probkujKoze(2500);

function czesc(c: number) {
  const p: [number, number, number][] = [];
  for (let i = 0; i < K.liczba; i++)
    if (K.czesci[i] === c)
      p.push([
        K.punkty[i * 6] as number,
        K.punkty[i * 6 + 1] as number,
        K.punkty[i * 6 + 2] as number,
      ]);
  return p;
}

describe("koza z cząstek: bryła", () => {
  it("wszystkie próbki na powierzchni, normalne jednostkowe, ten sam kształt przy tym samym ziarnie", () => {
    expect(K.liczba).toBe(2500);
    for (let i = 0; i < K.liczba; i++) {
      const o = i * 6;
      const p: [number, number, number] = [
        K.punkty[o] as number,
        K.punkty[o + 1] as number,
        K.punkty[o + 2] as number,
      ];
      expect(Math.abs(sdfKozy(p).d)).toBeLessThan(0.0121);
      const n = Math.hypot(
        K.punkty[o + 3] as number,
        K.punkty[o + 4] as number,
        K.punkty[o + 5] as number,
      );
      expect(n).toBeCloseTo(1, 5);
    }
    expect(probkujKoze(300).punkty).toEqual(probkujKoze(300).punkty);
  });

  it("stoi na kopytach: najniższe punkty przy y = 0, nic pod ziemią", () => {
    const ys = czesc(CZESC.cialo).map((p) => p[1]);
    expect(Math.min(...ys)).toBeGreaterThan(-0.02);
    expect(Math.min(...ys)).toBeLessThan(0.05);
  });

  it("szarża: pysk niżej niż grzbiet, czoło przed piersią", () => {
    const glowa = czesc(CZESC.glowa);
    const cialo = czesc(CZESC.cialo);
    const grzbiet = Math.max(...cialo.map((p) => p[1]));
    const najnizszyPysk = Math.min(...glowa.map((p) => p[1]));
    const najwyzszaGlowa = Math.max(...glowa.map((p) => p[1]));
    expect(najwyzszaGlowa).toBeLessThan(grzbiet);
    expect(najnizszyPysk).toBeLessThan(0.6);
    expect(Math.max(...glowa.map((p) => p[0]))).toBeGreaterThan(
      Math.max(...cialo.map((p) => p[0])) - 0.1,
    );
  });

  it("rogi: wyraźne, szeroko rozstawione (oba boki), sięgają nad grzbiet", () => {
    const rogi = czesc(CZESC.rog);
    expect(rogi.length / K.liczba).toBeGreaterThan(0.08);
    const grzbiet = Math.max(...czesc(CZESC.cialo).map((p) => p[1]));
    expect(Math.max(...rogi.map((p) => p[1]))).toBeGreaterThan(grzbiet);
    expect(Math.max(...rogi.map((p) => p[2]))).toBeGreaterThan(0.35);
    expect(Math.min(...rogi.map((p) => p[2]))).toBeLessThan(-0.35);
  });
});

describe("koza z cząstek: klatka", () => {
  const podstawa: [number, number] = [100, 200];

  it("skala i podstawa: kopyta na linii podstawy, koza w zasięgu wysokości", () => {
    const iskry = rzutujKoze(K, 0.6, 0, 0, 50, podstawa);
    const ys = iskry.map((s) => s.y);
    // spojrzenie z góry (pochylenie 0,22 rad) podnosi i obniża punkty o |z|·sin(0,22)·skala
    expect(Math.max(...ys)).toBeLessThan(podstawa[1] + 0.8 * 0.22 * 50 + 1);
    expect(Math.min(...ys)).toBeGreaterThan(podstawa[1] - 2.2 * 50);
    for (const s of iskry) {
      expect(s.a).toBeGreaterThan(0);
      expect(s.a).toBeLessThanOrEqual(1);
    }
  });

  it("dwoje świecących oczu, czerwono-złote, najjaśniejsze w klatce", () => {
    const iskry = rzutujKoze(K, 0.6, 0, 0, 50, podstawa);
    const oczy = iskry.filter((s) => s.s > 1);
    expect(oczy).toHaveLength(OCZY.length);
    for (const o of oczy) {
      expect(o.r).toBe(1);
      expect(o.b).toBeLessThan(0.3);
      expect(o.a).toBe(1);
    }
  });

  it("kiwnięcie obniża oczy (obrót głowy wokół karku), tułów zostaje", () => {
    const oko = (k: number) => {
      const iskry = rzutujKoze(K, 0, 0, k, 50, podstawa);
      return iskry.filter((s) => s.s > 1)[0]?.y ?? Number.NaN;
    };
    // oko leży przed karkiem i pod nim: obrót o +0,1 rad przesuwa je w dół ekranu
    expect(OCZY[0]?.[0] as number).toBeGreaterThan(KARK[0]);
    expect(oko(0.1)).toBeGreaterThan(oko(0));
    const zad = (k: number) => {
      const iskry = rzutujKoze(K, 0, 0, k, 50, podstawa).filter((s) => s.s === 1);
      return Math.min(...iskry.map((s) => s.x));
    };
    expect(zad(0.1)).toBeCloseTo(zad(0), 6);
  });

  it("rogi złote (akcent), reszta w barwie lodu", () => {
    const iskry = rzutujKoze(K, 0.6, 0, 0, 50, podstawa).filter((s) => s.s === 1);
    const zlote = iskry.filter((s) => s.r > s.b + 0.3).length;
    expect(zlote / iskry.length).toBeGreaterThan(0.05);
    expect(zlote / iskry.length).toBeLessThan(0.5);
  });
});
