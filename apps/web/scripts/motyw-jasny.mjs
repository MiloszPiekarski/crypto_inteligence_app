// Generator trybu jasnego (E12-6): `app/jasny.css` z arkuszy sceny.
//
// Ciemny motyw zostaje domyślny i nietknięty: każda reguła trybu jasnego działa tylko pod
// `:root[data-motyw="jasny"]` (atrybut na <html> ustawia serwer z ciasteczka `motyw`, bez
// skryptu), w blokach @scope; przeglądarka bez @scope zostaje w całości przy ciemnym (także
// tokeny: app/tokens.css i app/jasny-reczne.css też są w @scope). Zasada działania:
//   1. Arkusze czytane w kolejności importu z `app/layout.tsx`.
//   2. Każda deklaracja „koloru” (kolor tekstu, tła, obramowania, cienie, wypełnienia SVG,
//      `color-scheme` i zmienne, które gdziekolwiek mają wartość koloru) dostaje kopię w bloku
//      `@scope (:root[data-motyw="jasny"]) to (<wyspy>)`. @scope nie zmienia specyficzności,
//      a kopie idą w tej samej kolejności i po wszystkich arkuszach, więc w trybie jasnym
//      wygrywa kopia tej samej reguły, która wygrywa w ciemnym (kaskada bez zmian). Granica
//      `to (…)` wyłącza wyspy ciemne (elementy na obrazach sal) spod kopii.
//   3. Kolory wpisane wprost przechodzą przez `mapuj` (OKLab: jasność odwrócona, barwa
//      zachowana, nasycone akcenty przyciemnione do kontrastu WCAG AA na jasnym tle).
//      Źródła tokenów dostają wartości z grup `motyw-jasny` (app/tokens.css, scripts/web_tokens.py)
//      i `kino-jasny` (blok `.kino` z kino.css); kontrola kontrastu: scripts/design_tokens.py
//      i scripts/kino_tokens.py. Późniejsze nadpisania tych zmiennych w arkuszach sceny (atlas,
//      orbita, studio: wygląd faktycznie widoczny w ciemnym) przechodzą przez `mapuj` jak każdy
//      inny kolor, żeby tryb jasny był odpowiednikiem tego, co widać w ciemnym.
//   4. Reguły elementów leżących na obrazach sal (pas ilustracji pod nagłówkiem, orbita
//      startu, plan biura) są „wspólne”: kopiowane bez zmiany kolorów, bo obraz zostaje ciemny.
//
// Uruchomienie (z katalogu apps/web): `node scripts/motyw-jasny.mjs` (zapis) albo
// `node scripts/motyw-jasny.mjs --check` (kod 1, gdy `app/jasny.css` jest nieaktualny).
// Zgodność i pokrycie sprawdza też `test/motyw-jasny.test.ts`.

import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const KATALOG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const APP = path.join(KATALOG, "app");
export const WYJSCIE = path.join(APP, "jasny.css");
/** Poprawki ręczne (po regułach generowanych, w tym samym pakiecie). */
export const RECZNE = path.join(APP, "jasny-reczne.css");
/** Pakiet dla przeglądarki: `jasny.css` + `jasny-reczne.css` zwarte i bez @scope (`splaszcz`), w nazwie
 * skrót treści (plik niezmienny, `Cache-Control: immutable` w next.config.ts). Wczytuje go
 * tylko tryb jasny: `<link rel="stylesheet">` w app/layout.tsx przy ciasteczku `motyw=jasny`,
 * więc tryb ciemny nie pobiera ani bajta arkusza jasnego. */
export const KATALOG_PAKIETU = path.join(KATALOG, "public", "style");
export const ADRES_PAKIETU = "/style";
/** Moduł z adresem pakietu dla układu (generowany razem z pakietem). */
export const MODUL_ADRESU = path.join(KATALOG, "lib", "arkusz-jasny.ts");
export const PRZEDROSTEK = ':root[data-motyw="jasny"]';

/** Arkusze w kolejności importu (globals.css importuje tokens.css, który ma własny blok). */
export const ARKUSZE = [
  "globals.css",
  "komponenty.css",
  "scena.css",
  "kino.css",
  "atlas.css",
  "biuro.css",
  "orbita.css",
  "pietro.css",
  "wyniki.css",
  "studio.css",
];

