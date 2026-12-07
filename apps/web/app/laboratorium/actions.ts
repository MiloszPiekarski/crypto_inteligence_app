"use server";
import { MAKS_ZDANIA } from "@/lib/ai";
import { type Blad, opiszStrategie, uruchomBacktest } from "@/lib/api";
import { type BledyPol, type Pola, sprawdz } from "@/lib/laboratorium";
import { adresKlienta, daneDlaApi } from "@/lib/sesja";
import type { Backtest, BacktestRequest, StrategyDraftAnswer } from "@/lib/typy";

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
  const sprawdzone = sprawdz(pola, new Date());
  if (!sprawdzone.ok) return { rodzaj: "bledy", bledy: sprawdzone.bledy };
  const wynik = await uruchomBacktest(sprawdzone.zadanie, await adresKlienta());
  return wynik.ok ? { rodzaj: "wynik", wynik: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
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
    return {
      rodzaj: "zdanie",
      tekst:
        zdanie === ""
          ? "Pole opisu jest puste (przykład: „EMA 20 i 50 na ETH przez ostatni rok”)."
          : `Opis może mieć najwyżej ${MAKS_ZDANIA} znaków.`,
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
      blad: { status: 400, title: "Niepoprawna konfiguracja", detail: null },
    };
  }
  const wynik = await uruchomBacktest(zadanie, await adresKlienta());
  return wynik.ok ? { rodzaj: "wynik", wynik: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
}
