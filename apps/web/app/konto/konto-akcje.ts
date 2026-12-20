"use server";
import { APIError } from "better-auth/api";
import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import {
  auth,
  DOSTAWCA,
  daneTokenu,
  emailDostepny,
  googleDostepne,
  HASLO_MAX,
  HASLO_MIN,
  SWIEZA_SESJA_MIN,
} from "@/lib/auth";
import { slabeHaslo } from "@/lib/hasla";
import { kluczIp, kluczLinku, limiter, REGULY, type Regula } from "@/lib/limity";
import { potwierdzTozsamosc, strazSkladnikow } from "@/lib/potwierdzenie";
import { adresKlienta } from "@/lib/sesja";

/** Akcje „Moje konto” i logowania e-mailem (ADR-0004 „Zmiany” 08.12.2026). Każda woła Better
 * Auth przez `auth.api` w procesie panelu (trasy HTTP Better Auth zamknięte, recenzja logowania
 * F1), więc limity prób liczy własny limiter (`lib/limity.ts`). Komunikaty nie zdradzają, czy
 * konto o danym adresie istnieje (rejestracja i reset hasła: ta sama odpowiedź). */

export type StanFormularza =
  | { rodzaj: "pusty" }
  | { rodzaj: "ok"; tekst: string }
  | { rodzaj: "blad"; tekst: string };

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });
const ok = (tekst: string): StanFormularza => ({ rodzaj: "ok", tekst });

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const NIEDOSTEPNE = blad("Rejestracja i logowanie e-mailem są wyłączone na tym serwerze.");
const BEZ_SESJI = blad("Sesja wygasła; po ponownym zalogowaniu zmiana będzie możliwa.");
const AWARIA = blad("Zmiana się nie udała (błąd serwera); ponowna próba jest możliwa od razu.");
const NIESWIEZA =
  "Ta zmiana wymaga logowania z ostatnich 24 godzin; po wylogowaniu i ponownym zalogowaniu będzie możliwa.";
const LINK_NIEWAZNY =
  "Link wygasł albo został już użyty. Nowy link można zamówić ponownie (ważny godzinę).";

function tekst(dane: FormData, pole: string, maks = 256): string {
  const w = dane.get(pole);
  return typeof w === "string" ? w.slice(0, maks) : "";
}

function minut(sekundy: number): string {
  const m = Math.max(1, Math.ceil(sekundy / 60));
  return m === 1 ? "minutę" : m < 5 ? `${m} minuty` : `${m} minut`;
}

const SERWER = "serwer";

/** Sprawdza limity; null = można dalej, inaczej stan z komunikatem. */
function limit(pary: ReadonlyArray<readonly [Regula, string]>): StanFormularza | null {
  const czekaj = limiter().sprawdz(pary);
  if (czekaj === null) return null;
  if (
    pary.some(([r]) => r === REGULY.pocztaSerwer) &&
    limiter().wyczerpana(REGULY.pocztaSerwer, SERWER)
  ) {
    // alert w logu panelu (bez adresów): dzienny limit wiadomości serwera wyczerpany
    console.warn("poczta: dzienny limit wiadomości serwera wyczerpany");
    return blad(
      "Dzienny limit wiadomości serwera jest wyczerpany; wysyłka wróci najpóźniej w ciągu doby.",
    );
  }
  return blad(`Za dużo prób w krótkim czasie. Kolejna będzie możliwa za ${minut(czekaj)}.`);
}

/** Limity wysyłki wiadomości na adres (z parą adres i klient), klienta i cały serwer (R3, R4). */
function poczta(email: string, ip: string): Array<readonly [Regula, string]> {
  return [
    [REGULY.pocztaEmailIp, `${email}|${ip}`],
    [REGULY.pocztaEmail, email],
    [REGULY.pocztaIp, ip],
    [REGULY.pocztaSerwer, SERWER],
  ];
}

