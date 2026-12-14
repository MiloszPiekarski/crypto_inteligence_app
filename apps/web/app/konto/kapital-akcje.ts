"use server";
import { cookies } from "next/headers";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { cenaZLiczby, procent } from "@/lib/format";
import { kapitalZCiasteczka, RYZYKO_MAX } from "@/lib/sygnaly";

const ROK_S = 365 * 24 * 3600;

/** Kapitał i ryzyko na transakcję (E19b, S3) w ciasteczku `gc_kapital` przeglądarki: bez
 * konta i bez zapisu na serwerze; plan transakcji liczy z nich ilość waluty. */
export async function ustawKapital(_: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const kapital = Number(
    String(dane.get("kapital") ?? "")
      .replace(/\s/g, "")
      .replace(",", "."),
  );
  const ryzykoProc = Number(String(dane.get("ryzyko") ?? "").replace(",", "."));
  const wartosc = `${kapital}:${ryzykoProc / 100}`;
  const k = kapitalZCiasteczka(wartosc);
  if (!k) {
    return {
      rodzaj: "blad",
      tekst: `Kapitał musi być liczbą większą od 0, a ryzyko od 0 do ${procent(RYZYKO_MAX, 0)}.`,
    };
  }
  (await cookies()).set("gc_kapital", wartosc, {
    maxAge: ROK_S,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    httpOnly: true,
    path: "/",
  });
  return {
    rodzaj: "ok",
    tekst: `Zapisano: kapitał ${cenaZLiczby(k.kapital)} USDT, ryzyko ${procent(k.ryzyko)} na transakcję.`,
  };
}
