/**
 * Kształty cząstek kinowego frontendu (wizja „Grań”, `docs/frontend-kinowy/wizja.md`).
 *
 * Czyste funkcje, bez DOM i WebGL: każdy kształt to zestaw cząstek z pozycją, ruchem, kolorem
 * i rolą. Silnik (`silnik.ts`) liczy z tego obraz jako funkcję czasu, więc te same dane dają
 * zawsze ten sam obraz (nagrania klatka po klatce).
 *
 * Zasada przewodnia: cząstka, która niesie dane, jest jednym możliwym scenariuszem albo jednym
 * punktem danych z API. Cząstki dekoracyjne (pył, wiatr, wypełnienie paneli w przejściu) nie
 * udają danych.
 */
import { cenaZLiczby } from "@/lib/format";
import type { Quantiles } from "@/lib/typy";

/** Rola cząstki: tło ekranu (nie przewija się), panel (znika po złożeniu widoku), dane. */
export const ROLA = { tlo: 0, panel: 1, dane: 2 } as const;
export type Rola = (typeof ROLA)[keyof typeof ROLA];

/** Liczba liczb na cząstkę w każdej tablicy kształtu. */
export const POLA = 4;

/**
 * Kształt: `n` cząstek; dla cząstki i:
 * - `tor`  [x0, y0, x1, y1] w pikselach CSS (strona albo ekran, zależnie od roli);
 * - `ruch` [prędkość (obiegi toru na s, 0 = stoi w x0,y0), faza 0..1, drganie px, rozmiar px];
 * - `kolor` [r, g, b, krycie] 0..1;
 * - `cechy` [blask 0..1 (0 = ostra kropka, 1 = miękkie światło), rola, 0, 0].
 */
export type Ksztalt = {
  n: number;
  tor: Float32Array;
  ruch: Float32Array;
  kolor: Float32Array;
  cechy: Float32Array;
};

export type Rgba = readonly [number, number, number, number];

/** Paleta sceny: chłodna (lód, mgła, granat); złoto tylko jako akcent. */
export const BARWY = {
  lod: [0.86, 0.92, 1.0, 0.9],
  mgla: [0.62, 0.74, 0.95, 0.34],
  panel: [0.78, 0.86, 1.0, 0.42],
  snieg: [0.92, 0.95, 1.0, 0.55],
  strumien: [0.62, 0.8, 1.0, 0.8],
  zloto: [0.95, 0.72, 0.29, 1.0],
} as const satisfies Record<string, Rgba>;

