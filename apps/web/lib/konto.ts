import "server-only";
import { headers } from "next/headers";
import { auth, DOSTAWCA, logowanieDostepne } from "@/lib/auth";
import { SILNA_SESJA_MAKS_S, silne } from "@/lib/sposob-logowania";

/** Dane „Moje konto” z Better Auth (sesja panelu): profil, sposoby logowania i sesje. Bez
 * tokenów: przeglądarka dostaje identyfikator sesji, a nie jej token (sekret ciasteczka). */
export type SesjaKonta = {
  id: string;
  biezaca: boolean;
  urzadzenie: string;
  ip: string | null;
  od: string;
  ostatnio: string;
};

export type Konto = {
  id: string;
  nazwa: string;
  email: string;
  potwierdzony: boolean;
  od: string;
  haslo: boolean;
  google: boolean;
  /** połączone konta Google (identyfikator wiersza Better Auth i data połączenia; bez `sub`) */
  kontaGoogle: { id: string; od: string }[];
  sesjaOd: string;
  /** bieżąca sesja z silnego logowania (TOTP, passkey, Google; `lib/sposob-logowania.ts`):
   * warunek panelu administratora (ADR-0004 pkt 6) */
  silneLogowanie: boolean;
  sesje: SesjaKonta[];
  /** weryfikacja dwuetapowa (TOTP) włączona (pełny E6) */
  totp: boolean;
  /** klucze passkey konta (nazwa i data dodania; bez klucza publicznego) */
  passkeys: { id: string; nazwa: string; od: string }[];
};

const PRZEGLADARKI: ReadonlyArray<readonly [RegExp, string]> = [
  [/Edg\//, "Edge"],
  [/OPR\/|Opera/, "Opera"],
  [/Firefox\//, "Firefox"],
  [/Chrome\/|CriOS\//, "Chrome"],
  [/Safari\//, "Safari"],
];
const SYSTEMY: ReadonlyArray<readonly [RegExp, string]> = [
  [/iPhone|iPad|iPod/, "iOS"],
  [/Android/, "Android"],
  [/Windows/, "Windows"],
  [/Mac OS X|Macintosh/, "macOS"],
  [/Linux/, "Linux"],
];

/** Opis urządzenia z nagłówka User-Agent (przeglądarka i system; bez wersji). */
export function urzadzenie(ua: string | null | undefined): string {
  if (!ua) return "nieznane urządzenie";
  const p = PRZEGLADARKI.find(([w]) => w.test(ua))?.[1];
  const s = SYSTEMY.find(([w]) => w.test(ua))?.[1];
  if (p && s) return `${p} · ${s}`;
  return p ?? s ?? "nieznane urządzenie";
}

const iso = (d: Date | string) => new Date(d).toISOString();

export async function pobierzKontoPanelu(): Promise<Konto | null> {
  if (!logowanieDostepne()) return null;
  try {
    const h = await headers();
    const s = await auth().api.getSession({ headers: h });
    if (!s) return null;
    const ctx = await auth().$context;
    const [konta, sesje, klucze] = await Promise.all([
      ctx.internalAdapter.findAccounts(s.user.id),
      ctx.internalAdapter.listSessions(s.user.id),
      ctx.adapter.findMany<{ id: string; name?: string | null; createdAt?: Date | string | null }>({
        model: "passkey",
        where: [{ field: "userId", value: s.user.id }],
      }),
    ]);
    const teraz = Date.now();
    return {
      id: s.user.id,
      nazwa: s.user.name,
      email: s.user.email,
      potwierdzony: s.user.emailVerified,
      od: iso(s.user.createdAt),
      haslo: konta.some((k) => k.providerId === "credential" && Boolean(k.password)),
      google: konta.some((k) => k.providerId === DOSTAWCA),
      kontaGoogle: konta
        .filter((k) => k.providerId === DOSTAWCA)
        .map((k) => ({ id: k.id, od: iso(k.createdAt) })),
      sesjaOd: iso(s.session.createdAt),
      // ten sam warunek co w API (`require_role`): silny sposób i sesja nie starsza niż 12 h
      silneLogowanie:
        silne((s.session as { amr?: unknown }).amr) &&
        Date.now() - new Date(s.session.createdAt).getTime() <= SILNA_SESJA_MAKS_S * 1000,
      sesje: sesje
        .filter((x) => new Date(x.expiresAt).getTime() > teraz)
        .sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime())
        .map((x) => ({
          id: x.id,
          biezaca: x.id === s.session.id,
          urzadzenie: urzadzenie(x.userAgent),
          ip: x.ipAddress ?? null,
          od: iso(x.createdAt),
          ostatnio: iso(x.updatedAt),
        })),
      totp: Boolean((s.user as { twoFactorEnabled?: boolean | null }).twoFactorEnabled),
      passkeys: klucze.map((k) => ({
        id: k.id,
        nazwa: k.name || "Klucz",
        od: iso(k.createdAt ?? s.user.createdAt),
      })),
    };
  } catch {
    return null; // baza sesji niedostępna: strona jak dla gościa
  }
}
