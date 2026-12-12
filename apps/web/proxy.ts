import { type NextRequest, NextResponse } from "next/server";
import { BEZ_TRASY, zlyAdresAktywa } from "@/lib/adresy";
import { contentSecurityPolicy } from "@/lib/csp";
import { atrapaOidc, GOOGLE_LOGOWANIE } from "@/lib/oidc";

const atrapa = atrapaOidc();
const FORMULARZE = atrapa ? [GOOGLE_LOGOWANIE, atrapa] : [GOOGLE_LOGOWANIE];

// Nagłówek CSP z jednorazowym nonce na każde żądanie strony (Next.js: plik `proxy.ts`).
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = contentSecurityPolicy(nonce, process.env.NODE_ENV !== "production", FORMULARZE);
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", csp);
  // `/aktywa/abc`: 404 z kodem 404 przed strumieniowaniem strony (drugi audyt E12b, U14);
  // strona aktywa z UUID, którego nie ma w API, nadal daje 200 z `noindex` (D12)
  const response = zlyAdresAktywa(request.nextUrl.pathname)
    ? NextResponse.rewrite(new URL(BEZ_TRASY, request.url), { request: { headers } })
    : NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", csp);
  response.headers.set("X-Content-Type-Options", "nosniff");
  response.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  response.headers.set("X-Frame-Options", "DENY");
  response.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
  // izolacja od innych źródeł: okno i zasoby panelu tylko dla app.goatcash.app
  // (drugi audyt E12b, U7; dla plików statycznych te same nagłówki dokłada Caddy)
  response.headers.set("Cross-Origin-Opener-Policy", "same-origin");
  response.headers.set("Cross-Origin-Resource-Policy", "same-origin");
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!_next/static|favicon.ico|logo.png|logo-maly.png).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
