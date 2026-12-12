/**
 * Tło miejsca jako cząstki (fala 3, prośba właściciela 11.12.2026: „niech to się rozpada
 * w cząstki”): jasne piksele obrazu tła (`public/kino/*.webp`) stają się cząstkami w tym samym
 * miejscu ekranu, w którym CSS rysuje obraz (`background-size: cover`, `background-position`),
 * więc w przejściu tło nie znika, tylko rozsypuje się w pył, a nowe tło składa się z pyłu.
 *
 * Część czysta (położenie obrazu w warstwie, przeliczenie próbki na ekran, wybór pikseli) jest
 * testowana w `tlo.test.ts`; wczytanie obrazu do płótna działa tylko w przeglądarce.
 */
import { type Budowa, ROLA } from "@/lib/kino/uklad";

/** Składowa `background-position` po rozwiązaniu przez przeglądarkę: procent albo piksele. */
export type Pozycja = { procent: boolean; wartosc: number };

/** Odczyt wartości `background-position-x/y` z `getComputedStyle` (np. „50%”, „194.4px”).
 * Czego nie da się odczytać (np. `calc(…)`), to środek (50%). */
export function pozycja(tekst: string): Pozycja {
  const t = tekst.trim().split(",")[0]?.trim() ?? "";
  const m = /^(-?\d+(?:\.\d+)?)(%|px)$/.exec(t);
  if (!m) return { procent: true, wartosc: 50 };
  return { procent: m[2] === "%", wartosc: Number(m[1]) };
}

/** Szerokość obrazu z `background-size` po rozwiązaniu przez przeglądarkę („1555.2px auto”);
 * `null` dla `cover` i wartości bez px (wtedy obraz pokrywa warstwę). */
export function szerokoscTla(tekst: string): number | null {
  const m = /^(\d+(?:\.\d+)?)px(?:\s+auto)?$/.exec(tekst.trim().split(",")[0]?.trim() ?? "");
  return m ? Number(m[1]) : null;
}

/** Prostokąt obrazu w warstwie (px warstwy): `background-size: cover` albo, gdy podano
 * `szerokosc`, obraz tej szerokości z zachowaniem proporcji (`<szer>px auto`). */
export function okladka(
  szerWarstwy: number,
  wysWarstwy: number,
  szerObrazu: number,
  wysObrazu: number,
  x: Pozycja,
  y: Pozycja,
  szerokosc: number | null = null,
): { x: number; y: number; w: number; h: number } {
  const s =
    szerokosc !== null
      ? szerokosc / szerObrazu
      : Math.max(szerWarstwy / szerObrazu, wysWarstwy / wysObrazu);
  const w = szerObrazu * s;
  const h = wysObrazu * s;
  return {
    // „+ 0”: bez −0 przy pozycji 0% (ten sam punkt, prostsze porównania)
    x: (x.procent ? ((szerWarstwy - w) * x.wartosc) / 100 : x.wartosc) + 0,
    y: (y.procent ? ((wysWarstwy - h) * y.wartosc) / 100 : y.wartosc) + 0,
    w,
    h,
  };
}

/** Próbki obrazu: [u, v, r, g, b, a] na próbkę; u, v w 0..1 obrazu, kolor 0..1. */
export type ProbkiTla = { szer: number; wys: number; dane: Float32Array; liczba: number };

/**
 * Wybór jasnych pikseli (RGBA 0..255, wiersz po wierszu): piksel przechodzi z szansą rosnącą
 * z jasnością (ciemne tło nie daje cząstek), z losowym przesunięciem w obrębie piksela.
 * Najwyżej `maks` próbek (równomierny wybór, gdy jest więcej).
 */
export function wybierzJasne(
  piksele: Uint8ClampedArray,
  szer: number,
  wys: number,
  maks: number,
  los: () => number,
): ProbkiTla {
  const kandydaci: number[] = [];
  for (let y = 0; y < wys; y++) {
    for (let x = 0; x < szer; x++) {
      const o = (y * szer + x) * 4;
      const r = (piksele[o] as number) / 255;
      const g = (piksele[o + 1] as number) / 255;
      const b = (piksele[o + 2] as number) / 255;
      const jasnosc = 0.3 * r + 0.59 * g + 0.11 * b;
      if (jasnosc < 0.06) continue;
      if (los() > Math.min(1, (jasnosc * 1.8) ** 1.4)) continue;
      kandydaci.push(x, y, r, g, b, Math.min(1, jasnosc * 2.2));
    }
  }
  const ile = kandydaci.length / 6;
  const liczba = Math.min(maks, ile);
  const krok = ile / Math.max(1, liczba);
  const dane = new Float32Array(liczba * 6);
  for (let k = 0; k < liczba; k++) {
    const i = Math.floor(k * krok) * 6;
    dane[k * 6] = ((kandydaci[i] as number) + los()) / szer;
    dane[k * 6 + 1] = ((kandydaci[i + 1] as number) + los()) / wys;
    for (let c = 2; c < 6; c++) dane[k * 6 + c] = kandydaci[i + c] as number;
  }
  return { szer, wys, dane, liczba };
}

/** Warstwa tła na ekranie: obraz w px warstwy i przeliczenie warstwy na ekran. */
export type WarstwaTla = {
  /** prostokąt obrazu w px warstwy (bez przekształceń CSS) */
  obraz: { x: number; y: number; w: number; h: number };
  /** lewy górny róg warstwy na ekranie i skala (z `getBoundingClientRect` / `offsetWidth`) */
  ekran: { x: number; y: number; skala: number };
  /** mnożnik jasności z `filter: brightness(…)` warstwy */
  jasnosc: number;
};

