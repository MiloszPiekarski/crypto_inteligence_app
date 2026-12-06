"use client";
/**
 * Kontroler sceny kinowej (wizja „Grań”): intro z kozą z logo, widoki Panorama grani
 * i Obserwatorium, przejście cząstkowe z lotem kamery.
 *
 * Wszystko, co się rusza, jest funkcją czasu `t` (sekundy): pętla `requestAnimationFrame`
 * podaje czas zegara, a w trybie nagrania (`?nagranie=1`) czas podaje skrypt nagrania przez
 * `window.__kino.klatka(t)`. Dzięki temu nagranie klatka po klatce pokazuje dokładnie to,
 * co widzi użytkownik.
 *
 * Dane są zawsze w DOM (panele, tabele, podpisy); cząstki są warstwą nad tłem. Bez WebGL2
 * scena działa bez cząstek (statyczne logo, wykres stożka z ECharts), przy
 * `prefers-reduced-motion` bez lotu cząstek i z krótkim przenikaniem.
 */
import Image from "next/image";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { probkujLogo } from "@/lib/kino/logo";
import { type Silnik, utworzSilnik } from "@/lib/kino/silnik";
import {
  Budowa,
  historia,
  type Ksztalt,
  koza,
  losowe,
  type Prostokat,
  panele,
  punktPlyty,
  pyl,
  silaWiatru,
  stozek,
  strumienie,
  ukladStozka,
  wiatr,
} from "@/lib/kino/uklad";
import type { Quantiles } from "@/lib/typy";

export type Widok = "panorama" | "obserwatorium";
type Miejsce = Widok | "intro";

export type DaneSceny = {
  ryzykoBtc: "niskie" | "podwyższone" | "wysokie" | null;
  stozek: { zamkniecia: number[]; zamkniecie: number; q: Quantiles } | null;
  czasDanych: string | null;
};

const NAZWY: Record<Widok, { miejsce: string; zakladka: string }> = {
  panorama: { miejsce: "Panorama grani", zakladka: "Przegląd rynku" },
  obserwatorium: { miejsce: "Obserwatorium", zakladka: "BTC" },
};

// Oś czasu intro (s): pył → koza → napis → koza rozwiewa się w świat.
/**
 * Kadry Panoramy „Grań z danych” (public/kino): proporcje i punkty odczytane z kadru (ułamki):
 * złoty szczyt i grzbiet grani przy lewej i prawej krawędzi. `przesuniecie` zsuwa kadr w dół
 * pod nagłówek, tak samo jak `background-position` w kino.css (21,6vh = 0,2 · 108vh;
 * 8,64vh = 0,08 · 108vh).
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
    przesuniecie: 0.08,
  },
} as const;
/** Ten sam warunek co w kino.css: telefon w pionie dostaje pionowe fotografie. */
const PION = "(max-aspect-ratio: 4/5)";
const INTRO_ZLOZ_OD = 0.3;
const INTRO_ZLOZ_CZAS = 2.4;
const INTRO_NAPIS_OD = 2.5;
const INTRO_ROZWIEJ_OD = 3.8;
const INTRO_ROZWIEJ_CZAS = 1.7;
// Przejście między zakładkami (s) i wygaszanie cząstek paneli po złożeniu widoku.
const PRZEJSCIE_CZAS = 1.15;
const PRZEJSCIE_SPOKOJNE = 0.35;
const PANELE_GASNA = 0.45;

type Etap =
  | { rodzaj: "intro"; start: number }
  | { rodzaj: "przejscie"; od: Miejsce; do: Widok; start: number; czas: number; kierunek: 1 | -1 }
  | { rodzaj: "spoczynek"; widok: Widok; od: number };

