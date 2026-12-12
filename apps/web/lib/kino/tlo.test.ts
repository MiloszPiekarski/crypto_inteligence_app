import { describe, expect, it } from "vitest";
import {
  adresObrazu,
  czastkiTla,
  jasnoscFiltra,
  naEkranie,
  okladka,
  pozycja,
  szerokoscTla,
  ulozPas,
  type WarstwaTla,
  wybierzJasne,
} from "@/lib/kino/tlo";
import { Budowa, losowe, ROLA } from "@/lib/kino/uklad";

describe("położenie obrazu tła jak w CSS (background-size: cover)", () => {
  it("odczyt pozycji: procent, piksele, a nieczytelne jako środek", () => {
    expect(pozycja("50%")).toEqual({ procent: true, wartosc: 50 });
    expect(pozycja("194.4px")).toEqual({ procent: false, wartosc: 194.4 });
    expect(pozycja("-12px")).toEqual({ procent: false, wartosc: -12 });
    expect(pozycja("calc(50% + 4px)")).toEqual({ procent: true, wartosc: 50 });
  });

  it("obraz 2:1 w warstwie 1:1: wysokość dopasowana, środek poziomo (liczone ręcznie)", () => {
    // warstwa 100 × 100, obraz 200 × 100: skala max(0,5; 1) = 1 → 200 × 100, x = (100 − 200)/2
    const o = okladka(100, 100, 200, 100, pozycja("50%"), pozycja("50%"));
    expect([o.x, o.y + 0, o.w, o.h]).toEqual([-50, 0, 200, 100]);
    // ten sam obraz przy lewej krawędzi
    expect(okladka(100, 100, 200, 100, pozycja("0%"), pozycja("50%")).x).toBe(0);
  });

  it("obraz zsunięty w dół o piksele (center top 72px): górna krawędź na 72 px", () => {
    // warstwa 1000 × 500, obraz 1600 × 900: skala max(0,625; 0,556) = 0,625 → 1000 × 562,5
    const o = okladka(1000, 500, 1600, 900, pozycja("50%"), pozycja("72px"));
    expect(o).toEqual({ x: 0, y: 72, w: 1000, h: 562.5 });
  });

  it("próbka na ekranie: warstwa przesunięta i przeskalowana", () => {
    const w: WarstwaTla = {
      obraz: { x: 0, y: 72, w: 1000, h: 562.5 },
      ekran: { x: -10, y: -20, skala: 1.06 },
      jasnosc: 1,
    };
    expect(naEkranie(w, 0, 0)).toEqual([-10, -20 + 72 * 1.06]);
    const [x, y] = naEkranie(w, 0.5, 1);
    expect(x).toBeCloseTo(-10 + 500 * 1.06, 9);
    expect(y).toBeCloseTo(-20 + (72 + 562.5) * 1.06, 9);
  });

  it("filtr jasności i adres obrazu z computed style", () => {
    expect(jasnoscFiltra("brightness(0.72)")).toBe(0.72);
    expect(jasnoscFiltra("brightness(80%)")).toBe(0.8);
    expect(jasnoscFiltra("none")).toBe(1);
    expect(adresObrazu('url("http://x/kino/start.webp"), radial-gradient(#000, #111)')).toBe(
      "http://x/kino/start.webp",
    );
    expect(adresObrazu("none")).toBeNull();
  });
});

