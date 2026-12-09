import { NextResponse } from "next/server";
import { pobierzKonto, pobierzObserwowane, pobierzStrategie } from "@/lib/api";
import { auth, DOSTAWCA } from "@/lib/auth";
import { pobierzKontoPanelu } from "@/lib/konto";
import { daneDlaApi } from "@/lib/sesja";

// Kopia danych konta („Moje konto” → Dane, ADR-0004 „Zmiany” 08.12.2026): profil, sposoby
// logowania i sesje z Better Auth (bez tokenów sesji i tokenów Google) oraz dane z API (profil,
// obserwowane, strategie). Tylko dla zalogowanego; odpowiedź bez zapisu w pamięci podręcznej.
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
  const [profil, obserwowane, strategie, uzytkownik, konta, sesje] = await Promise.all([
    pobierzKonto(api),
    pobierzObserwowane(api),
    pobierzStrategie(api),
    ctx.internalAdapter.findUserById(konto.id),
    ctx.internalAdapter.findAccounts(konto.id),
    ctx.internalAdapter.listSessions(konto.id),
  ]);
  const przegladarka = new Map(sesje.map((s) => [s.id, s.userAgent ?? null]));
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
            polaczone: new Date(k.createdAt).toISOString(),
          })),
      },
      sesje: konto.sesje.map((s) => ({
        urzadzenie: s.urzadzenie,
        przegladarka: przegladarka.get(s.id) ?? null,
        adres: s.ip,
        zalogowano: s.od,
        ostatnio_aktywna: s.ostatnio,
        biezaca: s.biezaca,
      })),
    },
    profil: wynik(profil),
    obserwowane: wynik(obserwowane),
    strategie: wynik(strategie),
  };
  return new NextResponse(`${JSON.stringify(dane, null, 2)}\n`, {
    headers: {
      ...NAGLOWKI,
      "content-type": "application/json; charset=utf-8",
      "content-disposition": 'attachment; filename="goatcash-konto.json"',
    },
  });
}