function kodBledu(e: unknown): string | null {
  if (!(e instanceof APIError)) return null;
  const kod = (e.body as { code?: unknown } | undefined)?.code;
  return typeof kod === "string" ? kod : null;
}

const NIEPOTWIERDZONY =
  "Adres e-mail nie jest jeszcze potwierdzony; link potwierdzający jest w skrzynce (ważny godzinę od wysłania).";

const KOMUNIKATY: Record<string, string> = {
  INVALID_EMAIL_OR_PASSWORD: "Nieprawidłowy adres e-mail albo hasło.",
  EMAIL_NOT_VERIFIED:
    "Adres e-mail nie jest jeszcze potwierdzony. Nowy link potwierdzający trafił na ten adres (ważny godzinę).",
  PASSWORD_TOO_SHORT: `Hasło musi mieć co najmniej ${HASLO_MIN} znaków.`,
  PASSWORD_TOO_LONG: `Hasło może mieć najwyżej ${HASLO_MAX} znaków.`,
  INVALID_PASSWORD: "Obecne hasło jest nieprawidłowe.",
  INVALID_EMAIL: "Nieprawidłowy adres e-mail.",
  INVALID_TOKEN: LINK_NIEWAZNY,
  TOKEN_EXPIRED: LINK_NIEWAZNY,
  SESSION_NOT_FRESH: NIESWIEZA,
  USER_NOT_FOUND: LINK_NIEWAZNY,
  FAILED_TO_UNLINK_LAST_ACCOUNT: "Ostatniego sposobu logowania nie da się odłączyć.",
  PASSWORD_ALREADY_SET: "Konto ma już hasło; zmiana jest możliwa w polu „Zmiana hasła”.",
  USER_ALREADY_HAS_PASSWORD: "Konto ma już hasło; zmiana jest możliwa w polu „Zmiana hasła”.",
  SOCIAL_ACCOUNT_ALREADY_LINKED: "To konto Google jest już połączone z innym kontem GoatCash.",
  LINKED_ACCOUNT_ALREADY_EXISTS: "To konto Google jest już połączone.",
  // link zmiany adresu otwarty na innym zalogowanym koncie (recenzja „Moje konto”, R9)
  INVALID_USER:
    "Link dotyczy innego konta niż zalogowane; po wylogowaniu albo w oknie prywatnym link zadziała.",
  EMAIL_MISMATCH:
    "Link dotyczy innego konta niż zalogowane; po wylogowaniu albo w oknie prywatnym link zadziała.",
};

const NIESWIEZA_DODANIE = `Dodanie sposobu logowania wymaga logowania z ostatnich ${SWIEZA_SESJA_MIN} minut; po wylogowaniu i ponownym zalogowaniu będzie możliwe.`;

/** Sesja młodsza niż SWIEZA_SESJA_MIN (dodanie sposobu logowania, recenzja R2). */
function swieza(s: { session: { createdAt: Date | string } }): boolean {
  return Date.now() - new Date(s.session.createdAt).getTime() < SWIEZA_SESJA_MIN * 60_000;
}

function zBledu(e: unknown): StanFormularza {
  const kod = kodBledu(e);
  const opis = kod ? KOMUNIKATY[kod] : undefined;
  if (opis) return blad(opis);
  if (kod === "UNAUTHORIZED") return BEZ_SESJI;
  console.error(`konto: nieoczekiwany błąd Better Auth (${kod ?? "bez kodu"})`);
  return AWARIA;
}

function hasla(dane: FormData, email?: string): { haslo: string } | StanFormularza {
  const haslo = tekst(dane, "haslo", HASLO_MAX + 1);
  if (haslo.length < HASLO_MIN) return blad(`Hasło musi mieć co najmniej ${HASLO_MIN} znaków.`);
  if (haslo.length > HASLO_MAX) return blad(`Hasło może mieć najwyżej ${HASLO_MAX} znaków.`);
  if (haslo !== tekst(dane, "haslo-powtorzone", HASLO_MAX + 1))
    return blad("Hasła w obu polach się różnią.");
  const slabe = slabeHaslo(haslo, email);
  if (slabe) return blad(slabe);
  return { haslo };
}

