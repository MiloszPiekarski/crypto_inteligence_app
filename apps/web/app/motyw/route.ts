import { type NextRequest, NextResponse } from "next/server";
import { adresPowrotu, CIASTECZKO_MOTYWU, motywZCiasteczka, WAZNOSC_MOTYWU_S } from "@/lib/motyw";

// Zmiana trybu kolorów (E12-6): zwykły formularz POST z przełącznika w nagłówku sceny (bez
// JavaScriptu w przeglądarce, budżet JS G12p3). Zapisuje ciasteczko `motyw` i wraca 303 na tę
// samą stronę (Referer tego samego hosta), która renderuje się od razu w nowym trybie.
// Formularz z obcej strony nie zmieni trybu (Sec-Fetch-Site / Origin), choć zmiana i tak
// dotyczy tylko wyglądu.
export async function POST(request: NextRequest) {
  const host = request.headers.get("host");
  const zrodlo = request.headers.get("sec-fetch-site");
  const origin = request.headers.get("origin");
  if (
    (zrodlo !== null && zrodlo !== "same-origin" && zrodlo !== "none") ||
    (origin !== null && hostZAdresu(origin) !== host)
  ) {
    return new NextResponse(null, { status: 403 });
  }
  const dane = await request.formData().catch(() => null);
  const motyw = motywZCiasteczka(String(dane?.get("motyw") ?? ""));
  const odpowiedz = new NextResponse(null, {
    status: 303,
    headers: { Location: adresPowrotu(request.headers.get("referer"), host) },
  });
  odpowiedz.cookies.set(CIASTECZKO_MOTYWU, motyw, {
    path: "/",
    maxAge: WAZNOSC_MOTYWU_S,
    sameSite: "lax",
    httpOnly: true,
    // za Caddy połączenie do Next.js jest zwykłym HTTP; HTTPS widać w X-Forwarded-Proto
    secure:
      request.nextUrl.protocol === "https:" || request.headers.get("x-forwarded-proto") === "https",
  });
  return odpowiedz;
}

function hostZAdresu(adres: string): string | null {
  try {
    return new URL(adres).host;
  } catch {
    return null;
  }
}
