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
