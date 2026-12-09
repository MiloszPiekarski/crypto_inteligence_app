import "server-only";
import czeste from "./hasla-czeste.json";

/** Odrzucanie słabych haseł (recenzja „Moje konto”, R6; NIST SP 800-63B 3.1.1.2: hasło
 * porównane z listą haseł z wycieków, słownikowych i powtarzalnych). Sprawdzane lokalnie, bez
 * wywołań zewnętrznych.
 *
 * Lista `hasla-czeste.json`: hasła o długości 10–128 znaków (krótsze odrzuca już minimum
 * długości) z listy 100 000 najczęstszych haseł z wycieków opublikowanej przez brytyjskie
 * NCSC, w zbiorze SecLists (`Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt`,
 * licencja MIT, © 2018 Daniel Miessler), małymi literami, bez powtórzeń: 9126 haseł. */
const CZESTE: ReadonlySet<string> = new Set(czeste as string[]);

const SLABE =
  "Hasło jest zbyt łatwe do odgadnięcia (częste, powtarzalne albo zawiera adres e-mail).";

/** Powód odrzucenia albo null. `email`: adres konta (hasło nie może go zawierać). */
export function slabeHaslo(haslo: string, email?: string): string | null {
  const h = haslo.toLowerCase();
  const bezSpacji = h.replace(/\s+/g, "");
  if (CZESTE.has(h) || CZESTE.has(bezSpacji)) return SLABE;
  // jeden znak albo krótki wzór powtórzony („aaaaaaaaaa”, „abcabcabca”)
  if (/^(.{1,3})\1+.{0,2}$/u.test(bezSpacji)) return SLABE;
  if (/goatcash|goat\s*cash/.test(h)) return SLABE;
  const lokalna = email?.toLowerCase().split("@")[0] ?? "";
  if (lokalna.length >= 4 && h.includes(lokalna)) return SLABE;
  return null;
}