/** Generator liczb losowych z ziarnem (mulberry32): ten sam obraz przy każdym uruchomieniu. */
export function losowe(ziarno: number): () => number {
  let a = ziarno >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Zbieracz cząstek do kształtu o stałej pojemności. */
export class Budowa {
  readonly n: number;
  private i = 0;
  readonly tor: Float32Array;
  readonly ruch: Float32Array;
  readonly kolor: Float32Array;
  readonly cechy: Float32Array;

  constructor(n: number) {
    this.n = n;
    this.tor = new Float32Array(n * POLA);
    this.ruch = new Float32Array(n * POLA);
    this.kolor = new Float32Array(n * POLA);
    this.cechy = new Float32Array(n * POLA);
  }

  get zajete(): number {
    return this.i;
  }

  get wolne(): number {
    return this.n - this.i;
  }

  dodaj(
    tor: readonly [number, number, number, number],
    ruch: readonly [number, number, number, number],
    kolor: Rgba,
    blask: number,
    rola: Rola,
    luk = 0,
  ): boolean {
    if (this.i >= this.n) return false;
    const o = this.i * POLA;
    this.tor.set(tor, o);
    this.ruch.set(ruch, o);
    this.kolor.set(kolor, o);
    this.cechy[o] = blask;
    this.cechy[o + 1] = rola;
    this.cechy[o + 2] = luk;
    this.i += 1;
    return true;
  }

  /** Reszta pojemności: niewidoczne cząstki rozsiane po ekranie (krycie 0), żeby w przejściu
   * nie wylatywały z jednego punktu. */
  dopelnij(szer: number, wys: number, los: () => number): Ksztalt {
    while (this.i < this.n) {
      const x = los() * szer;
      const y = los() * wys;
      this.dodaj([x, y, x, y], [0, 0, 0, 1], [0, 0, 0, 0], 0, ROLA.tlo);
    }
    return { n: this.n, tor: this.tor, ruch: this.ruch, kolor: this.kolor, cechy: this.cechy };
  }
}

export type Prostokat = { x: number; y: number; w: number; h: number };

/**
 * Punkt fotografii tła (ułamki kadru) na ekranie. Warstwa tła wystaje o `zapas` z każdej strony
 * ekranu i jest przeskalowana o `skala` wokół środka ekranu (spoczynek: 1,06). Zdjęcie jest
 * wpisane jak `background-size: cover`: wyśrodkowane, a gdy `przesuniecie` > 0, jego górna
 * krawędź leży `przesuniecie` · wysokość warstwy poniżej górnej krawędzi warstwy
 * (`background-position: center top <przesunięcie>`; kadry mają czarną górę, więc bez szwu).
 */
export function punktPlyty(
  punkt: readonly [number, number],
  proporcja: number,
  szer: number,
  wys: number,
  skala = 1.06,
  zapas = 0.04,
  przesuniecie = 0,
): [number, number] {
  const w = szer * (1 + 2 * zapas);
  const h = wys * (1 + 2 * zapas);
  const iw = Math.max(w, h * proporcja);
  const ih = iw / proporcja;
  const gora = przesuniecie > 0 ? -wys * zapas + przesuniecie * h : wys / 2 - ih / 2;
  return [
    szer / 2 + (punkt[0] - 0.5) * iw * skala,
    wys / 2 + (gora + punkt[1] * ih - wys / 2) * skala,
  ];
}

/**
 * Odstęp nad tytułem pierwszego ekranu (strona główna, Przegląd rynku) na telefonie w pionie:
 * tytuł zaczyna się `margines` px pod dolną krawędzią grani (`dolGrani`, px od góry ekranu
 * przy stronie przewiniętej na samą górę), a nie stałe 36vh niżej (zrzut 390 px z 11.12.2026:
 * ok. 150 px pustego tła). `goraTytulu`: górna krawędź tytułu bez jego własnego odstępu.
 * Nigdy mniej niż `min`.
 */
export function odstepPodGrania(
  dolGrani: number,
  goraTytulu: number,
  margines = 16,
  min = 24,
): number {
  return Math.max(min, Math.round(dolGrani + margines - goraTytulu));
}

/** Pył zawieszony w powietrzu: początek intro, zanim złoży się koza. Dekoracja, nie dane. */
export function pyl(b: Budowa, n: number, szer: number, wys: number, los: () => number): void {
  for (let k = 0; k < n; k++) {
    const x = los() * szer;
    const y = los() * wys;
    const zloty = los() < 0.18;
    const kolor: Rgba = zloty ? [0.95, 0.75, 0.38, 0.35] : [0.8, 0.86, 0.95, 0.22];
    b.dodaj([x, y, x, y], [0, 0, 14, 1 + los() * 1.6], kolor, 1, ROLA.tlo);
  }
}

/** Próbki logo: pozycje 0..1 w prostokącie obrazu i kolory z pikseli (bez zmian). */
export type ProbkiLogo = {
  szer: number;
  wys: number;
  /** [x, y, r, g, b, a] na próbkę; x, y w pikselach obrazu */
  dane: Float32Array;
  liczba: number;
};

/**
 * Koza z logo: każda cząstka to piksel `logo.png` (kształt i kolor 1:1), wpisany w prostokąt
 * z zachowaniem proporcji. Gdy próbek jest więcej niż miejsca, brana jest co k-ta.
 */
export function koza(b: Budowa, probki: ProbkiLogo, cel: Prostokat, n: number): void {
  const skala = Math.min(cel.w / probki.szer, cel.h / probki.wys);
  const ox = cel.x + (cel.w - probki.szer * skala) / 2;
  const oy = cel.y + (cel.h - probki.wys * skala) / 2;
  const krok = Math.max(1, probki.liczba / n);
  const rozmiar = Math.max(1.4, skala * Math.sqrt(krok) * 1.75);
  for (let f = 0; f < probki.liczba && b.wolne > 0; f += krok) {
    const o = Math.floor(f) * 6;
    const x = ox + (probki.dane[o] as number) * skala;
    const y = oy + (probki.dane[o + 1] as number) * skala;
    const kolor: Rgba = [
      probki.dane[o + 2] as number,
      probki.dane[o + 3] as number,
      probki.dane[o + 4] as number,
      probki.dane[o + 5] as number,
    ];
    b.dodaj([x, y, x, y], [0, 0, 0.6, rozmiar], kolor, 0.15, ROLA.tlo);
  }
}

/** Wypełnienie szklanych paneli widoku: z tych cząstek składa się widok w przejściu, a po
 * złożeniu znikają (panel przejmuje DOM). Liczba na panel proporcjonalna do pola. */
export function panele(b: Budowa, prostokaty: Prostokat[], n: number, los: () => number): void {
  const pole = prostokaty.reduce((s, p) => s + p.w * p.h, 0);
  if (pole <= 0) return;
  for (const p of prostokaty) {
    const ile = Math.round((n * p.w * p.h) / pole);
    for (let k = 0; k < ile; k++) {
      // gęściej przy krawędziach: ramka panelu czytelna już w locie
      const brzeg = los() < 0.35;
      let x = p.x + los() * p.w;
      let y = p.y + los() * p.h;
      if (brzeg) {
        if (los() < 0.5) y = los() < 0.5 ? p.y : p.y + p.h;
        else x = los() < 0.5 ? p.x : p.x + p.w;
      }
      b.dodaj([x, y, x, y], [0, 0, 1.2, 1.4 + los() * 1.2], BARWY.panel, 0.6, ROLA.panel);
    }
  }
}

/**
 * Siła wiatru z poziomu ryzyka BTC (pogoda = reżim, wiatr = ryzyko; wizja „Grań”).
 * Brak oceny = bezwietrznie (nie wymyślamy ryzyka).
 */
export function silaWiatru(ryzyko: "niskie" | "podwyższone" | "wysokie" | null): number {
  if (ryzyko === null) return 0;
  return { niskie: 0.2, podwyższone: 0.55, wysokie: 1 }[ryzyko];
}

/** Wiatr ze śniegiem: im wyższe ryzyko, tym więcej i szybciej. Tło ekranu, nie przewija się. */
export function wiatr(b: Budowa, sila: number, szer: number, wys: number, los: () => number): void {
  if (sila <= 0) return;
  const n = Math.round(600 + 3400 * sila);
  for (let k = 0; k < n; k++) {
    const y0 = los() * wys * 1.2 - wys * 0.1;
    const spad = (0.12 + 0.18 * sila) * wys;
    const x0 = -0.15 * szer;
    const x1 = 1.15 * szer;
    const predkosc = (0.04 + 0.16 * sila) * (0.6 + los() * 0.8);
    b.dodaj(
      [x0, y0, x1, y0 + spad * (0.6 + los() * 0.8)],
      [predkosc, los(), 3 + 6 * sila, 1 + los() * 1.8],
      BARWY.snieg,
      1,
      ROLA.tlo,
    );
  }
}

/**
 * Dostawa danych: z każdej giełdy (OKX, Bybit) jeden miękki nurt światła płynie wzdłuż grani
 * do stacji. Tor to łuk (wygięcie w bok), nie prosta. Tło ekranu.
 */
export function strumienie(
  b: Budowa,
  zrodla: { od: [number, number]; luk: number }[],
  stacja: [number, number],
  n: number,
  los: () => number,
): void {
  const naZrodlo = Math.floor(n / Math.max(1, zrodla.length));
  for (const z of zrodla) {
    for (let k = 0; k < naZrodlo; k++) {
      // jeden wąski nurt światła na giełdę, leżący na grzbiecie: rozrzut w poprzek ~ normalny
      const g = (los() + los() + los() - 1.5) / 1.5;
      const szer = 7;
      const luk = z.luk * (0.85 + los() * 0.3) + g * szer;
      b.dodaj(
        [
          z.od[0],
          z.od[1] + g * szer * 0.6,
          stacja[0] + (los() - 0.5) * 10,
          stacja[1] + (los() - 0.5) * 6,
        ],
        [0.028 + los() * 0.03, los(), 1.2, 1 + los() * 1.3],
        BARWY.strumien,
        1,
        ROLA.tlo,
        luk,
      );
    }
  }
}

// ---------------------------------------------------------------------------------------------
// Stożek scenariuszy (Obserwatorium)

/** Kwantyle z API (zwroty logarytmiczne w 24 h) jako punkty węzłowe funkcji kwantylowej. */
export const WEZLY: readonly (readonly [number, keyof Quantiles])[] = [
  [0.05, "q05"],
  [0.25, "q25"],
  [0.5, "q50"],
  [0.75, "q75"],
  [0.95, "q95"],
];

/**
 * Funkcja kwantylowa zwrotu logarytmicznego: liniowa między kwantylami z API, tylko w paśmie
 * 5–95% (poza nim API nic nie mówi, więc cząstek tam nie ma).
 */
export function kwantyl(q: Quantiles, u: number): number {
  const p = Math.min(0.95, Math.max(0.05, u));
  for (let i = 1; i < WEZLY.length; i++) {
    const [u1, k1] = WEZLY[i] as readonly [number, keyof Quantiles];
    if (p <= u1) {
      const [u0, k0] = WEZLY[i - 1] as readonly [number, keyof Quantiles];
      const t = (p - u0) / (u1 - u0);
      // postać a(1 − t) + b·t: w węźle (t = 0 albo 1) dokładnie wartość z API
      return q[k0] * (1 - t) + q[k1] * t;
    }
  }
  return q.q95;
}

/** Układ wykresu stożka w jednostkach 0..1 (x w prawo, y w dół): ten sam dla cząstek
 * (po przeskalowaniu do prostokąta) i dla podpisów w SVG. */
export type UkladStozka = {
  /** x końca historii = chwila oceny */
  x0: number;
  /** x horyzontu 24 h */
  x1: number;
  /** y ceny (0 = góra) */
  y: (cena: number) => number;
  min: number;
  max: number;
};

/** Węższy obszar niż ten (px) dostaje więcej miejsca na podpisy po prawej (telefon). */
export const STOZEK_WASKI = 640;
/** Wąski obszar: podpis granicy to sama cena (13 px, cyfry tabelaryczne); szerokość znaku
 * z zapasem, odstęp od kreski horyzontu i margines prawej krawędzi (px). */
export const PODPIS_WASKI = { znak: 7.8, odstep: 12, margines: 6 } as const;

/** Szerokość (px) najdłuższego podpisu ceny granicy na wąskim obszarze. */
export function szerokoscPodpisow(zamkniecie: number, q: Quantiles): number {
  const dl = Math.max(
    ...(["q05", "q50", "q95"] as const).map((k) => cenaZLiczby(zamkniecie * Math.exp(q[k])).length),
  );
  return dl * PODPIS_WASKI.znak;
}

export function ukladStozka(
  zamkniecia: number[],
  zamkniecie: number,
  q: Quantiles,
  szerokosc = 1000,
): UkladStozka {
  const waski = szerokosc < STOZEK_WASKI;
  const ceny = [...zamkniecia, zamkniecie * Math.exp(q.q05), zamkniecie * Math.exp(q.q95)];
  const lo = Math.min(...ceny);
  const hi = Math.max(...ceny);
  const zapas = (hi - lo) * 0.08 || zamkniecie * 0.01;
  const min = lo - zapas;
  const max = hi + zapas;
  // telefon (fala 4, uwaga właściciela 12.12.2026: „chujowo się rozkłada”): horyzont tak
  // daleko w prawo, jak pozwala najdłuższy podpis ceny (sama cena, nazwy są w liście pod
  // wykresem), zamiast stałych 0,6 z dwuwierszowymi podpisami, które ściskały wykres
  const x1Waski = Math.min(
    0.86,
    Math.max(
      0.6,
      1 -
        (szerokoscPodpisow(zamkniecie, q) + PODPIS_WASKI.odstep + PODPIS_WASKI.margines) /
          szerokosc,
    ),
  );
  return {
    x0: waski ? x1Waski * 0.56 : 0.5,
    x1: waski ? x1Waski : 0.78,
    min,
    max,
    y: (cena: number) => 0.06 + 0.86 * (1 - (cena - min) / (max - min)),
  };
}

/** Linia historii ceny (72 h przed oceną) jako grań z cząstek; ostatni punkt to cena oceny. */
export function historia(
  b: Budowa,
  zamkniecia: number[],
  u: UkladStozka,
  r: Prostokat,
  n: number,
  los: () => number,
): void {
  const k = zamkniecia.length;
  if (k < 2) return;
  for (let i = 0; i < n; i++) {
    const s = los();
    const pos = s * (k - 1);
    const j = Math.min(k - 2, Math.floor(pos));
    const t = pos - j;
    const cena = (zamkniecia[j] as number) * (1 - t) + (zamkniecia[j + 1] as number) * t;
    const x = r.x + r.w * (s * u.x0);
    const y = r.y + r.h * u.y(cena) + (los() - 0.5) * 1.5;
    b.dodaj([x, y, x, y], [0, 0, 0.5, 1.3 + los()], BARWY.lod, 0.5, ROLA.dane);
  }
}

/**
 * Scenariusze ceny na 24 h: cząstka i ma poziom u_i równomiernie z [0,05; 0,95], cenę końcową
 * zamkniecie · exp(kwantyl(u_i)) i płynie od ceny oceny do horyzontu. Gęstość mgły w pionie
 * = prawdopodobieństwo z kwantyli API. Zwraca ceny końcowe (do testu).
 */
export function stozek(
  b: Budowa,
  zamkniecie: number,
  q: Quantiles,
  u: UkladStozka,
  r: Prostokat,
  n: number,
  los: () => number,
): Float64Array {
  const konce = new Float64Array(n);
  const x0 = r.x + r.w * u.x0;
  const y0 = r.y + r.h * u.y(zamkniecie);
  const x1 = r.x + r.w * u.x1;
  for (let i = 0; i < n; i++) {
    const poziom = 0.05 + 0.9 * ((i + los()) / n);
    const cena = zamkniecie * Math.exp(kwantyl(q, poziom));
    konce[i] = cena;
    const y1 = r.y + r.h * u.y(cena);
    // mediana złotym akcentem, reszta chłodna mgła
    const mediana = Math.abs(poziom - 0.5) < 0.012;
    b.dodaj(
      [x0, y0, x1, y1],
      [0.07 + los() * 0.05, los(), 0.6, mediana ? 2.2 : 3 + los() * 4],
      mediana ? BARWY.zloto : BARWY.mgla,
      // mgła sumuje światło: gdzie scenariuszy gęściej, tam jaśniej (gęstość = prawdopodobieństwo)
      mediana ? 0.4 : 1,
      ROLA.dane,
    );
  }
  return konce;
}

// ---------------------------------------------------------------------------------------------
// Stół reliefowy (Laboratorium)

/**
 * Wspólna skala reliefu: teren (cena albo kapitał „kup i trzymaj”) i trasa strategii (krzywa
 * kapitału) w tych samych jednostkach, więc trasa pod terenem = strategia gorsza niż
 * „kup i trzymaj” w tej chwili. `y` daje 0 na szczycie pasma i 1 u jego podstawy.
 */
export type UkladReliefu = { min: number; max: number; y: (v: number) => number };

export function ukladReliefu(teren: number[], trasa: number[] | null): UkladReliefu {
  let lo = Number.POSITIVE_INFINITY;
  let hi = Number.NEGATIVE_INFINITY;
  for (const v of trasa ? [...teren, ...trasa] : teren) {
    if (!Number.isFinite(v)) continue;
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (!Number.isFinite(lo)) {
    lo = 0;
    hi = 1;
  }
  const zapas = (hi - lo) * 0.06 || Math.abs(hi) * 0.01 || 1;
  const min = lo - zapas;
  const max = hi + zapas;
  return { min, max, y: (v: number) => 1 - (v - min) / (max - min) };
}

/** Liczba warstw reliefu: przednia = dokładne dane, tylne = coraz gładsze echo w głębi. */
export const WARSTWY_RELIEFU = 14;

/**
 * Punkt reliefu w ułamkach prostokąta panelu: `s` 0..1 wzdłuż czasu, `v` wartość, `d`
 * głębokość 0 (przód) .. 1 (tył). Warstwa w głębi leży wyżej, jest niższa i węższa
 * (perspektywa stołu). Ten sam wzór dla cząstek i podpisów w SVG.
 */
export function naReliefie(s: number, v: number, d: number, u: UkladReliefu): [number, number] {
  const dol = 0.95 - 0.5 * d;
  const wys = 0.56 * (1 - 0.5 * d);
  const x = 0.5 + (0.03 + 0.94 * s - 0.5) * (1 - 0.3 * d);
  return [x, dol - wys + wys * u.y(v)];
}

/** Wartość szeregu w punkcie s 0..1 (liniowo między próbkami). */
function wartoscW(seria: ArrayLike<number>, s: number): number {
  const k = seria.length;
  if (k === 1) return seria[0] as number;
  const pos = Math.min(1, Math.max(0, s)) * (k - 1);
  const j = Math.min(k - 2, Math.floor(pos));
  const t = pos - j;
  return (seria[j] as number) * (1 - t) + (seria[j + 1] as number) * t;
}

/** Średnia krocząca (okno 2·pol + 1, przycięte na brzegach): gładsza grań w głębi. */
export function wygladz(seria: number[], pol: number): number[] {
  if (pol <= 0) return seria;
  const k = seria.length;
  const suma = new Float64Array(k + 1);
  for (let i = 0; i < k; i++) suma[i + 1] = (suma[i] as number) + (seria[i] as number);
  return seria.map((_, i) => {
    const a = Math.max(0, i - pol);
    const b = Math.min(k - 1, i + pol);
    return ((suma[b + 1] as number) - (suma[a] as number)) / (b - a + 1);
  });
}

/**
 * Teren z historii: warstwy grani w głębi stołu. Przednia warstwa leży dokładnie na danych
 * (żadnego wygładzania), tylne są tą samą historią coraz mocniej wygładzoną (w głębi trend
 * coraz dłuższy), ciemniejszą w głębi; nic poza danymi. Pod przednią
 * granią rzadki, ledwie widoczny pył bryły terenu. Rola: dane (przewija się z panelem).
 */
export function relief(
  b: Budowa,
  teren: number[],
  u: UkladReliefu,
  r: Prostokat,
  n: number,
  los: () => number,
): void {
  const k = teren.length;
  if (k < 2) return;
  const nPrzod = Math.round(n * 0.34);
  const nBryla = Math.round(n * 0.08);
  const nGlebia = n - nPrzod - nBryla;
  const naWarstwe = Math.floor(nGlebia / (WARSTWY_RELIEFU - 1));
  for (let w = 0; w < WARSTWY_RELIEFU; w++) {
    const d = w / (WARSTWY_RELIEFU - 1);
    const seria = d === 0 ? teren : wygladz(teren, Math.round(d * k * 0.05));
    const ile = d === 0 ? nPrzod : naWarstwe;
    const kolor: Rgba = [0.7 + 0.16 * (1 - d), 0.82 + 0.1 * (1 - d), 1, 0.82 - 0.66 * d];
    for (let i = 0; i < ile; i++) {
      const s = los();
      const [fx, fy] = naReliefie(s, wartoscW(seria, s), d, u);
      const x = r.x + r.w * fx;
      const y = r.y + r.h * fy;
      b.dodaj(
        [x, y, x, y],
        [0, 0, d === 0 ? 0.3 : 0.8, d === 0 ? 1.2 + los() * 0.8 : 1 + los() * 1.2],
        kolor,
        d === 0 ? 0.45 : 1,
        ROLA.dane,
      );
    }
  }
  for (let i = 0; i < nBryla; i++) {
    const s = los();
    const [fx, fy] = naReliefie(s, wartoscW(teren, s), 0, u);
    const x = r.x + r.w * fx;
    const y = r.y + r.h * (fy + (0.95 - fy) * los());
    b.dodaj([x, y, x, y], [0, 0, 1.5, 1 + los()], [0.62, 0.74, 0.95, 0.16], 1, ROLA.dane);
  }
}

/**
 * Trasa strategii po stole: krzywa kapitału (wynik testu z API) w tej samej skali co teren.
 * Złota linia z iskrami płynącymi w kierunku czasu; jedyny złoty akcent zakładki. Zwraca
 * wartości w punktach cząstek (do testu).
 */
export function trasaKapitalu(
  b: Budowa,
  trasa: number[],
  u: UkladReliefu,
  r: Prostokat,
  n: number,
  los: () => number,
): Float64Array {
  const wartosci = new Float64Array(n);
  if (trasa.length < 2) return wartosci;
  for (let i = 0; i < n; i++) {
    const s = (i + los()) / n;
    const v = wartoscW(trasa, s);
    wartosci[i] = v;
    const [fx, fy] = naReliefie(s, v, 0, u);
    const x = r.x + r.w * fx;
    const y = r.y + r.h * fy;
    if (los() < 0.22) {
      // iskra: krótki odcinek trasy przebiegany w kierunku czasu
      const s1 = Math.min(1, s + 0.025);
      const [gx, gy] = naReliefie(s1, wartoscW(trasa, s1), 0, u);
      b.dodaj(
        [x, y, r.x + r.w * gx, r.y + r.h * gy],
        [0.3 + los() * 0.3, los(), 0.2, 1.8 + los() * 0.8],
        [1, 0.82, 0.45, 0.9],
        0.8,
        ROLA.dane,
      );
    } else {
      b.dodaj([x, y, x, y], [0, 0, 0.2, 1.5 + los() * 0.6], BARWY.zloto, 0.4, ROLA.dane);
    }
  }
  return wartosci;
}

// ---------------------------------------------------------------------------------------------
// Stacja kalibracji (Metody i wiarygodność)

/** Tor agenta w wyścigu z punktem odniesienia: prostokąt pasa i przewaga z API (albo brak). */
export type TorStacji = { prost: Prostokat; przewaga: number | null };

/**
 * Odczyt przyrządu: x punktu agenta na pasie, ten sam wzór co pozycja kozy w dawnym `WyscigKoz`
 * (50% = punkt odniesienia, brzeg pasa = ±zakres).
 */
export function xOdczytu(t: TorStacji, zakres: number): number | null {
  if (t.przewaga === null) return null;
  return t.prost.x + t.prost.w * (0.5 + (t.przewaga / zakres) * 0.5);
}

/**
 * Stacja kalibracji: w każdym torze pionowy południk punktu odniesienia (prosta częstość
 * wzrostów z historii), ślad od południka do odczytu i igła odczytu na pozycji przewagi
 * Briera agenta. Długość śladu = przewaga (dane z API); złoto tylko u agenta lepszego od
 * punktu odniesienia, gorszy zostaje chłodny. Agent bez oceny kierunku nie ma odczytu.
 * Zwraca x odczytów (do testu).
 */
export function odczyty(
  b: Budowa,
  tory: TorStacji[],
  zakres: number,
  n: number,
  los: () => number,
): (number | null)[] {
  if (tory.length === 0) return [];
  const nPoludnik = Math.round(n * 0.18);
  for (let i = 0; i < nPoludnik; i++) {
    const t = tory[i % tory.length] as TorStacji;
    const y = t.prost.y - 3 + (t.prost.h + 6) * los();
    const x = t.prost.x + t.prost.w / 2 + (los() - 0.5) * 1.5;
    b.dodaj([x, y, x, y], [0, 0, 0.3, 1 + los() * 0.9], [0.82, 0.9, 1, 0.7], 0.6, ROLA.dane);
  }
  const naTor = Math.floor((n - nPoludnik) / tory.length);
  return tory.map((t) => {
    const x1 = xOdczytu(t, zakres);
    if (x1 === null) return null;
    const lepszy = (t.przewaga as number) > 0;
    const y = t.prost.y + t.prost.h / 2;
    const x0 = t.prost.x + t.prost.w / 2;
    const kolorSladu: Rgba = lepszy ? [0.95, 0.72, 0.29, 0.8] : [0.62, 0.8, 1, 0.7];
    const kolorIgly: Rgba = lepszy ? BARWY.zloto : BARWY.lod;
    const nSlad = Math.abs(x1 - x0) > 2 ? Math.round(naTor * 0.55) : 0;
    for (let i = 0; i < nSlad; i++) {
      const g = (los() + los() + los() - 1.5) / 1.5;
      b.dodaj(
        [x0, y + g * 3, x1, y + g * 1.5],
        [0.14 + los() * 0.2, los(), 0.3, 1 + los() * 1.2],
        kolorSladu,
        0.8,
        ROLA.dane,
      );
    }
    // igła: ostra pionowa kreska przez cały tor, z lekką poświatą
    for (let i = 0; i < naTor - nSlad; i++) {
      const poswiata = los() < 0.15;
      const x = x1 + (los() - 0.5) * (poswiata ? 8 : 0.8);
      const yy = t.prost.y - 4 + (t.prost.h + 8) * los();
      b.dodaj(
        [x, yy, x, yy],
        [0, 0, poswiata ? 0.8 : 0.15, poswiata ? 1.6 + los() * 1.4 : 1.2 + los() * 0.8],
        kolorIgly,
        poswiata ? 1 : 0.35,
        ROLA.dane,
      );
    }
    return x1;
  });
}

// ---------------------------------------------------------------------------------------------
// Grań rynku (Panorama): zmiana ceny 24 h każdej pary jako słup warstwic

/** Pary z danymi o zmianie, od największego wzrostu do największego spadku (pary bez danych
 * o zmianie poza wykresem); kolejność jak w dotychczasowej „Grani rynku” (`szczyty`). */
export function kolejnoscGrani<T extends { zmiana: number | null }>(pary: T[]): T[] {
  return pary
    .filter((p) => p.zmiana !== null)
    .sort((a, b) => (b.zmiana as number) - (a.zmiana as number));
}

/** Słup na osi toru: `a` = początek, `l` = długość, w ułamkach osi liczonych od końca
 * dodatniego (góra toru pionowego, prawa strona poziomego). */
export type PozycjaSlupa = { a: number; l: number };

/** Najkrótszy słup (ułamek osi): para bez zmiany też jest widoczna na linii zera. */
export const MIN_SLUP = 0.012;

/**
 * Układ grani: jedna skala dla wszystkich par i obu kierunków (długość słupa proporcjonalna
 * do |zmiany|, największy wzrost sięga końca dodatniego, największy spadek ujemnego). Linia
 * zera dzieli oś w stosunku największego wzrostu do największego spadku.
 */
export function pozycjeGrani(zmiany: number[]): { zero: number; slupy: PozycjaSlupa[] } {
  const gora = Math.max(0, ...zmiany);
  const dol = Math.max(0, ...zmiany.map((v) => -v));
  const suma = gora + dol;
  const zero = suma === 0 ? 0.5 : gora / suma;
  const slupy = zmiany.map((v) => {
    const f = suma === 0 ? zero : (gora - v) / suma;
    let a = Math.min(f, zero);
    let l = Math.abs(f - zero);
    if (l < MIN_SLUP) {
      l = MIN_SLUP;
      a = Math.max(0, Math.min(1 - l, v >= 0 ? zero - l : zero));
    }
    return { a, l };
  });
  return { zero, slupy };
}

/**
 * Grań rynku z cząstek: w każdym torze (prostokąt z DOM) słup z poziomych warstwic od linii
 * zera do wartości zmiany 24 h, w tym samym „materiale” co grań w tle. Tor wyższy niż szeroki
 * = słup pionowy (wzrost w górę), inaczej poziomy (wzrost w prawo, telefon). Koniec przy
 * wartości jaśniejszy; wzrosty lodowe, spadki przygaszone. Złota tu nie ma: akcent wybranej
 * pary rysuje CSS. Zwraca współrzędną końca każdego słupa na osi toru (do testu).
 */
export function slupyGrani(
  b: Budowa,
  tory: Prostokat[],
  zmiany: number[],
  n: number,
  los: () => number,
): number[] {
  const m = Math.min(tory.length, zmiany.length);
  if (m === 0) return [];
  const { slupy } = pozycjeGrani(zmiany.slice(0, m));
  const sumaL = slupy.reduce((s, p) => s + p.l, 0);
  const konce: number[] = [];
  for (let i = 0; i < m; i++) {
    const r = tory[i] as Prostokat;
    const v = zmiany[i] as number;
    const { a, l } = slupy[i] as PozycjaSlupa;
    const pion = r.h >= r.w;
    // ułamki osi: koniec przy wartości i przy linii zera
    const fKoniec = v >= 0 ? a : a + l;
    const fZero = v >= 0 ? a + l : a;
    const naOsi = (f: number) => (pion ? r.y + f * r.h : r.x + (1 - f) * r.w);
    const p0 = naOsi(fZero);
    const p1 = naOsi(fKoniec);
    konce.push(p1);
    const srodek = pion ? r.x + r.w / 2 : r.y + r.h / 2;
    const grubosc = (pion ? r.w : r.h) * 0.56;
    const dlugosc = Math.abs(p1 - p0);
    // równe warstwice: cząstki co ~1,6 px w poprzek słupa (czyta się jak linia), linie co
    // ≥ 3,6 px wzdłuż, tyle linii, ile mieści przydział słupa (proporcjonalny do długości)
    const naLinie = Math.max(3, Math.round(grubosc / 1.6));
    const przydzial = Math.max(naLinie * 2, Math.round((n * 0.85 * l) / sumaL + (n * 0.15) / m));
    const linie = Math.max(
      2,
      Math.min(Math.floor(przydzial / naLinie), Math.round(dlugosc / 3.6) + 1),
    );
    const wzrost = v >= 0;
    for (let k = 0; k < linie; k++) {
      const t = k / (linie - 1);
      const czapka = k === linie - 1;
      const wzdluz = p0 + (p1 - p0) * t;
      const krycie = czapka ? 1 : 0.7 + 0.3 * t;
      const kolor: Rgba = wzrost ? [0.86, 0.92, 1, krycie] : [0.68, 0.8, 0.98, krycie * 0.9];
      for (let j = 0; j < naLinie; j++) {
        const wpoprzek = srodek + ((j + 0.5) / naLinie - 0.5) * grubosc + (los() - 0.5) * 0.3;
        const [x, y] = pion ? [wpoprzek, wzdluz] : [wzdluz, wpoprzek];
        b.dodaj(
          [x, y, x, y],
          [0, 0, czapka ? 0.4 : 0.1, czapka ? 2.4 + los() * 0.6 : 1.9 + los() * 0.3],
          kolor,
          czapka ? 0.6 : 0.12,
          ROLA.dane,
        );
      }
    }
  }
  return konce;
}
