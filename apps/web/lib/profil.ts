import { UUID } from "@/lib/adresy";
import type { Blad } from "@/lib/api";
import type {
  AssignableRole,
  AuditItem,
  ConsentKind,
  Language,
  Me,
  ProfileInput,
  RiskProfile,
  Role,
} from "@/lib/typy";

/** Profil, zgody i panel administratora w „Moje konto” (pełny E6, rozmowa 02 ścieżki
 * produktu): odczyt formularzy, nazwy pokazywane użytkownikowi i komunikaty błędów API.
 * Czyste funkcje (testy w `profil.test.ts`); wywołania API w `lib/api.ts`. */

export const JEZYKI: Record<Language, string> = { pl: "polski", en: "angielski" };
export const PROFILE_RYZYKA: Record<RiskProfile, string> = {
  ostrozny: "ostrożny",
  zrownowazony: "zrównoważony",
  dynamiczny: "dynamiczny",
};
export const ROLE: Record<Role, string> = {
  user: "użytkownik",
  pro_tester: "tester Pro",
  admin: "administrator",
};
/** Role nadawane w panelu; rolę administratora nadaje tylko właściciel w bazie. */
export const ROLE_NADAWANE: readonly AssignableRole[] = ["user", "pro_tester"];
export const ZGODY: Record<ConsentKind, { nazwa: string; opis: string }> = {
  prywatnosc: {
    nazwa: "Przetwarzanie danych konta",
    opis: "Zgoda na przechowywanie i przetwarzanie danych konta (profil, obserwowane aktywa, zapisane strategie) według polityki prywatności.",
  },
  powiadomienia: {
    nazwa: "Powiadomienia e-mail",
    opis: "Zgoda na wiadomości e-mail z powiadomieniami (np. o alertach cenowych). Wysyłka powiadomień nie jest jeszcze włączona; zgoda zapisuje tylko wybór.",
  },
};
const POLA: Record<keyof ProfileInput, string> = {
  display_name: "nazwa wyświetlana",
  language: "język",
  timezone: "strefa czasowa",
  risk_profile: "profil ryzyka",
};
export const NAZWA_MAKS = 60;
/** Wielkość strony listy kont i dziennika audytu w panelu (API: najwyżej 100). */
export const STRONA_ADMINA = 20;

const jest = <K extends string>(mapa: Record<K, string>, w: string): w is K =>
  Object.hasOwn(mapa, w);

/** Strefy czasowe IANA środowiska (lista wyboru w profilu); bieżąca strefa profilu zawsze na
 * liście, nawet gdy środowisko jej nie zna (zapis i tak sprawdza API). */
export function strefyCzasowe(obecna?: string): string[] {
  const strefy = new Set(["UTC", ...Intl.supportedValuesOf("timeZone")]);
  if (obecna) strefy.add(obecna);
  return [...strefy].sort((a, b) => a.localeCompare(b, "en"));
}

// jak `str.isprintable()` w API: bez znaków sterujących, formatujących, rozdzielaczy wierszy
// i odstępów innych niż spacja
const NIEDRUKOWALNE = /[\p{C}\p{Zl}\p{Zp}]|(?! )\p{Zs}/u;

export type PolaProfilu = {
  nazwa: string | null;
  jezyk: string | null;
  strefa: string | null;
  ryzyko: string | null;
};

/** Pełny profil z formularza albo komunikat błędu (przed wysłaniem do API). Pusta nazwa
 * i „bez profilu” czyszczą pole (`null`). */
export function profilZFormularza(
  pola: PolaProfilu,
  strefy: ReadonlySet<string>,
): { ok: true; profil: ProfileInput } | { ok: false; blad: string } {
  const nazwa = (pola.nazwa ?? "").trim();
  if (nazwa.length > NAZWA_MAKS)
    return { ok: false, blad: `Nazwa wyświetlana może mieć najwyżej ${NAZWA_MAKS} znaków.` };
  if (NIEDRUKOWALNE.test(nazwa))
    return { ok: false, blad: "Nazwa wyświetlana nie może zawierać znaków sterujących." };
  const jezyk = pola.jezyk ?? "";
  if (!jest(JEZYKI, jezyk)) return { ok: false, blad: "Nieznany język." };
  const strefa = pola.strefa ?? "";
  if (!strefy.has(strefa)) return { ok: false, blad: "Nieznana strefa czasowa." };
  const ryzyko = pola.ryzyko ?? "";
  if (ryzyko !== "" && !jest(PROFILE_RYZYKA, ryzyko))
    return { ok: false, blad: "Nieznany profil ryzyka." };
  return {
    ok: true,
    profil: {
      display_name: nazwa === "" ? null : nazwa,
      language: jezyk,
      timezone: strefa,
      risk_profile: ryzyko === "" ? null : ryzyko,
    },
  };
}

