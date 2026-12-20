/** Wysyłka e-maili konta (rejestracja e-mailem, ADR-0004 „Zmiany” 08.12.2026): Resend przez
 * HTTPS (`POST https://api.resend.com/emails`, darmowy plan), bez biblioteki dostawcy.
 *
 * Konfiguracja tylko ze zmiennych środowiska (sekret z SOPS, sekcja `mail`, nigdy w repo):
 * `RESEND_API_KEY` (format `re_…`) i `GOATCASH_MAIL_FROM` (nadawca z domeny zweryfikowanej
 * w Resend, np. `GoatCash <konto@goatcash.app>`). Bez nich rejestracja e-mailem jest
 * wyłączona, a logowanie przez Google działa bez zmian.
 *
 * Tryb testowy (Playwright, Vitest): `GOATCASH_AUTH_TEST_MAIL` z adresem atrapy poczty **tylko
 * na pętli zwrotnej** (jak `GOATCASH_AUTH_TEST_OIDC`); razem z kluczem Resend to błąd
 * konfiguracji, a nie ciche przełączenie. */
import "server-only";

const PETLA = new Set(["127.0.0.1", "[::1]"]);
const RESEND = "https://api.resend.com/emails";
const KLUCZ = /^re_[A-Za-z0-9_]+$/;
// „Nazwa <adres@domena>” albo sam adres; bez znaków nowej linii (nagłówek wiadomości)
const NADAWCA =
  /^(?:[^<>\r\n"]{1,64} <[^\s<>@]+@[^\s<>@]+\.[a-z]{2,}>|[^\s<>@]+@[^\s<>@]+\.[a-z]{2,})$/i;
const LIMIT_MS = 10_000;

export type Poczta = { adres: string; klucz: string | null; nadawca: string };

export function atrapaPoczty(env: NodeJS.ProcessEnv = process.env): string | null {
  const adres = env.GOATCASH_AUTH_TEST_MAIL;
  if (!adres) return null;
  const url = new URL(adres);
  if (url.protocol !== "http:" || !PETLA.has(url.hostname)) {
    throw new Error("GOATCASH_AUTH_TEST_MAIL: tylko http na adresie pętli zwrotnej");
  }
  if (env.RESEND_API_KEY) {
    throw new Error("GOATCASH_AUTH_TEST_MAIL razem z RESEND_API_KEY: atrapa tylko w testach");
  }
  return url.origin;
}

/** Konfiguracja poczty albo null (wysyłka wyłączona). Klucz w złym formacie = wyłączona
 * (jak w deploy.sh: same spacje albo zły format nie włączają funkcji). */
export function konfiguracjaPoczty(env: NodeJS.ProcessEnv = process.env): Poczta | null {
  const atrapa = atrapaPoczty(env);
  if (atrapa) {
    return { adres: `${atrapa}/emails`, klucz: null, nadawca: "GoatCash <konto@goatcash.test>" };
  }
  const klucz = env.RESEND_API_KEY ?? "";
  const nadawca = env.GOATCASH_MAIL_FROM ?? "";
  if (!KLUCZ.test(klucz) || !NADAWCA.test(nadawca)) return null;
  return { adres: RESEND, klucz, nadawca };
}

export type Wiadomosc = { do: string; temat: string; tekst: string; html: string };

/** Wysyła wiadomość; błąd wysyłki (sieć, odmowa dostawcy) jest rzucany bez treści odpowiedzi
 * (może zawierać adres odbiorcy). */
export async function wyslij(poczta: Poczta, w: Wiadomosc, f: typeof fetch = fetch) {
  const odp = await f(poczta.adres, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(poczta.klucz ? { authorization: `Bearer ${poczta.klucz}` } : {}),
    },
    body: JSON.stringify({
      from: poczta.nadawca,
      to: [w.do],
      subject: w.temat,
      text: w.tekst,
      html: w.html,
    }),
    signal: AbortSignal.timeout(LIMIT_MS),
  });
  if (!odp.ok) throw new Error(`poczta: dostawca odpowiedział ${odp.status}`);
}

/** Wysyłka w tle: wynik nie zmienia odpowiedzi panelu (ta sama odpowiedź i podobny czas dla
 * istniejącego i nieistniejącego adresu przy resecie hasła), błąd trafia do logu bez adresu. */
export function wyslijWTle(poczta: Poczta, w: Wiadomosc, f: typeof fetch = fetch): void {
  void wyslij(poczta, w, f).catch((e: unknown) => {
    console.error(`poczta: wysyłka „${w.temat}” nieudana: ${(e as Error).message}`);
  });
}