describe("cząstki z jasnych pikseli tła", () => {
  /** Obraz 4 × 2: lewa połowa czarna, prawa biała. */
  const obraz = () => {
    const p = new Uint8ClampedArray(4 * 2 * 4);
    for (let y = 0; y < 2; y++)
      for (let x = 0; x < 4; x++) {
        const o = (y * 4 + x) * 4;
        const v = x >= 2 ? 255 : 0;
        p.set([v, v, v, 255], o);
      }
    return p;
  };

  it("ciemne piksele nie dają cząstek; jasne tak, w obrębie swojego piksela", () => {
    const pr = wybierzJasne(obraz(), 4, 2, 100, losowe(3));
    expect(pr.liczba).toBe(4);
    for (let k = 0; k < pr.liczba; k++) {
      const u = pr.dane[k * 6] as number;
      expect(u).toBeGreaterThanOrEqual(0.5);
      expect(u).toBeLessThanOrEqual(1);
      expect(pr.dane[k * 6 + 2]).toBe(1);
    }
  });

  it("limit liczby próbek", () => {
    const p = new Uint8ClampedArray(100 * 100 * 4).fill(255);
    expect(wybierzJasne(p, 100, 100, 500, losowe(1)).liczba).toBe(500);
  });

  it("cząstki tła mają rolę panelu (gasną po złożeniu widoku) i współrzędne strony", () => {
    const pr = wybierzJasne(obraz(), 4, 2, 100, losowe(3));
    const w: WarstwaTla = {
      obraz: { x: 0, y: 0, w: 400, h: 200 },
      ekran: { x: 0, y: 0, skala: 1 },
      jasnosc: 0.5,
    };
    const b = new Budowa(10);
    czastkiTla(b, pr, w, 10, 400, 200, 300, losowe(4));
    expect(b.zajete).toBe(4);
    for (let i = 0; i < b.zajete; i++) {
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.panel);
      // przewinięcie 300 px: y strony = y ekranu + 300
      expect(b.tor[i * 4 + 1] as number).toBeGreaterThanOrEqual(300);
      expect(b.tor[i * 4 + 1] as number).toBeLessThanOrEqual(500);
      // jasność filtra warstwy przenosi się na kolor
      expect(b.kolor[i * 4] as number).toBeCloseTo(0.55, 6);
    }
  });
});

describe("pas tła pod nagłówkiem (fala 4)", () => {
  it("szerokość z `background-size` w px; cover i inne wartości dają null", () => {
    expect(szerokoscTla("1555.2px auto")).toBe(1555.2);
    expect(szerokoscTla("900px")).toBe(900);
    expect(szerokoscTla("cover")).toBeNull();
    expect(szerokoscTla("50% auto")).toBeNull();
  });

  it("obraz o zadanej szerokości: skala z szerokości, wysokość z proporcji", () => {
    // obraz 2200 × 825 rozciągnięty do 1100 px: skala 0,5, wysokość 412,5
    const r = okladka(1000, 800, 2200, 825, pozycja("50%"), pozycja("120px"), 1100);
    expect(r).toEqual({ x: -50, y: 120, w: 1100, h: 412.5 });
  });

  it("wiersz `gora` obrazu na dolnej krawędzi nagłówka, tytuł na wierszu `dol` (ręcznie)", () => {
    // ekran 1440 × 900, warstwa 1555,2 × 972 (108%), skala 1,06, nagłówek do 165 px;
    // obraz 1555,2 × 583,2 (proporcja 8 : 3)
    const p = ulozPas({
      szerOkna: 1440,
      wysOkna: 900,
      szerWarstwy: 1555.2,
      wysWarstwy: 972,
      skala: 1.06,
      naglowekDol: 165,
      proporcja: 8 / 3,
      powiekszenie: 1,
      gora: 0.1,
      dol: 0.6,
    });
    // ekran 165 → warstwa (165 − 450) / 1,06 + 486 = 217,132…; minus 0,1 · 583,2 = 58,32
    expect(p.szer).toBeCloseTo(1555.2, 6);
    expect(p.y).toBeCloseTo((165 - 450) / 1.06 + 486 - 58.32, 6);
    // tytuł: wiersz 0,6 obrazu = 0,5 wysokości pod wierszem 0,1, na ekranie razy 1,06
    expect(p.tytul).toBeCloseTo(165 + 0.5 * 583.2 * 1.06, 6);
  });

  it("telefon: obraz szerszy od warstwy o powiększenie, środek pasa na ekranie", () => {
    const p = ulozPas({
      szerOkna: 390,
      wysOkna: 844,
      szerWarstwy: 421.2,
      wysWarstwy: 911.52,
      skala: 1.06,
      naglowekDol: 330,
      proporcja: 8 / 3,
      powiekszenie: 2.3,
      gora: 0.1,
      dol: 0.6,
    });
    expect(p.szer).toBeCloseTo(421.2 * 2.3, 6);
    expect(p.tytul).toBeCloseTo(330 + 0.5 * ((421.2 * 2.3) / (8 / 3)) * 1.06, 6);
  });
});
