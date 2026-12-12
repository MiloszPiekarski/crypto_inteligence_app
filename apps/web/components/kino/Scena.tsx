"use client";
/**
 * Scena kinowego frontendu (wizja „Grań”, docs/frontend-kinowy/wizja.md): wspólna dla
 * wszystkich zakładek (główny układ `app/layout.tsx`), więc płótno cząstek, tła
 * i nawigacja trwają przy przejściu między stronami. Baner porady jest jeden, z głównego
 * układu (nad `<main>`); scena prowadzi jego odnośnik do swojej zakładki Metod.
 *
 * Przejście między zakładkami: kliknięcie linku → widok rozpada się w chmurę („odlot”),
 * w tym czasie router pobiera nową stronę (dane z API), chmura dryfuje, dopóki strona nie
 * przyjdzie („czekanie”), potem cząstki składają się w nowy widok („przylot”). Do pominięcia
 * kliknięciem albo klawiszem Escape. Wewnątrz zakładki spokój: zmiana interwału wykresu
 * czy wyszukiwanie przebudowuje scenę po cichu, bez lotu.
 *
 * Wszystko, co się rusza, jest funkcją czasu `t`: pętla `requestAnimationFrame` podaje czas
 * zegara, a w trybie nagrania (`?nagranie=1`) skrypt nagrania przez `window.__kino`.
 * Bez WebGL2: bez cząstek, przejścia samym przenikaniem. Przy ograniczonym ruchu (ustawienie
 * systemu albo przełącznik „Animacje”): bez lotu cząstek, krótkie przenikanie.
 *
 * Poprawki interfejsu 10.12.2026 (pkt 2): na szczycie grani złota koza z logo (cząstki
 * z `logo.png` i ostry obraz nad nimi, z przesuwającym się połyskiem), grzbiet faluje o kilka
 * px (`lib/kino/fala.ts`), tło przesuwa się przy przewijaniu wolniej niż treść (paralaksa),
 * a przejście między zakładkami to przelot nad mapą: kadr odchyla się do widoku z góry
 * i oddala, chmura cząstek kręci się w wir, nowy kadr przybliża się i prostuje (ok. 1,5 s).
 *
 * Fala 2 (prośba właściciela 11.12.2026: „przy zmianie zakładek ma się robić wir z tych gór,
 * potem oddalamy się i przesuwamy jakby po mapie na inne miejsce, i te góry mają być już
 * inne”): odlot wkręca stare góry w wir razem z chmurą cząstek i odsłania mapę poziomicową
 * świata (`lib/kino/mapa.ts`) widzianą z wysoka; przylot to przelot kamery po mapie nad
 * miejsce nowej zakładki i zejście w dół, aż mapa ustąpi nowym górom, które rozkręcają się
 * z wiru (ok. 2,25 s). Tylko z WebGL i bez ograniczenia ruchu; inaczej jak wyżej.
 */
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useTransition,
} from "react";
import { Kontekst, type KontekstSceny, type Rejestracja } from "@/components/kino/kontekst";
import { Wyszukiwarka } from "@/components/kino/Wyszukiwarka";
import { PrzelacznikAnimacji } from "@/components/PrzelacznikAnimacji";
import { type Fala, utworzFale } from "@/lib/kino/fala";
import { probkujLogo } from "@/lib/kino/logo";
import { punktMiejsca, rysujMape } from "@/lib/kino/mapa";
import { type Silnik, utworzSilnik } from "@/lib/kino/silnik";
import type { AktywoSzukane } from "@/lib/kino/szukaj";
import {
  KOLEJNOSC_MIEJSC,
  kierunekLotu,
  type Miejsce,
  miejsceSciezki,
  trasaKina,
} from "@/lib/kino/trasy";
import {
  Budowa,
  historia,
  type Ksztalt,
  koza,
  losowe,
  oblok,
  odczyty,
  odstepPodGrania,
  type Prostokat,
  panele,
  punktPlyty,
  pyl,
  relief,
  silaWiatru,
  slupyGrani,
  stozek,
  strumienie,
  trasaKapitalu,
  ukladReliefu,
  ukladStozka,
  wiatr,
} from "@/lib/kino/uklad";

/**
 * Kadry Panoramy „Grań z danych” (public/kino): proporcje i punkty odczytane z kadru (ułamki):
 * złoty szczyt i grzbiet grani przy lewej i prawej krawędzi. `przesuniecie` zsuwa kadr w dół
 * pod nagłówek, tak samo jak `background-position` w kino.css (21,6vh = 0,2 · 108vh, w obu
 * kadrach).
 */
const PLYTY_PANORAMY = {
  poziom: {
    proporcja: 2400 / 1357,
    szczyt: [0.497, 0.135],
    okx: [0, 0.255],
    bybit: [1, 0.27],
    przesuniecie: 0.2,
  },
  pion: {
    proporcja: 1080 / 1910,
    szczyt: [0.499, 0.333],
    okx: [0, 0.385],
    bybit: [1, 0.375],
    // telefon: nagłówek ma ok. 350 px, więc szczyt z kozą zsunięty pod niego jak w poziomie
    // (poprawki interfejsu 10.12.2026; wcześniej 0,08 i szczyt chował się pod nagłówkiem)
    przesuniecie: 0.2,
  },
} as const;
/**
 * Kadry strony głównej (druga fala, prośba właściciela 11.12.2026: „na stronie głównej nie może
 * być to samo co na Przeglądzie rynku”): wstęga nici z `scripts/tla.mjs` (`start`), bez szczytu
 * i bez kozy. `okx` i `bybit`: dolny brzeg wstęgi (odczytany z obrazu), od którego liczy się
 * odstęp tytułu na telefonie. Zsunięcie jak Panorama (kino.css 21,6vh).
 */
const PLYTY_STARTU = {
  poziom: { proporcja: 1600 / 905, okx: [0, 0.417], bybit: [1, 0.417], przesuniecie: 0.2 },
  pion: { proporcja: 720 / 1273, okx: [0, 0.376], bybit: [1, 0.376], przesuniecie: 0.2 },
} as const;
/** Kadr tła strony głównej albo Przeglądu rynku (dla innych miejsc: Panorama). */
const plytaMiejsca = (m: Miejsce, kadr: "poziom" | "pion") =>
  m === "start" ? PLYTY_STARTU[kadr] : PLYTY_PANORAMY[kadr];
/** Miejsca z górnym kadrem (paralaksa, przygaszanie przy zjeździe w dół strony). */
const naKadrzeGrani = (m: Miejsce) => m === "panorama" || m === "start";
/** Dół etykiet OKX i Bybit pod punktem grzbietu (kino.css: `top: … + 18px`, wysokość ok. 30 px). */
const ETYKIETA_GRANI_DOL = 18 + 30;
/** Ten sam warunek co w kino.css: telefon w pionie dostaje pionowe kadry. */
const PION = "(max-aspect-ratio: 4/5)";
/** Warstwy tła: każde miejsce ma własną (od drugiej fali także strona główna, `start`). */
type Warstwa = Miejsce;
const WARSTWY: readonly Warstwa[] = KOLEJNOSC_MIEJSC;
const warstwa = (m: Miejsce): Warstwa => m;
/** Kadr grani w warstwie tła (kino.css): plik i zsunięcie w dół jako ułamek wysokości ekranu. */
const KADRY_FALI = {
  poziom: { adres: "/kino/panorama.webp", przesuniecie: 0.216 },
  pion: { adres: "/kino/panorama-pion.webp", przesuniecie: 0.216 },
} as const;
/** Koza z logo na szczycie: obrys znaku w `logo.png` (px obrazu 512 × 341), żeby dół znaku
 * stał na szczycie, a środek był nad nim. */
const ZNAK = { szer: 512, wys: 341, x: 251, dol: 296, wysokosc: 263 } as const;
/** Paralaksa tła: ułamek przewinięcia i górna granica (ułamek wysokości ekranu; pod kadrem
 * jest tyle zapasu obrazu). */
