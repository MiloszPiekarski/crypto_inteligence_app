"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { UUID } from "@/lib/adresy";
import {
  adresPush,
  komunikatAlertow,
  komunikatWypisania,
  regulaZFormularza,
  tokenWypisania,
  ustawieniaZFormularza,
} from "@/lib/alerty";
import {
  type Blad,
  dodajKanalAlertow,
  dodajReguleAlertu,
  kodTelegramuApi,
  oznaczAlertyApi,
  pobierzAktywa,
  pobierzUstawieniaAlertow,
  usunKanalAlertow,
  usunReguleAlertu,
  wlaczKanalAlertow,
  wypiszApi,
  zapiszUstawieniaAlertow,
  zmienReguleAlertu,
} from "@/lib/api";
import { czas } from "@/lib/format";
import { strefyCzasowe } from "@/lib/profil";
import { adresKlienta, daneDlaApi } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";

/** Akcje widoku „Alerty” (E13, rozmowa 08). Wszystko przez API z tokenem zalogowanego
 * (identyfikator użytkownika tylko z tokena; cudza reguła albo kanał: 404 w API); wypisanie
 * z e-maili bez logowania, tokenem z linku. Limity zapisów liczy API. */

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });
const ok = (tekst: string): StanFormularza => ({ rodzaj: "ok", tekst });
const BEZ_SESJI = blad("Sesja wygasła; po ponownym zalogowaniu zmiana będzie możliwa.");

const pole = (dane: FormData, nazwa: string, maks = 64): string | null => {
  const w = dane.get(nazwa);
  return typeof w === "string" ? w.slice(0, maks) : null;
};

async function poZmianie<T>(
  wynik: { ok: true; data?: T } | { ok: false; blad: Blad },
  tekst: string,
): Promise<StanFormularza> {
  if (!wynik.ok) {
    if (wynik.blad.status === 404) revalidatePath("/alerty");
    return blad(komunikatAlertow(wynik.blad));
  }
  revalidatePath("/alerty");
  return ok(tekst);
}

const idZFormularza = (dane: FormData): string | null => {
  const id = pole(dane, "id", 40);
  return id && UUID.test(id) ? id : null;
};

export async function dodajRegule(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const aktywa = await pobierzAktywa();
  const symbole = new Set(aktywa.ok ? aktywa.data.items.map((a) => a.symbol) : []);
  const odczyt = regulaZFormularza(
    {
      typ: pole(dane, "typ"),
      aktywo: pole(dane, "aktywo"),
      kierunek: pole(dane, "kierunek"),
      prog: pole(dane, "prog"),
      rezim: pole(dane, "rezim"),
      niezgoda: pole(dane, "niezgoda"),
      waga: pole(dane, "waga"),
      odchylenie: pole(dane, "odchylenie"),
      wyciszenie: pole(dane, "wyciszenie"),
    },
    symbole,
  );
  if (!odczyt.ok) return blad(odczyt.blad);
  return poZmianie(await dodajReguleAlertu(odczyt.body, konto), "Alert dodany.");
}

export async function przelaczRegule(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = idZFormularza(dane);
  const aktywna = pole(dane, "aktywna");
  if (!id || (aktywna !== "tak" && aktywna !== "nie")) return blad("Nieznany alert.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianie(
    await zmienReguleAlertu(id, { active: aktywna === "tak" }, konto),
    aktywna === "tak" ? "Alert włączony." : "Alert wyłączony.",
  );
}

