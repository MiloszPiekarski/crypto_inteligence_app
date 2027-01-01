import { createElement, Fragment, type ReactNode } from "react";
import { KOLEJNOSC_AGENTOW, WERDYKT } from "@/lib/etykiety";
import type { Direction, DqStatus, RiskLevel } from "@/lib/typy";
import type pl from "@/messages/pl.json";

/** Napisy ramy sceny dla komponentów klienckich (E12-5). Tłumaczy serwer (`next-intl`
 * w układzie), a klient dostaje gotowe teksty we właściwościach: bez runtime'u next-intl
 * i parsera ICU w przeglądarce (+41 KB JS ponad budżet G12p3). Kształt = słownik polski. */
export type Napisy = Pick<typeof pl, "rama" | "animacje" | "jezyk" | "porada" | "stany">;

/** Wstawia wartości w miejsca `{nazwa}` (słowniki ramy nie używają liczby mnogiej ani wyboru;
 * pilnuje tego lib/jezyk.test.ts). */
export function wstaw(szablon: string, wartosci: Record<string, string>): string {
  return szablon.replace(/\{(\w+)\}/g, (calosc, klucz: string) => wartosci[klucz] ?? calosc);
}

/** Nazwa strategii z typu podanego przez API: tylko własne klucze słownika (nie `toString`
 * z prototypu); nieznany typ zostaje nazwą techniczną (uwaga N1 recenzji E12-en-laboratorium). */
export function nazwaStrategiiN(nazwy: Readonly<Record<string, string>>, typ: string): string {
  return Object.hasOwn(nazwy, typ) ? (nazwy[typ] as string) : typ;
}

/** Etykiety nazw technicznych z API (stan rynku, ryzyko, jakość danych, werdykt) w języku
 * interfejsu (E12, EN część 2). Słownik polski = etykiety z lib/etykiety.ts (pilnuje
 * lib/jezyk.test.ts), więc polska strona wygląda tak samo jak przed tłumaczeniem. */
export type NapisyEtykiet = (typeof pl)["etykiety"];

export function rezimN(e: NapisyEtykiet, kod: string | null | undefined): string {
  if (kod == null) return e.brakOceny;
  return kod in e.rezim ? e.rezim[kod as keyof NapisyEtykiet["rezim"]] : wstaw(e.nieznany, { kod });
}

export function ryzykoN(e: NapisyEtykiet, poziom: RiskLevel): string {
  return e.ryzyko[poziom === "podwyższone" ? "podwyzszone" : poziom];
}

export function jakoscDanychN(e: NapisyEtykiet, status: DqStatus | null | undefined): string {
  return status == null ? e.dq.brak : e.dq[status];
}

export function werdyktN(e: NapisyEtykiet, k: Direction | null | undefined): string {
  return k ? `${WERDYKT[k].znak} ${e.werdykt[k]}` : e.werdykt.brak;
}

/** Napisy tabeli „Wszystkie pary” i wykresu zmian na Przeglądzie rynku (komponenty klienckie). */
/** Napisy sali sceny (`Pokoj`) i planu biura w języku interfejsu; nazwy sal w kolejności
 * `pokoje` z lib/kino/pokoje.ts (polski słownik = te nazwy, pilnuje lib/jezyk.test.ts). */
export type NapisySali = Pick<Napisy["rama"], "planBiura" | "doTresci" | "ilustracja" | "sale">;

export type NapisyTabeli = (typeof pl)["tabela"] & { etykiety: NapisyEtykiet };
export type NapisyGrani = (typeof pl)["gran"] & { etykiety: NapisyEtykiet };

/** Jak `wstaw`, ale wartościami mogą być elementy (liczby w `<strong>`, odnośniki): zdanie
 * zostaje jednym tekstem w słowniku, a kod wstawia w nie znaczniki (E12, EN część 3). */
export function wstawElementy(szablon: string, wartosci: Record<string, ReactNode>): ReactNode[] {
  return szablon
    .split(/(\{\w+\})/)
    .filter((c) => c !== "")
    .map((czesc, i) => {
      const k = /^\{(\w+)\}$/.exec(czesc)?.[1];
      const w = k !== undefined && k in wartosci ? wartosci[k] : czesc;
      return createElement(Fragment, { key: i }, w);
    });
}

/** Napisy strony aktywa (komponenty serwerowe i klienckie dostają swoją część). */
export type NapisyAktywa = (typeof pl)["aktywo"];

/** Nazwa agenta w języku interfejsu; nieznany agent jak w lib/etykiety.ts `agent`. */
export function agentN(e: NapisyEtykiet, nazwa: string): string {
  return nazwa in e.agenci
    ? e.agenci[nazwa as keyof NapisyEtykiet["agenci"]].etykieta
    : wstaw(e.agentNieznany, { nazwa });
}

export function opisAgentaN(
  e: NapisyEtykiet,
  nazwa: string,
): { etykieta: string; krotko: string; poLudzku?: string } | undefined {
  return nazwa in e.agenci ? e.agenci[nazwa as keyof NapisyEtykiet["agenci"]] : undefined;
}

/** Napisy wirtualnego biura agentów (komponent kliencki, start i strona aktywa): stanowiska
 * w kolejności `KOLEJNOSC_AGENTOW` z nazwą i opisem po ludzku w języku interfejsu. */
export type NapisyBiura = (typeof pl)["biuro"] & { agenci: { nazwa: string; opis: string }[] };

export function napisyBiura(s: Pick<typeof pl, "biuro" | "etykiety">): NapisyBiura {
  return {
    ...s.biuro,
    agenci: KOLEJNOSC_AGENTOW.map((a) => ({
      nazwa: agentN(s.etykiety, a),
      opis: opisAgentaN(s.etykiety, a)?.poLudzku ?? "",
    })),
  };
}

/** Napisy interaktywnej części Laboratorium (formularz testu, wyniki, stół reliefowy, generator,
 * konto papierowe; E12, EN część 5): komponenty klienckie dostają gotowe teksty od strony.
 * `strategie`: opcje formularza (lib/napisy-laboratorium.ts) z nazwą i opisem. */
type SlownikLaboratorium = (typeof pl)["laboratorium"];
export type NapisyLaboratorium = Pick<
  SlownikLaboratorium,
  "nazwyStrategii" | "formularz" | "wyniki" | "stol" | "papierowe" | "generator" | "przeszlosc"
> & {
  strategie: { id: string; nazwa: string; opis: string }[];
  komunikat: (typeof pl)["aktywo"]["komunikat"];
  ladowanie: string;
};
export type NapisyWynikow = Pick<
  NapisyLaboratorium,
  "nazwyStrategii" | "wyniki" | "przeszlosc" | "komunikat"
>;
