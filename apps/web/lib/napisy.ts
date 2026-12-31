import { WERDYKT } from "@/lib/etykiety";
import type { Direction, DqStatus, RiskLevel } from "@/lib/typy";
import type pl from "@/messages/pl.json";

/** Napisy ramy sceny dla komponentów klienckich (E12-5). Tłumaczy serwer (`next-intl`
 * w układzie), a klient dostaje gotowe teksty we właściwościach: bez runtime'u next-intl
 * i parsera ICU w przeglądarce (+41 KB JS ponad budżet G12p3). Kształt = słownik polski. */
export type Napisy = Pick<typeof pl, "rama" | "animacje" | "jezyk" | "porada">;

/** Wstawia wartości w miejsca `{nazwa}` (słowniki ramy nie używają liczby mnogiej ani wyboru;
 * pilnuje tego lib/jezyk.test.ts). */
export function wstaw(szablon: string, wartosci: Record<string, string>): string {
  return szablon.replace(/\{(\w+)\}/g, (calosc, klucz: string) => wartosci[klucz] ?? calosc);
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
