"use server";
import { type Blad, uruchomBacktest } from "@/lib/api";
import { type BledyPol, type Pola, sprawdz } from "@/lib/laboratorium";
import type { Backtest } from "@/lib/typy";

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
  const wynik = await uruchomBacktest(sprawdzone.zadanie);
  return wynik.ok ? { rodzaj: "wynik", wynik: wynik.data } : { rodzaj: "blad", blad: wynik.blad };
}
