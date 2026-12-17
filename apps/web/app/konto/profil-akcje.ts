"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { UUID } from "@/lib/adresy";
import {
  pobierzKonto,
  ustawBlokadeApi,
  ustawRoleApi,
  ustawZgodeApi,
  zmienProfilApi,
} from "@/lib/api";
import {
  komunikatAdmina,
  komunikatKonta,
  profilZFormularza,
  rodzajZgody,
  rolaNadawana,
  strefyCzasowe,
  zmianyProfilu,
} from "@/lib/profil";
import { daneDlaApi } from "@/lib/sesja";

/** Akcje profilu, zgód i panelu administratora (pełny E6, rozmowa 02). Wszystko przez API
 * z tokenem zalogowanego; uprawnienia (rola administratora, blokada) sprawdza API przy
 * każdym zapytaniu, limity zapisów też liczy API (`WRITE_LIMIT`). */

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });
const ok = (tekst: string): StanFormularza => ({ rodzaj: "ok", tekst });
const BEZ_SESJI = blad("Sesja wygasła; po ponownym zalogowaniu zmiana będzie możliwa.");

const pole = (dane: FormData, nazwa: string, maks = 128): string | null => {
  const w = dane.get(nazwa);
  return typeof w === "string" ? w.slice(0, maks) : null;
};

export async function zapiszProfil(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const obecny = await pobierzKonto(konto);
  if (!obecny.ok) return blad(komunikatKonta(obecny.blad));
  const odczyt = profilZFormularza(
    {
      nazwa: pole(dane, "nazwa", 200),
      jezyk: pole(dane, "jezyk"),
      strefa: pole(dane, "strefa"),
      ryzyko: pole(dane, "ryzyko"),
    },
    new Set(strefyCzasowe(obecny.data.timezone)),
  );
  if (!odczyt.ok) return blad(odczyt.blad);
  const zmiany = zmianyProfilu(obecny.data, odczyt.profil);
  if (Object.keys(zmiany).length === 0) return ok("Bez zmian: profil jest już taki.");
  const wynik = await zmienProfilApi(zmiany, konto);
  if (!wynik.ok) return blad(komunikatKonta(wynik.blad));
  revalidatePath("/konto");
  return ok("Profil zapisany.");
}

export async function ustawZgode(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const rodzaj = rodzajZgody(dane.get("rodzaj"));
  const wersja = pole(dane, "wersja", 33);
  const udziel = dane.get("udziel");
  if (!rodzaj || !wersja || wersja.length > 32 || (udziel !== "tak" && udziel !== "nie"))
    return blad("Nieznana zgoda.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const wynik = await ustawZgodeApi(rodzaj, { granted: udziel === "tak", version: wersja }, konto);
  if (!wynik.ok) {
    // nowa wersja tekstu: strona pokazuje ją po odświeżeniu
    if (wynik.blad.status === 409) revalidatePath("/konto");
    return blad(komunikatKonta(wynik.blad));
  }
  revalidatePath("/konto");
  return ok(udziel === "tak" ? "Zgoda udzielona." : "Zgoda wycofana.");
}

function kontoZFormularza(dane: FormData): string | null {
  const id = dane.get("uzytkownik");
  return typeof id === "string" && UUID.test(id) ? id : null;
}

async function poZmianieAdmina(
  wynik: Awaited<ReturnType<typeof ustawRoleApi>>,
  tekst: string,
): Promise<StanFormularza> {
  if (!wynik.ok) {
    // konto usunięte albo awansowane równolegle: lista po odświeżeniu pokazuje stan z API
    if (wynik.blad.status === 404 || wynik.blad.status === 409) revalidatePath("/konto");
    return blad(komunikatAdmina(wynik.blad));
  }
  revalidatePath("/konto");
  return ok(tekst);
}

export async function zmienRole(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = kontoZFormularza(dane);
  const rola = rolaNadawana(dane.get("rola"));
  if (!id) return blad("Nieznane konto.");
  if (!rola) return blad("Panel nadaje tylko role użytkownika i testera Pro.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianieAdmina(await ustawRoleApi(id, rola, konto), "Rola zapisana.");
}

export async function zmienBlokade(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = kontoZFormularza(dane);
  const zablokuj = dane.get("zablokuj");
  if (!id) return blad("Nieznane konto.");
  if (zablokuj !== "tak" && zablokuj !== "nie") return blad("Nieznana zmiana blokady.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianieAdmina(
    await ustawBlokadeApi(id, zablokuj === "tak", konto),
    zablokuj === "tak" ? "Konto zablokowane." : "Konto odblokowane.",
  );
}
