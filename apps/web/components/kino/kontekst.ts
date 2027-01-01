"use client";
/**
 * Kontekst sceny kinowej: strona (zakładka) zgłasza scenie, czym jest i jakie dane niesie
 * ruch (`MiejsceSceny`), a scena (`Scena`, w głównym układzie) prowadzi przejście
 * cząstkowe między zakładkami.
 */
import { createContext, type RefObject, useContext } from "react";
import type { Miejsce } from "@/lib/kino/trasy";
import type { Napisy } from "@/lib/napisy";
import type { Quantiles } from "@/lib/typy";

export type Zakladka = Exclude<Miejsce, "intro">;

/** Dane, które niesie ruch sceny; wszystkie z API, przekazane przez stronę. */
export type DaneSceny = {
  ryzyko: "niskie" | "podwyższone" | "wysokie" | null;
  stozek: { zamkniecia: number[]; zamkniecie: number; q: Quantiles } | null;
  czasDanych: string | null;
  /** Stół reliefowy: teren z historii ceny i trasa strategii (krzywa kapitału), w tej samej
   * skali; przed testem sam teren (zamknięcia dzienne). */
  relief?: { teren: number[]; trasa: number[] | null } | null;
  /** Stacja kalibracji: przewagi Briera agentów nad częstością z historii (kolejność torów
   * w wyścigu) i zakres toru. */
  wyscig?: { przewagi: (number | null)[]; zakres: number } | null;
  /** Grań rynku w Panoramie: zmiany 24 h par w kolejności słupów (`kolejnoscGrani`). */
  gran?: { zmiany: number[] } | null;
};

export type Rejestracja = {
  /** Ścieżka strony: zmiana ścieżki = przejście; te same ścieżki z nowymi danymi = cicha
   * przebudowa (np. inny interwał wykresu). */
  klucz: string;
  miejsce: Zakladka;
  dane: DaneSceny;
  /** Podpis zakładki w nawigacji (np. symbol aktywa w Obserwatorium). */
  podpis?: string;
  /** Nowe dane tej samej zakładki: „cicha” przebudowa (domyślnie) albo „lot” (cząstki
   * przelatują ze starego kształtu w nowy, np. wynik testu na Stole reliefowym). */
  przebudowa?: "cicha" | "lot";
  /** Strona startowa wita intro z kozą (tylko przy pierwszym wejściu do sceny). */
  intro: boolean;
};

export type KontekstSceny = {
  rejestruj: (r: Rejestracja) => void;
  pomin: () => void;
  /** Intro już się odbyło albo nie było potrzebne: kolejne wejścia na stronę startową bez intro. */
  poIntro: boolean;
  webgl: boolean | null;
  intro: RefObject<HTMLDivElement | null>;
  napis: RefObject<HTMLDivElement | null>;
  /** Napisy stanów (ponowienie, błąd widoku) w języku interfejsu dla komponentów klienckich
   * spoza komponentów stron (`PonowProbe`, `app/error.tsx`; E12, EN część 4). */
  stany: Napisy["stany"];
};

export const Kontekst = createContext<KontekstSceny | null>(null);

export function useScena(): KontekstSceny {
  const k = useContext(Kontekst);
  if (!k) throw new Error("MiejsceSceny poza Sceną (app/layout.tsx)");
  return k;
}