/** Tylko pola różne od obecnego profilu (dziennik audytu notuje nazwy zmienionych pól). */
export function zmianyProfilu(obecny: Me, nowy: ProfileInput): ProfileInput {
  const zmiany: ProfileInput = {};
  if (nowy.display_name !== undefined && nowy.display_name !== (obecny.display_name ?? null))
    zmiany.display_name = nowy.display_name;
  if (nowy.language != null && nowy.language !== obecny.language) zmiany.language = nowy.language;
  if (nowy.timezone != null && nowy.timezone !== obecny.timezone) zmiany.timezone = nowy.timezone;
  if (nowy.risk_profile !== undefined && nowy.risk_profile !== (obecny.risk_profile ?? null))
    zmiany.risk_profile = nowy.risk_profile;
  return zmiany;
}

/** Rodzaj zgody z formularza (niezaufany tekst) albo null. */
export function rodzajZgody(w: unknown): ConsentKind | null {
  return typeof w === "string" && Object.hasOwn(ZGODY, w) ? (w as ConsentKind) : null;
}

/** Rola nadawana w panelu z formularza albo null (rola administratora: null). */
export function rolaNadawana(w: unknown): AssignableRole | null {
  return typeof w === "string" && (ROLE_NADAWANE as readonly string[]).includes(w)
    ? (w as AssignableRole)
    : null;
}

/** Identyfikator konta z formularza panelu administratora: tylko UUID (bez ścieżek i znaków
 * specjalnych w adresie API; recenzja panelu, R5). */
export function kontoZFormularza(dane: FormData): string | null {
  const id = dane.get("uzytkownik");
  return typeof id === "string" && UUID.test(id) ? id : null;
}

/** Kursor listy kont z adresu (`po`): UUID albo brak. */
export function kursorKont(w: string | undefined): string | undefined {
  return w && UUID.test(w) ? w : undefined;
}

/** Kursor dziennika audytu z adresu (`przed`): dodatnia liczba całkowita albo brak. */
export function kursorAudytu(w: string | undefined): number | undefined {
  if (!w || !/^[1-9]\d{0,14}$/.test(w)) return undefined;
  return Number(w);
}

const nazwaRoli = (w: unknown) => (typeof w === "string" && jest(ROLE, w) ? ROLE[w] : String(w));
const nazwaZgody = (w: unknown) =>
  typeof w === "string" && Object.hasOwn(ZGODY, w) ? ZGODY[w as ConsentKind].nazwa : String(w);

/** Sposób logowania z wpisu panelu (E6-7, `lib/audyt.ts`). */
const SPOSOBY: Record<string, string> = {
  haslo: "e-mail i hasło",
  google: "Google",
  passkey: "klucz passkey",
  totp: "hasło i kod z aplikacji",
  kod_zapasowy: "hasło i kod zapasowy",
};
const ZAKRESY: Record<string, string> = {
  jedna: "Zakończenie jednej z pozostałych sesji",
  inne: "Zakończenie wszystkich pozostałych sesji",
  wszystkie: "Zakończenie wszystkich sesji",
};
/** Zdarzenia bez szczegółów (panel, E6-7). */
const ZDARZENIA_PANELU: Record<string, string> = {
  wylogowanie: "Wylogowanie",
  haslo_zmienione: "Zmiana hasła",
  haslo_zresetowane: "Nowe hasło z linku e-mail",
  haslo_ustawione: "Ustawienie hasła (nowy sposób logowania)",
  haslo_usuniete: "Usunięcie hasła jako sposobu logowania",
  email_zmieniony: "Zmiana adresu e-mail",
  totp_wlaczony: "Weryfikacja dwuetapowa (TOTP) włączona",
  totp_wylaczony: "Weryfikacja dwuetapowa (TOTP) wyłączona",
  kody_zapasowe_wygenerowane: "Nowe kody zapasowe weryfikacji dwuetapowej",
  passkey_dodany: "Klucz passkey dodany",
  passkey_usuniety: "Klucz passkey usunięty",
  google_polaczone: "Połączenie z kontem Google",
  google_odlaczone: "Odłączenie konta Google",
};

