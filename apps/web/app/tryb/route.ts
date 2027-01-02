import { type NextRequest, NextResponse } from "next/server";
import { adresPowrotu } from "@/lib/motyw";
import { CIASTECZKO_TRYBU, KOTWICA_TRYBU, trybZCiasteczka, WAZNOSC_TRYBU_S } from "@/lib/tryb";

// Zmiana trybu panelu (E12-2, persona quant): zwykły formularz POST z panelu „Surowe liczby”
// na stronie aktywa (bez JavaScriptu w przeglądarce, budżet JS G12p3). Ten sam wzór co
// `/motyw`: zapisuje ciasteczko `tryb` i wraca 303 na tę samą stronę (Referer tego samego
// hosta, `adresPowrotu` z lib/motyw.ts), z dopisaną stałą kotwicą panelu, żeby strona otworzyła
// się przy przełączniku, a nie na górze. Formularz z obcej strony nie zmieni trybu
// (Sec-Fetch-Site / Origin), choć zmiana i tak dotyczy tylko widoku publicznych danych.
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
  const tryb = trybZCiasteczka(String(dane?.get("tryb") ?? ""));
  const odpowiedz = new NextResponse(null, {
    status: 303,
    headers: {
      Location: `${adresPowrotu(request.headers.get("referer"), host)}#${KOTWICA_TRYBU}`,
    },
  });
  odpowiedz.cookies.set(CIASTECZKO_TRYBU, tryb, {
    path: "/",
    maxAge: WAZNOSC_TRYBU_S,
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
