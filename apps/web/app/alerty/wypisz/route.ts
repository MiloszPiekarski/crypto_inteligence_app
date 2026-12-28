import type { NextRequest } from "next/server";
import { tokenWypisania } from "@/lib/alerty";

/** Link wypisania z e-maili `/alerty/wypisz?token=…` (U5 z recenzji PR 2 rozmowy 08): strona
 * wypisania jest panelem zakładki Alerty (`/alerty?wypisz=…`), bo każda strona panelu jest
 * zakładką sceny (spojnosc.md, zasada 1). Przekierowanie niczego nie zmienia (skanery linków
 * w poczcie otwierają adresy); wypisuje dopiero przycisk na stronie. Adres względny w
 * `Location`: za Caddy adres żądania w procesie panelu nie jest adresem publicznym. */
export function GET(request: NextRequest) {
  const token = tokenWypisania(request.nextUrl.searchParams.get("token") ?? undefined) ?? "";
  return new Response(null, {
    status: 303,
    headers: {
      Location: `/alerty?wypisz=${encodeURIComponent(token)}`,
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
    },
  });
}