const ZNAKI: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};
export function html(tekst: string): string {
  return tekst.replace(/[&<>"']/g, (z) => ZNAKI[z] ?? z);
}

type Rodzaj =
  | "potwierdzenie"
  | "reset"
  | "zmiana-adresu"
  | "nowy-adres"
  | "konto-istnieje"
  | "nowy-sposob"
  | "totp-wylaczony"
  | "passkey-usuniety";

const TRESC: Record<Rodzaj, { temat: string; wstep: string; przycisk: string; koniec: string }> = {
  potwierdzenie: {
    temat: "GoatCash: potwierdzenie adresu e-mail",
    wstep: "Ten adres podano przy zakładaniu konta GoatCash.",
    przycisk: "Potwierdź adres e-mail",
    koniec: "Jeśli to nie Ty, wiadomość można pominąć: bez potwierdzenia konto nie zadziała.",
  },
  reset: {
    temat: "GoatCash: ustawienie nowego hasła",
    wstep: "Ktoś poprosił o ustawienie nowego hasła do konta GoatCash z tym adresem.",
    przycisk: "Ustaw nowe hasło",
    koniec: "Jeśli to nie Ty, wiadomość można pominąć: hasło zostaje bez zmian.",
  },
  "zmiana-adresu": {
    temat: "GoatCash: potwierdzenie zmiany adresu e-mail",
    wstep: "Na koncie GoatCash z tym adresem zażądano zmiany adresu e-mail na:",
    przycisk: "Potwierdź zmianę adresu",
    koniec:
      "Jeśli to nie Ty, wiadomość można pominąć: adres zostaje bez zmian. Ktoś zna jednak " +
      "hasło do tego konta: po zmianie hasła w „Moje konto” ta osoba traci dostęp.",
  },
  "konto-istnieje": {
    temat: "GoatCash: konto z tym adresem już istnieje",
    wstep:
      "Ktoś próbował założyć konto GoatCash na ten adres, ale konto z tym adresem już istnieje.",
    przycisk: "Ustaw nowe hasło, jeśli go nie pamiętasz",
    koniec: "Jeśli to nie Ty, wiadomość można pominąć: konto zostaje bez zmian.",
  },
  "nowy-sposob": {
    temat: "GoatCash: nowy sposób logowania",
    wstep: "Do konta GoatCash z tym adresem dodano sposób logowania:",
    przycisk: "Sesje i sposoby logowania",
    koniec:
      "Jeśli to nie Ty, ktoś ma dostęp do konta: nowe hasło z linku „Nowe hasło” na stronie logowania wylogowuje wszystkie urządzenia, a nieznany sposób logowania można potem odłączyć.",
  },
  // wyłączenie drugiego składnika (E6, recenzja 02 C): przejęta świeża sesja nie zdejmie go
  // po cichu
  "totp-wylaczony": {
    temat: "GoatCash: wyłączono weryfikację dwuetapową",
    wstep: "Na koncie GoatCash z tym adresem wyłączono weryfikację dwuetapową (TOTP).",
    przycisk: "Sesje i sposoby logowania",
    koniec:
      "Jeśli to nie Ty, ktoś ma dostęp do konta: nowe hasło z linku „Nowe hasło” na stronie logowania wylogowuje wszystkie urządzenia, a weryfikację dwuetapową można potem włączyć ponownie.",
  },
  // usunięcie klucza passkey (audyt 19.12.2026, A3)
  "passkey-usuniety": {
    temat: "GoatCash: usunięto klucz passkey",
    wstep: "Z konta GoatCash z tym adresem usunięto klucz passkey.",
    przycisk: "Sesje i sposoby logowania",
    koniec:
      "Jeśli to nie Ty, ktoś ma dostęp do konta: nowe hasło z linku „Nowe hasło” na stronie logowania wylogowuje wszystkie urządzenia, a klucz można potem dodać ponownie.",
  },
  "nowy-adres": {
    temat: "GoatCash: potwierdzenie nowego adresu e-mail",
    wstep: "Ten adres ma zastąpić dotychczasowy adres konta GoatCash.",
    przycisk: "Potwierdź nowy adres",
    koniec: "Jeśli to nie Ty, wiadomość można pominąć: adres konta się nie zmieni.",
  },
};

/** Wiadomość z linkiem do strony panelu (link prowadzi do strony z przyciskiem, nie wykonuje
 * zmiany sam: skanery linków w skrzynkach otwierają je bez wiedzy odbiorcy). Ważność 1 h. */
export function wiadomosc(rodzaj: Rodzaj, odbiorca: string, link: string, nowy?: string) {
  const t = TRESC[rodzaj];
  const wstep = nowy ? `${t.wstep} ${nowy}` : t.wstep;
  // link do strony konta (bez tokenu) nie wygasa
  const bezWaznosci =
    rodzaj === "konto-istnieje" ||
    rodzaj === "nowy-sposob" ||
    rodzaj === "totp-wylaczony" ||
    rodzaj === "passkey-usuniety";
  const waznosc = bezWaznosci ? "" : "Link jest ważny przez godzinę.";
  const tekst = `${wstep}\n\n${t.przycisk}: ${link}\n\n${waznosc ? `${waznosc}\n` : ""}${t.koniec}\n\nGoatCash`;
  const tresc = `<p>${html(wstep)}</p><p><a href="${html(link)}">${html(t.przycisk)}</a></p><p>${waznosc ? `${waznosc}<br>` : ""}${html(t.koniec)}</p><p>GoatCash</p>`;
  return { do: odbiorca, temat: t.temat, tekst, html: tresc };
}
