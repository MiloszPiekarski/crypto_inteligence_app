"use server";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { type Blad, usunKontoApi } from "@/lib/api";
import { auth, DOSTAWCA, logowanieDostepne, usunLinkiKonta } from "@/lib/auth";
import { daneDlaApi } from "@/lib/sesja";

const POWROT = { callbackURL: "/konto", errorCallbackURL: "/konto?blad=logowanie" };

/** Logowanie Google: Better Auth zwraca adres dostawcy (stan i PKCE w ciasteczkach), panel
 * przekierowuje przeglądarkę. W testach dostawca `google` to atrapa OIDC (`lib/auth.ts`). */
export async function zaloguj(): Promise<void> {
  if (!logowanieDostepne()) redirect("/konto");
  const naglowki = await headers();
  // atrapa OIDC (testy) jest zarejestrowana pod tą samą nazwą dostawcy co Google
  const odp = await auth().api.signInSocial({
    body: { provider: DOSTAWCA, ...POWROT },
    headers: naglowki,
  });
  redirect("url" in odp && odp.url ? odp.url : "/konto");
}

export async function wyloguj(): Promise<void> {
  if (logowanieDostepne()) {
    try {
      await auth().api.signOut({ headers: await headers() });
    } catch {
      // brak sesji: i tak wracamy do strony konta
    }
  }
  redirect("/konto");
}

export type StanUsuniecia = { rodzaj: "pusty" } | { rodzaj: "blad"; blad: Blad };

const BEZ_POTWIERDZENIA: Blad = {
  status: 400,
  title: "Brak potwierdzenia",
  detail: "Zaznacz potwierdzenie, że usunięcia konta nie da się cofnąć.",
};
const BEZ_SESJI: Blad = {
  status: 401,
  title: "Sesja wygasła",
  detail: "Zaloguj się ponownie, żeby usunąć konto.",
};

// API odmawia usunięcia przy sesji starszej niż doba (`sat`, ADR-0004 „Zmiany”); komunikat
// panelu mówi, co zrobić, bez trybu rozkazującego z odpowiedzi API.
const NIESWIEZA_SESJA: Blad = {
  status: 403,
  title: "Sesja starsza niż doba",
  detail:
    "Usunięcie konta wymaga logowania z ostatnich 24 godzin. Po wylogowaniu i ponownym zalogowaniu usunięcie będzie możliwe; konto zostało bez zmian.",
};

/** Usunięcie konta: API kasuje użytkownika z sesjami i danymi (`DELETE /v1/me`, wymaga
 * świeżej sesji), potem panel czyści ciasteczko sesji. */
export async function usunKonto(_poprzedni: StanUsuniecia, dane: FormData): Promise<StanUsuniecia> {
  if (dane.get("potwierdzam") !== "tak") return { rodzaj: "blad", blad: BEZ_POTWIERDZENIA };
  const naglowki = await headers();
  const sesja = await auth()
    .api.getSession({ headers: naglowki })
    .catch((e: unknown) => {
      // błąd odczytu (np. baza): nic nie usuwamy; w logu tylko rodzaj błędu (recenzja K4, R4)
      console.error("usuniecie-konta: odczyt sesji", e instanceof Error ? e.name : "");
      return null;
    });
  const konto = await daneDlaApi();
  if (!konto || !sesja) return { rodzaj: "blad", blad: BEZ_SESJI };
  const wynik = await usunKontoApi(konto);
  if (!wynik.ok) {
    return { rodzaj: "blad", blad: wynik.blad.status === 403 ? NIESWIEZA_SESJA : wynik.blad };
  }
  try {
    await usunLinkiKonta(await auth().$context, sesja.user.id);
  } catch (e) {
    // konto już usunięte; link nowego hasła bez konta nic nie zmieni (Better Auth szuka
    // użytkownika), a wiersz wygasa po godzinie i znika przy odczycie
    console.error("usuniecie-konta: linki nowego hasla zostaly", e instanceof Error ? e.name : "");
  }
  try {
    await auth().api.signOut({ headers: naglowki });
  } catch {
    // sesji już nie ma (usunięta kaskadowo z kontem)
  }
  redirect("/konto?usuniete=1");
}
