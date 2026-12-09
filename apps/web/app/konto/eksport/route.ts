import { NextResponse } from "next/server";
import { pobierzKonto, pobierzObserwowane, pobierzStrategie } from "@/lib/api";
import { pobierzKontoPanelu } from "@/lib/konto";
import { daneDlaApi } from "@/lib/sesja";

// Kopia danych konta („Moje konto” → Dane, ADR-0004 „Zmiany” 08.12.2026): profil, sposoby
// logowania i sesje z Better Auth (bez tokenów sesji i tokenów Google) oraz dane z API (profil,
// obserwowane, strategie). Tylko dla zalogowanego; odpowiedź bez zapisu w pamięci podręcznej.
export const dynamic = "force-dynamic";

const NAGLOWKI = { "cache-control": "no-store", "x-content-type-options": "nosniff" };

export async function GET(): Promise<Response> {
  const konto = await pobierzKontoPanelu();
  const api = konto ? await daneDlaApi() : null;
  if (!konto || !api) {
    return NextResponse.json({ title: "Wymagane zalogowanie" }, { status: 401, headers: NAGLOWKI });
  }
  const [profil, obserwowane, strategie] = await Promise.all([
    pobierzKonto(api),
    pobierzObserwowane(api),
    pobierzStrategie(api),
  ]);
  const wynik = (w: { ok: true; data: unknown } | { ok: false; blad: { title: string } }) =>
    w.ok ? w.data : { blad: w.blad.title };
  const dane = {
    wygenerowano: new Date().toISOString(),
    konto: {
      nazwa: konto.nazwa,
      email: konto.email,
      email_potwierdzony: konto.potwierdzony,
      utworzone: konto.od,
      logowanie: { haslo: konto.haslo, google: konto.google },
      sesje: konto.sesje.map((s) => ({
        urzadzenie: s.urzadzenie,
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