/** Ponowne potwierdzenie z pól formularza `potwierdzenie-haslo` i `potwierdzenie-kod`. */
function potwierdzenie(
  z: { h: Headers; s: { session: { id: string }; user: object } },
  dane: FormData,
  liczProby = true,
): Promise<string | null> {
  return potwierdzTozsamosc(
    {
      h: z.h,
      sesja: z.s.session.id,
      totp: Boolean((z.s.user as { twoFactorEnabled?: boolean | null }).twoFactorEnabled),
    },
    { haslo: dane.get("potwierdzenie-haslo"), kod: dane.get("potwierdzenie-kod") },
    liczProby,
  );
}

async function sesja() {
  const h = await headers();
  try {
    const s = await auth().api.getSession({ headers: h });
    return s ? { s, h } : null;
  } catch {
    return null;
  }
}

// --- gość: logowanie, rejestracja, nowe hasło, potwierdzenie adresu ---

export async function zalogujEmailem(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const email = tekst(dane, "email").trim().toLowerCase();
  const haslo = tekst(dane, "haslo", HASLO_MAX + 1);
  if (!EMAIL.test(email) || !haslo) return blad("Adres e-mail i hasło są wymagane.");
  const ip = kluczIp(await adresKlienta());
  const zaDuzo = limit([
    [REGULY.logowanieEmailIp, `${email}|${ip}`],
    [REGULY.logowanieEmail, email],
    [REGULY.logowanieIp, ip],
  ]);
  if (zaDuzo) return zaDuzo;
  let drugiKrok = false;
  try {
    const wynik: unknown = await auth().api.signInEmail({
      body: { email, password: haslo, rememberMe: true },
      headers: await headers(),
    });
    // konto z TOTP (pełny E6): Better Auth nie tworzy sesji, tylko ciasteczko drugiego kroku
    drugiKrok =
      typeof wynik === "object" &&
      wynik !== null &&
      (wynik as { twoFactorRedirect?: unknown }).twoFactorRedirect === true;
  } catch (e) {
    if (kodBledu(e) !== "EMAIL_NOT_VERIFIED") return zBledu(e);
    // poprawne hasło, adres niepotwierdzony: nowy link w granicach limitu poczty (Better Auth
    // ma `sendOnSignIn` wyłączone, bo wysyłałby przy każdej próbie bez limitu)
    if (limit(poczta(email, ip))) return blad(NIEPOTWIERDZONY);
    try {
      await auth().api.sendVerificationEmail({ body: { email, callbackURL: "/konto" } });
    } catch (e2) {
      return zBledu(e2);
    }
    return zBledu(e);
  }
  limiter().wyczysc(REGULY.logowanieEmailIp, `${email}|${ip}`);
  redirect(drugiKrok ? "/konto?widok=kod" : "/konto");
}

const WYSLANO_REJESTRACJA =
  "Jeśli adres jest poprawny, trafił na niego link potwierdzający (ważny godzinę). Logowanie będzie możliwe po potwierdzeniu adresu.";

export async function zarejestruj(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const nazwa = tekst(dane, "nazwa", 101).trim();
  const email = tekst(dane, "email").trim().toLowerCase();
  if (nazwa.length < 1 || nazwa.length > 100) return blad("Nazwa musi mieć od 1 do 100 znaków.");
  if (!EMAIL.test(email) || email.length > 254) return blad("Nieprawidłowy adres e-mail.");
  const h = hasla(dane, email);
  if ("rodzaj" in h) return h;
  const ip = kluczIp(await adresKlienta());
  const zaDuzo = limit([[REGULY.rejestracjaIp, ip], ...poczta(email, ip)]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.signUpEmail({
      body: { name: nazwa, email, password: h.haslo, callbackURL: "/konto" },
      headers: await headers(),
    });
  } catch (e) {
    return zBledu(e);
  }
  return ok(WYSLANO_REJESTRACJA);
}