/** Wpis dziennika audytu zwykłymi słowami (nieznany rodzaj: nazwa z API i szczegóły). */
export function opisWpisu(w: AuditItem): string {
  const d = w.details;
  const zdarzenie = Object.hasOwn(ZDARZENIA_PANELU, w.action) && ZDARZENIA_PANELU[w.action];
  if (zdarzenie) return zdarzenie;
  switch (w.action) {
    case "logowanie":
      return typeof d.sposob === "string" && Object.hasOwn(SPOSOBY, d.sposob)
        ? `Logowanie (${SPOSOBY[d.sposob]})`
        : "Logowanie";
    case "sesje_uniewaznione":
      return (
        (typeof d.zakres === "string" && Object.hasOwn(ZAKRESY, d.zakres) && ZAKRESY[d.zakres]) ||
        "Zakończenie sesji"
      );
    case "profil_zmieniony": {
      const pola = Array.isArray(d.pola)
        ? d.pola.map((p) => (typeof p === "string" && jest(POLA, p) ? POLA[p] : String(p)))
        : [];
      return pola.length ? `Zmiana profilu: ${pola.join(", ")}` : "Zmiana profilu";
    }
    case "zgoda_udzielona":
    case "zgoda_wycofana": {
      const czynnosc = w.action === "zgoda_udzielona" ? "Zgoda udzielona" : "Zgoda wycofana";
      const wersja = typeof d.wersja === "string" ? ` (wersja tekstu ${d.wersja})` : "";
      return `${czynnosc}: ${nazwaZgody(d.rodzaj)}${wersja}`;
    }
    case "rola_zmieniona":
      return `Zmiana roli: z „${nazwaRoli(d.z)}” na „${nazwaRoli(d.na)}”`;
    case "konto_zablokowane":
      return "Konto zablokowane";
    case "konto_odblokowane":
      return "Konto odblokowane";
    case "konto_usuniete":
      return "Konto usunięte";
    default: {
      const reszta = Object.keys(d).length ? ` ${JSON.stringify(d)}` : "";
      return `${w.action}${reszta}`;
    }
  }
}

const BLAD_SERWERA = "Zmiana się nie udała (błąd serwera); ponowna próba jest możliwa od razu.";
export const KONTO_ZABLOKOWANE =
  "Konto jest zablokowane przez administratora; ta zmiana nie jest możliwa. Wycofanie zgód, kopia danych i usunięcie konta działają dalej.";

function ogolny(blad: Blad): string {
  if (blad.status === 0) return blad.detail ?? blad.title;
  if (blad.status === 429) return blad.detail ?? "Za dużo zmian w krótkim czasie.";
  if (blad.status === 401) return "Sesja wygasła; po ponownym zalogowaniu zmiana będzie możliwa.";
  if (blad.status >= 500) return BLAD_SERWERA;
  return blad.detail ?? blad.title;
}

/** Komunikat błędu zapisu profilu albo zgody. */
export function komunikatKonta(blad: Blad): string {
  if (blad.status === 403) return KONTO_ZABLOKOWANE;
  if (blad.status === 409)
    return "Tekst zgody zmienił się w międzyczasie; odpowiedź nie została zapisana. Strona pokazuje teraz bieżącą wersję tekstu.";
  if (blad.status === 422 && blad.detail) return `Niepoprawne dane: ${blad.detail}`;
  return ogolny(blad);
}

/** Komunikat błędu zmiany roli albo blokady (panel administratora). */
export function komunikatAdmina(blad: Blad): string {
  if (blad.status === 404)
    return "Tego konta już nie ma (usunięte w międzyczasie); lista została odświeżona.";
  if (blad.status === 409)
    return "To konto jest teraz kontem administratora; jego rolę i blokadę zmienia tylko właściciel w bazie. Lista została odświeżona.";
  if (blad.status === 403)
    return "Brak uprawnień administratora (rola mogła się zmienić); zmiana nie została zapisana.";
  if (blad.status === 422 && blad.detail) return `Niepoprawne dane: ${blad.detail}`;
  return ogolny(blad);
}
