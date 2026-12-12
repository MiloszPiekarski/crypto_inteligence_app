import "server-only";
import { createHash } from "node:crypto";

/** Limity prób w akcjach konta (logowanie e-mailem, rejestracja, reset i zmiana hasła, zmiana
 * adresu). Limiter Better Auth działa tylko na trasach HTTP `/api/auth/*`, a panel woła
 * Better Auth przez `auth.api` w akcjach serwera (trasy HTTP zamknięte, recenzja logowania F1),
 * więc ma własny limiter.
 *
 * Okno przesuwne w pamięci procesu panelu (jeden kontener `web` na staging; panel nie ma
 * dostępu do Valkey, compose.yaml). Restart panelu (wdrożenie) zeruje liczniki; to świadome
 * ograniczenie ścieżki pracy (ADR-0004 „Zmiany” 08.12.2026), w produkcie: wspólny magazyn.
 * Klucze to skróty (adres e-mail i IP nie leżą w pamięci jawnie). Mapa ma górny rozmiar:
 * po jego przekroczeniu wypada wpis najdawniej użyty, więc zalew unikalnych kluczy nie zapcha
 * pamięci (licznik IP napastnika jest odświeżany przy każdej próbie, więc nie wypada).
 * Odrzucona próba nie tworzy nowych kluczy (recenzja „Moje konto”, R1: zalew odrzuconych prób
 * z unikalnymi adresami omijał górny rozmiar). */

export type Regula = { nazwa: string; limit: number; oknoS: number };

/** Limity (recenzja „Moje konto”, R3 i R4):
 * - logowanie: 10 pomyłek na parę (adres, klient) w 15 min, więc obcy klient nie blokuje
 *   właścicielowi konta logowania z jego adresu; do tego 50 na sam adres na godzinę (zgadywanie
 *   rozproszone: ok. 1200 prób na dobę na konto przy haśle ≥ 10 znaków spoza listy częstych
 *   haseł, `lib/hasla.ts`) i 30 na klienta w 15 min (próby na wielu kontach);
 * - wiadomości: 3 na parę (adres, klient) i 10 na sam adres na godzinę (zasypywanie skrzynki;
 *   obcy klient nie wyczerpie sam limitu adresu), 10 na klienta na godzinę i **80 na dobę
 *   dla całego serwera** (dzienny limit planu Resend i reputacja domeny);
 * Ryzyko świadome (ADR-0004 „Zmiany” 08.12.2026 pkt 4): napastnik z wielu adresów może
 * czasowo wyczerpać limit adresu albo serwera; skutkiem jest opóźnienie, nie przejęcie. */
export const REGULY = {
  logowanieEmailIp: { nazwa: "logowanie-email-ip", limit: 10, oknoS: 15 * 60 },
  logowanieEmail: { nazwa: "logowanie-email", limit: 50, oknoS: 60 * 60 },
  logowanieIp: { nazwa: "logowanie-ip", limit: 30, oknoS: 15 * 60 },
  rejestracjaIp: { nazwa: "rejestracja-ip", limit: 5, oknoS: 60 * 60 },
  pocztaEmailIp: { nazwa: "poczta-email-ip", limit: 3, oknoS: 60 * 60 },
  pocztaEmail: { nazwa: "poczta-email", limit: 10, oknoS: 60 * 60 },
  pocztaIp: { nazwa: "poczta-ip", limit: 10, oknoS: 60 * 60 },
  pocztaSerwer: { nazwa: "poczta-serwer", limit: 80, oknoS: 24 * 60 * 60 },
  // Akcje zalogowanego konta (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 22,
  // recenzja K22 w docs/recenzje/audyt-konto-dane.md). Czynności obronne (hasło, kończenie
  // sesji, odłączenie Google) liczone na sesję, nie na konto: ktoś ze skradzioną sesją
  // wyczerpałby licznik konta i właściciel nie mógłby zmienić hasła, zakończyć cudzej sesji
  // ani odłączyć cudzego Google (K22-R1, R6). Cena (K22-R8, ryzyko przyjęte): napastnik
  // z podłączonym własnym Google dostaje przy każdym logowaniu nową sesję i nowy licznik
  // zgadywania obecnego hasła; konto i tak jest wtedy w jego rękach, a obrona to odłączenie
  // Google i reset hasła, których limit na sesję nie blokuje.
  hasloSesja: { nazwa: "haslo-sesja", limit: 10, oknoS: 15 * 60 },
  obronaSesja: { nazwa: "obrona-sesja", limit: 30, oknoS: 15 * 60 },
  // nazwa i łączenie Google: licznik na konto (zablokowanie to tylko opóźnienie)
  kontoUzytkownik: { nazwa: "konto-uzytkownik", limit: 30, oknoS: 15 * 60 },
  tokenIp: { nazwa: "token-ip", limit: 20, oknoS: 15 * 60 },
  // link potwierdzenia zmiany adresu działa raz na proces panelu (audyt końcowy rozszerzenia,
  // K2): token Better Auth jest bezstanowy (JWT, godzina), a każde jego użycie wysyła link na
  // nowy adres; klucz `kluczLinku(token)`. Restart panelu zeruje rejestr (ADR-0004 „Zmiany”)
  linkZmianyAdresu: { nazwa: "link-zmiany-adresu", limit: 1, oknoS: 60 * 60 },
} as const satisfies Record<string, Regula>;