const PARALAKSA = 0.15;
const PARALAKSA_MAKS = 0.18;
// Oś czasu intro (s): pył → koza → napis → koza rozwiewa się w świat.
const INTRO_ZLOZ_OD = 0.3;
const INTRO_ZLOZ_CZAS = 2.4;
const INTRO_NAPIS_OD = 2.5;
const INTRO_ROZWIEJ_OD = 3.8;
const INTRO_ROZWIEJ_CZAS = 1.7;
// Przejście między zakładkami (s): rozpad w chmurę, złożenie nowego widoku; przy
// ograniczonym ruchu samo przenikanie. Cząstki paneli gasną po złożeniu widoku.
const ODLOT_CZAS = 0.6;
const PRZYLOT_CZAS = 0.95;
/** Przejście z mapą (fala 2, 11.12.2026): odlot w wir i przelot po mapie (s). */
const ODLOT_MAPY_CZAS = 0.85;
const PRZYLOT_MAPY_CZAS = 1.4;
/** Mapa świata jest tyle razy szersza od okna (przelot ma dokąd lecieć); wysokość z proporcji,
 * ale nie mniej niż okno z zapasem (telefon w pionie). */
const MAPA_SZEROKOSC = 1.8;
const SPOKOJNE_CZAS = 0.2;
const PANELE_GASNA = 0.45;
/** Nowy wynik na tej samej zakładce (test na Stole reliefowym): stary relief przelewa się
 * w nowy, treść zostaje na miejscu. */
const PRZEBUDOWA_CZAS = 1.4;
/** Po tylu sekundach czekania na stronę pod chmurą pojawia się napis „Wczytywanie”. */
const CZEKANIE_NAPIS = 0.8;
const KLUCZ_ANIMACJI = "goatcash-animacje";

type Etap =
  | { rodzaj: "intro"; start: number }
  | { rodzaj: "odlot"; zrodlo: string; miejsce: Miejsce; start: number; czas: number }
  | { rodzaj: "czekanie"; miejsce: Miejsce; od: number }
  | {
      rodzaj: "przylot";
      /** Kształt startowy: chmura, intro albo poprzednia zakładka (cofnięcie w historii). */
      zrodlo: string;
      miejsceZ: Miejsce;
      start: number;
      czas: number;
    }
  | { rodzaj: "przebudowa"; start: number; czas: number }
  | { rodzaj: "spoczynek"; od: number };

declare global {
  interface Window {
    __kino?: {
      klatka: (t: number) => void;
      przejdz: (href: string) => void;
      pomin: () => void;
      etap: () => Etap["rodzaj"];
      gotowe: boolean;
    };
  }
}