declare global {
  interface Window {
    __kino?: {
      klatka: (t: number) => void;
      przejdz: (cel: Widok) => void;
      pomin: () => void;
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

export function Kino({
  poczatek,
  panorama,
  obserwatorium,
  baner: banerPorady,
  stopka,
  dane,
}: {
  poczatek: Miejsce;
  panorama: ReactNode;
  obserwatorium: ReactNode;
  baner: ReactNode;
  stopka: ReactNode;
  dane: DaneSceny;
}) {
  const [aktywny, setAktywny] = useState<Miejsce>(poczatek);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  const plotno = useRef<HTMLCanvasElement>(null);
  const widoki = useRef<Record<Widok, HTMLDivElement | null>>({
    panorama: null,
    obserwatorium: null,
  });
  const tla = useRef<Record<Miejsce, HTMLDivElement | null>>({
    intro: null,
    panorama: null,
    obserwatorium: null,
  });
  const intro = useRef<HTMLDivElement>(null);
  const napis = useRef<HTMLDivElement>(null);
  const etykiety = useRef<HTMLDivElement>(null);
  const naglowek = useRef<HTMLElement>(null);
  const baner = useRef<HTMLDivElement>(null);
  const sterowanie = useRef<{
    przejdz: (cel: Widok, historiaUrl?: boolean) => void;
    pomin: () => void;
  }>({
    przejdz: () => {},
    pomin: () => {},
  });

  useEffect(() => {
    const plotnoEl = plotno.current;
    if (!plotnoEl) return;
    const spokojnie = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const nagranie = new URLSearchParams(window.location.search).has("nagranie");
    // ograniczony ruch: koza i napis od razu, bez składania; wejście do Panoramy po 1,5 s
    const rozwiejOd = spokojnie ? 1.5 : INTRO_ROZWIEJ_OD;
    const napisOd = spokojnie ? 0 : INTRO_NAPIS_OD;
    // rozmiar płótna (przypiętego do ekranu), nie window.inner*: gdy coś wystaje w poziomie,
    // inner* na telefonie podaje szerszy widok układu i cząstki rozjeżdżają się z treścią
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

    let probki: Awaited<ReturnType<typeof probkujLogo>> | null = null;
    const ksztalty = new Map<Miejsce | "pyl", Ksztalt>();

    const prostokatyPaneli = (w: Widok): Prostokat[] => {
      const el = widoki.current[w];
      if (!el) return [];
      const sy = window.scrollY;
      return [...el.querySelectorAll<HTMLElement>("[data-kino-panel]")].map((p) => {
        const r = p.getBoundingClientRect();
        return { x: r.left, y: r.top + sy, w: r.width, h: r.height };
      });
    };

    const zbuduj = (m: Miejsce | "pyl"): Ksztalt => {
      const gotowy = ksztalty.get(m);
      if (gotowy) return gotowy;
      const b = new Budowa(n);
      const los = losowe(m.length * 7919 + 17);
      if (m === "pyl") {
        pyl(b, Math.round(n * 0.35), szer, wys, los);
      } else if (m === "intro") {
        if (probki) {
          // pod banerem porady (zostaje widoczny), nad napisem marki
          const gora = (baner.current?.getBoundingClientRect().bottom ?? 0) + wys * 0.03;
          const dol = wys * 0.7;
          const h = Math.min(dol - gora, (szer * 0.8 * probki.wys) / probki.szer);
          const w = (h * probki.szer) / probki.wys;
          koza(b, probki, { x: (szer - w) / 2, y: gora + (dol - gora - h) / 2, w, h }, n);
        }
      } else {
        panele(b, prostokatyPaneli(m), Math.round(n * 0.3), los);
        const sila = spokojnie ? 0 : silaWiatru(dane.ryzykoBtc);
        if (m === "panorama") {
          // punkty z kadru Panoramy: nurty OKX i Bybit płyną grzbietem grani do złotego szczytu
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
          wiatr(b, sila, szer, wys, los);
        } else {
          const el = widoki.current.obserwatorium?.querySelector<HTMLElement>("[data-kino-stozek]");
          if (el && dane.stozek) {
            const r = el.getBoundingClientRect();
            const prost = { x: r.left, y: r.top + window.scrollY, w: r.width, h: r.height };
            const u = ukladStozka(dane.stozek.zamkniecia, dane.stozek.zamkniecie, dane.stozek.q);
            historia(b, dane.stozek.zamkniecia, u, prost, Math.round(n * 0.08), los);
            stozek(b, dane.stozek.zamkniecie, dane.stozek.q, u, prost, Math.round(n * 0.26), los);
          }
          wiatr(b, sila * 0.6, szer, wys, los);
        }
      }
      const k = b.dopelnij(szer, wys, los);
      ksztalty.set(m, k);
      return k;
    };

    let etap: Etap =
      poczatek === "intro"
        ? { rodzaj: "intro", start: 0 }
        : { rodzaj: "spoczynek", widok: poczatek, od: -10 };
    let ostatniCzas = 0;
    let wgraneA: Miejsce | "pyl" | null = null;
    let wgraneB: Miejsce | null = null;
    const mysz = { x: 0, y: 0, gx: 0, gy: 0 };

    const wgraj = (a: Miejsce | "pyl", b: Miejsce) => {
      if (!silnik) return;
      if (wgraneA !== a) {
        silnik.ustawA(zbuduj(a));
        wgraneA = a;
      }
      if (wgraneB !== b) {
        silnik.ustawB(zbuduj(b));
        wgraneB = b;
      }
    };

    const ustawWidok = (w: Widok, krycie: number, widoczny: boolean) => {
      const el = widoki.current[w];
      if (!el) return;
      el.style.opacity = String(krycie);
      el.style.visibility = widoczny ? "visible" : "hidden";
    };

    const ustawTlo = (m: Miejsce, krycie: number, skala: number, dx: number) => {
      const el = tla.current[m];
      if (!el) return;
      el.style.opacity = String(krycie);
      el.style.transform = `translate3d(${dx}%, 0, 0) scale(${skala})`;
    };

    const zakoncz = (w: Widok, t: number) => {
      etap = { rodzaj: "spoczynek", widok: w, od: t };
      setAktywny(w);
    };

    const klatka = (t: number) => {
      ostatniCzas = t;
      // paralaksa za myszą: tylko w spoczynku, wygładzona
      mysz.gx += (mysz.x - mysz.gx) * 0.06;
      mysz.gy += (mysz.y - mysz.gy) * 0.06;
      const czasSceny = spokojnie ? t * 0.25 : t;
      let postep = 1;
      let chmura: [number, number] = [szer * 0.5, wys * 0.45];
      let promien = Math.min(szer, wys) * 0.2;
      let panelA = 1;
      let panelB = 0;
      for (const m of ["intro", "panorama", "obserwatorium"] as Miejsce[]) ustawTlo(m, 0, 1.06, 0);

      if (etap.rodzaj === "intro") {
        const ti = t - etap.start;
        if (ti >= rozwiejOd) {
          etap = {
            rodzaj: "przejscie",
            od: "intro",
            do: "panorama",
            start: etap.start + rozwiejOd,
            czas: spokojnie ? PRZEJSCIE_SPOKOJNE : INTRO_ROZWIEJ_CZAS,
            kierunek: 1,
          };
        } else {
          wgraj("pyl", "intro");
          postep = spokojnie ? 1 : gladko(0, 1, (ti - INTRO_ZLOZ_OD) / INTRO_ZLOZ_CZAS);
          chmura = [szer * 0.5, wys * 0.44];
          promien = Math.min(szer, wys) * 0.12;
          ustawTlo("intro", 1, 1.04 + 0.02 * gladko(0, rozwiejOd, ti), 0);
          if (intro.current) {
            intro.current.style.opacity = "1";
            intro.current.style.visibility = "visible";
          }
          if (napis.current)
            napis.current.style.opacity = String(gladko(napisOd, napisOd + 0.6, ti));
          ustawWidok("panorama", 0, false);
          ustawWidok("obserwatorium", 0, false);
        }
      }

      if (etap.rodzaj === "przejscie") {
        const e = etap;
        const p = Math.min(1, (t - e.start) / e.czas);
        wgraj(e.od, e.do);
        postep = spokojnie ? (p < 0.5 ? 0 : 1) : p;
        // chmura leci w stronę lotu kamery: na środku przejścia jest przesunięta i rozległa
        chmura =
          e.od === "intro"
            ? [szer * 0.72, wys * 0.28]
            : [szer * (0.5 - 0.12 * e.kierunek), wys * 0.46];
        promien = Math.min(szer, wys) * (e.od === "intro" ? 0.55 : 0.24);
        panelA = 1;
        panelB = 1;
        const zrodloZnika = 1 - gladko(0, 0.16, p);
        const celPojawia = gladko(0.8, 1, p);
        if (e.od === "intro") {
          if (intro.current) intro.current.style.opacity = String(zrodloZnika);
          if (napis.current) napis.current.style.opacity = String(zrodloZnika);
        } else {
          ustawWidok(e.od, zrodloZnika, zrodloZnika > 0);
        }
        for (const w of ["panorama", "obserwatorium"] as Widok[]) {
          if (w === e.do) ustawWidok(w, celPojawia, true);
          else if (w !== e.od) ustawWidok(w, 0, false);
        }
        // lot kamery: stare tło odjeżdża i przybliża się, nowe nadlatuje z kierunku lotu
        const k = e.kierunek;
        ustawTlo(e.od, 1 - gladko(0.3, 0.75, p), 1.06 + 0.2 * p, -7 * k * p);
        ustawTlo(e.do, gladko(0.3, 0.75, p), 1.26 - 0.2 * p, 7 * k * (1 - p));
        if (p >= 0.5 && window.scrollY !== 0) window.scrollTo({ top: 0, behavior: "instant" });
        if (p >= 1) {
          if (intro.current) intro.current.style.visibility = "hidden";
          zakoncz(e.do, e.start + e.czas);
        }
      }

      if (etap.rodzaj === "spoczynek") {
        const w = etap.widok;
        wgraj(wgraneA ?? w, w);
        postep = 1;
        panelB = 1 - gladko(0, PANELE_GASNA, t - etap.od);
        ustawWidok(w, 1, true);
        ustawWidok(w === "panorama" ? "obserwatorium" : "panorama", 0, false);
        ustawTlo(w, 1, 1.06, 0);
        const el = tla.current[w];
        if (el && !spokojnie) {
          el.style.transform = `translate3d(${-mysz.gx * 0.8}%, ${-mysz.gy * 0.6}%, 0) scale(1.06)`;
        }
        if (intro.current) intro.current.style.visibility = "hidden";
      }

      if (naglowek.current) {
        const k =
          etap.rodzaj === "intro"
            ? 0
            : etap.rodzaj === "przejscie" && etap.od === "intro"
              ? gladko(0.6, 1, (t - etap.start) / etap.czas)
              : 1;
        naglowek.current.style.opacity = String(k);
        naglowek.current.style.visibility = k > 0 ? "visible" : "hidden";
      }

      if (etykiety.current) {
        const naPanoramie =
          (etap.rodzaj === "spoczynek" && etap.widok === "panorama") ||
          (etap.rodzaj === "przejscie" &&
            etap.do === "panorama" &&
            t - etap.start > etap.czas * 0.8);
        etykiety.current.style.opacity = naPanoramie ? "1" : "0";
      }

      silnik?.rysuj({
        czas: czasSceny,
        postep,
        chmura,
        promien,
        przewiniecie: window.scrollY,
        panelA,
        panelB,
        spokoj: spokojnie ? 0.2 : 1,
      });
    };

    const przejdz = (cel: Widok, historiaUrl = true) => {
      const t = ostatniCzas;
      let od: Miejsce;
      if (etap.rodzaj === "spoczynek") {
        if (etap.widok === cel) return;
        od = etap.widok;
      } else if (etap.rodzaj === "przejscie") {
        // kolejne kliknięcie w trakcie lotu: dokończ bieżący lot od razu
        if (etap.do === cel) return;
        od = etap.do;
      } else {
        od = "intro";
      }
      if (silnik) {
        silnik.ustawA(zbuduj(od));
        wgraneA = od;
      }
      etap = {
        rodzaj: "przejscie",
        od,
        do: cel,
        start: t,
        czas: spokojnie ? PRZEJSCIE_SPOKOJNE : PRZEJSCIE_CZAS,
        kierunek: cel === "obserwatorium" ? 1 : -1,
      };
      if (historiaUrl) {
        const url = new URL(window.location.href);
        url.searchParams.set("widok", cel);
        window.history.pushState({ widok: cel }, "", url);
      }
    };

    const pomin = () => {
      if (etap.rodzaj !== "intro") return;
      const ti = ostatniCzas - etap.start;
      if (ti < rozwiejOd) etap = { rodzaj: "intro", start: ostatniCzas - rozwiejOd };
    };
    sterowanie.current = { przejdz, pomin };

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
    const naHistorie = () => {
      const w = new URLSearchParams(window.location.search).get("widok");
      if (w === "panorama" || w === "obserwatorium") przejdz(w, false);
    };
    window.addEventListener("resize", naRozmiar);
    // Kształty widoków są przypięte do położeń paneli i wykresu na stronie. Gdy układ się
    // przesunie (nagłówek po intro, doczytana czcionka, łamanie tekstu na telefonie), cząstki
    // muszą zostać przeliczone, inaczej stożek rozjedzie się z osiami wykresu.
    const naUklad = new ResizeObserver(() => {
      for (const m of ["panorama", "obserwatorium", "intro"] as const) ksztalty.delete(m);
      if (wgraneA !== "pyl") wgraneA = null;
      wgraneB = null;
    });
    naUklad.observe(document.body);
    for (const el of Object.values(widoki.current)) if (el) naUklad.observe(el);
    window.addEventListener("pointermove", naMysz);
    window.addEventListener("popstate", naHistorie);

    let ramka = 0;
    let zyje = true;
    const start = performance.now();
    const petla = () => {
      if (!zyje) return;
      klatka((performance.now() - start) / 1000);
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
        window.__kino = { klatka, przejdz: (c) => przejdz(c), pomin, gotowe: true };
        klatka(0);
      } else {
        petla();
      }
    })();

    return () => {
      zyje = false;
      cancelAnimationFrame(ramka);
      window.removeEventListener("resize", naRozmiar);
      naUklad.disconnect();
      window.removeEventListener("pointermove", naMysz);
      window.removeEventListener("popstate", naHistorie);
      silnik?.zniszcz();
      delete window.__kino;
    };
  }, [poczatek, dane]);

  // bez WebGL: wykres stożka z ECharts zamiast cząstek
  useEffect(() => {
    if (webgl !== false) return;
    for (const el of document.querySelectorAll<HTMLElement>("[data-kino-zapas]")) el.hidden = false;
    for (const el of document.querySelectorAll<HTMLElement>("[data-kino-stozek]")) el.hidden = true;
  }, [webgl]);

  const naKlawisz = useCallback((e: React.KeyboardEvent) => {
    if (e.key === "Escape" || e.key === "Enter" || e.key === " ") sterowanie.current.pomin();
  }, []);

  const nawigacja = (w: Widok) => (e: React.MouseEvent) => {
    e.preventDefault();
    sterowanie.current.przejdz(w);
  };

  return (
    <div className="kino" data-webgl={webgl === null ? undefined : webgl ? "1" : "0"}>
      <div className="kino-tla" aria-hidden="true">
        {(["intro", "panorama", "obserwatorium"] as Miejsce[]).map((m) => (
          <div
            key={m}
            className={`kino-tlo kino-tlo--${m}`}
            ref={(el) => {
              tla.current[m] = el;
            }}
          />
        ))}
        <div className="kino-winieta" />
      </div>
      {/* płótno to dekoracja i obraz danych dostępnych też w tekście; czytnik ekranu go pomija */}
      <div aria-hidden="true">
        <canvas ref={plotno} className="kino-plotno" />
      </div>
      <div className="kino-etykiety" ref={etykiety} aria-hidden="true">
        <span className="kino-etykieta kino-etykieta--okx">OKX</span>
        <span className="kino-etykieta kino-etykieta--bybit">Bybit</span>
        <span className="kino-etykieta kino-etykieta--stacja">
          GoatCash · dane do {dane.czasDanych ?? "—"}
        </span>
      </div>

      <div className="kino-baner" ref={baner}>
        {banerPorady}
      </div>
      <header className="kino-naglowek" ref={naglowek} inert={aktywny === "intro"}>
        <a href="?widok=panorama" className="kino-marka" onClick={nawigacja("panorama")}>
          <Image src="/logo-maly.png" alt="" width={54} height={36} priority />
          <span>GoatCash</span>
        </a>
        <nav aria-label="Główna">
          <ul className="kino-nawigacja">
            {(["panorama", "obserwatorium"] as Widok[]).map((w) => (
              <li key={w}>
                <a
                  href={`?widok=${w}`}
                  onClick={nawigacja(w)}
                  aria-current={aktywny === w ? "page" : undefined}
                >
                  <span className="kino-nawigacja__miejsce">{NAZWY[w].miejsce}</span>
                  <span className="kino-nawigacja__zakladka">{NAZWY[w].zakladka}</span>
                </a>
              </li>
            ))}
            <li>
              <a href="/laboratorium">
                <span className="kino-nawigacja__miejsce">Stół reliefowy</span>
                <span className="kino-nawigacja__zakladka">Laboratorium</span>
              </a>
            </li>
            <li>
              <a href="/metody">
                <span className="kino-nawigacja__miejsce">Stacja kalibracji</span>
                <span className="kino-nawigacja__zakladka">Metody i wiarygodność</span>
              </a>
            </li>
          </ul>
        </nav>
        <p className="kino-czas liczby">Dane do {dane.czasDanych ?? "—"}</p>
      </header>

      {/* biome-ignore lint/a11y/noStaticElementInteractions: klik w intro pomija animację; klawiatura obsłużona przyciskiem i skrótami */}
      <div
        className="kino-intro"
        ref={intro}
        onClick={() => sterowanie.current.pomin()}
        onKeyDown={naKlawisz}
        hidden={aktywny !== "intro"}
      >
        {webgl === false ? (
          <Image
            src="/logo.png"
            alt=""
            width={512}
            height={341}
            className="kino-intro__logo"
            priority
          />
        ) : null}
        <div className="kino-intro__napis" ref={napis}>
          <p className="kino-intro__marka">GoatCash</p>
          <p className="kino-intro__haslo">Analiza rynku kryptowalut z przejrzystymi dowodami</p>
        </div>
        <button type="button" className="kino-pomin" onClick={() => sterowanie.current.pomin()}>
          Pomiń intro
        </button>
      </div>

      <div id="kino-tresc" className="kino-widoki">
        {(["panorama", "obserwatorium"] as Widok[]).map((w) => (
          <div
            key={w}
            className="kino-widok"
            ref={(el) => {
              widoki.current[w] = el;
            }}
            inert={aktywny !== w}
            aria-hidden={aktywny !== w}
          >
            {w === "panorama" ? panorama : obserwatorium}
          </div>
        ))}
      </div>
      <div className="kino-stopka">{stopka}</div>
    </div>
  );
}
