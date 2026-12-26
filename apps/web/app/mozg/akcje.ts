"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { wyslijProsbeApi } from "@/lib/api";
import { komunikatProsby, rodzajProsby } from "@/lib/biurko";
import { daneDlaApi } from "@/lib/sesja";

/** Prośba administratora do Mózgu AI (E21b, BA8). Rolę i silne logowanie sprawdza API;
 * „zapisana” to nie „wykonana”: wykonanie widać na ekranie po odczycie z dziennika. */
export async function wyslijProsbe(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const rodzaj = rodzajProsby(dane.get("rodzaj"));
  if (!rodzaj) return { rodzaj: "blad", tekst: "Nieznana prośba; nic nie zostało wysłane." };
  if (rodzaj === "stop_flatten" && dane.get("potwierdzam") !== "tak")
    return { rodzaj: "blad", tekst: "Zamknięcie pozycji wymaga zaznaczenia zgody." };
  const konto = await daneDlaApi();
  if (!konto)
    return {
      rodzaj: "blad",
      tekst: "Sesja wygasła; prośba nie została zapisana. Zaloguj się ponownie.",
    };
  const wynik = await wyslijProsbeApi(rodzaj, konto);
  revalidatePath("/mozg");
  if (!wynik.ok) return { rodzaj: "blad", tekst: komunikatProsby(wynik.blad) };
  return {
    rodzaj: "ok",
    tekst: "Prośba wysłana. Mózg sprawdza prośby co 3 sekundy; wykonanie pokaże lista próśb.",
  };
}