/** Elementy na obrazach sal (zostają ciemne): reguła jest wspólna, gdy każdy jej selektor
 * pasuje do któregoś wzorca. Powód każdego wzorca w komentarzu. */
export const WSPOLNE = [
  /kino-start__hero/, // pas orbity na stronie startowej (czarna dziura, WebGL)
  /\.sala(?![\w-])|\.sala-|\[data-sala\]/, // ilustracje sal agentów pod nagłówkiem
  /\.do-tresci/, // przycisk „Do treści” na ilustracji sali
  /kino-etykiet/, // etykiety giełd na ilustracji rynku
  /\.kino-tlo(?![\w-])|\.kino-tlo--|kino-winieta/, // obrazy tła sceny (pas sali) i ich winieta
  /\.gwiazdy|\.dysk|\.horyzont/, // pole gwiazd i dysk orbity (WebGL pod obrazem)
  /ponow-lot/, // przycisk powtórki przelotu na orbicie
  /#plan-biura|\.plan-/, // plan biura: mapa pięter w ciemnym oknie dialogowym
  /\.kino-intro|kino-tlo--intro/, // wejście sceny (intro) nad orbitą
];

export const WLASCIWOSC_KOLORU =
  /^(color|background(-.*)?|border(?!-radius|-spacing|-collapse)(-.*)?|outline(-.*)?|box-shadow|text-shadow|fill|stroke|caret-color|accent-color|text-decoration(-.*)?|text-emphasis(-.*)?|column-rule(-.*)?|filter|scrollbar-color|color-scheme|stop-color|flood-color)$/;
export const MASKA = /^(-webkit-)?mask/;
export const KOLOR =
  /#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|\b(?:white|black)\b(?![-\w])|\btransparent\b/g;

// ---------------------------------------------------------------------------- parser CSS