function gladko(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

function liczbaCzastek(szer: number): number {
  return szer < 700 ? 18000 : 52000;
}

/** Ruch ograniczony: przełącznik „Animacje” ma pierwszeństwo przed ustawieniem systemu. */
function trybSpokojny(): boolean {
  const wybor =
    document.documentElement.dataset.animacje ?? window.localStorage.getItem(KLUCZ_ANIMACJI);
  if (wybor === "wyl") return true;
  if (wybor === "wl") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function Scena({
  children,
  stopka,
  aktywa = [],
}: {
  children: ReactNode;
  stopka: ReactNode;
  /** lista aktywów do podpowiedzi wyszukiwarki (pusta przy błędzie API: zostaje zwykłe szukanie) */
  aktywa?: readonly AktywoSzukane[];
}) {
  const router = useRouter();
  const [obecna, setObecna] = useState<Rejestracja | null>(null);
  const [poIntro, setPoIntro] = useState(false);
  const [wIntro, setWIntro] = useState(false);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  // Zmiana parametrów w tej samej zakładce (interwał wykresu, źródło i agent w Trafności
  // modeli): serwer liczy nowy widok, a scena od razu pokazuje, że kliknięcie zadziałało
  // (uwaga właściciela 11.12.2026: „długo się ładuje, a w międzyczasie nie ma nic”).
  const [laduje, startLadowania] = useTransition();
  const klikniety = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (laduje || !klikniety.current) return;
    klikniety.current.removeAttribute("aria-busy");
    klikniety.current = null;
  }, [laduje]);
  const plotno = useRef<HTMLCanvasElement>(null);
  const plotnoFali = useRef<HTMLCanvasElement>(null);
  const plotnoMapy = useRef<HTMLCanvasElement>(null);
  const widok = useRef<HTMLDivElement>(null);
  const tla = useRef<Record<Warstwa, HTMLDivElement | null>>({
    intro: null,
    start: null,
    panorama: null,
    obserwatorium: null,
    laboratorium: null,
    stacja: null,
    rozmowa: null,
    konto: null,
  });
  const intro = useRef<HTMLDivElement>(null);
  const napis = useRef<HTMLDivElement>(null);
  const etykiety = useRef<HTMLDivElement>(null);
  const korzen = useRef<HTMLDivElement>(null);
  const naglowek = useRef<HTMLElement>(null);
  const czekanie = useRef<HTMLParagraphElement>(null);
  // ostatnie zgłoszenie strony: pierwsze przychodzi przed startem silnika (efekty dzieci
  // biegną pierwsze), a w trybie deweloperskim React uruchamia efekt silnika dwa razy
  const ostatnia = useRef<Rejestracja | null>(null);
  const sterowanie = useRef<{
    rejestruj: ((r: Rejestracja) => void) | null;
    idz: (href: string) => void;
    pomin: () => void;
  }>({ rejestruj: null, idz: () => {}, pomin: () => {} });
  const routerRef = useRef(router);
  routerRef.current = router;

  const rejestruj = useCallback((r: Rejestracja) => {
    setObecna((p) =>
      p && p.klucz === r.klucz && p.podpis === r.podpis && p.dane === r.dane ? p : r,
    );
    ostatnia.current = r;
    sterowanie.current.rejestruj?.(r);
  }, []);

  useEffect(() => {
    const plotnoEl = plotno.current;
    if (!plotnoEl) return;
    let spokojnie = trybSpokojny();
    const nagranie = new URLSearchParams(window.location.search).has("nagranie");
    const ekranSzer = () => plotnoEl.clientWidth || window.innerWidth;
    const ekranWys = () => plotnoEl.clientHeight || window.innerHeight;
    let szer = ekranSzer();
    let wys = ekranWys();
    const n = liczbaCzastek(szer);
    let silnik: Silnik | null = null;
    try {
      silnik = utworzSilnik(plotnoEl, n, 20261206);
    } catch {
      silnik = null;
    }
    setWebgl(silnik !== null);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    silnik?.rozmiar(szer, wys, dpr);
    // fala grani tylko na większych ekranach (telefon: lżej, nieruchome tło CSS)
    let fala: Fala | null = null;
    const kadrFali = () => KADRY_FALI[window.matchMedia(PION).matches ? "pion" : "poziom"];
    if (silnik && plotnoFali.current && szer >= 700) {
      try {
        fala = utworzFale(plotnoFali.current, kadrFali);
      } catch {
        fala = null;
      }
    }

    // mapa świata do przelotu między zakładkami: rysowana raz (w wolnej chwili po starcie
    // i po zmianie rozmiaru okna), w locie kamera tylko przesuwa i skaluje płótno
    const mapaEl = silnik ? plotnoMapy.current : null;
    const mapa = { w: 0, h: 0, gotowa: false, krycie: -1, srodekY: 0 };
    const narysujMape = () => {
      if (!mapaEl || mapa.gotowa) return;
      mapa.w = Math.round(MAPA_SZEROKOSC * Math.max(szer, wys * 0.8));
      mapa.h = Math.round(Math.max(mapa.w * 0.62, wys * 1.15));
      mapaEl.style.width = `${mapa.w}px`;
      mapaEl.style.height = `${mapa.h}px`;
      rysujMape(mapaEl, mapa.w, mapa.h, szer < 700 ? 1.25 : 1);
      mapa.gotowa = true;
    };
    let mapaCzeka = 0;
    const mapaWWolnejChwili = () => {
      if (!mapaEl) return;
      window.clearTimeout(mapaCzeka);
      mapaCzeka = window.setTimeout(narysujMape, 1500);
    };
    mapaWWolnejChwili();
    /** Kamera nad mapą: punkt mapy (0..1) na środku ekranu, przybliżenie i krycie. */
    const ustawMape = (u: number, v: number, z: number, krycie: number) => {
      if (!mapaEl) return;
      if (krycie > 0) narysujMape();
      if (krycie !== mapa.krycie) {
        // środek kadru kamery: środek wolnego pola pod nagłówkiem (na telefonie nagłówek
        // zajmuje górę ekranu), liczony na początku lotu, nie w każdej klatce
        if (mapa.krycie <= 0 && krycie > 0) {
          const dol = naglowek.current?.getBoundingClientRect().bottom ?? 0;
          mapa.srodekY = (Math.min(Math.max(dol, 0), wys * 0.5) + wys) / 2;
        }
        mapa.krycie = krycie;
        mapaEl.style.opacity = krycie.toFixed(3);
        mapaEl.style.visibility = krycie > 0 ? "visible" : "hidden";
      }
      if (krycie <= 0) return;
      const tx = szer / 2 - u * mapa.w * z;
      const ty = mapa.srodekY - v * mapa.h * z;
      mapaEl.style.transform = `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${z.toFixed(4)})`;
    };
    const lotMapy = () => mapaEl !== null && !spokojnie;

    let probki: Awaited<ReturnType<typeof probkujLogo>> | null = null;
    const ksztalty = new Map<string, Ksztalt>();
    // zakładka, której treść jest teraz w DOM (kształt liczony z jej paneli)
    let biezaca: Rejestracja | null = null;
    let fokusPoPrzylocie = false;
    let introOd = { rozwiej: INTRO_ROZWIEJ_OD, napis: INTRO_NAPIS_OD };

    const tresc = () => widok.current?.querySelector<HTMLElement>(":scope > .kino-tresc") ?? null;
    const srodekChmury = (k: number): [number, number] => [szer * (0.5 + 0.08 * k), wys * 0.46];

    const zbudujZakladke = (b: Budowa, r: Rejestracja, los: () => number) => {
      const el = tresc();
      const sy = window.scrollY;
      const prostokaty: Prostokat[] = el
        ? [...el.querySelectorAll<HTMLElement>("[data-kino-panel]")].map((p) => {
            const q = p.getBoundingClientRect();
            return { x: q.left, y: q.top + sy, w: q.width, h: q.height };
          })
        : [];
      panele(b, prostokaty, Math.round(n * 0.3), los);
      const sila = spokojnie ? 0 : silaWiatru(r.dane.ryzyko);
      if (r.miejsce === "start") {
        // strona główna: własny kadr (wstęga nici, kino.css), w nim tylko pył i wiatr
        wiatr(b, sila, szer, wys, los);
      } else if (r.miejsce === "panorama") {
        // punkty z kadru grani (Przegląd rynku): strumienie danych z OKX i Bybit płyną
        // grzbietem do złotego szczytu
        const plyta = PLYTY_PANORAMY[window.matchMedia(PION).matches ? "pion" : "poziom"];
        const naEkran = (p: readonly [number, number]) =>
          punktPlyty(p, plyta.proporcja, szer, wys, 1.06, 0.04, plyta.przesuniecie);
        const stacja = naEkran(plyta.szczyt);
        const okx = naEkran(plyta.okx);
        const bybit = naEkran(plyta.bybit);
        strumienie(
          b,
          [
            { od: [Math.min(okx[0], 0) - szer * 0.04, okx[1]], luk: wys * 0.028 },
            { od: [Math.max(bybit[0], szer) + szer * 0.04, bybit[1]], luk: -wys * 0.028 },
          ],
          stacja,
          Math.round(n * 0.12),
          los,
        );
        // koza z logo na szczycie: cząstki z pikseli `logo.png`; ostry obraz nad nimi
        // (kino.css, `.kino-koza`) ma ten sam rozmiar (`--koza`) i to samo położenie
        const rozmiarKozy = Math.min(110, Math.max(56, Math.min(szer, wys) * 0.075));
        if (probki) {
          const s = rozmiarKozy / ZNAK.wysokosc;
          koza(
            b,
            probki,
            {
              x: stacja[0] - ZNAK.x * s,
              y: stacja[1] - 4 - ZNAK.dol * s,
              w: ZNAK.szer * s,
              h: ZNAK.wys * s,
            },
            Math.round(n * 0.05),
          );
        }
        const e = etykiety.current;
        if (e) {
          e.style.setProperty("--koza", `${rozmiarKozy}px`);
          e.style.setProperty("--stacja-x", `${stacja[0]}px`);
          e.style.setProperty("--stacja-y", `${stacja[1]}px`);
          e.style.setProperty("--okx-y", `${okx[1]}px`);
          e.style.setProperty("--bybit-y", `${bybit[1]}px`);
        }
        // zmiana ceny w 24 h: słupek na parę w torach listy (dane przeglądu)
        const g = r.dane.gran;
        const tory = el
          ? [...el.querySelectorAll<HTMLElement>("[data-kino-gran] .kgran__tor")]
          : [];
        if (g && tory.length === g.zmiany.length) {
          const prost = tory.map((t) => {
            const q = t.getBoundingClientRect();
            return { x: q.left, y: q.top + sy, w: q.width, h: q.height };
          });
          slupyGrani(b, prost, g.zmiany, Math.round(n * 0.36), los);
        }
        wiatr(b, sila, szer, wys, los);
      } else if (r.miejsce === "stacja") {
        // Stacja kalibracji: odczyty agentów na torach wyścigu z punktem odniesienia
        const w = r.dane.wyscig;
        const pasy = el
          ? [...el.querySelectorAll<HTMLElement>("[data-kino-wyscig] .stacja__pas")]
          : [];
        if (w && pasy.length === w.przewagi.length) {
          const tory = pasy.map((p, i) => {
            const q = p.getBoundingClientRect();
            return {
              prost: { x: q.left, y: q.top + sy, w: q.width, h: q.height },
              przewaga: w.przewagi[i] ?? null,
            };
          });
          odczyty(b, tory, w.zakres, Math.round(n * 0.3), los);
        }
      } else if (r.miejsce === "rozmowa" || r.miejsce === "konto") {
        // Zapytaj rynek i Konto: bez nowego miejsca w świecie (plan zamiany, Z4); same panele
        // na przygaszonym tle Panoramy, bez wiatru (te zakładki nie pokazują ryzyka BTC)
      } else if (r.miejsce === "laboratorium") {
        // Stół reliefowy: teren z historii i trasa strategii, w jednej skali (bez pogody:
        // to laboratorium na historii, nie bieżący rynek)
        const st = el?.querySelector<HTMLElement>("[data-kino-relief]");
        const dane = r.dane.relief;
        if (st && dane) {
          const q = st.getBoundingClientRect();
          const prost = { x: q.left, y: q.top + sy, w: q.width, h: q.height };
          const u = ukladReliefu(dane.teren, dane.trasa);
          relief(b, dane.teren, u, prost, Math.round(n * (dane.trasa ? 0.42 : 0.52)), los);
          if (dane.trasa) trasaKapitalu(b, dane.trasa, u, prost, Math.round(n * 0.12), los);
        }
      } else {
        const st = el?.querySelector<HTMLElement>("[data-kino-stozek]");
        if (st && r.dane.stozek) {
          const q = st.getBoundingClientRect();
          const prost = { x: q.left, y: q.top + sy, w: q.width, h: q.height };
          const { zamkniecia, zamkniecie, q: kw } = r.dane.stozek;
          const u = ukladStozka(zamkniecia, zamkniecie, kw, prost.w);
          historia(b, zamkniecia, u, prost, Math.round(n * 0.08), los);
          stozek(b, zamkniecie, kw, u, prost, Math.round(n * 0.26), los);
        }
        wiatr(b, sila * 0.6, szer, wys, los);
      }
    };

    /** Kształt: „pyl”, „intro”, „oblok” albo ścieżka zakładki (z jej treści w DOM). */
    const zbuduj = (klucz: string): Ksztalt => {
      const gotowy = ksztalty.get(klucz);
      if (gotowy) return gotowy;
      const b = new Budowa(n);
      const los = losowe(klucz.length * 7919 + klucz.charCodeAt(klucz.length - 1) + 17);
      if (klucz === "pyl") {
        pyl(b, Math.round(n * 0.35), szer, wys, los);
      } else if (klucz === "intro") {
        if (probki) {
          // pod banerem porady (zostaje widoczny), nad napisem marki
          const gora =
            (document.querySelector(".baner-porady")?.getBoundingClientRect().bottom ?? 0) +
            wys * 0.03;
          const dol = wys * 0.7;
          const h = Math.min(dol - gora, (szer * 0.8 * probki.wys) / probki.szer);
          const w = (h * probki.szer) / probki.wys;
          koza(b, probki, { x: (szer - w) / 2, y: gora + (dol - gora - h) / 2, w, h }, n);
        }
      } else if (klucz.startsWith("oblok")) {
        const k = klucz === "oblok-" ? -1 : 1;
        oblok(b, srodekChmury(k), Math.min(szer, wys) * 0.2, Math.round(n * 0.6), los);
      } else if (biezaca && klucz === biezaca.klucz) {
        zbudujZakladke(b, biezaca, los);
      }
      const k = b.dopelnij(szer, wys, los);
      ksztalty.set(klucz, k);
      return k;
    };

    let etap: Etap = { rodzaj: "spoczynek", od: -10 };
    let kierunek: 1 | -1 = 1;
    let ostatniCzas = 0;
    let wgraneA: string | null = null;
    let wgraneB: string | null = null;
    // kształt widoczny teraz jako B (zostaje, choć zmiana układu usunie go z pamięci kształtów):
    // przebudowa po nowym wyniku startuje z tego, co jest na ekranie
    let widocznyB: { klucz: string; k: Ksztalt } | null = null;
    const mysz = { x: 0, y: 0, gx: 0, gy: 0 };
    const chmura = () => `oblok${kierunek < 0 ? "-" : ""}`;
    // zejście do danych 0..1 (jak `--kino-zjazd` w kino.css)
    const zjazd = () => Math.min(1, Math.max(0, window.scrollY / (window.innerHeight * 0.8)));
    let tloKrycie = 1;

    const wgraj = (a: string, b: string) => {
      if (!silnik) return;
      if (wgraneA !== a) {
        silnik.ustawA(zbuduj(a));
        wgraneA = a;
      }
      if (wgraneB !== b) {
        const k = zbuduj(b);
        silnik.ustawB(k);
        wgraneB = b;
        widocznyB = { klucz: b, k };
      }
    };

    const ustawTresc = (krycie: number) => {
      const el = tresc();
      if (!el) return;
      el.style.opacity = String(krycie);
      el.style.visibility = krycie > 0 ? "visible" : "hidden";
      el.inert = krycie < 1;
    };

    // przesunięcie kadru grani przy przewijaniu (px, wygładzone) i kąt „mapy” w przelocie
    let paralaksa = 0;
    const maski: Partial<Record<string, string>> = {};
    /**
     * Tło miejsca: krycie, skala, przesunięcie w bok (%), odchylenie do widoku z góry (0..1,
     * przelot nad mapą) i ruch za myszą (%). Kadr grani dostaje też paralaksę przewijania.
     */
    const ustawTlo = (
      m: Miejsce,
      krycie: number,
      skala: number,
      dx: number,
      mapa = 0,
      mysz: [number, number] = [0, 0],
      obrot = 0,
    ) => {
      const w = warstwa(m);
      const el = tla.current[w];
      if (!el) return;
      el.style.opacity = String(krycie);
      const ty = naKadrzeGrani(w) ? -paralaksa : 0;
      // wir: obracane tło dostaje okrągłą maskę (bez prostych krawędzi prostokąta), tym
      // mocniejszą, im większy obrót; bez obrotu bez maski
      const k = Math.min(1, Math.abs(obrot) / 60);
      const maska =
        k > 0.01
          ? `radial-gradient(farthest-corner, #000 ${Math.round(100 - 75 * k)}%, transparent ${Math.round(100 - 30 * k)}%)`
          : "";
      if (maski[w] !== maska) {
        maski[w] = maska;
        el.style.maskImage = maska;
        el.style.webkitMaskImage = maska;
      }
      el.style.transform =
        `perspective(1600px) translate3d(${dx + mysz[0]}%, calc(${mysz[1]}% + ${ty.toFixed(1)}px), 0) ` +
        `rotateX(${(mapa * 52).toFixed(2)}deg) rotateZ(${obrot.toFixed(2)}deg) scale(${skala})`;
    };

    const rozpocznijPrzylot = (zrodlo: string, miejsceZ: Miejsce, t: number) => {
      etap = {
        rodzaj: "przylot",
        zrodlo,
        miejsceZ,
        start: t,
        czas:
          zrodlo === "intro"
            ? spokojnie
              ? SPOKOJNE_CZAS
              : INTRO_ROZWIEJ_CZAS
            : spokojnie
              ? SPOKOJNE_CZAS
              : zrodlo.startsWith("oblok") && lotMapy()
                ? PRZYLOT_MAPY_CZAS
                : PRZYLOT_CZAS,
      };
    };

    // etap i tryb spokojny na korzeniu sceny: obserwowane przez testy ruchu (G12p3,
    // web-kino-ruch); zapis tylko przy zmianie, nie w każdej klatce
    let pokazanyEtap = "";
    let czasRuchu = 0;
    let pokazanySpokoj: boolean | null = null;
    const oznacz = () => {
      const k = korzen.current;
      if (!k) return;
      if (etap.rodzaj !== pokazanyEtap) {
        pokazanyEtap = etap.rodzaj;
        k.dataset.kinoEtap = pokazanyEtap;
      }
      if (spokojnie !== pokazanySpokoj) {
        pokazanySpokoj = spokojnie;
        k.dataset.kinoSpokoj = spokojnie ? "1" : "0";
      }
    };

    const klatka = (t: number) => {
      ostatniCzas = t;
      oznacz();
      mysz.gx += (mysz.x - mysz.gx) * 0.06;
      mysz.gy += (mysz.y - mysz.gy) * 0.06;
      // tryb spokojny: ruch tła stoi (WCAG 2.2.2, D6: przełącznik „Animacje” zatrzymuje ruch,
      // nie tylko go zwalnia); czas sceny zamarza w chwili przełączenia
      if (!spokojnie) czasRuchu = t;
      const czasSceny = czasRuchu;
      let postep = 1;
      let srodek: [number, number] = srodekChmury(kierunek);
      let promien = Math.min(szer, wys) * 0.2;
      let panelA = 1;
      let panelB = 0;
      let wir = 0;
      for (const m of WARSTWY) ustawTlo(m, 0, 1.06, 0);
      let mapaKadr: [number, number, number, number] = [0, 0, 1, 0];
      const cel: Miejsce = biezaca?.miejsce ?? "start";
      const naGrani = naKadrzeGrani(cel);
      // paralaksa tylko na kadrze grani i w spoczynku; w locie wraca do zera (przylot i tak
      // przewija na górę strony)
      const celParalaksy =
        naGrani && etap.rodzaj === "spoczynek" && !spokojnie
          ? Math.min(window.scrollY * PARALAKSA, wys * PARALAKSA_MAKS)
          : 0;
      paralaksa += (celParalaksy - paralaksa) * (spokojnie ? 1 : 0.25);
      let krycieCzekania = 0;

      if (etap.rodzaj === "intro") {
        const ti = t - etap.start;
        if (ti >= introOd.rozwiej) {
          rozpocznijPrzylot("intro", "intro", etap.start + introOd.rozwiej);
        } else {
          wgraj("pyl", "intro");
          postep = spokojnie ? 1 : gladko(0, 1, (ti - INTRO_ZLOZ_OD) / INTRO_ZLOZ_CZAS);
          srodek = [szer * 0.5, wys * 0.44];
          promien = Math.min(szer, wys) * 0.12;
          ustawTlo("intro", 1, 1.04 + 0.02 * gladko(0, introOd.rozwiej, ti), 0);
          if (intro.current) intro.current.style.opacity = "1";
          if (napis.current)
            napis.current.style.opacity = String(gladko(introOd.napis, introOd.napis + 0.6, ti));
          ustawTresc(0);
        }
      }

      if (etap.rodzaj === "odlot") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        wgraj(e.zrodlo, chmura());
        postep = spokojnie ? (p < 0.5 ? 0 : 1) : p;
        promien = Math.min(szer, wys) * 0.3;
        panelA = 1;
        panelB = 1;
        wir = spokojnie ? 0 : 1.4 * p;
        // treść znika pierwsza, potem kamera wznosi się nad mapę: kadr odchyla się do widoku
        // z góry, oddala i odjeżdża w stronę lotu; chmura kręci się w wir
        if (biezaca?.klucz === e.zrodlo) ustawTresc(1 - gladko(0, 0.3, p));
        const m = spokojnie ? 0 : gladko(0, 1, p);
        if (lotMapy()) {
          // stare góry wkręcają się w wir (obrót w stronę lotu, zmniejszenie) i odsłaniają
          // mapę świata, nad którą kamera wznosi się z miejsca, z którego odlatuje
          const w = gladko(0.05, 1, p);
          ustawTlo(
            e.miejsce,
            1 - gladko(0.3, 0.97, p),
            1.06 - 0.72 * w,
            0,
            0.3 * m,
            [0, 0],
            175 * kierunek * w * w,
          );
          const [u, v] = punktMiejsca(e.miejsce);
          mapaKadr = [u, v, 2.6 - 1.6 * gladko(0.25, 1, p), gladko(0.2, 0.75, p)];
        } else ustawTlo(e.miejsce, 1 - gladko(0.15, 0.95, p), 1.06 - 0.2 * m, -6 * kierunek * p, m);
        if (p >= 1) {
          if (biezaca && biezaca.klucz !== e.zrodlo) rozpocznijPrzylot(chmura(), e.miejsce, t);
          else etap = { rodzaj: "czekanie", miejsce: e.miejsce, od: t };
        }
      }

      if (etap.rodzaj === "czekanie") {
        wgraj(wgraneA ?? chmura(), chmura());
        postep = 1;
        wir = spokojnie ? 0 : 1.4 + 0.9 * (t - etap.od);
        ustawTresc(0);
        // mapa czeka nad miejscem odlotu (chmura cząstek kręci się nad nią)
        if (lotMapy()) {
          const [u, v] = punktMiejsca(etap.miejsce);
          mapaKadr = [u, v, 1, 1];
        }
        krycieCzekania = gladko(CZEKANIE_NAPIS, CZEKANIE_NAPIS + 0.4, t - etap.od);
      }

      if (etap.rodzaj === "przylot") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        const klucz = biezaca?.klucz ?? "pyl";
        wgraj(e.zrodlo, klucz);
        postep = spokojnie ? (p < 0.5 ? 0 : 1) : p;
        const zIntro = e.zrodlo === "intro";
        const zChmury = e.zrodlo.startsWith("oblok");
        if (zIntro) {
          srodek = [szer * 0.72, wys * 0.28];
          promien = Math.min(szer, wys) * 0.55;
        } else if (!zChmury) {
          // przejście bez odlotu (cofnięcie w historii): lot przez chmurę w połowie drogi
          promien = Math.min(szer, wys) * 0.24;
        }
        panelA = 1;
        panelB = 1;
        const zrodloZnika = 1 - gladko(0, 0.16, p);
        if (zIntro) {
          if (intro.current) intro.current.style.opacity = String(zrodloZnika);
          if (napis.current) napis.current.style.opacity = String(zrodloZnika);
        }
        ustawTresc(gladko(0.78, 1, p));
        wir = spokojnie || zIntro ? 0 : 1.4 * (1 - p);
        // lot kamery: stare tło odjeżdża, nowy kadr nadlatuje z kierunku lotu jako mapa
        // widziana z góry, przybliża się i prostuje
        const mapaZ = spokojnie || zIntro ? 0 : gladko(0, 0.6, p);
        const mapaDo = spokojnie || zIntro ? 0 : 1 - gladko(0.25, 0.95, p);
        if (zChmury && lotMapy()) {
          // przelot po mapie: kamera sunie nad miejsce nowej zakładki (lekko się przy tym
          // oddalając), potem schodzi w dół; mapa ustępuje nowym górom, które rozkręcają się
          // z wiru w przeciwną stronę
          ustawTresc(gladko(0.82, 1, p));
          const [u0, v0] = punktMiejsca(e.miejsceZ);
          const [u1, v1] = punktMiejsca(cel);
          const s = gladko(0, 0.52, p);
          const zejscie = gladko(0.45, 0.97, p);
          mapaKadr = [
            u0 + (u1 - u0) * s,
            v0 + (v1 - v0) * s,
            (1 - 0.16 * Math.sin(Math.PI * s)) * (1 + 1.9 * zejscie),
            1 - gladko(0.72, 0.97, p),
          ];
          const nowe = gladko(0.55, 1, p);
          ustawTlo(
            cel,
            gladko(0.6, 0.9, p),
            0.45 + 0.61 * nowe,
            0,
            0,
            [0, 0],
            -120 * kierunek * (1 - nowe) * (1 - nowe),
          );
        } else {
          if (!zChmury)
            ustawTlo(
              e.miejsceZ,
              1 - gladko(0.3, 0.75, p),
              1.06 - 0.2 * mapaZ,
              -7 * kierunek * p,
              mapaZ,
            );
          ustawTlo(
            cel,
            gladko(zChmury ? 0.05 : 0.3, 0.75, p),
            zIntro ? 1.2 - 0.14 * p : 0.86 + 0.2 * p,
            6 * kierunek * (1 - p),
            mapaDo,
          );
        }
        if (p >= 0.5 && window.scrollY !== 0 && !window.location.hash)
          window.scrollTo({ top: 0, behavior: "instant" });
        if (p >= 1) {
          etap = { rodzaj: "spoczynek", od: e.start + e.czas };
          if (zIntro) {
            setPoIntro(true);
            setWIntro(false);
          }
          if (fokusPoPrzylocie) {
            fokusPoPrzylocie = false;
            const h1 = tresc()?.querySelector<HTMLElement>("h1");
            if (h1) {
              h1.tabIndex = -1;
              h1.focus({ preventScroll: true });
            }
          }
        }
      }

      if (etap.rodzaj === "przebudowa") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        const klucz = biezaca?.klucz ?? "pyl";
        wgraj("poprzedni", klucz);
        postep = p;
        // cząstki przelewają się przez środek stołu, nie przez chmurę lotu
        const st = tresc()?.querySelector<HTMLElement>("[data-kino-relief]");
        if (st) {
          const q = st.getBoundingClientRect();
          srodek = [q.left + q.width / 2, q.top + q.height * 0.55];
          promien = q.width * 0.22;
        }
        panelA = 0;
        panelB = 0;
        ustawTresc(1);
        ustawTlo(cel, 1, 1.06, 0);
        if (p >= 1) {
          etap = { rodzaj: "spoczynek", od: t - PANELE_GASNA };
          ksztalty.delete("poprzedni");
        }
      }

      if (etap.rodzaj === "spoczynek") {
        const klucz = biezaca?.klucz ?? "pyl";
        wgraj(wgraneA ?? klucz, klucz);
        postep = 1;
        panelB = 1 - gladko(0, PANELE_GASNA, t - etap.od);
        ustawTresc(1);
        ustawTlo(cel, 1, 1.06, 0, 0, spokojnie ? [0, 0] : [-mysz.gx * 0.8, -mysz.gy * 0.6]);
      }

      ustawMape(...mapaKadr);
      if (czekanie.current) czekanie.current.style.opacity = String(krycieCzekania);

      if (naglowek.current) {
        const k =
          etap.rodzaj === "intro"
            ? 0
            : etap.rodzaj === "przylot" && etap.zrodlo === "intro"
              ? gladko(0.6, 1, (t - etap.start) / etap.czas)
              : 1;
        naglowek.current.style.opacity = String(k);
        naglowek.current.style.visibility = k > 0 ? "visible" : "hidden";
      }

      if (etykiety.current) {
        const e = etykiety.current;
        const naPanoramie =
          naGrani &&
          (etap.rodzaj === "spoczynek" ||
            (etap.rodzaj === "przylot" && t - etap.start > etap.czas * 0.8));
        // podpisy kadru (OKX, Bybit, szczyt) i koza należą do górnego kadru: gasną przy zejściu
        // w dół i jadą z kadrem (paralaksa, ruch za myszą)
        e.style.opacity = naPanoramie && cel === "panorama" ? String(1 - zjazd()) : "0";
        e.style.transform = `translate3d(0, ${(-paralaksa).toFixed(1)}px, 0)`;
        // połysk kozy: pasek światła przechodzi przez znak co 7 s (czas sceny: stoi przy
        // ograniczonym ruchu)
        e.style.setProperty("--koza-blysk", `${(130 - ((czasSceny / 7) % 1) * 160).toFixed(1)}%`);
      }
      // cząstki tła Panoramy (nurty, wiatr) przygasają przy zejściu do danych; w przejściu
      // wracają płynnie do pełnego krycia (chmura w locie jest z cząstek tła)
      const celTlo = naGrani && etap.rodzaj === "spoczynek" ? 1 - 0.75 * zjazd() : 1;
      tloKrycie += (celTlo - tloKrycie) * 0.2;

      silnik?.rysuj({
        czas: czasSceny,
        postep,
        chmura: srodek,
        promien,
        przewiniecie: window.scrollY,
        panelA,
        panelB,
        spokoj: spokojnie ? 0.2 : 1,
        tlo: tloKrycie,
        paralaksa,
        wir,
      });
      const krycieGrani = Number(tla.current.panorama?.style.opacity ?? 0);
      fala?.rysuj(czasSceny, !spokojnie && krycieGrani > 0);
    };

    // pierwsza strona: intro tylko na stronie startowej, i tylko gdy strona o nie prosi; bez
    // lotu (treść jest już w HTML z serwera). Strona w granicy Suspense (`loading.tsx`)
    // hydratuje się po scenie z głównego układu, więc jej zgłoszenie przychodzi zwykle po
    // starcie silnika (E12d): decyzja zapada przy pierwszym zgłoszeniu, nie przy starcie
    let pierwsza = true;
    const zacznijOd = (start: Rejestracja) => {
      pierwsza = false;
      biezaca = start;
      if (start.intro) {
        introOd = spokojnie
          ? { rozwiej: 1.5, napis: 0 }
          : { rozwiej: INTRO_ROZWIEJ_OD, napis: INTRO_NAPIS_OD };
        etap = { rodzaj: "intro", start: ostatniCzas };
        setWIntro(true);
      } else {
        setPoIntro(true);
      }
    };

    /** Nowa strona w DOM: przylot z chmury albo cicha przebudowa tej samej zakładki. */
    const naRejestracje = (r: Rejestracja) => {
      if (pierwsza) {
        zacznijOd(r);
        return;
      }
      const poprzednia = biezaca;
      biezaca = r;
      if (poprzednia && poprzednia.klucz === r.klucz) {
        if (poprzednia.dane === r.dane) return;
        // te same dane w nowym obiekcie (np. inny agent na wykresach kalibracji): bez lotu;
        // zmiany układu przelicza ResizeObserver
        if (JSON.stringify(poprzednia.dane) === JSON.stringify(r.dane)) return;
        // nowy wynik testu: stary kształt przelewa się w nowy (bez ruchu treści i tła)
        const stary = widocznyB?.klucz === r.klucz ? widocznyB.k : ksztalty.get(r.klucz);
        if (
          r.przebudowa === "lot" &&
          stary &&
          silnik &&
          !spokojnie &&
          (etap.rodzaj === "spoczynek" || etap.rodzaj === "przebudowa")
        ) {
          ksztalty.set("poprzedni", stary);
          ksztalty.delete(r.klucz);
          if (silnik) {
            silnik.ustawA(stary);
            wgraneA = "poprzedni";
          }
          wgraneB = null;
          etap = { rodzaj: "przebudowa", start: ostatniCzas, czas: PRZEBUDOWA_CZAS };
          return;
        }
        // ta sama zakładka (inny interwał, wyszukiwanie, odświeżone dane): bez lotu
        ksztalty.delete(r.klucz);
        if (wgraneB === r.klucz) wgraneB = null;
        if (wgraneA === r.klucz) wgraneA = null;
        return;
      }
      ksztalty.delete(r.klucz);
      if (wgraneB === r.klucz) wgraneB = null;
      if (wgraneA === r.klucz) wgraneA = null;
      // nowa treść niewidoczna od pierwszej klatki: pokaże się, gdy cząstki ją złożą
      ustawTresc(0);
      const t = ostatniCzas;
      if (etap.rodzaj === "czekanie") {
        rozpocznijPrzylot(chmura(), etap.miejsce, t);
      } else if (etap.rodzaj === "przylot") {
        rozpocznijPrzylot(chmura(), etap.miejsceZ, t);
      } else if (etap.rodzaj === "spoczynek") {
        // wejście bez kliknięcia w scenie (przycisk „wstecz”, wyszukiwarka): lot od starego
        // kształtu, jeśli jest jeszcze w pamięci
        const z = poprzednia && ksztalty.has(poprzednia.klucz) ? poprzednia.klucz : "pyl";
        kierunek = kierunekLotu(poprzednia?.miejsce ?? "intro", r.miejsce);
        rozpocznijPrzylot(z, poprzednia?.miejsce ?? "intro", t);
      }
      // w odlocie: przylot zacznie się po rozpadzie widoku (klatka)
    };

    const idz = (href: string) => {
      const docel = trasaKina(href, window.location.href);
      if (!docel) {
        window.location.assign(href);
        return;
      }
      const sciezka = new URL(docel, window.location.href).pathname;
      if (etap.rodzaj === "intro") return;
      if (biezaca && sciezka === biezaca.klucz) {
        routerRef.current.push(docel, { scroll: false });
        return;
      }
      fokusPoPrzylocie = true;
      if (
        etap.rodzaj === "spoczynek" ||
        etap.rodzaj === "przylot" ||
        etap.rodzaj === "przebudowa"
      ) {
        const od = biezaca;
        const miejsceCelu = miejsceSciezki(sciezka) ?? "start";
        kierunek = kierunekLotu(od?.miejsce ?? "intro", miejsceCelu);
        const zrodlo = od?.klucz ?? "pyl";
        if (silnik) {
          silnik.ustawA(zbuduj(zrodlo));
          wgraneA = zrodlo;
        }
        etap = {
          rodzaj: "odlot",
          zrodlo,
          miejsce: od?.miejsce ?? "start",
          start: ostatniCzas,
          czas: spokojnie ? SPOKOJNE_CZAS : lotMapy() ? ODLOT_MAPY_CZAS : ODLOT_CZAS,
        };
      }
      routerRef.current.push(docel, { scroll: false });
    };

    const pomin = () => {
      const t = ostatniCzas;
      if (etap.rodzaj === "intro") {
        const ti = t - etap.start;
        if (ti < introOd.rozwiej) etap = { rodzaj: "intro", start: t - introOd.rozwiej };
      } else if (
        etap.rodzaj === "odlot" ||
        etap.rodzaj === "przylot" ||
        etap.rodzaj === "przebudowa"
      ) {
        etap = { ...etap, start: t - etap.czas };
      }
    };
    sterowanie.current = { rejestruj: naRejestracje, idz, pomin };

    if (ostatnia.current) zacznijOd(ostatnia.current);

    const naRozmiar = () => {
      szer = ekranSzer();
      wys = ekranWys();
      silnik?.rozmiar(szer, wys, dpr);
      fala?.rozmiar();
      mapa.gotowa = false;
      mapaWWolnejChwili();
      ksztalty.clear();
      wgraneA = null;
      wgraneB = null;
    };
    const naMysz = (e: PointerEvent) => {
      mysz.x = (e.clientX / szer) * 2 - 1;
      mysz.y = (e.clientY / wys) * 2 - 1;
    };
    const naKlawisz = (e: KeyboardEvent) => {
      if (e.key === "Escape") pomin();
    };
    const naWskazanie = () => {
      if (etap.rodzaj === "odlot" || etap.rodzaj === "przylot" || etap.rodzaj === "przebudowa")
        pomin();
    };
    window.addEventListener("resize", naRozmiar);
    // Kształty zakładek są przypięte do położeń paneli i wykresów. Gdy układ się przesunie
    // (nagłówek po intro, doczytana czcionka, wykres ECharts, łamanie tekstu na telefonie),
    // cząstki muszą zostać przeliczone, inaczej rozjadą się z treścią.
    // Tylko kształt bieżącej zakładki: w odlocie kształt poprzedniej jest właśnie w locie.
    const naUklad = new ResizeObserver(() => {
      if (!biezaca) return;
      ksztalty.delete(biezaca.klucz);
      if (wgraneB === biezaca.klucz) wgraneB = null;
      if (wgraneA === biezaca.klucz && etap.rodzaj !== "odlot") wgraneA = null;
    });
    naUklad.observe(document.body);
    if (widok.current) naUklad.observe(widok.current);
    window.addEventListener("pointermove", naMysz);
    window.addEventListener("keydown", naKlawisz);
    window.addEventListener("pointerdown", naWskazanie);
    // przełącznik „Animacje” w nagłówku zmienia tryb w locie
    const naTryb = new MutationObserver(() => {
      spokojnie = trybSpokojny();
      ksztalty.clear();
      wgraneA = null;
      wgraneB = null;
    });
    naTryb.observe(document.documentElement, { attributeFilter: ["data-animacje"] });

    let ramka = 0;
    let zyje = true;
    const t0 = performance.now();
    const petla = () => {
      if (!zyje) return;
      klatka((performance.now() - t0) / 1000);
      ramka = requestAnimationFrame(petla);
    };

    (async () => {
      try {
        probki = await probkujLogo("/logo.png", n * 0.9);
      } catch {
        probki = null;
      }
      // czcionki zmieniają wymiary paneli: kształty liczone po ich wczytaniu
      await document.fonts.ready;
      if (!zyje) return;
      if (nagranie) {
        window.__kino = {
          klatka,
          przejdz: (href) => idz(href),
          pomin,
          etap: () => etap.rodzaj,
          gotowe: true,
        };
        klatka(0);
      } else {
        petla();
      }
    })();

    return () => {
      zyje = false;
      cancelAnimationFrame(ramka);
      window.clearTimeout(mapaCzeka);
      window.removeEventListener("resize", naRozmiar);
      naUklad.disconnect();
      naTryb.disconnect();
      window.removeEventListener("pointermove", naMysz);
      window.removeEventListener("keydown", naKlawisz);
      window.removeEventListener("pointerdown", naWskazanie);
      sterowanie.current.rejestruj = null;
      silnik?.zniszcz();
      fala?.zniszcz();
      delete window.__kino;
    };
  }, []);

  // telefon w pionie: tytuł pierwszego ekranu (strona główna, Przegląd rynku) tuż pod granią
  // (pod etykietami OKX i Bybit), a nie stałe 36vh niżej; kadr grani jest tłem CSS, więc
  // liczymy z tych samych punktów kadru także bez WebGL. Pozycja przez `offsetTop` (treść
  // ma `transform` w czasie przejścia).
  useEffect(() => {
    if (!obecna) return;
    const ustaw = () => {
      const t = widok.current?.querySelector<HTMLElement>(".kino-tytul--scena");
      if (!t) return;
      if (!window.matchMedia(PION).matches) {
        t.style.removeProperty("--tytul-odstep");
        return;
      }
      const szer = window.innerWidth;
      const wys = window.innerHeight;
      const plyta = plytaMiejsca(obecna.miejsce, "pion");
      const y = (p: readonly [number, number]) =>
        punktPlyty(p, plyta.proporcja, szer, wys, 1.06, 0.04, plyta.przesuniecie)[1];
      const dolGrani =
        Math.max(y(plyta.okx), y(plyta.bybit)) +
        (obecna.miejsce === "start" ? 0 : ETYKIETA_GRANI_DOL);
      let gora = 0;
      for (let e: HTMLElement | null = t; e; e = e.offsetParent as HTMLElement | null)
        gora += e.offsetTop;
      t.style.setProperty("--tytul-odstep", `${odstepPodGrania(dolGrani, gora)}px`);
    };
    ustaw();
    window.addEventListener("resize", ustaw);
    void document.fonts?.ready.then(ustaw);
    // układ nad tytułem może zmienić się bez zmiany okna (nagłówek po hydratacji, zegar
    // z datą łamiący się na telefonie, doczytana treść): bez przeliczenia zostawał pusty
    // pas pod granią (main 33cfe47, G12p3 na macOS, audyt końcowy 12.12.2026). Własna zmiana
    // `--tytul-odstep` nie przesuwa `offsetTop` tytułu, więc przeliczenie się nie zapętla.
    const naUklad = new ResizeObserver(ustaw);
    naUklad.observe(document.body);
    if (widok.current) naUklad.observe(widok.current);
    return () => {
      window.removeEventListener("resize", ustaw);
      naUklad.disconnect();
    };
  }, [obecna]);

  // bez WebGL: wykres stożka z ECharts zamiast cząstek (na każdej nowej stronie)
  useEffect(() => {
    if (webgl !== false || !obecna) return;
    for (const el of document.querySelectorAll<HTMLElement>("[data-kino-zapas]")) el.hidden = false;
    for (const el of document.querySelectorAll<HTMLElement>("[data-kino-stozek]")) el.hidden = true;
  }, [webgl, obecna]);

  // zejście do danych: im niżej strona, tym ciemniejsza fotografia tła (kino.css,
  // `--kino-zjazd` 0..1), żeby panele z cząstkami (grań rynku) nie walczyły z kadrem
  useEffect(() => {
    const html = document.documentElement;
    const ustaw = () => {
      const z = Math.min(1, Math.max(0, window.scrollY / (window.innerHeight * 0.8)));
      html.style.setProperty("--kino-zjazd", z.toFixed(3));
    };
    ustaw();
    window.addEventListener("scroll", ustaw, { passive: true });
    window.addEventListener("resize", ustaw);
    return () => {
      window.removeEventListener("scroll", ustaw);
      window.removeEventListener("resize", ustaw);
      html.style.removeProperty("--kino-zjazd");
    };
  }, []);

  /** Linki wspólnych komponentów (tabela przeglądu, okruszki) prowadzą do zakładek sceny. */
  const naKlik = (e: React.MouseEvent | MouseEvent) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)
      return;
    const a = (e.target as Element).closest?.("a[href]");
    if (!(a instanceof HTMLAnchorElement)) return;
    if ((a.target && a.target !== "_self") || a.hasAttribute("download")) return;
    const href = a.getAttribute("href") ?? "";
    // kotwica na tej samej stronie (np. opis metody agenta): zwykły skok przeglądarki
    if (href.startsWith("#")) return;
    const docel = trasaKina(href, window.location.href);
    if (!docel) return;
    // ten sam widok z innymi parametrami (interwał wykresu, źródło w Trafności modeli):
    // nawigacja Next.js bez lotu, ze stanem ładowania na klikniętym elemencie i w scenie
    const cel = new URL(docel, window.location.href);
    if (cel.pathname === window.location.pathname) {
      if (cel.search === window.location.search) return;
      e.preventDefault();
      e.stopPropagation();
      klikniety.current?.removeAttribute("aria-busy");
      a.setAttribute("aria-busy", "true");
      klikniety.current = a;
      startLadowania(() => router.push(docel, { scroll: false }));
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    sterowanie.current.idz(docel);
  };

  // baner porady z głównego układu leży poza sceną: jego odnośnik („Trafność modeli”)
  // też prowadzi do zakładki sceny
  const naKlikRef = useRef(naKlik);
  naKlikRef.current = naKlik;
  useEffect(() => {
    const el = document.querySelector<HTMLElement>("body > .baner-porady");
    if (!el) return;
    const obsluz = (e: MouseEvent) => naKlikRef.current(e);
    el.addEventListener("click", obsluz, true);
    return () => el.removeEventListener("click", obsluz, true);
  }, []);

  const kontekst = useMemo<KontekstSceny>(
    () => ({
      rejestruj,
      pomin: () => sterowanie.current.pomin(),
      poIntro,
      webgl,
      intro,
      napis,
    }),
    [rejestruj, poIntro, webgl],
  );

  const miejsce = obecna?.miejsce ?? null;
  const czasDanych = obecna?.dane.czasDanych ?? null;
  const klucz = obecna?.klucz ?? null;

  // telefon: pasek zakładek przewija się w poziomie; bieżąca zakładka na środek paska
  useEffect(() => {
    if (klucz === null) return;
    const lista = naglowek.current?.querySelector<HTMLElement>(".kino-nawigacja");
    const biezacy = lista?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!lista || !biezacy || lista.scrollWidth <= lista.clientWidth) return;
    const l = lista.getBoundingClientRect();
    const b = biezacy.getBoundingClientRect();
    lista.scrollLeft += b.left - l.left - (l.width - b.width) / 2;
  }, [klucz]);

  return (
    <Kontekst.Provider value={kontekst}>
      <div
        className="kino"
        ref={korzen}
        data-webgl={webgl === null ? undefined : webgl ? "1" : "0"}
        onClickCapture={naKlik}
      >
        <div className="kino-tla" aria-hidden="true">
          {/* mapa świata pod tłami: widać ją tylko w przelocie między zakładkami */}
          <canvas ref={plotnoMapy} className="kino-mapa" />
          {WARSTWY.map((m) => (
            <div
              key={m}
              className={`kino-tlo kino-tlo--${m}`}
              ref={(el) => {
                tla.current[m] = el;
              }}
            >
              {/* falowanie grzbietu (lib/kino/fala.ts); bez niego widać to samo tło z CSS */}
              {m === "panorama" ? <canvas ref={plotnoFali} className="kino-fala" /> : null}
            </div>
          ))}
          <div className="kino-winieta" />
        </div>
        {/* płótno to dekoracja i obraz danych dostępnych też w tekście; czytnik ekranu go pomija */}
        <div aria-hidden="true">
          <canvas ref={plotno} className="kino-plotno" />
        </div>
        <div className="kino-etykiety" ref={etykiety} aria-hidden="true">
          {/* znak marki na szczycie grani (decyzja właściciela 10.12.2026: jedna koza z logo,
              bez innych maskotek); obraz 1:1 z logo.png, ostry na ekranach 2x */}
          <span className="kino-koza">
            <Image src="/logo.png" alt="" width={ZNAK.szer} height={ZNAK.wys} />
            <span className="kino-koza__blysk" />
          </span>
          <span className="kino-etykieta kino-etykieta--okx">OKX</span>
          <span className="kino-etykieta kino-etykieta--bybit">Bybit</span>
          <span className="kino-etykieta kino-etykieta--stacja">
            GoatCash · dane do {czasDanych ?? "—"}
          </span>
        </div>
        {/* stan ładowania widoku po zmianie parametrów (zawsze w DOM: czytnik ogłasza zmianę) */}
        <p
          className="kino-laduje"
          role="status"
          data-testid="ladowanie-widoku"
          data-aktywne={laduje ? "1" : "0"}
        >
          {laduje ? <span className="kino-laduje__napis">Wczytywanie…</span> : null}
        </p>
        <p className="kino-czekanie" ref={czekanie} aria-hidden="true">
          Wczytywanie zakładki…
        </p>

        <header className="kino-naglowek" ref={naglowek} inert={wIntro}>
          <Link href="/" className="kino-marka">
            <Image src="/logo-maly.png" alt="" width={54} height={36} priority />
            <span>GoatCash</span>
          </Link>
          <nav aria-label="Główna">
            <ul className="kino-nawigacja">
              {/* nazwy zakładek bez metafor sceny (poprawki interfejsu 10.12.2026) */}
              <li>
                <Link href="/" aria-current={miejsce === "start" ? "page" : undefined}>
                  <span className="kino-nawigacja__zakladka">Strona główna</span>
                </Link>
              </li>
              <li>
                <Link href="/rynek" aria-current={miejsce === "panorama" ? "page" : undefined}>
                  <span className="kino-nawigacja__zakladka">Przegląd rynku</span>
                </Link>
              </li>
              {miejsce === "obserwatorium" && obecna ? (
                <li>
                  <Link href={obecna.klucz} aria-current="page">
                    <span className="kino-nawigacja__zakladka">
                      Aktywo{obecna.podpis ? `: ${obecna.podpis}` : ""}
                    </span>
                  </Link>
                </li>
              ) : null}
              <li>
                <Link
                  href="/laboratorium"
                  aria-current={miejsce === "laboratorium" ? "page" : undefined}
                >
                  <span className="kino-nawigacja__zakladka">Laboratorium strategii</span>
                </Link>
              </li>
              <li>
                <Link href="/metody" aria-current={miejsce === "stacja" ? "page" : undefined}>
                  <span className="kino-nawigacja__zakladka">Trafność modeli</span>
                </Link>
              </li>
              <li>
                <Link href="/zapytaj" aria-current={miejsce === "rozmowa" ? "page" : undefined}>
                  <span className="kino-nawigacja__zakladka">Zapytaj rynek</span>
                </Link>
              </li>
            </ul>
          </nav>
          <Wyszukiwarka aktywa={aktywa} idz={(href) => sterowanie.current.idz(href)} />
          <div className="kino-animacje">
            <PrzelacznikAnimacji />
          </div>
          {/* czas ostatniej świecy z danych zakładki; przy braku danych napisany wprost */}
          <p className="kino-czas liczby" data-testid="czas-danych">
            {obecna === null ? "Dane do —" : czasDanych ? `Dane do ${czasDanych}` : "Dane: brak"}
          </p>
          {/* Moje konto: ikona w prawym rogu nagłówka (prośba właściciela 08.12.2026),
              jak w innych aplikacjach; nazwa dla czytnika i podpowiedź w `title` */}
          <Link
            href="/konto"
            className="kino-konto"
            aria-current={miejsce === "konto" ? "page" : undefined}
            aria-label="Moje konto"
            title="Moje konto"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22" focusable="false">
              <circle cx="12" cy="8.5" r="3.75" />
              <path d="M4.5 20c1.2-3.6 4.1-5.5 7.5-5.5s6.3 1.9 7.5 5.5" />
            </svg>
          </Link>
        </header>

        <div id="kino-tresc" className="kino-widoki" ref={widok}>
          {children}
        </div>
        <div className="kino-stopka">
          {stopka}
          {/* polityka prywatności: zakładka na tle Konta (audyt końcowy rozszerzenia, K1) */}
          <p className="kino-stopka__odnosniki drugorzedny">
            <Link href="/prywatnosc">Polityka prywatności</Link>
          </p>
        </div>
      </div>
    </Kontekst.Provider>
  );
}
