"use client";
/**
 * Wspólny układ utrzymuje nawigację, cząstki i kamerę między zmianami adresu.
 * Pokój jest częścią nagłówka. Plan otwiera się wyłącznie na żądanie.
 * Jeden zegar steruje całą sceną, także w trybie nagrania (?nagranie=1).
 * Bez WebGL2 zostają nieruchome wnętrza i nawigacja HTML. Systemowe ograniczenie
 * ruchu i przełącznik „Animacje” zatrzymują agentów i zatrzymują scenę.
 * Szczegóły w docs/produkt/stan/codex-orbita.md.
 */
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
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
import { PrzelacznikJezyka } from "@/components/PrzelacznikJezyka";
import type { Jezyk } from "@/lib/jezyk";
import type { kamera } from "@/lib/kino/kamera";
import { probkujLogo } from "@/lib/kino/logo";
import { przedmiot } from "@/lib/kino/przedmioty";
import { type Silnik, utworzSilnik } from "@/lib/kino/silnik";
import type { AktywoSzukane } from "@/lib/kino/szukaj";
import {
  adresObrazu,
  czastkiTla,
  jasnoscFiltra,
  okladka,
  type ProbkiTla,
  pozycja,
  probkujTlo,
  szerokoscTla,
  ulozPas,
} from "@/lib/kino/tlo";
import { KOLEJNOSC_MIEJSC, type Miejsce, miejsceSciezki, trasaKina } from "@/lib/kino/trasy";
import {
  Budowa,
  historia,
  type Ksztalt,
  koza,
  losowe,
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
import { type Napisy, wstaw } from "@/lib/napisy";
import { Ikona } from "./Ikona";
import { Plan } from "./Plan";
import { Swiatlo } from "./Swiatlo";

/**
 * Kadry Panoramy „Grań z danych” (public/kino): proporcje i punkty odczytane z kadru (ułamki):
 * złoty szczyt i grzbiet grani przy lewej i prawej krawędzi. `przesuniecie` zsuwa kadr w dół
 * pod nagłówek, tak samo jak `background-position` w kino.css (21,6vh w poziomie, 0 w pionie).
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
    // Po przeniesieniu nawigacji na dół szczyt mieści się pod nagłówkiem.
    przesuniecie: 0,
  },
} as const;
/**
 * Pasy tła zakładek z `scripts/tla.mjs` (fala 4, prośby właściciela 12.12.2026: tła ostre jak
 * grań Przeglądu rynku i „odpowiednie odstępy od góry … tak aby ta grafika w tle ładnie się
 * prezentowała”): obraz 2200 × 825 leży tuż pod nagłówkiem (wiersz `gora` obrazu na dolnej
 * krawędzi nagłówka), tytuł zakładki zaczyna się na wierszu `dol`. Telefon w pionie: pas
 * `powiekszenie` razy szerszy od ekranu (środek pasa, motyw większy). `lib/kino/tlo.ts`: ulozPas.
 */
const PASY: Partial<Record<Miejsce, { gora: number; dol: number }>> = {
  start: { gora: 0.2, dol: 0.56 },
  laboratorium: { gora: 0.2, dol: 0.6 },
  stacja: { gora: 0.2, dol: 0.6 },
  rozmowa: { gora: 0.24, dol: 0.64 },
  konto: { gora: 0.3, dol: 0.68 },
};
const PROPORCJA_PASA = 2200 / 825;
const POWIEKSZENIE_PASA_PION = 0.9;
/** Miejsca z górnym kadrem (paralaksa, przygaszanie przy zjeździe w dół strony). */
const naKadrzeGrani = (m: Miejsce) => m === "panorama";
/** Ten sam warunek co w kino.css: telefon w pionie dostaje pionowe kadry. */
const PION = "(max-aspect-ratio: 4/5)";
/** Warstwy tła: każde miejsce ma własną (od drugiej fali także strona główna, `start`). */
type Warstwa = Miejsce;
const WARSTWY: readonly Warstwa[] = KOLEJNOSC_MIEJSC;
const warstwa = (m: Miejsce): Warstwa => m;
/** Paralaksa tła: ułamek przewinięcia i górna granica (ułamek wysokości ekranu; pod kadrem
 * jest tyle zapasu obrazu). */
const PARALAKSA = 0.15;
const PARALAKSA_MAKS = 0.18;
// Oś czasu intro (s): pył → koza → napis → koza rozwiewa się w świat.
const INTRO_ZLOZ_OD = 0.04;
const INTRO_ZLOZ_CZAS = 0.65;
const INTRO_NAPIS_OD = 0.34;
const INTRO_ROZWIEJ_OD = 1.15;
const INTRO_ROZWIEJ_CZAS = 0.55;
/** Krycie orbity strony startowej pod intro; to samo co `--krycie-orbity` w kino.css przed
 * startem skryptu (pilnuje test w `test/spojnosc-kina.test.ts`). */
const ORBITA_POD_INTRO = 0.5;
// Nawigacja bez lotu. Znak ładowania pokazujemy tylko przy wolnej odpowiedzi.
const ODLOT_CZAS = 0.07;
const PRZYLOT_CZAS = 0.16;
/** Część cząstek, która składa się w znak zakładki (reszta to pył rozwiany po ekranie). */
const UDZIAL_PRZEDMIOTU = 0.36;
/** Najwięcej cząstek z obrazu tła w kształcie zakładki (ułamek wszystkich). */
const UDZIAL_TLA = 0.3;
const SPOKOJNE_CZAS = 0.05;
const PANELE_GASNA = 0.45;
/** Nowy wynik na tej samej zakładce (test na Stole reliefowym): stary relief przelewa się
 * w nowy, treść zostaje na miejscu. */
const PRZEBUDOWA_CZAS = 1.4;
/** Po tylu sekundach czekania na stronę pod chmurą pojawia się napis „Wczytywanie”. */
const CZEKANIE_NAPIS = 0.8;
const KLUCZ_ANIMACJI = "goatcash-animacje";

type Etap =
  | { rodzaj: "intro"; start: number }
  | {
      rodzaj: "odlot";
      zrodlo: string;
      miejsce: Miejsce;
      /** zakładka docelowa: jej znak składa się z rozwianych cząstek */
      cel: Miejsce;
      start: number;
      czas: number;
    }
  | { rodzaj: "czekanie"; zrodlo: string; miejsce: Miejsce; cel: Miejsce; od: number }
  | {
      rodzaj: "przylot";
      /** Kształt startowy: znak zakładki, intro albo poprzednia zakładka (cofnięcie). */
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
function odczytajAnimacje() {
  try {
    return window.localStorage.getItem(KLUCZ_ANIMACJI);
  } catch {
    return null;
  }
}
function trybSpokojny(): boolean {
  const wybor = document.documentElement.dataset.animacje ?? odczytajAnimacje();
  if (wybor === "wyl") return true;
  if (wybor === "wl") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function Scena({
  children,
  stopka,
  motyw,
  aktywa = [],
  napisy,
  jezyk,
}: {
  children: ReactNode;
  stopka: ReactNode;
  /** przełącznik trybu jasny/ciemny: formularz renderowany na serwerze (E12-6, bez JS) */
  motyw: ReactNode;
  /** napisy ramy w języku interfejsu (tłumaczy serwer, lib/napisy.ts; E12-5) */
  napisy: Napisy;
  jezyk: Jezyk;
  /** lista aktywów do podpowiedzi wyszukiwarki (pusta przy błędzie API: zostaje zwykłe szukanie) */
  aktywa?: readonly AktywoSzukane[];
}) {
  const router = useRouter();
  const sciezka = usePathname();
  const t = napisy.rama;
  const [obecna, setObecna] = useState<Rejestracja | null>(null);
  const [poIntro, setPoIntro] = useState(false);
  const [wIntro, setWIntro] = useState(false);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  // tła pozostałych zakładek: po wczytaniu strony w bezczynności albo przy pierwszym kliknięciu
  // (`data-kino-tla`, app/kino.css; Lighthouse, E12-10)
  const [tlaWszystkie, setTlaWszystkie] = useState(false);
  useEffect(() => {
    let bezczynnosc: number | undefined;
    let zegar: number | undefined;
    const wlacz = () => {
      if (typeof window.requestIdleCallback === "function") {
        bezczynnosc = window.requestIdleCallback(() => setTlaWszystkie(true), { timeout: 3000 });
      } else {
        zegar = window.setTimeout(() => setTlaWszystkie(true), 1500);
      }
    };
    // 2,5 s po `load`: obrazy innych zakładek nie konkurują z treścią i skryptami bieżącej
    const poLoad = () => {
      zegar = window.setTimeout(wlacz, 2500);
    };
    if (document.readyState === "complete") poLoad();
    else window.addEventListener("load", poLoad, { once: true });
    return () => {
      window.removeEventListener("load", poLoad);
      if (bezczynnosc !== undefined) window.cancelIdleCallback(bezczynnosc);
      window.clearTimeout(zegar);
    };
  }, []);
  // Zmiana parametrów w tej samej zakładce (interwał wykresu, źródło i agent w Trafności
  // modeli): serwer liczy nowy widok, a scena od razu pokazuje, że kliknięcie zadziałało
  // (uwaga właściciela 11.12.2026: „długo się ładuje, a w międzyczasie nie ma nic”).
  const [laduje, startLadowania] = useTransition();
  const klikniety = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (laduje || !klikniety.current) return;
    // Po skróceniu listy wyników stara pozycja przewijania może wypaść za końcem strony.
    const id = klikniety.current.dataset.poczatekListy;
    if (id) {
      const tytul = document.getElementById(id);
      tytul?.focus({ preventScroll: true });
      tytul?.scrollIntoView({ block: "start", behavior: "instant" });
    }
    klikniety.current.removeAttribute("aria-busy");
    klikniety.current = null;
  }, [laduje]);
  const plotno = useRef<HTMLCanvasElement>(null);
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

  // Wysokość przypiętego nagłówka dla `scroll-padding-top` (app/kino.css): przewijanie do
  // fokusu z klawiatury i do kotwic kończy się pod nagłówkiem, a nie schowane pod nim
  // (WCAG 2.4.11; nagłówek ma 1 albo 2 rzędy zakładek, zależnie od szerokości)
  useEffect(() => {
    const n = naglowek.current;
    if (!n) return;
    const html = document.documentElement;
    // na telefonie nagłówek nie jest przypięty (app/atlas.css, ≤ 860 px): wtedy 0
    const ustaw = () =>
      html.style.setProperty(
        "--wysokosc-naglowka",
        `${getComputedStyle(n).position === "sticky" ? n.offsetHeight : 0}px`,
      );
    ustaw();
    const obserwator = new ResizeObserver(ustaw);
    obserwator.observe(n);
    // Safari (WebKit) przy przewijaniu do fokusu pomija `scroll-padding-top`: pole z fokusem
    // zostawało pod nagłówkiem (G12, WebKit). Po fokusie dosuwamy więc stronę o brakujący
    // odstęp; w przeglądarkach, które odstęp uwzględniają, element jest już niżej i nic się
    // nie dzieje. Tylko fokus z klawiatury (`:focus-visible`), żeby kliknięcie nie przewijało.
    const dosun = (e: FocusEvent) => {
      const el = e.target;
      if (!(el instanceof HTMLElement) || n.contains(el) || !el.matches(":focus-visible")) return;
      if (getComputedStyle(n).position !== "sticky") return;
      // po przewinięciu przeglądarki do fokusu (bywa po zdarzeniu `focusin`)
      requestAnimationFrame(() => {
        const dol = n.getBoundingClientRect().bottom;
        const gora = el.getBoundingClientRect().top;
        if (gora < dol) window.scrollBy({ top: gora - dol - 12, behavior: "instant" });
      });
    };
    document.addEventListener("focusin", dosun);
    return () => {
      obserwator.disconnect();
      document.removeEventListener("focusin", dosun);
      html.style.removeProperty("--wysokosc-naglowka");
    };
  }, []);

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
    let biuro: ReturnType<typeof kamera>;
    // Pierwszy kadr także na telefonie bez akceleracji, po inicjalizacji treści.
    const sygnal = new AbortController();
    const uruchomBiuro = (poInterakcji = false) => {
      sygnal.abort();
      // Korzystamy z wyniku rozpoznania GPU w silniku cząstek.
      // Przy WebGL liczonym na CPU nie kompilujemy shaderów po raz drugi.
      void Promise.all([
        import("@/lib/kino/kamera"),
        silnik
          ? import("@/lib/kino/wnetrza").then((m) => m.renderer)
          : import("@/lib/kino/rzut").then((m) => m.rzut),
      ])
        .then(([{ kamera }, renderer]) => {
          if (zyje && korzen.current) biuro = kamera(korzen.current, poInterakcji, renderer);
        })
        .catch(() => {
          /* Nawigacja i natywny dialog działają niezależnie od płótna. */
        });
    };
    if (silnik || szer > 860 || spokojnie) uruchomBiuro();
    else {
      const czekaj = setTimeout(() => uruchomBiuro(), 950);
      sygnal.signal.addEventListener("abort", () => clearTimeout(czekaj));
      const obudz = (e: Event) => {
        if (e.target instanceof Element && e.target.closest(".sala, #plan-biura"))
          uruchomBiuro(true);
      };
      for (const typ of ["focusin", "pointermove", "pointerdown", "click"]) {
        korzen.current?.addEventListener(typ, obudz, { signal: sygnal.signal });
      }
    }

    // przejście z wiatrem: tylko z cząstkami i bez ograniczenia ruchu
    const lotWiatru = () => silnik !== null && !spokojnie;
    // próbki obrazów tła (adres → próbki), wczytywane w wolnej chwili po starcie
    const probkiTla = new Map<string, ProbkiTla>();

    let probki: Awaited<ReturnType<typeof probkujLogo>> | null = null;
    const ksztalty = new Map<string, Ksztalt>();
    // zakładka, której treść jest teraz w DOM (kształt liczony z jej paneli)
    let biezaca: Rejestracja | null = null;
    let fokusPoPrzylocie = false;
    let introOd = { rozwiej: INTRO_ROZWIEJ_OD, napis: INTRO_NAPIS_OD };

    const tresc = () => widok.current?.querySelector<HTMLElement>(":scope > .kino-tresc") ?? null;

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
        const e = etykiety.current;
        if (e) {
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
      // tło miejsca jako cząstki (rola panel: widać je tylko w przejściu, w spoczynku tło
      // rysuje CSS): w odlocie tło rozsypuje się w pył, w przylocie składa się z pyłu
      const warstwaTla = tla.current[warstwa(r.miejsce)];
      const g = warstwaTla ? geometriaTla(warstwaTla) : null;
      const pr = g ? probkiTla.get(g.adres) : undefined;
      if (g?.warstwa && pr)
        czastkiTla(b, pr, g.warstwa, Math.round(n * UDZIAL_TLA), szer, wys, sy, los);
    };

    /**
     * Gdzie CSS rysuje obraz tła warstwy (w spoczynku: krycie 1, skala 1,06, bez paralaksy):
     * `cover` i `background-position` z `getComputedStyle`, przekształcenie z prostokąta
     * warstwy na ekranie. Adres obrazu z `background-image` (telefon: kadr pionowy).
     */
    const geometriaTla = (el: HTMLElement) => {
      const st = getComputedStyle(el);
      const adres = adresObrazu(st.backgroundImage);
      const pr = adres ? probkiTla.get(adres) : undefined;
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      if (!adres || w === 0 || h === 0) return null;
      // obraz jeszcze bez próbek: wczytaj w tle (następna budowa kształtu już je ma)
      if (!pr) {
        void probkujTlo(adres, losowe(adres.length * 131)).then((p) => {
          if (!p || probkiTla.has(adres)) return;
          probkiTla.set(adres, p);
          // kształt bieżącej zakładki bez cząstek tła: przelicz w spoczynku (cząstki tła są
          // wtedy niewidoczne, więc zmiana nie skacze na ekranie)
          const r = biezaca;
          if (r && etap.rodzaj === "spoczynek") {
            ksztalty.delete(r.klucz);
            if (wgraneA === r.klucz) wgraneA = null;
            if (wgraneB === r.klucz) wgraneB = null;
          }
        });
        return { adres, warstwa: null };
      }
      // warstwa wystaje o 4% z każdej strony i w spoczynku ma skalę 1,06 wokół środka ekranu
      const skala = 1.06;
      const lewo = szer / 2 - (w * skala) / 2;
      const gora = wys / 2 - (h * skala) / 2;
      return {
        adres,
        warstwa: {
          obraz: okladka(
            w,
            h,
            pr.szer,
            pr.wys,
            pozycja(st.backgroundPositionX),
            pozycja(st.backgroundPositionY),
            szerokoscTla(st.backgroundSize),
          ),
          ekran: { x: lewo, y: gora, skala },
          jasnosc: jasnoscFiltra(st.filter),
        },
      };
    };

    /** Środek i połowa boku znaku zakładki: pod nagłówkiem, w środku wolnego pola. */
    const miejsceZnaku = (): [[number, number], number] => {
      const dol = Math.min(
        Math.max(naglowek.current?.getBoundingClientRect().bottom ?? 0, 0),
        wys * 0.45,
      );
      const polowa = Math.min(szer * 0.3, (wys - dol) * 0.3, 230);
      return [[szer / 2, dol + (wys - dol) * 0.47], polowa];
    };

    /** Kształt: „pyl”, „intro”, „przedmiot:<miejsce>” albo ścieżka zakładki (z treści w DOM). */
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
      } else if (klucz.startsWith("przedmiot:")) {
        const [srodek, polowa] = miejsceZnaku();
        const m = klucz.slice("przedmiot:".length) as Miejsce;
        przedmiot(b, m, srodek, polowa, UDZIAL_PRZEDMIOTU, szer, wys, los);
      } else if (biezaca && klucz === biezaca.klucz) {
        zbudujZakladke(b, biezaca, los);
      }
      const k = b.dopelnij(szer, wys, los);
      ksztalty.set(klucz, k);
      return k;
    };

    let etap: Etap = { rodzaj: "spoczynek", od: -10 };
    let ostatniCzas = 0;
    let wgraneA: string | null = null;
    let wgraneB: string | null = null;
    // kształt widoczny teraz jako B (zostaje, choć zmiana układu usunie go z pamięci kształtów):
    // przebudowa po nowym wyniku startuje z tego, co jest na ekranie
    let widocznyB: { klucz: string; k: Ksztalt } | null = null;
    const mysz = { x: 0, y: 0, gx: 0, gy: 0 };
    const znak = (m: Miejsce) => `przedmiot:${m}`;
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

    /** Krycie treści zakładki. Strona startowa ma osobne krycie orbity (tła pierwszego ekranu):
     * pod intro orbita świeci od pierwszej klatki, a pył kozy wlatuje w nią (decyzja
     * właściciela 28.12.2026, opcja (a): „zrób tak, żeby efekt był jak najlepszy”). Treść
     * i orbita dostają wtedy krycie przez zmienne CSS (`.kino-start`, kino.css). */
    const ustawTresc = (krycie: number, orbita = krycie) => {
      const el = tresc();
      if (!el) return;
      if (el.classList.contains("kino-start")) {
        el.style.opacity = "";
        el.style.visibility = "";
        el.style.setProperty("--krycie-tresci", String(krycie));
        el.style.setProperty("--widocznosc-tresci", krycie > 0 ? "visible" : "hidden");
        el.style.setProperty("--krycie-orbity", String(orbita));
      } else {
        el.style.opacity = String(krycie);
        el.style.visibility = krycie > 0 ? "visible" : "hidden";
      }
      el.inert = krycie < 1;
    };

    // przesunięcie kadru grani przy przewijaniu (px, wygładzone)
    let paralaksa = 0;
    /** Tło miejsca: krycie, skala, przesunięcie w bok (%) i ruch za myszą (%). Kadr grani
     * dostaje też paralaksę przewijania. */
    const ustawTlo = (
      m: Miejsce,
      krycie: number,
      skala: number,
      dx: number,
      mysz: [number, number] = [0, 0],
    ) => {
      const w = warstwa(m);
      const el = tla.current[w];
      if (!el) return;
      el.style.opacity = String(krycie);
      const ty = naKadrzeGrani(w) ? -paralaksa : 0;
      el.style.transform = `translate3d(${dx + mysz[0]}%, calc(${mysz[1]}% + ${ty.toFixed(1)}px), 0) scale(${skala})`;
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
              : PRZYLOT_CZAS,
      };
    };

    // etap i tryb spokojny na korzeniu sceny: obserwowane przez testy ruchu (G12p3,
    // web-kino-ruch); zapis tylko przy zmianie, nie w każdej klatce
    let pokazanyEtap = "";
    let czasRuchu = 0;
    let pokazanySpokoj: boolean | null = null;
    let pokazanyZnak = "";
    const oznacz = () => {
      const k = korzen.current;
      if (!k) return;
      if (etap.rodzaj !== pokazanyEtap) {
        pokazanyEtap = etap.rodzaj;
        k.dataset.kinoEtap = pokazanyEtap;
      }
      // znak zakładki w przejściu z wiatrem (obserwowany przez test ruchu): miejsce docelowe
      const z =
        etap.rodzaj === "odlot" || etap.rodzaj === "czekanie"
          ? wgraneB === znak(etap.cel)
            ? etap.cel
            : ""
          : etap.rodzaj === "przylot" && etap.zrodlo.startsWith("przedmiot:")
            ? etap.zrodlo.slice("przedmiot:".length)
            : "";
      if (z !== pokazanyZnak) {
        pokazanyZnak = z;
        if (z) k.dataset.kinoZnak = z;
        else delete k.dataset.kinoZnak;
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
      // pokój 3D (drugi kontekst WebGL) rysujemy dopiero w spoczynku, nie w przylocie: pierwsza
      // klatka pokoju nowej zakładki (przeniesione płótno, nowy rozmiar bufora, nowa bryła) przy
      // wolnym GPU albo WebGL liczonym na procesorze blokuje potok na 0,5–1 s, a w przylocie
      // wydłużała lot ponad 1 s (G12p3, `kino-ruch`, 02.01.2027); przez 0,16 s przylotu sala
      // pokazuje własne tło i wejście z CSS (biuro.css, kino.css)
      if (etap.rodzaj === "spoczynek") biuro?.klatka(t, spokojnie);
      let postep = 1;
      let srodek: [number, number] = [szer * 0.5, wys * 0.46];
      let promien = Math.min(szer, wys) * 0.2;
      let panelA = 1;
      let panelB = 0;
      let wiatr = 0;
      for (const m of WARSTWY) ustawTlo(m, 0, 1.06, 0);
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
          ustawTresc(0, ORBITA_POD_INTRO);
        }
      }

      if (etap.rodzaj === "odlot") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        // treść i tło rozsypują się w cząstki, wiatr rozwiewa je po ekranie i składa w znak
        // zakładki docelowej; tło CSS gaśnie pod swoimi cząstkami
        // przy ograniczonym ruchu bez znaku: widok przechodzi skokiem przez pył
        wgraj(e.zrodlo, lotWiatru() ? znak(e.cel) : "pyl");
        postep = spokojnie ? (p < 0.5 ? 0 : 1) : p;
        promien = Math.max(szer, wys) * 0.55;
        panelA = 1;
        panelB = 1;
        wiatr = spokojnie ? 0 : 1;
        if (biezaca?.klucz === e.zrodlo) ustawTresc(1 - gladko(0, 0.25, p));
        ustawTlo(
          e.miejsce,
          1 - gladko(silnik ? 0.02 : 0.15, silnik ? 0.4 : 0.95, p),
          1.06 + (spokojnie ? 0 : 0.05 * gladko(0, 1, p)),
          0,
        );
        if (p >= 1)
          etap = { rodzaj: "czekanie", zrodlo: e.zrodlo, miejsce: e.miejsce, cel: e.cel, od: t };
      }

      if (etap.rodzaj === "czekanie") {
        const e = etap;
        const docelowy = lotWiatru() ? znak(e.cel) : "pyl";
        wgraj(docelowy, docelowy);
        postep = 1;
        ustawTresc(0);
        if (biezaca && biezaca.klucz !== e.zrodlo) rozpocznijPrzylot(docelowy, e.miejsce, t);
        else krycieCzekania = gladko(CZEKANIE_NAPIS, CZEKANIE_NAPIS + 0.4, t - e.od);
      }

      if (etap.rodzaj === "przylot") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        const klucz = biezaca?.klucz ?? "pyl";
        wgraj(e.zrodlo, klucz);
        postep = spokojnie ? (p < 0.5 ? 0 : 1) : p;
        const zIntro = e.zrodlo === "intro";
        const zeZnaku = e.zrodlo.startsWith("przedmiot:");
        if (zIntro) {
          srodek = [szer * 0.72, wys * 0.28];
          promien = Math.min(szer, wys) * 0.55;
        } else {
          // znak (albo poprzednia zakładka przy cofnięciu) rozwiewa się w nowy widok
          promien = Math.max(szer, wys) * 0.5;
          wiatr = spokojnie ? 0 : 1;
        }
        panelA = 1;
        panelB = 1;
        const zrodloZnika = 1 - gladko(0, 0.16, p);
        if (zIntro) {
          if (intro.current) intro.current.style.opacity = String(zrodloZnika);
          if (napis.current) napis.current.style.opacity = String(zrodloZnika);
        }
        if (zIntro)
          // pył kozy wlatuje w orbitę (środek lotu leży na dysku), a ona rozjaśnia się do pełna
          ustawTresc(
            gladko(0.78, 1, p),
            ORBITA_POD_INTRO + (1 - ORBITA_POD_INTRO) * gladko(0.15, 0.7, p),
          );
        else ustawTresc(spokojnie ? 1 : gladko(0, 0.85, p));
        if (zIntro) ustawTlo(cel, gladko(0.3, 0.75, p), 1.2 - 0.14 * p, 0);
        else if (zeZnaku) {
          // nowe tło składa się z pyłu: CSS pojawia się pod cząstkami tła, które potem gasną
          ustawTlo(
            cel,
            gladko(silnik ? 0.5 : 0.05, silnik ? 0.95 : 0.75, p),
            1.06 - (spokojnie ? 0 : 0.04 * (1 - gladko(0.4, 1, p))),
            0,
          );
        } else {
          // cofnięcie w historii (bez odlotu): stare tło gaśnie, nowe się pojawia
          ustawTlo(e.miejsceZ, 1 - gladko(0.05, 0.45, p), 1.06, 0);
          ustawTlo(cel, gladko(0.45, 0.95, p), 1.06, 0);
        }
        if ((!zIntro || p >= 0.5) && window.scrollY !== 0 && !window.location.hash)
          window.scrollTo({ top: 0, behavior: "instant" });
        if (p >= 1) {
          etap = { rodzaj: "spoczynek", od: e.start + e.czas };
          if (zIntro) {
            setPoIntro(true);
            setWIntro(false);
          }
          if (fokusPoPrzylocie) {
            fokusPoPrzylocie = false;
            // Przy zmianie trasy Next może szukać kotwicy, gdy w DOM jest
            // jeszcze szkielet. Po przylocie karta modelu ma już własne miejsce.
            const id = window.location.hash.slice(1);
            const karta =
              id.startsWith("agent-") || id === "agenci-tytul" ? document.getElementById(id) : null;
            const celFokusu = karta ?? tresc()?.querySelector<HTMLElement>("h1");
            if (celFokusu) {
              celFokusu.tabIndex = -1;
              celFokusu.focus({ preventScroll: true });
              karta?.scrollIntoView({ block: "start", behavior: "instant" });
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
        ustawTlo(cel, 1, 1.06, 0, spokojnie ? [0, 0] : [-mysz.gx * 0.8, -mysz.gy * 0.6]);
      }

      if (czekanie.current) czekanie.current.style.opacity = String(krycieCzekania);
      // treść w drodze: `aria-busy` na obszarze zakładek (jak dawny szkielet `loading.tsx`,
      // który zakładki tej sceny zastąpiły czekaniem sceny; E12-10, spojnosc.md, zasada 7)
      const w = widok.current;
      if (w) {
        const zajety = etap.rodzaj === "czekanie" || etap.rodzaj === "odlot";
        if (zajety !== (w.getAttribute("aria-busy") === "true")) {
          if (zajety) w.setAttribute("aria-busy", "true");
          else w.removeAttribute("aria-busy");
        }
      }
      // szkielet ładowania nowej zakładki (`loading.tsx`) nie zasłania rozwiania: w odlocie
      // niewidoczny; w czekaniu ze znakiem zakładki też (fala 4, prośba właściciela 12.12.2026:
      // „cokolwiek ma się pokazać dopiero po szali”; wcześniej przy wolnej Trafności modeli tytuł
      // i pusta tabela szkieletu wchodziły na wagę, a potem waga wracała przy przylocie), wtedy
      // znak z napisem „Wczytywanie zakładki…” mówi, że strona jest w drodze; bez znaku (bez
      // WebGL, ograniczony ruch) szkielet pojawia się z napisem, gdy strona się spóźnia
      const szkielet = widok.current?.querySelector<HTMLElement>(":scope > .kino-ladowanie");
      if (szkielet)
        szkielet.style.opacity =
          etap.rodzaj === "odlot" || (etap.rodzaj === "czekanie" && lotWiatru())
            ? "0"
            : etap.rodzaj === "czekanie"
              ? String(krycieCzekania)
              : "";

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
        // podpisy kadru (OKX, Bybit, szczyt) należą do górnego kadru: gasną przy zejściu
        // w dół i jadą z kadrem (paralaksa, ruch za myszą)
        e.style.opacity = naPanoramie && cel === "panorama" ? String(1 - zjazd()) : "0";
        e.style.transform = `translate3d(0, ${(-paralaksa).toFixed(1)}px, 0)`;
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
        wiatr,
      });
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
          ? { rozwiej: 0.45, napis: 0 }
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
      if (etap.rodzaj === "przylot") {
        // nowa strona w trakcie przylotu (szybkie kliknięcia): lot od tego, co jest na ekranie
        const z = wgraneB && ksztalty.has(wgraneB) ? wgraneB : "pyl";
        rozpocznijPrzylot(z, etap.miejsceZ, t);
      } else if (etap.rodzaj === "spoczynek") {
        // wejście bez kliknięcia w scenie (przycisk „wstecz”, wyszukiwarka): lot od starego
        // kształtu, jeśli jest jeszcze w pamięci
        const z = poprzednia && ksztalty.has(poprzednia.klucz) ? poprzednia.klucz : "pyl";
        rozpocznijPrzylot(z, poprzednia?.miejsce ?? "intro", t);
      }
      // w odlocie i czekaniu: przylot zacznie się po złożeniu znaku zakładki (klatka)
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
        const zrodlo = od?.klucz ?? "pyl";
        if (silnik) {
          silnik.ustawA(zbuduj(zrodlo));
          wgraneA = zrodlo;
        }
        etap = {
          rodzaj: "odlot",
          zrodlo,
          miejsce: od?.miejsce ?? "start",
          cel: miejsceCelu,
          start: ostatniCzas,
          czas: spokojnie ? SPOKOJNE_CZAS : ODLOT_CZAS,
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

    // próbki obrazów tła wszystkich miejsc w wolnej chwili po starcie: pierwsze przejście
    // ma już z czego rozsypać tło (bez cząstek: tylko przenikanie)
    const wczytajTla = window.setTimeout(() => {
      if (!silnik) return;
      for (const m of WARSTWY) {
        const el = tla.current[m];
        if (el) geometriaTla(el);
      }
    }, 1200);

    if (ostatnia.current) zacznijOd(ostatnia.current);

    const naRozmiar = () => {
      szer = ekranSzer();
      wys = ekranWys();
      silnik?.rozmiar(szer, wys, dpr);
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
    const preferencje = window.matchMedia("(prefers-reduced-motion: reduce)");
    const zmienRuch = () => {
      spokojnie = trybSpokojny();
    };
    preferencje.addEventListener("change", zmienRuch);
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
        if (silnik) probki = await probkujLogo("/logo.png", n * 0.9);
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
      window.clearTimeout(wczytajTla);
      window.removeEventListener("resize", naRozmiar);
      naUklad.disconnect();
      preferencje.removeEventListener("change", zmienRuch);
      naTryb.disconnect();
      window.removeEventListener("pointermove", naMysz);
      window.removeEventListener("keydown", naKlawisz);
      window.removeEventListener("pointerdown", naWskazanie);
      sterowanie.current.rejestruj = null;
      sygnal.abort();
      biuro?.koniec();
      silnik?.zniszcz();
      delete window.__kino;
    };
  }, []);

  // Na telefonie źródła cen mieszczą się w jednym wierszu tuż pod wyszukiwarką.
  useEffect(() => {
    if (!obecna) return;
    const ustaw = () => {
      const t = widok.current?.querySelector<HTMLElement>(".kino-tytul--scena");
      if (!t) return;
      if (naglowek.current)
        etykiety.current?.style.setProperty(
          "--dane-y",
          naglowek.current.offsetTop + naglowek.current.offsetHeight + 12 + "px",
        );
      if (!window.matchMedia(PION).matches) {
        t.style.removeProperty("--tytul-odstep");
        return;
      }
      const n = naglowek.current;
      if (!n) return;
      const wiersz = n.offsetTop + n.offsetHeight + 24;
      etykiety.current?.style.setProperty("--dane-y", wiersz + "px");
      let dolGrani = wiersz + 52;
      // Pasek z informacją o ryzyku jest poza korzeniem sceny.
      for (
        let el = n.offsetParent as HTMLElement | null;
        el;
        el = el.offsetParent as HTMLElement | null
      )
        dolGrani += el.offsetTop;
      let gora = 0;
      for (let e: HTMLElement | null = t; e; e = e.offsetParent as HTMLElement | null)
        gora += e.offsetTop;
      t.style.setProperty("--tytul-odstep", `${odstepPodGrania(dolGrani, gora, 24, 0)}px`);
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

  // pasy tła zakładek (fala 4): obraz pasa tuż pod nagłówkiem, tytuł zakładki pod motywem
  // (`ulozPas`); na każdym ekranie, przeliczane przy zmianie okna i układu nad tytułem
  useEffect(() => {
    if (!obecna) return;
    const ustaw = () => {
      const n = naglowek.current;
      if (!n) return;
      const pion = window.matchMedia(PION).matches;
      const naglowekDol = n.getBoundingClientRect().bottom + window.scrollY;
      let tytulY: number | null = null;
      for (const [m, pas] of Object.entries(PASY) as [Miejsce, { gora: number; dol: number }][]) {
        const el = tla.current[m as Warstwa];
        if (!el || el.offsetWidth === 0) continue;
        const p = ulozPas({
          szerOkna: window.innerWidth,
          wysOkna: window.innerHeight,
          szerWarstwy: el.offsetWidth,
          wysWarstwy: el.offsetHeight,
          skala: 1.06,
          naglowekDol: naglowekDol + 4,
          proporcja: PROPORCJA_PASA,
          // Na telefonie pas cząstek sięga łuku orbity nad tytułem.
          powiekszenie: m === "start" ? (pion ? 2.35 : 0.38) : pion ? POWIEKSZENIE_PASA_PION : 0.28,
          gora: pas.gora,
          dol: pas.dol,
        });
        el.style.setProperty("--tlo-szer", `${p.szer.toFixed(1)}px`);
        el.style.setProperty("--tlo-y", `${p.y.toFixed(1)}px`);
        if (m === obecna.miejsce) tytulY = p.tytul;
      }
      const t = widok.current?.querySelector<HTMLElement>(":scope > .kino-tresc .kino-tytul");
      if (!t) return;
      if (tytulY === null) {
        t.style.removeProperty("--pas-odstep");
        return;
      }
      let gora = 0;
      for (let e: HTMLElement | null = t; e; e = e.offsetParent as HTMLElement | null)
        gora += e.offsetTop;
      // własny odstęp nie wlicza się do `offsetTop` tytułu (padding), więc bez zapętlenia
      t.style.setProperty("--pas-odstep", `${odstepPodGrania(tytulY, gora, 0, 0)}px`);
    };
    ustaw();
    window.addEventListener("resize", ustaw);
    void document.fonts?.ready.then(ustaw);
    const naUklad = new ResizeObserver(ustaw);
    naUklad.observe(document.body);
    if (naglowek.current) naUklad.observe(naglowek.current);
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
    setTlaWszystkie(true);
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
      stany: napisy.stany,
    }),
    [rejestruj, poIntro, webgl, napisy.stany],
  );

  const miejsce = obecna?.miejsce ?? null;
  const czasDanych = obecna?.dane.czasDanych ?? null;
  const klucz = obecna?.klucz ?? null;
  // Sygnały (E19b, ADR-0011) stoją na tle Trafności modeli (miejsce „stacja”), jak Polityka
  // prywatności na tle Konta; zakładkę odróżnia adres strony
  const naSygnalach = klucz?.split("?")[0] === "/sygnaly";
  const naMozgu = klucz?.split("?")[0] === "/mozg";
  // Alerty (E13, rozmowa 08) stoją na tle Konta; zakładkę odróżnia adres strony
  const naAlertach = klucz?.split("?")[0] === "/alerty";
  // Skaner Solana (E18) stoi na tle Zapytaj rynek (miejsce „rozmowa”)
  const naSkanerze = klucz?.split("?")[0] === "/skaner";

  // Pierwszy render bez JS zachowuje wszystkie odnośniki. Po zmianie trasy
  // zwijamy menu również przy przejściu wstecz.
  const [menu, setMenu] = useState(false);
  const przyciskMenu = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (klucz !== null) setMenu(false);
  }, [klucz]);
  useEffect(() => {
    if (!menu) return;
    const zamknij = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented && przyciskMenu.current?.offsetWidth) {
        setMenu(false);
        przyciskMenu.current.focus();
      }
    };
    window.addEventListener("keydown", zamknij);
    return () => window.removeEventListener("keydown", zamknij);
  }, [menu]);

  return (
    <Kontekst.Provider value={kontekst}>
      <div
        className="kino"
        ref={korzen}
        data-webgl={webgl === null ? undefined : webgl ? "1" : "0"}
        data-kino-tla={tlaWszystkie ? "" : undefined}
        onClickCapture={naKlik}
      >
        <Plan
          adres={klucz ?? "/"}
          aktywo={(aktywa.find((a) => a.symbol === "BTC") ?? aktywa[0])?.id}
          idz={(href) => sterowanie.current.idz(href)}
          napisy={t}
        />
        <div className="kino-tla" aria-hidden="true">
          {WARSTWY.map((m) => (
            <div
              key={m}
              className={`kino-tlo kino-tlo--${m}`}
              ref={(el) => {
                tla.current[m] = el;
              }}
            ></div>
          ))}
          <div className="kino-winieta" />
          <Swiatlo />
        </div>
        {/* płótno to dekoracja i obraz danych dostępnych też w tekście; czytnik ekranu go pomija */}
        <div aria-hidden="true">
          <canvas ref={plotno} className="kino-plotno" />
        </div>
        <div className="kino-etykiety" ref={etykiety} aria-hidden="true">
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
          {laduje ? <span className="kino-laduje__napis">{t.wczytywanie}</span> : null}
        </p>
        <p className="kino-czekanie" ref={czekanie} aria-hidden="true">
          {t.wczytywanieZakladki}
        </p>

        <header
          className="kino-naglowek"
          ref={naglowek}
          inert={wIntro}
          data-menu={menu ? "otwarte" : "zamkniete"}
        >
          <Link href="/" className="kino-marka">
            <Image src="/logo-maly.png" alt="" width={54} height={36} priority />
            <span>GoatCash</span>
          </Link>
          <button
            type="button"
            ref={przyciskMenu}
            className="kino-menu"
            aria-controls="zakladki-kina ustawienia-kina"
            aria-expanded={menu === true}
            onClick={() => setMenu(!menu)}
          >
            <svg
              aria-hidden="true"
              width="18"
              height="18"
              viewBox="0 0 20 20"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
            >
              <path d={menu ? "M4 4L16 16M4 16L16 4" : "M2 5h16M2 10h16M2 15h16"} />
            </svg>
            Menu
          </button>
          <nav aria-label={t.nawigacja} id="zakladki-kina">
            <span className="opis-menu">{t.nawigacja}</span>
            <ul className="kino-nawigacja">
              {/* nazwy zakładek bez metafor sceny (poprawki interfejsu 10.12.2026) */}
              <li>
                <Link href="/" aria-current={miejsce === "start" ? "page" : undefined}>
                  <Ikona nazwa="start" />
                  <span className="kino-nawigacja__zakladka">{t.start}</span>
                </Link>
              </li>
              <li>
                <Link href="/rynek" aria-current={miejsce === "panorama" ? "page" : undefined}>
                  <Ikona nazwa="rynek" />
                  <span className="kino-nawigacja__zakladka">{t.rynek}</span>
                </Link>
              </li>
              {/* Zakładka aktywa jest w HTML z serwera (ścieżka `/aktywa/…`), zanim widok się
                  zarejestruje: dodana dopiero po hydratacji zawijała pasek zakładek do drugiej
                  linii i przesuwała całą treść (CLS 0,73 na komputerze, Lighthouse, E12-10). */}
              {miejsce === "obserwatorium" ||
              (miejsce === null && sciezka.startsWith("/aktywa/")) ? (
                <li className="zakladka-aktywa">
                  <Link href={obecna?.klucz ?? sciezka} aria-current="page">
                    <Ikona nazwa="aktywo" />
                    <span className="kino-nawigacja__zakladka">
                      {obecna?.podpis ? wstaw(t.aktywoZNazwa, { nazwa: obecna.podpis }) : t.aktywo}
                    </span>
                  </Link>
                </li>
              ) : null}
              <li>
                <Link
                  href="/laboratorium"
                  aria-current={miejsce === "laboratorium" ? "page" : undefined}
                >
                  <Ikona nazwa="laboratorium" />
                  <span className="kino-nawigacja__zakladka">{t.laboratorium}</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/sygnaly"
                  aria-current={miejsce === "stacja" && naSygnalach ? "page" : undefined}
                >
                  <Ikona nazwa="sygnaly" />
                  <span className="kino-nawigacja__zakladka">{t.sygnaly}</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/metody"
                  aria-current={
                    miejsce === "stacja" && !naSygnalach && !naMozgu ? "page" : undefined
                  }
                >
                  <Ikona nazwa="metody" />
                  <span className="kino-nawigacja__zakladka">{t.metody}</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/mozg"
                  aria-current={miejsce === "stacja" && naMozgu ? "page" : undefined}
                >
                  <Ikona nazwa="mozg" />
                  <span className="kino-nawigacja__zakladka">{t.mozg}</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/zapytaj"
                  aria-current={miejsce === "rozmowa" && !naSkanerze ? "page" : undefined}
                >
                  <Ikona nazwa="zapytaj" />
                  <span className="kino-nawigacja__zakladka">{t.zapytaj}</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/skaner"
                  aria-current={miejsce === "rozmowa" && naSkanerze ? "page" : undefined}
                >
                  <Ikona nazwa="skaner" />
                  <span className="kino-nawigacja__zakladka">{t.skaner}</span>
                </Link>
              </li>
              <li>
                <Link href="/alerty" aria-current={naAlertach ? "page" : undefined}>
                  <Ikona nazwa="alerty" />
                  <span className="kino-nawigacja__zakladka">{t.alerty}</span>
                </Link>
              </li>
            </ul>
          </nav>
          <Wyszukiwarka aktywa={aktywa} idz={(href) => sterowanie.current.idz(href)} napisy={t} />
          <div className="kino-animacje" id="ustawienia-kina">
            <PrzelacznikAnimacji napisy={napisy.animacje} />
            <PrzelacznikJezyka jezyk={jezyk} napisy={napisy.jezyk} />
            {motyw}
          </div>
          {/* czas ostatniej świecy z danych zakładki; przy braku danych napisany wprost */}
          <p className="kino-czas liczby" data-testid="czas-danych">
            {obecna === null
              ? t.daneDoBrak
              : czasDanych
                ? wstaw(t.daneDo, { czas: czasDanych })
                : t.daneBrak}
          </p>
          {/* Moje konto: ikona w prawym rogu nagłówka (prośba właściciela 08.12.2026),
              jak w innych aplikacjach; nazwa dla czytnika i podpowiedź w `title` */}
          <Link
            href="/konto"
            className="kino-konto"
            aria-current={miejsce === "konto" && !naAlertach ? "page" : undefined}
            aria-label={t.konto}
            title={t.konto}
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
            <Link href="/prywatnosc">{t.prywatnosc}</Link>
          </p>
        </div>
      </div>
    </Kontekst.Provider>
  );
}
