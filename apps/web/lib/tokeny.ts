import tokens from "@/design/tokens.json";

type NazwaMotywu = Exclude<keyof typeof tokens.motyw, "$description">;

/** Kolor motywu aplikacji dla bibliotek wykresów (rysują w canvas / SVG, nie czytają
 * zmiennych CSS). Te same wartości co zmienne `--kolor-*` w `app/tokens.css`. */
export function kolor(nazwa: NazwaMotywu): string {
  return tokens.motyw[nazwa].$value;
}

export const RODZINA = tokens.typografia.rodzina.$value.join(", ");
