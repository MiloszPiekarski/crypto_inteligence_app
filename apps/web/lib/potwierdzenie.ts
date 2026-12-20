import "server-only";
import { pobierzKonto } from "@/lib/api";
import { auth, DOSTAWCA } from "@/lib/auth";
import { limiter, REGULY } from "@/lib/limity";
import { daneDlaApi } from "@/lib/sesja";
import { SILNA_SESJA_MAKS_S, silne } from "@/lib/sposob-logowania";

/** Ponowne potwierdzenie tożsamości przed dodaniem sposobu logowania: klucza passkey,
 * połączenia z Google i hasła (recenzja 02 C, R3; audyt 19.12.2026, A2: dołączone konto Google
 * loguje bez TOTP, więc bez potwierdzenia świeżo przejęte ciasteczko dawało trwały dostęp,
 * także do panelu administratora; decyzja asystenta, zgoda ogólna właściciela 16.12.2026).
 *
 * Konto z hasłem podaje hasło, konto bez hasła z włączonym TOTP podaje kod z aplikacji, konto
 * bez hasła i bez TOTP nie ma czego podać, więc zostaje świeża sesja (sprawdza ją wywołujący)
 * i wiadomość na adres konta. Limit prób na sesję jak przy zmianie hasła (`REGULY.hasloSesja`):
 * przejęta sesja nie zgadnie hasła ani kodu. Rodzaj potwierdzenia wybiera serwer z konta, nie
 * formularz. Moduł serwera, nie akcja (`"use server"` wystawiłby funkcję przeglądarce).
 *
 * Wynik: null = potwierdzone, inaczej tekst błędu dla formularza. */
export async function potwierdzTozsamosc(
  sesja: { h: Headers; sesja: string; totp: boolean },
  dane: { haslo?: unknown; kod?: unknown },
  liczProby = true,
): Promise<string | null> {
  let maHaslo: boolean;
  try {
    const konta = await auth().api.listUserAccounts({ headers: sesja.h });
    maHaslo = konta.some((k) => k.providerId === "credential");
  } catch {
    return AWARIA;
  }
  if (!maHaslo && !sesja.totp) return null;
  // `liczProby = false`: wywołujący już policzył tę próbę tą samą regułą (recenzja R3)
  if (liczProby && limiter().sprawdz([[REGULY.hasloSesja, sesja.sesja]]) !== null) return ZA_DUZO;
  if (maHaslo) {
    const haslo = typeof dane.haslo === "string" ? dane.haslo.slice(0, 200) : "";
    if (!haslo) return "Hasło jest wymagane.";
    try {
      await auth().api.verifyPassword({ body: { password: haslo }, headers: sesja.h });
    } catch (e) {
      const kod = (e as { body?: { code?: string } })?.body?.code;
      if (kod === "INVALID_PASSWORD") return "Hasło jest niepoprawne.";
      console.error(`potwierdzenie: błąd Better Auth (${kod ?? "bez kodu"})`);
      return AWARIA;
    }
    return null;
  }
  const kod = typeof dane.kod === "string" ? dane.kod.replace(/\s+/g, "").slice(0, 40) : "";
  if (!/^\d{6}$/.test(kod)) return "Kod ma 6 cyfr.";
  try {
    // z sesją Better Auth tylko sprawdza kod (TOTP już potwierdzony: bez wymiany sesji)
    await auth().api.verifyTOTP({ body: { code: kod }, headers: sesja.h });
  } catch {
    return "Kod jest niepoprawny albo wygasł. Wpisz aktualny kod z aplikacji.";
  }
  return null;
}

const AWARIA = "Operacja się nie udała (błąd serwera); ponowna próba jest możliwa od razu.";
const ZA_DUZO = "Za dużo prób; spróbuj ponownie za kilka minut.";

export const WYMAGA_SILNEJ_SESJI =
  "Zmiana drugiego składnika (TOTP, klucze passkey, Google) na tym koncie wymaga sesji z silnego logowania z ostatnich 12 godzin: hasła z kodem z aplikacji, klucza passkey albo konta Google. Wyloguj się i zaloguj ponownie jednym z tych sposobów.";

/** Strażnik zmian drugiego składnika (recenzja silnego logowania, R2; ADR-0004 pkt 6).
 *
 * Silny składnik (TOTP, passkey, Google) daje sesję z silnym logowaniem, a z nią panel
 * administratora. Gdyby sesja z samego hasła mogła go dodać (z potwierdzeniem tym samym
 * hasłem), znajomość hasła wystarczałaby do silnej sesji. Dlatego dodanie i usunięcie
 * drugiego składnika wymaga silnej sesji (sposób z `SILNE`, nie starszej niż 12 h), gdy konto
 * ma już silny składnik albo rolę administratora. Zwykłe konto bez silnego składnika (samo
 * hasło) dodaje pierwszy po potwierdzeniu hasłem (`potwierdzTozsamosc`): inaczej nie miałoby
 * jak włączyć 2FA. Administrator bez silnego składnika (sam je usunął) nie doda go z sesji
 * hasła: rolę zdejmuje i nadaje ponownie właściciel (workflow `staging-admin.yml`).
 * Rola z API (`/v1/me`); API niedostępne = traktowane jak administrator (odmowa).
 *
 * Wynik: null = zmiana dozwolona, inaczej tekst błędu dla formularza. */
export async function strazSkladnikow(h: Headers): Promise<string | null> {
  try {
    const s = await auth().api.getSession({ headers: h });
    if (!s) return "Sesja wygasła; zaloguj się ponownie.";
    const wiek = Date.now() - new Date(s.session.createdAt).getTime();
    if (silne((s.session as { amr?: unknown }).amr) && wiek <= SILNA_SESJA_MAKS_S * 1000)
      return null;
    const totp = Boolean((s.user as { twoFactorEnabled?: boolean | null }).twoFactorEnabled);
    const ctx = await auth().$context;
    const [konta, klucze] = await Promise.all([
      ctx.internalAdapter.findAccounts(s.user.id),
      ctx.adapter.count({ model: "passkey", where: [{ field: "userId", value: s.user.id }] }),
    ]);
    if (totp || klucze > 0 || konta.some((k) => k.providerId === DOSTAWCA))
      return WYMAGA_SILNEJ_SESJI;
    const api = await daneDlaApi();
    const profil = api ? await pobierzKonto(api) : null;
    if (!profil?.ok || profil.data.role === "admin") return WYMAGA_SILNEJ_SESJI;
    return null;
  } catch {
    return AWARIA;
  }
}