/** Próbka (u, v) obrazu → punkt ekranu. */
export function naEkranie(w: WarstwaTla, u: number, v: number): [number, number] {
  return [
    w.ekran.x + (w.obraz.x + u * w.obraz.w) * w.ekran.skala,
    w.ekran.y + (w.obraz.y + v * w.obraz.h) * w.ekran.skala,
  ];
}

/**
 * Cząstki tła: `ile` próbek w ich miejscu na ekranie (rola panel: widoczne w przejściu, po
 * złożeniu widoku gasną, bo w spoczynku tło rysuje CSS). `przewiniecie`: strona jest
 * przewinięta o tyle px (cząstki paneli żyją we współrzędnych strony). Próbki poza ekranem
 * są pomijane.
 */
export function czastkiTla(
  b: Budowa,
  p: ProbkiTla,
  w: WarstwaTla,
  ile: number,
  szer: number,
  wys: number,
  przewiniecie: number,
  los: () => number,
): void {
  if (p.liczba === 0 || ile <= 0) return;
  const krok = Math.max(1, p.liczba / ile);
  const start = los() * krok;
  for (let f = start; f < p.liczba && b.wolne > 0; f += krok) {
    const o = Math.floor(f) * 6;
    const [x, y] = naEkranie(w, p.dane[o] as number, p.dane[o + 1] as number);
    if (x < -8 || x > szer + 8 || y < -8 || y > wys + 8) continue;
    const j = w.jasnosc;
    b.dodaj(
      [x, y + przewiniecie, x, y + przewiniecie],
      [0, 0, 0.8, 1.2 + los() * 1.4],
      [
        Math.min(1, (p.dane[o + 2] as number) * j * 1.1),
        Math.min(1, (p.dane[o + 3] as number) * j * 1.1),
        Math.min(1, (p.dane[o + 4] as number) * j * 1.1),
        (p.dane[o + 5] as number) * 0.8,
      ],
      0.6,
      ROLA.panel,
    );
  }
}

/** Mnożnik z `filter` warstwy („brightness(0.72)”; inne filtry i brak: 1). */
export function jasnoscFiltra(filtr: string): number {
  const m = /brightness\((\d+(?:\.\d+)?)(%?)\)/.exec(filtr);
  if (!m) return 1;
  const v = Number(m[1]);
  return m[2] === "%" ? v / 100 : v;
}

/** Adres pierwszego obrazu z `background-image` (gradienty pomijane). */
export function adresObrazu(tlo: string): string | null {
  const m = /url\(["']?([^"')]+)["']?\)/.exec(tlo);
  return m ? (m[1] as string) : null;
}

const pamiec = new Map<string, Promise<ProbkiTla | null>>();

/** Próbki obrazu tła (w przeglądarce; raz na adres). Szerokość próbkowania 480 px. */
export function probkujTlo(adres: string, los: () => number): Promise<ProbkiTla | null> {
  const gotowe = pamiec.get(adres);
  if (gotowe) return gotowe;
  const obietnica = new Promise<ProbkiTla | null>((ok) => {
    const img = new Image();
    img.decoding = "async";
    img.onload = () => {
      try {
        const szer = 480;
        const wys = Math.max(1, Math.round((img.naturalHeight / img.naturalWidth) * szer));
        const c = document.createElement("canvas");
        c.width = szer;
        c.height = wys;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        if (!ctx) return ok(null);
        ctx.drawImage(img, 0, 0, szer, wys);
        ok(wybierzJasne(ctx.getImageData(0, 0, szer, wys).data, szer, wys, 60000, los));
      } catch {
        ok(null);
      }
    };
    img.onerror = () => ok(null);
    img.src = adres;
  });
  pamiec.set(adres, obietnica);
  return obietnica;
}

/**
 * Pas tła zakładki (fala 4, prośba właściciela 12.12.2026: „trzeba zachować odpowiednie odstępy
 * od góry … tak aby ta grafika w tle ładnie się prezentowała”): obraz pasa (proporcja
 * `proporcja`, `scripts/tla.mjs`) leży tuż pod nagłówkiem, a tytuł zakładki zaczyna się pod
 * motywem. Warstwa tła wystaje o 4% z każdej strony i w spoczynku ma skalę `skala` wokół środka
 * ekranu, więc położenie w warstwie (`y`, px warstwy) liczymy wstecz z położenia na ekranie.
 *
 * - `szer`: szerokość obrazu w warstwie (px; telefon w pionie: `powiekszenie` razy szerzej,
 *   środek pasa);
 * - `y`: górna krawędź obrazu w warstwie (px), tak by wiersz `gora` obrazu (ułamek wysokości)
 *   wypadł na ekranie na `naglowekDol`;
 * - `tytul`: położenie na ekranie (px) wiersza `dol` obrazu, czyli miejsce na tytuł.
 */
export function ulozPas(o: {
  szerOkna: number;
  wysOkna: number;
  szerWarstwy: number;
  wysWarstwy: number;
  skala: number;
  naglowekDol: number;
  proporcja: number;
  powiekszenie: number;
  gora: number;
  dol: number;
}): { szer: number; y: number; tytul: number } {
  const szer = o.szerWarstwy * o.powiekszenie;
  const wys = szer / o.proporcja;
  const doWarstwy = (yEkranu: number) => (yEkranu - o.wysOkna / 2) / o.skala + o.wysWarstwy / 2;
  const naEkran = (yWarstwy: number) => o.wysOkna / 2 + (yWarstwy - o.wysWarstwy / 2) * o.skala;
  const y = doWarstwy(o.naglowekDol) - o.gora * wys;
  return { szer, y, tytul: naEkran(y + o.dol * wys) };
}
