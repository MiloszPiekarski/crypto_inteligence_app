"use server";
import { revalidatePath } from "next/cache";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { MAKS_ZDANIA } from "@/lib/ai";
import {
  type Blad,
  opiszStrategie,
  uruchomBacktest,
  wlaczKontoPapierowe,
  zapiszStrategieApi,
} from "@/lib/api";
import { type BledyPol, type Pola, sprawdz } from "@/lib/laboratorium";
import { adresKlienta, daneDlaApi } from "@/lib/sesja";
import { slownik } from "@/lib/slownik";
import type {
  Backtest,
  BacktestRequest,
  SavedStrategyInput,
  StrategyDraftAnswer,
} from "@/lib/typy";

export type StanTestu =
  | { rodzaj: "pusty" }
  | { rodzaj: "bledy"; bledy: BledyPol }
  | { rodzaj: "blad"; blad: Blad }
  | { rodzaj: "wynik"; wynik: Backtest };

const POLA: (keyof Pola)[] = [
  "aktywo",
  "od",
  "do",
  "strategia",
  "emaSzybka",
  "emaWolna",
  "progStart",
  "progKoniec",
  "sl",
  "tp",
  "prowizja",
  "poslizg",
];

export async function uruchomTest(_poprzedni: StanTestu, dane: FormData): Promise<StanTestu> {
  const pola = Object.fromEntries(
    POLA.map((p) => {
      const w = dane.get(p);
      return [p, typeof w === "string" ? w.slice(0, 64) : ""];
    }),
  ) as Pola;
  const { s } = await slownik();
  const sprawdzone = sprawdz(pola, new Date(), s.laboratorium.bledy);
  if (!sprawdzone.ok) return { rodzaj: "bledy", bledy: sprawdzone.bledy };
  const wynik = await uruchomBacktest(sprawdzone.zadanie, await adresKlienta());
  return wynik.ok ? { rodzaj: "wynik", wynik: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
}

const blad = (tekst: string): StanFormularza => ({ rodzaj: "blad", tekst });

/** Komunikaty akcji w języku interfejsu (słownik żądania, E12, EN część 5). */
type Komunikaty = Awaited<ReturnType<typeof slownik>>["s"]["laboratorium"]["akcje"];
const komunikaty = async (): Promise<Komunikaty> => (await slownik()).s.laboratorium.akcje;

/** Nazwa i konfiguracja z formularza pod wynikiem testu albo tekst błędu. */
function nazwaIKonfiguracja(
  dane: FormData,
  k: Komunikaty,
): { nazwa: string; konfiguracja: object } | string {
  const pole = dane.get("nazwa");
  const surowa = dane.get("konfiguracja");
  const nazwa = typeof pole === "string" ? pole.trim() : "";
  const sterujacy = [...nazwa].some((z) => z.charCodeAt(0) < 32 || z.charCodeAt(0) === 127);
  if (nazwa === "" || nazwa.length > 80 || sterujacy) {
    return k.nazwa;
  }
  if (typeof surowa !== "string" || surowa.length > 2000) return k.brakWyniku;
  try {
    const konfiguracja: unknown = JSON.parse(surowa);
    if (typeof konfiguracja === "object" && konfiguracja !== null && !Array.isArray(konfiguracja)) {
      return { nazwa, konfiguracja };
    }
  } catch {
    // nie-JSON: ten sam komunikat co brak wyniku
  }
  return k.brakWyniku;
}

/** Zapis strategii z wyniku testu na koncie (audyt końcowy, F1): nazwa od użytkownika,
 * konfiguracja i koszty z wyniku (`strategy`, `costs`). Kształt i reguły sprawdza API
 * (`POST /v1/me/strategies`, te same co backtest; zła konfiguracja = 422), tu tylko
 * granice wejścia. Lista jest w „Moje konto” → „Dane”. */
export async function zapiszStrategie(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const k = await komunikaty();
  const wejscie = nazwaIKonfiguracja(dane, k);
  if (typeof wejscie === "string") return blad(wejscie);
  const { strategy, costs } = wejscie.konfiguracja as Partial<SavedStrategyInput>;
  if (strategy === undefined || costs === undefined) return blad(k.brakWyniku);
  const konto = await daneDlaApi();
  if (!konto) return blad(k.sesjaZapis);
  const zapis = await zapiszStrategieApi({ name: wejscie.nazwa, strategy, costs }, konto);
  if (!zapis.ok) return blad(zapis.blad.detail ?? zapis.blad.title);
  revalidatePath("/konto");
  return { rodzaj: "ok", tekst: k.zapisano };
}

/** Strategia z wyniku testu na koncie papierowym (Mózg AI BA7). O wstępie decyduje API: jeszcze
 * raz liczy ten sam test, także przy podwojonych kosztach, i odmawia z powodem. */
export async function wlaczNaKoncie(_p: StanFormularza, dane: FormData): Promise<StanFormularza> {
  const k = await komunikaty();
  const wejscie = nazwaIKonfiguracja(dane, k);
  if (typeof wejscie === "string") return blad(wejscie);
  const konto = await daneDlaApi();
  if (!konto) return blad(k.sesjaPapierowe);
  const wynik = await wlaczKontoPapierowe(
    { name: wejscie.nazwa, request: wejscie.konfiguracja as BacktestRequest },
    konto,
  );
  if (!wynik.ok) return blad(wynik.blad.detail ?? wynik.blad.title);
  revalidatePath("/konto");
  return { rodzaj: "ok", tekst: k.wlaczono };
}

/** Generator strategii (ADR-0009 pkt 8, F-20): zdanie → konfiguracja E11 z API (po walidacji
 * schematem i kontrolą liczb ze zdania) → podgląd. Backtest rusza dopiero po potwierdzeniu
 * podglądu przez człowieka (`uruchomSzkic`), tym samym `POST /v1/backtests` co formularz. */
export type StanGeneratora =
  | { rodzaj: "pusty" }
  | { rodzaj: "zdanie"; tekst: string }
  | { rodzaj: "bez-sesji" }
  | { rodzaj: "limit"; blad: Blad }
  | { rodzaj: "blad"; blad: Blad }
  | { rodzaj: "szkic"; zdanie: string; szkic: StrategyDraftAnswer };

export async function opiszSlowami(
  _poprzedni: StanGeneratora,
  dane: FormData,
): Promise<StanGeneratora> {
  const surowe = dane.get("zdanie");
  const zdanie = typeof surowe === "string" ? surowe.trim() : "";
  if (zdanie === "" || zdanie.length > MAKS_ZDANIA) {
    const k = await komunikaty();
    return {
      rodzaj: "zdanie",
      tekst: zdanie === "" ? k.pusteZdanie : k.dlugieZdanie.replace("{maks}", String(MAKS_ZDANIA)),
    };
  }
  const konto = await daneDlaApi();
  if (konto === null) return { rodzaj: "bez-sesji" };
  const wynik = await opiszStrategie(zdanie, konto);
  if (!wynik.ok) {
    if (wynik.blad.status === 401) return { rodzaj: "bez-sesji" };
    return { rodzaj: wynik.blad.status === 429 ? "limit" : "blad", blad: wynik.blad };
  }
  return { rodzaj: "szkic", zdanie, szkic: wynik.data };
}

export type StanSzkicu =
  | { rodzaj: "pusty" }
  | { rodzaj: "blad"; blad: Blad }
  | { rodzaj: "wynik"; wynik: Backtest };

/** Uruchomienie potwierdzonego podglądu. Konfiguracja wraca z przeglądarki, więc przechodzi
 * schemat zapytania backtestu jeszcze raz w API (to samo `POST /v1/backtests`, te same
 * reguły i limity); tu tylko odrzucamy nie-JSON i zbyt duże ciało. */
export async function uruchomSzkic(_poprzedni: StanSzkicu, dane: FormData): Promise<StanSzkicu> {
  const surowe = dane.get("konfiguracja");
  let zadanie: BacktestRequest;
  try {
    if (typeof surowe !== "string" || surowe.length > 2000) throw new Error("rozmiar");
    zadanie = JSON.parse(surowe) as BacktestRequest;
  } catch {
    return {
      rodzaj: "blad",
      blad: { status: 400, title: (await komunikaty()).konfiguracja, detail: null },
    };
  }
  const wynik = await uruchomBacktest(zadanie, await adresKlienta());
  return wynik.ok ? { rodzaj: "wynik", wynik: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
}
