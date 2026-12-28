"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { UUID } from "@/lib/adresy";
import { type Blad, pobierzKontoPapierowe, usunStrategieApi } from "@/lib/api";
import { daneDlaApi } from "@/lib/sesja";
import type { PaperAccount } from "@/lib/typy";

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });

/** Usunięcie jednej zapisanej strategii z „Moje konto” → „Dane” (audyt końcowy rozszerzenia
 * 12.12.2026, macierz kont, poz. 35): polityka prywatności obiecuje, że użytkownik usuwa
 * zapisane strategie sam, a panel dotąd tylko je wyświetlał. Limit prób liczy API
 * (`WRITE_LIMIT`), strategia innego konta daje 404 jak nieistniejąca. */
export async function usunStrategie(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = dane.get("strategia");
  if (typeof id !== "string" || !UUID.test(id)) return blad("Nieznana strategia.");
  // potwierdzenie także na serwerze: `required` w przeglądarce bez JS albo po zmianie
  // formularza nie działa (spojnosc.md, zasada 6: czynność nieodwracalna z potwierdzeniem)
  if (dane.get("potwierdzam") !== "tak") {
    return blad("Zaznacz potwierdzenie, że usunięcia strategii nie da się cofnąć.");
  }
  const konto = await daneDlaApi();
  if (!konto) return blad("Sesja wygasła; usunięcie strategii działa po zalogowaniu.");
  const wynik = await usunStrategieApi(id, konto);
  if (!wynik.ok) {
    return blad(
      wynik.blad.status === 404
        ? "Tej strategii już nie ma na koncie."
        : (wynik.blad.detail ?? wynik.blad.title),
    );
  }
  revalidatePath("/konto");
  return { rodzaj: "ok", tekst: "Strategia usunięta." };
}

export type StanKontaPapierowego =
  | { rodzaj: "pusty" }
  | { rodzaj: "blad"; blad: Blad }
  | { rodzaj: "konto"; konto: PaperAccount };

/** Stan konta papierowego na żądanie: API odtwarza je backtestem, więc nie liczymy wszystkich
 * kont przy każdym wejściu na stronę. */
export async function stanKontaPapierowego(
  _p: StanKontaPapierowego,
  dane: FormData,
): Promise<StanKontaPapierowego> {
  const id = dane.get("strategia");
  if (typeof id !== "string" || !UUID.test(id)) {
    return { rodzaj: "blad", blad: { status: 422, title: "Nieznana strategia", detail: null } };
  }
  const konto = await daneDlaApi();
  if (!konto) {
    const detail = "Stan konta pojawi się po ponownym zalogowaniu.";
    return { rodzaj: "blad", blad: { status: 401, title: "Sesja wygasła", detail } };
  }
  const wynik = await pobierzKontoPapierowe(id, konto);
  return wynik.ok ? { rodzaj: "konto", konto: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
}