const WYSLANO_RESET =
  "Jeśli konto z tym adresem istnieje, trafił na niego link do ustawienia nowego hasła (ważny godzinę).";

export async function zamowNoweHaslo(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const email = tekst(dane, "email").trim().toLowerCase();
  if (!EMAIL.test(email)) return blad("Nieprawidłowy adres e-mail.");
  const ip = kluczIp(await adresKlienta());
  const zaDuzo = limit(poczta(email, ip));
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.requestPasswordReset({ body: { email }, headers: await headers() });
  } catch (e) {
    return zBledu(e);
  }
  return ok(WYSLANO_RESET);
}

export async function ustawNoweHaslo(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const token = tekst(dane, "token", 200);
  const h = hasla(dane);
  if ("rodzaj" in h) return h;
  const zaDuzo = limit([[REGULY.tokenIp, kluczIp(await adresKlienta())]]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.resetPassword({ body: { newPassword: h.haslo, token } });
  } catch (e) {
    return zBledu(e);
  }
  redirect("/konto?komunikat=haslo-ustawione");
}

const LINK_UZYTY =
  "Ten link potwierdzający został już użyty; link na nowy adres jest w jego skrzynce (ważny godzinę od wysłania). Gdy nie dotarł, zmianę adresu można zamówić ponownie w zakładce „Profil”.";

export async function potwierdzEmail(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const token = tekst(dane, "token", 2000);
  const ip = kluczIp(await adresKlienta());
  const t = daneTokenu(token);
  // potwierdzenie zmiany ze starego adresu wysyła wiadomość na nowy adres (Better Auth
  // `verifyEmail`, gałąź `change-email-confirmation`), a token działa godzinę i nie jest
  // zapisywany: bez tej kontroli każde kliknięcie wysyłało kolejną wiadomość z pominięciem
  // limitów poczty (audyt końcowy rozszerzenia, K2). Treść tokenu to ta sama, którą
  // `verifyEmail` sprawdza podpisem, więc podrobiony rodzaj nie przejdzie dalej.
  const zmiana = t.rodzaj === "change-email-confirmation";
  const klucz = kluczLinku(token);
  if (zmiana && limiter().wyczerpana(REGULY.linkZmianyAdresu, klucz)) return blad(LINK_UZYTY);
  // rezerwacja linku razem z limitami (jedno synchroniczne `sprawdz`): dwa równoległe
  // kliknięcia nie przejdą oba; nieudane potwierdzenie zwalnia link
  const zaDuzo = limit([
    [REGULY.tokenIp, ip],
    ...(zmiana
      ? [[REGULY.linkZmianyAdresu, klucz] as const, ...poczta((t.nowy ?? "").toLowerCase(), ip)]
      : []),
  ]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.verifyEmail({ query: { token }, headers: await headers() });
  } catch (e) {
    if (zmiana) limiter().wyczysc(REGULY.linkZmianyAdresu, klucz);
    return zBledu(e);
  }
  const rodzaj = t.rodzaj;
  redirect(
    rodzaj === "change-email-confirmation"
      ? "/konto?komunikat=link-na-nowy-adres"
      : rodzaj === "change-email-verification"
        ? "/konto?komunikat=adres-zmieniony"
        : "/konto?komunikat=adres-potwierdzony",
  );
}

// --- zalogowany: profil, adres, hasło, sesje, Google ---

export async function zmienNazwe(_p: StanFormularza, dane: FormData) {
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const nazwa = tekst(dane, "nazwa", 101).trim();
  if (nazwa.length < 1 || nazwa.length > 100) return blad("Nazwa musi mieć od 1 do 100 znaków.");
  const zaDuzo = limit([[REGULY.kontoUzytkownik, z.s.user.id]]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.updateUser({ body: { name: nazwa }, headers: z.h });
  } catch (e) {
    return zBledu(e);
  }
  revalidatePath("/konto");
  return ok("Nazwa zapisana.");
}

