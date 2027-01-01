import tokens from "@/design/tokens.json";

type NazwaMotywu = Exclude<keyof typeof tokens.motyw, "$description">;

/** Kolor motywu aplikacji dla bibliotek wykresów (rysują w canvas / SVG, nie czytają
 * zmiennych CSS). Te same wartości co zmienne `--kolor-*` w `app/tokens.css`. Wartość
 * z ciemnego motywu (jak HTML z serwera); w efektach rysujących wykres `naMotyw` podmienia ją
 * na odpowiednik trybu jasnego (E12-6). */
export function kolor(nazwa: NazwaMotywu): string {
  return tokens.motyw[nazwa].$value;
}

/** Kolory ciemne → jasne (grupy `motyw` i `motyw-jasny`, te same nazwy; scripts/design_tokens.py). */
const NA_JASNY = new Map(
  (Object.keys(tokens.motyw) as (NazwaMotywu | "$description")[])
    .filter((k): k is NazwaMotywu => k !== "$description")
    .map((k) => [tokens.motyw[k].$value.toUpperCase(), tokens["motyw-jasny"][k].$value]),
);

function jasny(): boolean {
  return typeof document !== "undefined" && document.documentElement.dataset.motyw === "jasny";
}

/** Opcje wykresu w bieżącym trybie: w jasnym każdy kolor tokenu ciemnego (napis `#RRGGBB`)
 * zamieniony na jasny, w głąb zwykłych obiektów i tablic (funkcje formatujące bez zmian).
 * Tylko w przeglądarce, w efekcie rysującym wykres: HTML z serwera się nie zmienia. */
export function naMotyw<T>(opcje: T): T {
  return jasny() ? (zamien(opcje) as T) : opcje;
}

/** Kolor tokenu w bieżącym trybie, do rysowania w efekcie (canvas lightweight-charts). */
export function kolorRysunku(nazwa: NazwaMotywu): string {
  return naMotyw(kolor(nazwa));
}

function zamien(w: unknown): unknown {
  if (typeof w === "string") return NA_JASNY.get(w.toUpperCase()) ?? w;
  if (Array.isArray(w)) return w.map(zamien);
  if (w !== null && typeof w === "object" && Object.getPrototypeOf(w) === Object.prototype) {
    return Object.fromEntries(Object.entries(w).map(([k, v]) => [k, zamien(v)]));
  }
  return w;
}

export const RODZINA = tokens.typografia.rodzina.$value.join(", ");
