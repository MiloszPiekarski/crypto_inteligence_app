"use server";
import type {
  AuthenticationResponseJSON,
  PublicKeyCredentialCreationOptionsJSON,
  PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";
import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { auth, SWIEZA_SESJA_MIN, WYSTAWCA_TOTP } from "@/lib/auth";
import { kluczIp, limiter, REGULY } from "@/lib/limity";
import { konfiguracjaPoczty, wiadomosc, wyslijWTle } from "@/lib/poczta";
import { adresKlienta } from "@/lib/sesja";

/** Drugi składnik i passkeys w „Moje konto” (pełny E6, rozmowa 02; E6-1, E6-2).
 *
 * Wszystko przez `auth.api` w procesie panelu (trasy HTTP Better Auth zamknięte, `TRASY_HTTP`).
 * Włączenie i wyłączenie TOTP oraz dodanie passkey wymagają sesji młodszej niż
 * `SWIEZA_SESJA_MIN` (przejęte ciasteczko nie zablokuje właściciela konta ani nie doda
 * mu cudzego klucza). Kod przy logowaniu ma limit prób (`REGULY.logowanieIp`), a Better Auth
 * dodatkowo blokuje drugi składnik po serii złych kodów. */

export type StanDrugiegoSkladnika =
  | { rodzaj: "pusty" }
  | { rodzaj: "ok"; tekst: string }
  | { rodzaj: "blad"; tekst: string }
  | { rodzaj: "konfiguracja"; uri: string; sekret: string; kodyZapasowe: string[] };

type Blad = { rodzaj: "blad"; tekst: string };
const blad = (tekst: string): Blad => ({ rodzaj: "blad", tekst });
const KOD = /^\d{6}$/;
const KOD_ZAPASOWY = /^[A-Za-z0-9-]{6,32}$/;
const NIESWIEZA = blad(
  `Ta zmiana wymaga logowania z ostatnich ${SWIEZA_SESJA_MIN} minut; po wylogowaniu i ponownym zalogowaniu będzie możliwa.`,
);
const BEZ_SESJI = blad("Sesja wygasła; zaloguj się ponownie.");
const ZLY_KOD = blad("Kod jest niepoprawny albo wygasł. Wpisz aktualny kod z aplikacji.");
const AWARIA = blad("Operacja się nie udała (błąd serwera); ponowna próba jest możliwa od razu.");

async function swiezaSesja(): Promise<{ blad: Blad } | { h: Headers; email: string }> {
  const h = await headers();
  const s = await auth()
    .api.getSession({ headers: h })
    .catch(() => null);
  if (!s) return { blad: BEZ_SESJI };
  const wiek = Date.now() - new Date(s.session.createdAt).getTime();
  if (wiek >= SWIEZA_SESJA_MIN * 60_000) return { blad: NIESWIEZA };
  return { h, email: s.user.email };
}

/** Hasło z formularza (konto z hasłem musi je podać przy włączaniu i wyłączaniu TOTP). */
function haslo(dane: FormData): { password?: string } {
  const v = dane.get("haslo");
  return typeof v === "string" && v ? { password: v.slice(0, 200) } : {};
}

/** Wiadomość na adres konta o zmianie drugiego składnika i kluczy (recenzja 02 C, R3:
 * przejęta świeża sesja nie doda klucza ani nie wyłączy TOTP po cichu). Tylko z pocztą. */
function powiadom(email: string, zmiana: string): void {
  const poczta = konfiguracjaPoczty();
  const adres = process.env.BETTER_AUTH_URL ?? "";
  if (!poczta || !email) return;
  wyslijWTle(
    poczta,
    wiadomosc(
      "nowy-sposob",
      email,
      `${adres.replace(/\/$/, "")}/konto?sekcja=bezpieczenstwo`,
      zmiana,
    ),
  );
}

function kodZFormularza(dane: FormData): string {
  const v = dane.get("kod");
  return typeof v === "string" ? v.replace(/\s+/g, "").slice(0, 40) : "";
}

/** Sekret z adresu `otpauth://` (wpis ręczny w aplikacji uwierzytelniającej); funkcja
 * pomocnicza, nie akcja serwera (recenzja 02 C). */
function sekretZUri(uri: string): string {
  try {
    return new URL(uri).searchParams.get("secret") ?? "";
  } catch {
    return "";
  }
}

// --- TOTP: włączenie (dwa kroki), wyłączenie ------------------------------------------------

export async function wlaczTotp(
  _p: StanDrugiegoSkladnika,
  dane: FormData,
): Promise<StanDrugiegoSkladnika> {
  const sesja = await swiezaSesja();
  if ("blad" in sesja) return sesja.blad;
  try {
    const wynik = await auth().api.enableTwoFactor({
      body: { issuer: WYSTAWCA_TOTP, ...haslo(dane) },
      headers: sesja.h,
    });
    if (wynik.method !== "totp") return AWARIA;
    return {
      rodzaj: "konfiguracja",
      uri: wynik.totpURI,
      sekret: sekretZUri(wynik.totpURI),
      kodyZapasowe: wynik.backupCodes,
    };
  } catch (e) {
    return blednyKod(e) ?? AWARIA;
  }
}

/** Złe hasło przy włączaniu albo wyłączaniu TOTP: komunikat zamiast ogólnego błędu. */
function blednyKod(e: unknown): Blad | null {
  const kod = (e as { body?: { code?: string } })?.body?.code;
  if (kod === "INVALID_PASSWORD") return blad("Hasło jest niepoprawne.");
  console.error(`drugi składnik: błąd Better Auth (${kod ?? "bez kodu"})`);
  return null;
}

export async function potwierdzTotp(
  _p: StanDrugiegoSkladnika,
  dane: FormData,
): Promise<StanDrugiegoSkladnika> {
  const kod = kodZFormularza(dane);
  if (!KOD.test(kod)) return blad("Kod ma 6 cyfr.");
  const sesja = await swiezaSesja();
  if ("blad" in sesja) return sesja.blad;
  try {
    await auth().api.verifyTOTP({ body: { code: kod }, headers: sesja.h });
  } catch {
    return ZLY_KOD;
  }
  powiadom(sesja.email, "weryfikacja dwuetapowa (TOTP)");
  // Better Auth wymienia sesję po włączeniu TOTP: odświeżenie w tej samej akcji czytałoby stare
  // ciasteczko z nagłówków zapytania (strona jak dla gościa), więc nowe zapytanie
  redirect("/konto?sekcja=bezpieczenstwo");
}

export async function wylaczTotp(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const sesja = await swiezaSesja();
  if ("blad" in sesja) return sesja.blad;
  try {
    // konto z hasłem musi je podać (recenzja 02 C, R2)
    await auth().api.disableTwoFactor({ body: haslo(dane), headers: sesja.h });
  } catch (e) {
    return blednyKod(e) ?? AWARIA;
  }
  redirect("/konto?sekcja=bezpieczenstwo");
}

/** Drugi krok logowania hasłem (po `twoFactorRedirect`): kod z aplikacji albo kod zapasowy.
 * Ciasteczko drugiego kroku ustawia Better Auth przy logowaniu hasłem. */
export async function kodLogowania(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const kod = kodZFormularza(dane);
  const ip = kluczIp(await adresKlienta());
  const zaDuzo = limiter().sprawdz([[REGULY.logowanieIp, ip]]);
  if (zaDuzo !== null) return blad("Za dużo prób; spróbuj ponownie za kilka minut.");
  const h = await headers();
  try {
    if (KOD.test(kod)) {
      await auth().api.verifyTOTP({ body: { code: kod, trustDevice: false }, headers: h });
    } else if (KOD_ZAPASOWY.test(kod)) {
      await auth().api.verifyBackupCode({ body: { code: kod, trustDevice: false }, headers: h });
    } else {
      return blad("Wpisz 6 cyfr z aplikacji albo kod zapasowy.");
    }
  } catch {
    return ZLY_KOD;
  }
  redirect("/konto");
}

// --- passkeys -------------------------------------------------------------------------------

/** Opcje rejestracji passkey (WebAuthn) dla zalogowanego użytkownika ze świeżą sesją. */
export async function opcjeNowegoPasskey(): Promise<
  { opcje: PublicKeyCredentialCreationOptionsJSON } | { blad: string }
> {
  const sesja = await swiezaSesja();
  if ("blad" in sesja) return { blad: sesja.blad.tekst };
  try {
    const opcje = await auth().api.generatePasskeyRegistrationOptions({ headers: sesja.h });
    return { opcje };
  } catch {
    return { blad: AWARIA.tekst };
  }
}

/** Zwykły obiekt (nie tablica, nie null). */
function obiekt(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

/** Kształt odpowiedzi WebAuthn z przeglądarki; podpis i wyzwanie sprawdza Better Auth. */
function odpowiedzWebAuthn(x: unknown): x is AuthenticationResponseJSON {
  return (
    obiekt(x) &&
    typeof x.id === "string" &&
    typeof x.rawId === "string" &&
    x.type === "public-key" &&
    obiekt(x.response) &&
    obiekt(x.clientExtensionResults)
  );
}

export async function zapiszPasskey(
  odpowiedz: unknown,
  nazwa: unknown,
): Promise<{ ok: true } | { blad: string }> {
  const etykieta = typeof nazwa === "string" ? nazwa.trim().slice(0, 60) : "";
  if (!odpowiedzWebAuthn(odpowiedz))
    return { blad: "Klucz nie został zapisany (weryfikacja nieudana)." };
  const sesja = await swiezaSesja();
  if ("blad" in sesja) return { blad: sesja.blad.tekst };
  try {
    await auth().api.verifyPasskeyRegistration({
      body: { response: odpowiedz, name: etykieta || "Klucz" },
      headers: sesja.h,
    });
  } catch {
    return { blad: "Klucz nie został zapisany (weryfikacja nieudana)." };
  }
  powiadom(sesja.email, `klucz passkey „${etykieta || "Klucz"}”`);
  revalidatePath("/konto");
  return { ok: true };
}

export async function usunPasskey(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = dane.get("id");
  if (typeof id !== "string" || !id || id.length > 200) return AWARIA;
  const h = await headers();
  try {
    await auth().api.deletePasskey({ body: { id }, headers: h });
  } catch {
    return AWARIA;
  }
  revalidatePath("/konto");
  return { rodzaj: "ok", tekst: "Klucz usunięty." };
}

/** Opcje logowania passkey (gość). */
export async function opcjeLogowaniaPasskey(): Promise<
  { opcje: PublicKeyCredentialRequestOptionsJSON } | { blad: string }
> {
  try {
    const opcje = await auth().api.generatePasskeyAuthenticationOptions({
      headers: await headers(),
    });
    return { opcje };
  } catch {
    return { blad: AWARIA.tekst };
  }
}

export async function zalogujPasskey(odpowiedz: unknown): Promise<{ blad: string } | undefined> {
  const ip = kluczIp(await adresKlienta());
  if (limiter().sprawdz([[REGULY.logowanieIp, ip]]) !== null) {
    return { blad: "Za dużo prób; spróbuj ponownie za kilka minut." };
  }
  if (!odpowiedzWebAuthn(odpowiedz)) return { blad: "Logowanie kluczem nie powiodło się." };
  try {
    await auth().api.verifyPasskeyAuthentication({
      body: { response: odpowiedz },
      headers: await headers(),
    });
  } catch {
    return { blad: "Logowanie kluczem nie powiodło się." };
  }
  redirect("/konto");
}
