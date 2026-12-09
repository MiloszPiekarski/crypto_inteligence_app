"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { UUID } from "@/lib/adresy";
import { pobierzObserwowane, ustawObserwowane } from "@/lib/api";
import { daneDlaApi } from "@/lib/sesja";

/** Najwięcej obserwowanych aktywów na koncie (API: `MAX_WATCHLIST`). */
const MAKS_OBSERWOWANYCH = 20;

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });

/** Dodanie albo usunięcie aktywa z obserwowanych (audyt końcowy, F1). API zastępuje całą
 * listę, więc akcja czyta bieżącą, zmienia jedno aktywo i zapisuje; aktywo spoza bazy API
 * odrzuca (422). Lista jest w „Moje konto” → „Dane”. */
export async function przelaczObserwowane(
  _p: StanFormularza,
  dane: FormData,
): Promise<StanFormularza> {
  const id = dane.get("aktywo");
  if (typeof id !== "string" || !UUID.test(id)) return blad("Nieznane aktywo.");
  const konto = await daneDlaApi();
  if (!konto) return blad("Sesja wygasła; obserwowanie działa po zalogowaniu.");
  const teraz = await pobierzObserwowane(konto);
  if (!teraz.ok) return blad(teraz.blad.detail ?? teraz.blad.title);
  const lista = teraz.data.assets;
  const bylo = lista.includes(id);
  const nowa = bylo ? lista.filter((x) => x !== id) : [...lista, id];
  if (nowa.length > MAKS_OBSERWOWANYCH) {
    return blad(
      `Lista ma już ${MAKS_OBSERWOWANYCH} aktywów (najwięcej); miejsce zwalnia usunięcie innego aktywa.`,
    );
  }
  const zapis = await ustawObserwowane(nowa, konto);
  if (!zapis.ok) return blad(zapis.blad.detail ?? zapis.blad.title);
  revalidatePath(`/aktywa/${id}`);
  revalidatePath("/konto");
  return {
    rodzaj: "ok",
    tekst: bylo
      ? "Usunięte z obserwowanych."
      : "Dodane do obserwowanych; lista jest w „Moje konto” → „Dane”.",
  };
}
