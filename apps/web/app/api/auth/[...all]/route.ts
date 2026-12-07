import { NextResponse } from "next/server";
import { auth, logowanieDostepne, TRASY_HTTP } from "@/lib/auth";

// Trasy Better Auth przez HTTP: tylko powrót od Google i JWKS dla API (`TRASY_HTTP`, recenzja
// logowania panelu F1). Logowanie, wylogowanie, sesja i token idą przez `auth.api` w akcjach
// serwera, więc przeglądarka nie dostaje JWT ani tokenów Google. Bez konfiguracji logowania
// (brak klienta Google albo sekretu) każda trasa daje 404.
export const dynamic = "force-dynamic";

const BRAK = () => NextResponse.json({ title: "Nie znaleziono" }, { status: 404 });

export async function GET(request: Request): Promise<Response> {
  if (!logowanieDostepne()) {
    return NextResponse.json({ title: "Logowanie wyłączone" }, { status: 404 });
  }
  if (!TRASY_HTTP.has(new URL(request.url).pathname)) return BRAK();
  return auth().handler(request);
}

// Żadna dozwolona trasa nie przyjmuje POST (Google wraca GET-em z kodem w zapytaniu).
export async function POST(): Promise<Response> {
  return BRAK();
}
