import "server-only";
import { headers } from "next/headers";
import { auth, logowanieDostepne, NAGLOWEK_IP } from "@/lib/auth";

/** Zalogowany użytkownik do pokazania w panelu (z sesji Better Auth; bez tokenów). */
export type Uzytkownik = { nazwa: string; email: string };

// Nagłówek z adresem klienta od Caddy (`NAGLOWEK_IP`); panel przekazuje go do API przy
// wywołaniach z serwera (limit per IP, G6p2).

/** Adres klienta od Caddy (bez sesji: backtest ma limit per IP także dla gości). */
export async function adresKlienta(): Promise<string | null> {
  return (await headers()).get(NAGLOWEK_IP);
}

export async function pobierzUzytkownika(): Promise<Uzytkownik | null> {
  if (!logowanieDostepne()) return null;
  try {
    const sesja = await auth().api.getSession({ headers: await headers() });
    if (!sesja) return null;
    return { nazwa: sesja.user.name, email: sesja.user.email };
  } catch {
    return null; // baza sesji niedostępna: panel działa jak dla gościa
  }
}

/** Dane do wywołania API w imieniu zalogowanego: JWT (15 min) i adres klienta; null bez sesji. */
export async function daneDlaApi(): Promise<{ token: string; ip: string | null } | null> {
  if (!logowanieDostepne()) return null;
  try {
    const naglowki = await headers();
    const { token } = await auth().api.getToken({ headers: naglowki });
    return token ? { token, ip: naglowki.get(NAGLOWEK_IP) } : null;
  } catch {
    return null;
  }
}