export async function zmienEmail(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const email = tekst(dane, "email").trim().toLowerCase();
  if (!EMAIL.test(email) || email.length > 254) return blad("Nieprawidłowy adres e-mail.");
  if (email === z.s.user.email.toLowerCase()) return blad("To jest obecny adres konta.");
  const zaDuzo = limit([
    [REGULY.pocztaEmail, z.s.user.id],
    [REGULY.pocztaEmail, email],
    [REGULY.pocztaSerwer, SERWER],
  ]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.changeEmail({
      body: { newEmail: email, callbackURL: "/konto" },
      headers: z.h,
    });
  } catch (e) {
    return zBledu(e);
  }
  return ok(
    z.s.user.emailVerified
      ? "Link potwierdzający zmianę trafił na obecny adres konta (ważny godzinę); po jego potwierdzeniu kolejny link trafi na nowy adres."
      : "Link potwierdzający trafił na nowy adres (ważny godzinę).",
  );
}

export async function zmienHaslo(_p: StanFormularza, dane: FormData) {
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const obecne = tekst(dane, "obecne", HASLO_MAX + 1);
  const h = hasla(dane, z.s.user.email);
  if ("rodzaj" in h) return h;
  const zaDuzo = limit([[REGULY.hasloSesja, z.s.session.id]]);
  if (zaDuzo) return zaDuzo;
  try {
    // nowe hasło wylogowuje pozostałe urządzenia (ktoś mógł znać stare)
    await auth().api.changePassword({
      body: { currentPassword: obecne, newPassword: h.haslo, revokeOtherSessions: true },
      headers: z.h,
    });
  } catch (e) {
    return zBledu(e);
  }
  // nowa sesja jest już w ciasteczku, ale odświeżenie widoku w tej samej akcji czytałoby stare
  // nagłówki żądania (usuniętą sesję); przekierowanie wczytuje stronę z nowym ciasteczkiem
  redirect("/konto?sekcja=bezpieczenstwo&komunikat=haslo-zmienione");
}

export async function ustawHaslo(_p: StanFormularza, dane: FormData) {
  if (!emailDostepny()) return NIEDOSTEPNE;
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  if (!swieza(z.s)) return blad(NIESWIEZA_DODANIE);
  const h = hasla(dane, z.s.user.email);
  if ("rodzaj" in h) return h;
  const zaDuzo = limit([[REGULY.hasloSesja, z.s.session.id]]);
  if (zaDuzo) return zaDuzo;
  // konto bez hasła z TOTP podaje kod (audyt 19.12.2026, A2; `lib/potwierdzenie.ts`); próbę
  // policzył już `limit` wyżej (recenzja R3)
  const nieudane = await potwierdzenie(z, dane, false);
  if (nieudane) return blad(nieudane);
  try {
    await auth().api.setPassword({ body: { newPassword: h.haslo }, headers: z.h });
  } catch (e) {
    return zBledu(e);
  }
  revalidatePath("/konto");
  return ok("Hasło ustawione; logowanie e-mailem i hasłem jest teraz możliwe.");
}

export async function wylogujSesje(_p: StanFormularza, dane: FormData) {
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const id = tekst(dane, "sesja", 200);
  if (id === z.s.session.id) return blad("Bieżącą sesję kończy przycisk „Wyloguj”.");
  const zaDuzo = limit([[REGULY.obronaSesja, z.s.session.id]]);
  if (zaDuzo) return zaDuzo;
  try {
    // przeglądarka zna tylko identyfikator sesji; token (sekret ciasteczka) zostaje na serwerze
    const ctx = await auth().$context;
    const moje = await ctx.internalAdapter.listSessions(z.s.user.id);
    const cel = moje.find((x) => x.id === id);
    if (!cel) return blad("Tej sesji już nie ma.");
    await auth().api.revokeSession({ body: { token: cel.token }, headers: z.h });
  } catch (e) {
    return zBledu(e);
  }
  revalidatePath("/konto");
  return ok("Sesja zakończona.");
}

