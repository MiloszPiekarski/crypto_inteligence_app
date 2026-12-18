import { NextResponse } from "next/server";
import { pobierzKonto, pobierzObserwowane, pobierzStrategie, pobierzZgody } from "@/lib/api";
import { auth, DOSTAWCA } from "@/lib/auth";
import { pobierzKontoPanelu, urzadzenie } from "@/lib/konto";
import { daneDlaApi } from "@/lib/sesja";

// Kopia danych konta („Moje konto” → Dane, ADR-0004 „Zmiany” 08.12.2026): profil, sposoby
// logowania i sesje z Better Auth (bez tokenów sesji i tokenów Google) oraz dane z API (profil,
// obserwowane, strategie, zgody). Tylko dla zalogowanego; odpowiedź bez zapisu w pamięci
// podręcznej.
// Od audytu końcowego (K5) także zdjęcie profilu z Google, identyfikator konta Google i pełny
// nagłówek User-Agent sesji: tylko tu, nie w danych strony „Moje konto”.
export const dynamic = "force-dynamic";

const NAGLOWKI = { "cache-control": "no-store", "x-content-type-options": "nosniff" };

export async function GET(): Promise<Response> {
  const konto = await pobierzKontoPanelu();
  const api = konto ? await daneDlaApi() : null;
  if (!konto || !api) {
    return NextResponse.json({ title: "Wymagane zalogowanie" }, { status: 401, headers: NAGLOWKI });
  }
  const ctx = await auth().$context;
  let baza: [
    Awaited<ReturnType<typeof ctx.internalAdapter.findUserById>>,
    Awaited<ReturnType<typeof ctx.internalAdapter.findAccounts>>,
    Awaited<ReturnType<typeof ctx.internalAdapter.listSessions>>,
  ];
  try {
    // wszystkie sesje konta, także wygasłe, które jeszcze leżą w bazie (recenzja K5, R1)
    baza = await Promise.all([
      ctx.internalAdapter.findUserById(konto.id),
      ctx.internalAdapter.findAccounts(konto.id),
      ctx.internalAdapter.listSessions(konto.id, { onlyActiveSessions: false }),
    ]);
  } catch {
    // awaria bazy w trakcie odczytu; baza niedostępna już przy sprawdzeniu sesji daje wyżej
    // 401 (`pobierzKontoPanelu` nie odróżnia jej od braku sesji)
    return NextResponse.json(
      { title: "Kopia danych chwilowo niedostępna", detail: "Baza kont nie odpowiada." },
      { status: 503, headers: NAGLOWKI },
    );
  }
  const [uzytkownik, konta, sesje] = baza;
  const [profil, obserwowane, strategie, zgody] = await Promise.all([
    pobierzKonto(api),
    pobierzObserwowane(api),
    pobierzStrategie(api),
    pobierzZgody(api),
  ]);
  const teraz = Date.now();
  const iso = (d: Date | string) => new Date(d).toISOString();
  const wynik = (w: { ok: true; data: unknown } | { ok: false; blad: { title: string } }) =>
    w.ok ? w.data : { blad: w.blad.title };
  const dane = {
    wygenerowano: new Date().toISOString(),
    konto: {
      nazwa: konto.nazwa,
      email: konto.email,
      email_potwierdzony: konto.potwierdzony,
      utworzone: konto.od,
      zdjecie: uzytkownik?.image ?? null,
      logowanie: {
        haslo: konto.haslo,
        google: konto.google,
        konta_google: konta
          .filter((k) => k.providerId === DOSTAWCA)
          .map((k) => ({
            identyfikator_google: k.accountId,
            polaczone: iso(k.createdAt),
          })),
      },
      // najpierw ostatnio używana (jak lista sesji w „Moje konto”)
      sesje: sesje
        .toSorted((a, b) => +new Date(b.updatedAt) - +new Date(a.updatedAt))
        .map((s) => ({
          urzadzenie: urzadzenie(s.userAgent),
          przegladarka: s.userAgent ?? null,
          adres: s.ipAddress ?? null,
          zalogowano: iso(s.createdAt),
          ostatnio_aktywna: iso(s.updatedAt),
          wygasa: iso(s.expiresAt),
          wygasla: new Date(s.expiresAt).getTime() <= teraz,
          biezaca: konto.sesje.some((x) => x.biezaca && x.id === s.id),
        })),
    },
    profil: wynik(profil),
    obserwowane: wynik(obserwowane),
    strategie: wynik(strategie),
    // pełny E6: zgody z wersją tekstu i chwilą odpowiedzi
    zgody: wynik(zgody),
  };
  return new NextResponse(`${JSON.stringify(dane, null, 2)}\n`, {
    headers: {
      ...NAGLOWKI,
      "content-type": "application/json; charset=utf-8",
      "content-disposition": 'attachment; filename="goatcash-konto.json"',
    },
  });
}