export async function usunRegule(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = idZFormularza(dane);
  if (!id) return blad("Nieznany alert.");
  // potwierdzenie także na serwerze (spojnosc.md, zasada 6; jak usunięcie strategii)
  if (dane.get("potwierdzam") !== "tak")
    return blad("Zaznacz potwierdzenie, że usunięcia alertu nie da się cofnąć.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianie(await usunReguleAlertu(id, konto), "Alert usunięty.");
}

/** Kanał e-mail z adresem konta; ten sam przycisk odświeża kanał po potwierdzeniu adresu
 * (API: upsert po adresie). */
export async function dodajEmail(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const odswiez = pole(dane, "odswiez") === "tak";
  return poZmianie(
    await dodajKanalAlertow({ kind: "email", language: "pl" }, konto),
    odswiez ? "Kanał e-mail odświeżony z adresem konta." : "Kanał e-mail dodany (adres konta).",
  );
}

/** Subskrypcja Web Push z przeglądarki (`PushSubscription.endpoint`). */
export async function dodajPush(endpoint: unknown): Promise<StanFormularza> {
  const adres = adresPush(endpoint);
  if (!adres) return blad("Przeglądarka podała niepoprawny adres subskrypcji.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianie(
    await dodajKanalAlertow({ kind: "web_push", endpoint: adres, language: "pl" }, konto),
    "Powiadomienia w tej przeglądarce włączone.",
  );
}

export async function wlaczKanal(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = idZFormularza(dane);
  if (!id) return blad("Nieznany kanał.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianie(await wlaczKanalAlertow(id, konto), "Kanał włączony ponownie.");
}

export async function usunKanal(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const id = idZFormularza(dane);
  if (!id) return blad("Nieznany kanał.");
  if (dane.get("potwierdzam") !== "tak")
    return blad("Zaznacz potwierdzenie, że usunięcia kanału nie da się cofnąć.");
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  return poZmianie(await usunKanalAlertow(id, konto), "Kanał usunięty.");
}

export type StanKoduTelegramu =
  | StanFormularza
  | { rodzaj: "kod"; kod: string; link: string | null; wazny: string };

export async function kodTelegramu(
  _p: StanKoduTelegramu,
  _dane: FormData,
): Promise<StanKoduTelegramu> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const wynik = await kodTelegramuApi(konto);
  if (!wynik.ok) return blad(komunikatAlertow(wynik.blad));
  const strefa = await strefaZadania();
  return {
    rodzaj: "kod",
    kod: wynik.data.code,
    link: wynik.data.link,
    wazny: czas(wynik.data.expires_at, strefa),
  };
}

export async function zapiszUstawienia(
  _p: StanFormularza,
  dane: FormData,
): Promise<StanFormularza> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const obecne = await pobierzUstawieniaAlertow(konto);
  const odczyt = ustawieniaZFormularza(
    {
      strefa: pole(dane, "strefa"),
      ciszaOd: pole(dane, "cisza-od"),
      ciszaDo: pole(dane, "cisza-do"),
      limit: pole(dane, "limit"),
      podsumowanie: pole(dane, "podsumowanie"),
      godzinaPodsumowania: pole(dane, "godzina-podsumowania"),
    },
    new Set(strefyCzasowe(obecne.ok ? obecne.data.timezone : undefined)),
  );
  if (!odczyt.ok) return blad(odczyt.blad);
  return poZmianie(await zapiszUstawieniaAlertow(odczyt.body, konto), "Ustawienia zapisane.");
}

export async function oznaczWszystkie(
  _p: StanFormularza,
  _dane: FormData,
): Promise<StanFormularza> {
  const konto = await daneDlaApi();
  if (!konto) return BEZ_SESJI;
  const wynik = await oznaczAlertyApi(konto);
  if (!wynik.ok) return blad(komunikatAlertow(wynik.blad));
  revalidatePath("/alerty");
  return ok(
    wynik.data.updated === 0
      ? "Nie było nieprzeczytanych alertów."
      : `Oznaczono jako przeczytane: ${wynik.data.updated}.`,
  );
}

/** Wypisanie z alertów e-mail linkiem z wiadomości (bez logowania; U5 z recenzji PR 2). */
export async function wypisz(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const token = tokenWypisania(pole(dane, "token", 201) ?? undefined);
  if (!token) return blad("Niepoprawny link wypisania.");
  const wynik = await wypiszApi(token, await adresKlienta());
  if (!wynik.ok) return blad(komunikatWypisania(wynik.blad));
  // bez odświeżenia strony: wynik zostaje przy przycisku (po ponownym wejściu panel mówi,
  // że adres jest już wypisany)
  return ok("Wypisano: alerty nie będą już wysyłane na ten adres e-mail.");
}