export async function wylogujInne(_p: StanFormularza, _dane: FormData) {
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const zaDuzo = limit([[REGULY.obronaSesja, z.s.session.id]]);
  if (zaDuzo) return zaDuzo;
  try {
    await auth().api.revokeOtherSessions({ headers: z.h });
  } catch (e) {
    return zBledu(e);
  }
  revalidatePath("/konto");
  return ok("Pozostałe sesje zakończone.");
}

export async function polaczGoogle(_p: StanFormularza, dane: FormData) {
  if (!googleDostepne()) return blad("Logowanie przez Google jest wyłączone na tym serwerze.");
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  if (!swieza(z.s)) return blad(NIESWIEZA_DODANIE);
  const zaDuzo = limit([[REGULY.kontoUzytkownik, z.s.user.id]]);
  if (zaDuzo) return zaDuzo;
  // dołączone konto Google loguje bez TOTP: silna sesja przy koncie z drugim składnikiem
  // (recenzja silnego logowania, R2), potem hasło albo kod (audyt 19.12.2026, A2)
  const nieStraz = await strazSkladnikow(z.h);
  if (nieStraz) return blad(nieStraz);
  const nieudane = await potwierdzenie(z, dane);
  if (nieudane) return blad(nieudane);
  let adres: string | undefined;
  try {
    // drugie konto Google nie jest dodawane (recenzja R2: ukryty dodatkowy sposób logowania)
    const konta = await auth().api.listUserAccounts({ headers: z.h });
    if (konta.some((k) => k.providerId === DOSTAWCA))
      return blad("Konto Google jest już połączone; drugie konto Google nie jest dodawane.");
    const odp = await auth().api.linkSocialAccount({
      body: {
        provider: DOSTAWCA,
        callbackURL: "/konto?sekcja=bezpieczenstwo&komunikat=google-polaczone",
        errorCallbackURL: "/konto?sekcja=bezpieczenstwo&blad=google",
      },
      headers: z.h,
    });
    adres = odp.url;
  } catch (e) {
    return zBledu(e);
  }
  redirect(adres ?? "/konto?sekcja=bezpieczenstwo");
}

export async function odlaczGoogle(_p: StanFormularza, dane: FormData) {
  // bez logowania hasłem (poczta wyłączona) odłączenie Google odcięłoby konto (recenzja R7)
  if (!emailDostepny()) return NIEDOSTEPNE;
  const z = await sesja();
  if (!z) return BEZ_SESJI;
  const id = tekst(dane, "konto", 200);
  const zaDuzo = limit([[REGULY.obronaSesja, z.s.session.id]]);
  if (zaDuzo) return zaDuzo;
  // Google to silny składnik: odłączenie tylko z silnej sesji (recenzja R2)
  const nieStraz = await strazSkladnikow(z.h);
  if (nieStraz) return blad(nieStraz);
  try {
    const konta = await auth().api.listUserAccounts({ headers: z.h });
    // tylko konto Google tego użytkownika, wskazane na liście (lista z sesji, nie z formularza)
    const google = konta.find((k) => k.providerId === DOSTAWCA && k.id === id);
    if (!google) return blad("Konto Google nie jest połączone.");
    if (!konta.some((k) => k.providerId === "credential"))
      return blad("Przed odłączeniem Google potrzebne jest hasło (pole „Ustawienie hasła”).");
    // identyfikator wiersza konta w Better Auth (nie identyfikator konta u Google)
    await auth().api.unlinkAccount({ body: { accountId: google.id }, headers: z.h });
  } catch (e) {
    return zBledu(e);
  }
  revalidatePath("/konto");
  return ok("Konto Google odłączone; logowanie e-mailem i hasłem działa dalej.");
}
