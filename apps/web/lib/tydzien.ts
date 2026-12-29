import { chwila, nazwaStrategii, para } from "@/lib/biurko";
import { koniecTransakcji } from "@/lib/dziennik";
import { data, liczba } from "@/lib/format";
import type { BrainWeek } from "@/lib/typy";

// Raport tygodnia Mózgu AI (E21b, BA8, część 5). Zdania i liczby podaje API; tu tylko adres strony,
// nazwy i zapis.

export const NAJDALEJ = 520; // tyle tygodni wstecz przyjmuje API

/** Ile tygodni wstecz z adresu strony; `null` = raport zamknięty, więc nie pytamy API. */
export function odczytajTydzien(w: string | string[] | undefined): number | null {
  const jeden = (Array.isArray(w) ? w[0] : w)?.trim() ?? "";
  if (!/^\d{1,3}$/.test(jeden)) return null;
  const n = Number.parseInt(jeden, 10);
  return n <= NAJDALEJ ? n : null;
}

export const adresTygodnia = (wstecz: number): string => `/mozg?tydzien=${wstecz}#biurko-tydzien`;

/** „21.12.2026 – 27.12.2026 (UTC)”: tydzień liczy się w UTC, jak dzień strażnika ryzyka. */
export const zakresTygodnia = (t: Pick<BrainWeek, "from_ms" | "to_ms">): string =>
  `${data(chwila(t.from_ms))} – ${data(chwila(t.to_ms - 1))} (UTC)`;

const CZYNNOSCI: Record<BrainWeek["owner"][number]["kind"], string> = {
  stop: "zatrzymania",
  restart: "wznowienia",
  limit: "zmiany limitów",
  reduce_risk: "zmniejszenia ryzyka",
  cash: "zmiany kapitału",
};

/** Co w tym tygodniu zrobił właściciel; `null` = nic. */
export function opisWlasciciela(o: BrainWeek["owner"]): string | null {
  if (o.length === 0) return null;
  return `Twoje polecenia: ${o.map((x) => `${CZYNNOSCI[x.kind]} ${liczba(x.count, 0)}`).join(", ")}.`;
}

export function opisTransakcji(t: NonNullable<BrainWeek["best"]>): string {
  const strona = t.direction === "long" ? "na wzrost" : "na spadek";
  return `${para(t.symbol)} ${strona}, ${nazwaStrategii(t.family)} (koniec: ${koniecTransakcji(t.end)})`;
}