/** Drzewo arkusza: reguły {sel, decl[]} i bloki @media/@supports {at, dzieci}. */
export function parsuj(css) {
  const tekst = css.replace(/\/\*[\s\S]*?\*\//g, "");
  let i = 0;
  function blok() {
    const wezly = [];
    let poczatek = i;
    while (i < tekst.length) {
      const c = tekst[i];
      if (c === '"' || c === "'") {
        i = tekst.indexOf(c, i + 1) + 1;
        continue;
      }
      if (c === ";") {
        i++;
        poczatek = i; // @import … ;
        continue;
      }
      if (c === "{") {
        const glowa = tekst.slice(poczatek, i).trim();
        i++;
        if (/^@(media|supports|container|layer|scope)\b/.test(glowa)) {
          wezly.push({ at: glowa, dzieci: blok() });
        } else if (glowa.startsWith("@")) {
          zamknij(); // @keyframes, @font-face: poza trybem (ruch i czcionki bez kolorów treści)
        } else {
          const start = i;
          zamknij();
          wezly.push({ sel: glowa, decl: deklaracje(tekst.slice(start, i - 1)) });
        }
        poczatek = i;
        continue;
      }
      if (c === "}") {
        i++;
        return wezly;
      }
      i++;
    }
    return wezly;
  }
  function zamknij() {
    let glebokosc = 1;
    while (i < tekst.length && glebokosc > 0) {
      if (tekst[i] === "{") glebokosc++;
      else if (tekst[i] === "}") glebokosc--;
      i++;
    }
  }
  return blok();
}

export function podziel(tekst, znak) {
  const czesci = [];
  let glebokosc = 0;
  let cudzyslow = "";
  let start = 0;
  for (let i = 0; i < tekst.length; i++) {
    const c = tekst[i];
    if (cudzyslow) {
      if (c === cudzyslow) cudzyslow = "";
    } else if (c === '"' || c === "'") cudzyslow = c;
    else if (c === "(" || c === "[") glebokosc++;
    else if (c === ")" || c === "]") glebokosc--;
    else if (c === znak && glebokosc === 0) {
      czesci.push(tekst.slice(start, i));
      start = i + 1;
    }
  }
  czesci.push(tekst.slice(start));
  return czesci.map((s) => s.trim()).filter(Boolean);
}

function deklaracje(tresc) {
  return podziel(tresc, ";").flatMap((d) => {
    const k = d.indexOf(":");
    if (k < 0) return [];
    return [
      {
        wl: d.slice(0, k).trim(),
        wart: d
          .slice(k + 1)
          .trim()
          .replace(/\s+/g, " "),
      },
    ];
  });
}

// ---------------------------------------------------------------------------- kolory

const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const gam = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

function doOklab([r, g, b]) {
  const [R, G, B] = [r, g, b].map((v) => lin(v / 255));
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

function zOklab([L, a, b]) {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
}

/** OKLCH → sRGB 0–255; poza gamą zmniejsza nasycenie (barwa i jasność zostają). */
function zOklch(L, C, h) {
  let lo = 0;
  let hi = C;
  let rgb = zOklab([L, C * Math.cos(h), C * Math.sin(h)]);
  const wGamie = (v) => v.every((c) => c >= -1e-4 && c <= 1 + 1e-4);
  if (!wGamie(rgb)) {
    for (let k = 0; k < 24; k++) {
      const mid = (lo + hi) / 2;
      const t = zOklab([L, mid * Math.cos(h), mid * Math.sin(h)]);
      if (wGamie(t)) lo = mid;
      else hi = mid;
    }
    rgb = zOklab([L, lo * Math.cos(h), lo * Math.sin(h)]);
  }
  return rgb.map((c) => Math.round(Math.min(1, Math.max(0, gam(Math.max(0, c)))) * 255));
}

/** Kolor CSS → [r, g, b, a] albo null (np. `transparent` zostaje bez zmian). */
export function czytajKolor(tekst) {
  const t = tekst.toLowerCase();
  if (t === "white") return [255, 255, 255, 1];
  if (t === "black") return [0, 0, 0, 1];
  if (t.startsWith("#")) {
    let h = t.slice(1);
    if (h.length === 3 || h.length === 4) h = [...h].map((c) => c + c).join("");
    if (h.length !== 6 && h.length !== 8) return null;
    const n = (k) => Number.parseInt(h.slice(k, k + 2), 16);
    return [n(0), n(2), n(4), h.length === 8 ? n(6) / 255 : 1];
  }
  const m = t.match(/^rgba?\((.*)\)$/);
  if (!m) return null;
  const czesci = m[1].split(/[\s,/]+/).filter(Boolean);
  if (czesci.length < 3) return null;
  const kanal = (s) => (s.endsWith("%") ? (Number.parseFloat(s) * 255) / 100 : Number(s));
  const a =
    czesci[3] === undefined
      ? 1
      : czesci[3].endsWith("%")
        ? Number.parseFloat(czesci[3]) / 100
        : Number(czesci[3]);
  const wynik = [kanal(czesci[0]), kanal(czesci[1]), kanal(czesci[2]), a];
  return wynik.every((v) => Number.isFinite(v)) ? wynik : null;
}

function zapisz([r, g, b, a]) {
  const hex = `#${[r, g, b].map((c) => c.toString(16).padStart(2, "0")).join("")}`;
  if (a >= 0.999) return hex;
  return `rgb(${r} ${g} ${b} / ${Math.round(a * 1000) / 1000})`;
}

const ogranicz = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/**
 * Kolor ciemnego motywu → odpowiednik jasny. `rola`: tekst (kolor tekstu, ikony SVG), linia
 * (obramowania), tlo (tła, gradienty), cien (cienie i poświaty), cien-tekstu, auto (zmienne).
 * Jasność w OKLab odwrócona (tło ciemne → jasne, tekst jasny → ciemny), barwa zachowana;
 * nasycone jasne akcenty (złoto, błękit wzrostu, pomarańcz spadku) schodzą do L ≈ 0,5, żeby
 * miały kontrast ≥ 4,5:1 na jasnym tle; ciemne tła barwne stają się jasnymi, spokojnymi
 * odcieniami tej samej barwy.
 */
export function mapuj(rgba, rola) {
  const [r, g, b, a] = rgba;
  const [L, A, B] = doOklab([r, g, b]);
  const C = Math.hypot(A, B);
  const h = Math.atan2(B, A);
  const barwny = C >= 0.04;
  let wlasciwa = rola;
  if (rola === "auto") wlasciwa = a < 0.6 ? "linia" : L > 0.6 ? "tekst" : "tlo";
  const odwrocona = ogranicz(1.115 - 0.963 * L, 0, 1);
  let L2 = odwrocona;
  let C2 = C;
  let a2 = a;
  if (wlasciwa === "cien-tekstu") {
    // cień pod tekstem służył czytelności na gwiazdach i obrazach; na jasnym tle tylko mgiełka
    return zapisz([...zOklch(0.25, Math.min(C, 0.03), barwny ? h : 4.6), ogranicz(a * 0.08, 0, 1)]);
  }
  if (wlasciwa === "cien") {
    if (L < 0.5) {
      // cień pod panelem: na jasnym tle lżejszy i chłodny (granat zamiast czerni)
      return zapisz([
        ...zOklch(0.25, Math.min(C, 0.03), barwny ? h : 4.6),
        ogranicz(a * 0.4, 0, 1),
      ]);
    }
    // poświata (jasny blask na ciemnym): na jasnym tle ledwie widoczna
    a2 = a * 0.35;
    L2 = L;
  } else if (wlasciwa === "tekst") {
    if (barwny) {
      L2 = ogranicz(0.84 - 0.45 * L, 0.36, 0.46);
      C2 = Math.min(C, 0.16);
    }
  } else if (wlasciwa === "linia") {
    if (barwny && L > 0.6) {
      L2 = ogranicz(0.9 - 0.45 * L, 0.42, 0.56);
      C2 = Math.min(C, 0.15);
    }
  } else if (barwny) {
    // tło barwne: jasne wypełnienie (pasek, słupek) zostaje widoczne (kontrast grafiki),
    // ciemne tło barwne staje się jasnym odcieniem tej samej barwy
    if (L > 0.6) {
      L2 = ogranicz(L - 0.12, 0.5, 0.68);
    } else {
      L2 = Math.max(odwrocona, 0.9);
      C2 = Math.min(C, 0.025);
    }
  }
  // jasne tła i linie prawie bez barwy (granat ciemnego motywu dawałby fiolet na jasnym)
  if (wlasciwa === "tlo" && !barwny && L2 > 0.8) C2 = Math.min(C, 0.012);
  if (wlasciwa === "linia" && !barwny) C2 = Math.min(C, 0.02);
  return zapisz([...zOklch(L2, C2, h), a2]);
}

// ---------------------------------------------------------------------------- generator

function rola(wl) {
  if (wl.startsWith("--")) return "auto";
  if (wl === "text-shadow") return "cien-tekstu";
  if (/^(box-shadow|filter)$/.test(wl)) return "cien";
  if (/^(border|outline|column-rule)/.test(wl)) return "linia";
  if (/^background/.test(wl)) return "tlo";
  return "tekst";
}

function czytajJson(plik) {
  return JSON.parse(readFileSync(path.join(KATALOG, "design", plik), "utf8"));
}

/** Tokeny trybu jasnego: nazwa zmiennej → wartość (z grup `motyw-jasny` i `kino-jasny`). */
export function tokenyJasne() {
  const wynik = new Map();
  const motyw = czytajJson("tokens.json")["motyw-jasny"];
  for (const [k, v] of Object.entries(motyw))
    if (!k.startsWith("$")) wynik.set(`--kolor-${k}`, v.$value);
  const kino = czytajJson("kino-tokens.json")["kino-jasny"];
  for (const [k, v] of Object.entries(kino)) {
    if (k.startsWith("$")) continue;
    wynik.set(`--kino-${k}`, wartoscKino(v));
  }
  return wynik;
}

/** Ten sam zapis co scripts/kino_tokens.py (`css_value`): hex małymi albo rgba(r, g, b, a). */
function wartoscKino(tok) {
  const hex = tok.$value.toLowerCase();
  const alpha = tok.alpha ?? 1;
  if (alpha === 1) return hex;
  const [r, g, b] = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function czyWspolna(sel) {
  return podziel(sel, ",").every((s) => WSPOLNE.some((w) => w.test(s)));
}

function zmienneKoloru(drzewa) {
  const nazwy = new Set();
  const odwiedz = (wezly) => {
    for (const w of wezly) {
      if (w.dzieci) odwiedz(w.dzieci);
      else
        for (const d of w.decl)
          if (d.wl.startsWith("--") && czyZawieraKolor(d.wart)) nazwy.add(d.wl);
    }
  };
  for (const d of drzewa) odwiedz(d);
  return nazwy;
}

function czyZawieraKolor(wart) {
  KOLOR.lastIndex = 0;
  const m = wart.match(KOLOR);
  return m?.some((k) => k !== "transparent") ?? false;
}

function przeksztalc(d, wspolna, tokeny, zrodloTokenow) {
  if (d.wl === "color-scheme") return d.wart.replace(/\bdark\b/, "light");
  if (zrodloTokenow && tokeny.has(d.wl) && czyZawieraKolor(d.wart)) return tokeny.get(d.wl);
  if (wspolna) return d.wart;
  const r = rola(d.wl);
  return d.wart.replace(KOLOR, (k) => {
    const c = czytajKolor(k);
    return c === null ? k : mapuj(c, r);
  });
}

/** Rodzina właściwości: skrót (`background`, `border` …) nadpisuje swoje właściwości cząstkowe. */
function rodzina(wl) {
  const m = wl.match(/^(background|border|outline|text-decoration|text-emphasis|column-rule)/);
  return m ? m[1] : wl;
}

/** Specyficzność selektora (Selectors 4) jako liczba a·10⁶ + b·10³ + c. */
export function specyficznosc(sel) {
  let a = 0;
  let b = 0;
  let c = 0;
  let i = 0;
  const nazwa = () => {
    const m = sel.slice(i).match(/^-?[_a-zA-Z\u00a0-\uffff][-\w\u00a0-\uffff]*|^\*/);
    const w = m ? m[0] : "";
    i += w.length || 1;
    return w;
  };
  const nawias = () => {
    const start = i + 1;
    let g = 0;
    for (; i < sel.length; i++) {
      if (sel[i] === "(") g++;
      else if (sel[i] === ")" && --g === 0) break;
    }
    i++;
    return sel.slice(start, i - 1);
  };
  while (i < sel.length) {
    const z = sel[i];
    if (z === "#") {
      i++;
      nazwa();
      a++;
    } else if (z === ".") {
      i++;
      nazwa();
      b++;
    } else if (z === "[") {
      i = sel.indexOf("]", i) + 1;
      b++;
    } else if (z === ":") {
      const element = sel[i + 1] === ":";
      i += element ? 2 : 1;
      const n = nazwa().toLowerCase();
      const arg = sel[i] === "(" ? nawias() : null;
      if (element || /^(before|after|first-line|first-letter)$/.test(n)) c++;
      else if (n === "where") {
        // bez specyficzności
      } else if (/^(is|not|has|matches)$/.test(n) && arg !== null) {
        const w = Math.max(0, ...podziel(arg, ",").map(specyficznosc));
        a += Math.floor(w / 1e6);
        b += Math.floor((w % 1e6) / 1e3);
        c += w % 1e3;
      } else b++;
    } else if (/[-_a-zA-Z*]/.test(z)) {
      if (nazwa() !== "*") c++;
    } else i++;
  }
  return a * 1e6 + b * 1e3 + c;
}

/** Wyspy ciemne: elementy na obrazach sal, które w trybie jasnym zostają dokładnie jak
 * w ciemnym (granica `to (…)` reguły @scope: kopie jasne nie sięgają ani wyspy, ani jej wnętrza;
 * zmienne i kolor dziedziczony przywraca app/jasny-reczne.css). */
export const WYSPY = [
  ".kino-start__hero", // orbita i tytuł strony startowej
  ".sala", // ilustracja sali agentów pod nagłówkiem zakładki (z podpisem i „Do treści”)
  ".kino-etykiety", // etykiety giełd na ilustracji rynku
  "#plan-biura", // plan biura (okno dialogowe z mapą pięter)
];
export const ZAKRES = `@scope (${PRZEDROSTEK}) to (${WYSPY.join(", ")})`;

/** Cały plik `app/jasny.css`. */
export function generuj() {
  const drzewa = ARKUSZE.map((p) => parsuj(readFileSync(path.join(APP, p), "utf8")));
  const zmienne = zmienneKoloru(drzewa);
  const tokeny = tokenyJasne();
  const kino = [...tokeny].filter(([k]) => k.startsWith("--kino-"));
  const linie = [
    "/* Plik generowany: node scripts/motyw-jasny.mjs (E12-6, tryb jasny). Nie edytuj ręcznie:",
    "   zasada działania w nagłówku generatora, poprawki ręczne w app/jasny-reczne.css. */",
    "",
    "/* tokeny aplikacji w trybie jasnym (design/tokens.json, grupa motyw-jasny) */",
    `@scope (${PRZEDROSTEK}) {`,
    "  :scope {",
    ...Object.entries(czytajJson("tokens.json")["motyw-jasny"])
      .filter(([k]) => !k.startsWith("$"))
      .map(([k, v]) => `    --kolor-${k}: ${v.$value};`),
    "  }",
    "}",
    "",
    "/* tokeny sceny w trybie jasnym (design/kino-tokens.json, grupa kino-jasny) */",
    `${ZAKRES} {`,
    "  .kino {",
    ...kino.map(([k, v]) => `    ${k}: ${v};`),
    "  }",
    "}",
  ];
  // próbki legend wykresów mają kolor tokenu w stylu wpisanym przez React (`kolor()` z
  // lib/tokeny.ts, ten sam HTML z serwera w obu trybach); w jasnym dostają kolor jasny
  const motyw = czytajJson("tokens.json");
  const pary = new Map();
  for (const [k, v] of Object.entries(motyw.motyw))
    if (!k.startsWith("$")) pary.set(v.$value.toUpperCase(), motyw["motyw-jasny"][k].$value);
  linie.push("", "/* kolory tokenów w stylach wpisanych (legendy wykresów) */", `${ZAKRES} {`);
  for (const [ciemny, jasny] of pary) {
    linie.push(
      // dwa selektory zamiast `:is(…)`: przeglądarka sprawdza je tylko na elementach z atrybutem
      // `style` (kubełek atrybutu), a `:is` z listą sprawdzała na każdym elemencie strony
      `  [style^="color:${ciemny}" i],`,
      `  [style*=";color:${ciemny}" i] {`,
      `    color: ${jasny} !important;`,
      "  }",
    );
  }
  linie.push("}");
  // Kopie bez zmiany wartości (same zmienne, reguły wspólne) są potrzebne tylko tam, gdzie
  // bez nich wcześniejsza kopia zmieniona o tej samej specyficzności wygrałaby z oryginałem
  // (w ciemnym oryginał wygrywał kolejnością). Reszta kopii bez zmian jest pomijana: arkusz
  // jest o połowę mniejszy, a kaskada trybu jasnego ta sama (test w spojnosc-kina.test.ts).
  const zmienione = new Map(); // rodzina właściwości → [specyficzność oryginału, kopii][]
  const regula = (w, wciecie, plik) => {
    const wszystkie = w.decl.filter(
      (d) => !MASKA.test(d.wl) && (WLASCIWOSC_KOLORU.test(d.wl) || zmienne.has(d.wl)),
    );
    if (!wszystkie.length) return [];
    const wspolna = czyWspolna(w.sel);
    // blok `.kino` w kino.css jest źródłem tokenów sceny (scripts/kino_tokens.py)
    const zrodloTokenow = plik === "kino.css" && w.sel === ".kino";
    const oryginalne = podziel(w.sel, ",");
    // w @scope selektor bez :scope jest względny (potomek korzenia), więc korzeń dokumentu
    // (`html`, `:root`) to `:where(:scope)`: ta sama strona, specyficzność 0 zamiast (0,0,1)
    const kopie = oryginalne.map((s) => s.replace(/^(html|:root)(?![\w-])/, ":where(:scope)"));
    const spec = oryginalne.map((s, k) => [specyficznosc(s), specyficznosc(kopie[k])]);
    const decl = [];
    for (const d of wszystkie) {
      const wart = przeksztalc(d, wspolna, tokeny, zrodloTokenow);
      const rodz = rodzina(d.wl);
      const wczesniej = zmienione.get(rodz) ?? [];
      if (wart !== d.wart || zrodloTokenow) {
        wczesniej.push(...spec);
        zmienione.set(rodz, wczesniej);
        decl.push([d.wl, wart]);
      } else if (spec.some(([r]) => wczesniej.some(([c, ck]) => ck >= r && c <= r))) {
        decl.push([d.wl, wart]);
      }
    }
    if (!decl.length) return [];
    return [
      "",
      `${kopie.map((s) => `${wciecie}${s}`).join(",\n")} {`,
      ...decl.map(([wl, wart]) => `${wciecie}  ${wl}: ${wart};`),
      `${wciecie}}`,
    ];
  };
  // ciągi zwykłych reguł idą w jeden blok @scope; @media zostaje na zewnątrz z @scope w środku
  const wypisz = (wezly, wciecie, plik) => {
    const out = [];
    let ciag = [];
    const domknij = () => {
      if (ciag.length) out.push("", `${wciecie}${ZAKRES} {`, ...ciag.slice(1), `${wciecie}}`);
      ciag = [];
    };
    for (const w of wezly) {
      if (w.dzieci) {
        domknij();
        const wnetrze = wypisz(w.dzieci, `${wciecie}  `, plik);
        if (wnetrze.length) out.push("", `${wciecie}${w.at} {`, ...wnetrze.slice(1), `${wciecie}}`);
      } else {
        ciag.push(...regula(w, `${wciecie}  `, plik));
      }
    }
    domknij();
    return out;
  };
  ARKUSZE.forEach((plik, k) => {
    const blok = wypisz(drzewa[k], "", plik);
    if (blok.length) linie.push("", `/* ---- ${plik} ---- */`, ...blok);
  });
  return `${linie.join("\n")}\n`;
}

// Pakiet dla przeglądarki bez @scope (E12-6, pomiar w docs/gates/G12.md): reguły w @scope
// kosztują w Chromium ok. 2× więcej przy przeliczaniu stylów niż te same reguły zwykłe
// (pełne przeliczenie strony aktywa na telefonie: ciemny 37 ms, jasny w @scope 82 ms, jasny
// bez @scope 50 ms przy 4× wolniejszym procesorze), a TBT na telefonie to głównie przeliczanie
// stylów przy hydratacji. Pliki źródłowe zostają w @scope (czytelne, testy kaskady), a pakiet
// dostaje te same reguły jako zwykłe selektory o tej samej specyficzności:
//   `@scope (R) to (W) { X {…} }` → `:where(R) X:where(:not(W, W *)) {…}`
// (`:where` nie dodaje specyficzności, jak korzeń i granica w @scope; granica `to (W)` wyklucza
// samą wyspę i jej wnętrze, jak `:not(W, W *)`). `:where(:scope)` → `:where(R)`, `:scope` →
// `:root:where([data-motyw="jasny"])` (specyficzność pseudoklasy jak `:scope`). Kolejność reguł
// bez zmian, a wszystkie reguły pakietu mają ten sam korzeń, więc bliskość zakresu (kryterium
// kaskady @scope) niczego nie rozstrzygała: wygrywa ta sama deklaracja co w @scope.

const PSEUDOELEMENT =
  /::?(before|after|first-line|first-letter|placeholder|selection|marker|backdrop|file-selector-button)\b|::[\w-]+/;

/** Pozycja pseudoelementu w selektorze złożonym (poza nawiasami i napisami), inaczej długość. */
function pozycjaPseudoelementu(sel) {
  let glebokosc = 0;
  let cudzyslow = "";
  for (let i = 0; i < sel.length; i++) {
    const c = sel[i];
    if (cudzyslow) {
      if (c === cudzyslow) cudzyslow = "";
    } else if (c === '"' || c === "'") cudzyslow = c;
    else if (c === "(" || c === "[") glebokosc++;
    else if (c === ")" || c === "]") glebokosc--;
    else if (
      c === ":" &&
      glebokosc === 0 &&
      PSEUDOELEMENT.test(sel.slice(i)) &&
      sel.slice(i).search(PSEUDOELEMENT) === 0
    )
      return i;
  }
  return sel.length;
}

/** Selektor względny z bloku @scope jako zwykły selektor o tej samej specyficzności. */
export function bezZakresu(sel, korzen, granica) {
  const s = sel.replace(/\s+/g, " ").trim();
  let wynik;
  if (s.startsWith(":where(:scope)"))
    wynik = `:where(${korzen})${s.slice(":where(:scope)".length)}`;
  else if (s.startsWith(":scope"))
    wynik = `${korzen.replace(/^:root/, ":root:where(")})${s.slice(":scope".length)}`;
  else wynik = `:where(${korzen}) ${s}`;
  if (wynik.includes(":scope")) throw new Error(`:scope w środku selektora: ${sel}`);
  if (!granica) return wynik;
  const w = podziel(granica, ",");
  const wyklucz = `:where(:not(${[...w, ...w.map((x) => `${x} *`)].join(",")}))`;
  const k = pozycjaPseudoelementu(wynik);
  return `${wynik.slice(0, k)}${wyklucz}${wynik.slice(k)}`;
}

/** Arkusz trybu jasnego (z @scope) jako zwarty CSS bez @scope, do pakietu. */
export function splaszcz(css) {
  const wypisz = (wezly, zakres) =>
    wezly
      .map((w) => {
        if (w.dzieci) {
          const m = w.at.match(/^@scope\s*\((.*?)\)(?:\s*to\s*\((.*)\))?$/s);
          if (m) {
            if (zakres) throw new Error(`@scope w @scope: ${w.at}`);
            if (m[1].trim() !== PRZEDROSTEK) throw new Error(`nieznany korzeń: ${w.at}`);
            return wypisz(w.dzieci, { korzen: PRZEDROSTEK, granica: m[2]?.trim() });
          }
          const wnetrze = wypisz(w.dzieci, zakres);
          return wnetrze ? `${w.at.replace(/\s+/g, " ")}{${wnetrze}}` : "";
        }
        const sel = podziel(w.sel, ",")
          .map((x) =>
            zakres ? bezZakresu(x, zakres.korzen, zakres.granica) : x.replace(/\s+/g, " "),
          )
          .join(",");
        return `${sel}{${w.decl.map((d) => `${d.wl}:${d.wart}`).join(";")}}`;
      })
      .join("");
  return wypisz(parsuj(css), null);
}

/** Pakiet trybu jasnego: nazwa pliku ze skrótem treści, treść i moduł z adresem. */
export function pakiet(jasny = generuj(), reczne = readFileSync(RECZNE, "utf8")) {
  const tresc = `${splaszcz(jasny)}${splaszcz(reczne)}\n`;
  const skrot = createHash("sha256").update(tresc).digest("hex").slice(0, 12);
  const nazwa = `jasny-${skrot}.css`;
  const adres = `${ADRES_PAKIETU}/${nazwa}`;
  const modul = [
    "// Plik generowany: node scripts/motyw-jasny.mjs (E12-6). Nie edytuj ręcznie.",
    "/** Arkusz trybu jasnego (public/style, nazwa ze skrótem treści); wczytuje go tylko tryb",
    " * jasny (app/layout.tsx), więc tryb ciemny nie pobiera go wcale. */",
    `export const ARKUSZ_JASNY = "${adres}";`,
    "",
  ].join("\n");
  return { nazwa, tresc, adres, modul };
}

const czytaj = (p) => {
  try {
    return readFileSync(p, "utf8");
  } catch {
    return null;
  }
};

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const tekst = generuj();
  const p = pakiet(tekst);
  const obecne = (() => {
    try {
      return readdirSync(KATALOG_PAKIETU).filter((f) => /^jasny-.*\.css$/.test(f));
    } catch {
      return [];
    }
  })();
  if (process.argv.includes("--check")) {
    const bledy = [];
    if (czytaj(WYJSCIE) !== tekst) bledy.push("app/jasny.css nieaktualny");
    if (czytaj(path.join(KATALOG_PAKIETU, p.nazwa)) !== p.tresc || obecne.length !== 1)
      bledy.push(`public/style: oczekiwany jedyny pakiet ${p.nazwa}`);
    if (czytaj(MODUL_ADRESU) !== p.modul) bledy.push("lib/arkusz-jasny.ts nieaktualny");
    if (bledy.length) {
      console.error(`FAIL  ${bledy.join("; ")}: node scripts/motyw-jasny.mjs`);
      process.exit(1);
    }
    console.log(`PASS  app/jasny.css, ${p.adres} i lib/arkusz-jasny.ts zgodne z arkuszami`);
  } else {
    writeFileSync(WYJSCIE, tekst);
    mkdirSync(KATALOG_PAKIETU, { recursive: true });
    for (const f of obecne) if (f !== p.nazwa) rmSync(path.join(KATALOG_PAKIETU, f));
    writeFileSync(path.join(KATALOG_PAKIETU, p.nazwa), p.tresc);
    writeFileSync(MODUL_ADRESU, p.modul);
  }
}