const MAKS_KLUCZY = 50_000;

export class Limiter {
  private readonly proby = new Map<string, number[]>();
  constructor(private readonly teraz: () => number = Date.now) {}

  /** Zużywa próbę dla każdej pary (reguła, wartość), jeśli żadna nie jest wyczerpana; zwraca
   * null albo liczbę sekund do zwolnienia najdalszej blokady (nic nie jest wtedy zużywane). */
  sprawdz(pary: ReadonlyArray<readonly [Regula, string]>): number | null {
    const t = this.teraz();
    let czekaj = 0;
    const klucze: string[] = [];
    for (const [r, wartosc] of pary) {
      const klucz = `${r.nazwa}:${skrot(wartosc)}`;
      const okno = r.oknoS * 1000;
      const stara = this.proby.get(klucz);
      const lista = (stara ?? []).filter((x) => t - x < okno);
      // bez nowych kluczy przy odrzuceniu; puste listy znikają
      if (stara && lista.length === 0) this.proby.delete(klucz);
      else if (stara) this.proby.set(klucz, lista);
      if (lista.length >= r.limit) {
        const najstarsza = lista[lista.length - r.limit] ?? t;
        czekaj = Math.max(czekaj, Math.ceil((najstarsza + okno - t) / 1000));
      }
      klucze.push(klucz);
    }
    if (czekaj > 0) {
      this.przytnij();
      return czekaj;
    }
    for (const klucz of klucze) {
      const lista = this.proby.get(klucz) ?? [];
      lista.push(t);
      // odświeżenie kolejności: Map trzyma kolejność wstawiania, najstarszy wpis jest pierwszy
      this.proby.delete(klucz);
      this.proby.set(klucz, lista);
    }
    this.przytnij();
    return null;
  }

  private przytnij(): void {
    while (this.proby.size > MAKS_KLUCZY) {
      const pierwszy = this.proby.keys().next().value;
      if (pierwszy === undefined) break;
      this.proby.delete(pierwszy);
    }
  }

  /** Czy reguła dla wartości jest teraz wyczerpana (bez zużycia próby). */
  wyczerpana(r: Regula, wartosc: string): boolean {
    const t = this.teraz();
    const lista = this.proby.get(`${r.nazwa}:${skrot(wartosc)}`) ?? [];
    return lista.filter((x) => t - x < r.oknoS * 1000).length >= r.limit;
  }

  /** Udane logowanie czyści licznik pomyłek tego adresu (licznik IP zostaje). */
  wyczysc(r: Regula, wartosc: string): void {
    this.proby.delete(`${r.nazwa}:${skrot(wartosc)}`);
  }

  get rozmiar(): number {
    return this.proby.size;
  }
}

/** Klucz linku z tokenem JWT do reguły jednorazowości (recenzja K2, R1): tylko podpisana część
 * `nagłówek.treść`. Weryfikacja podpisu (jose przez `atob`) przyjmuje wiele zapisów tego samego
 * podpisu (dopełnienie `=`, białe znaki, nieznaczące bity ostatniego znaku), a każda zmiana
 * nagłówka albo treści psuje HMAC, więc ta część jest jedna dla jednego ważnego tokenu. */
export function kluczLinku(token: string): string {
  return token.trim().split(".").slice(0, 2).join(".");
}

function skrot(wartosc: string): string {
  return createHash("sha256").update(wartosc.trim().toLowerCase()).digest("base64url");
}

/** Adres klienta do limitu: IPv6 liczony na /64 (jeden przydział operatora ma ich wiele, jak
 * limit IP w API, ADR-0004 „Zmiany” pkt 4); brak nagłówka (test lokalny) to jeden wspólny
 * klucz. */
export function kluczIp(ip: string | null): string {
  if (!ip) return "brak";
  if (!ip.includes(":")) return ip;
  const czesci = rozwinIpv6(ip);
  return czesci ? `${czesci.slice(0, 4).join(":")}::/64` : ip;
}

function rozwinIpv6(ip: string): string[] | null {
  const [lewa, prawa, ...reszta] = ip.split("::");
  if (reszta.length > 0) return null;
  const l = lewa ? lewa.split(":") : [];
  const p = prawa !== undefined ? (prawa ? prawa.split(":") : []) : [];
  const brak = 8 - l.length - p.length;
  if (prawa === undefined ? l.length !== 8 : brak < 0) return null;
  const wszystkie = [...l, ...Array<string>(prawa === undefined ? 0 : brak).fill("0"), ...p];
  if (wszystkie.some((c) => !/^[0-9a-f]{1,4}$/i.test(c))) return null;
  return wszystkie.map((c) => c.toLowerCase().replace(/^0+(?=.)/, ""));
}

const globalny = globalThis as typeof globalThis & { __goatcashLimiter?: Limiter };

/** Jeden limiter na proces (akcje serwera i trasy są w Next.js osobnymi paczkami). */
export function limiter(): Limiter {
  globalny.__goatcashLimiter ??= new Limiter();
  return globalny.__goatcashLimiter;
}
