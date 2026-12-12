/** Model widoku „Trafność modeli”: wiersze porównania agentów z metryk API. */
import { czyOdniesienie } from "@/lib/etykiety";
import { liczba } from "@/lib/format";
import type { Agent, AgentMetrics, BrierPoint, MetricsBlock } from "@/lib/typy";

export type Zrodlo = "historia" | "zywo";
export const ZRODLA: Record<Zrodlo, string> = {
  historia: "test na historii",
  zywo: "prognozy sprawdzone na żywo",
};

export type WierszMetod = {
  nazwa: string;
  opis: string;
  odniesienie: boolean;
  status: Agent["status"];
  blok: MetricsBlock | null;
  /** liczba rozliczonych prognoz i wymagane minimum, gdy metryk jeszcze nie ma */
  n: number;
  minimum: number;
  /** przewaga nad punktem odniesienia (częstość): (odniesienie − Brier) / odniesienie */
  przewaga: number | null;
};

export function blokZrodla(m: AgentMetrics, zrodlo: Zrodlo): MetricsBlock | null {
  return zrodlo === "historia" ? m.walk_forward : m.live;
}

export function wierszeMetod(
  agenci: Agent[],
  metryki: Record<string, AgentMetrics | undefined>,
  zrodlo: Zrodlo,
): WierszMetod[] {
  return agenci.map((a) => {
    const m = metryki[a.name];
    const surowy = m ? blokZrodla(m, zrodlo) : null;
    const blok = surowy?.enough ? surowy : null;
    const przewaga =
      blok &&
      blok.brier !== null &&
      blok.brier_baseline_freq !== null &&
      blok.brier_baseline_freq > 0
        ? (blok.brier_baseline_freq - blok.brier) / blok.brier_baseline_freq
        : null;
    return {
      nazwa: a.name,
      opis: a.description,
      odniesienie: czyOdniesienie(a.name),
      status: a.status,
      blok,
      n: surowy?.n ?? 0,
      minimum: m?.min_settled ?? 30,
      przewaga,
    };
  });
}

/** Czy w wybranym źródle nie ma jeszcze żadnej rozliczonej prognozy żadnego agenta. */
export function bezRozliczen(w: WierszMetod[]): boolean {
  return w.every((x) => x.n === 0);
}

export function podsumowanieMetod(w: WierszMetod[]): { lepsi: number; oceniani: number } {
  const oceniani = w.filter((x) => !x.odniesienie && x.przewaga !== null);
  return {
    lepsi: oceniani.filter((x) => (x.przewaga as number) > 0).length,
    oceniani: oceniani.length,
  };
}

/** Granica ECE, powyżej której agent jest eksperymentalny (ta sama co w API). */
export const PROG_ECE = 0.05;

/**
 * Odpowiedź pod wykresem „Czy podawane szanse się sprawdzają?” (poprawki interfejsu
 * 10.12.2026, pkt 9): ECE to średni (ważony liczbą prognoz) rozjazd między podaną szansą
 * wzrostu a częstością wzrostów w koszyku, więc w punktach procentowych to ECE · 100.
 */
export function odpowiedzKalibracji(nazwa: string, ece: number | null): string {
  if (ece === null) return `Za mało prognoz modelu „${nazwa}”, żeby to ocenić.`;
  const pp = liczba(ece * 100, 1);
  const ocena =
    ece <= PROG_ECE
      ? "To mieści się w granicy 5 pkt proc., którą uznajemy za dobrą zgodność."
      : "To więcej niż 5 pkt proc., dlatego traktujemy ten model jako eksperymentalny.";
  return `Szanse podawane przez model „${nazwa}” różniły się od tego, jak często cena naprawdę rosła, średnio o ${pp} pkt proc. ${ocena} Na wykresie: im bliżej przekątnej, tym lepiej.`;
}

/**
 * Odpowiedź pod wykresem Briera dzień po dniu: w ilu dniach model miał mniejszy błąd niż
 * zgadywanie z częstości wzrostów (te same chwile; dni bez punktu odniesienia pominięte).
 */
export function odpowiedzBriera(
  punkty: readonly Pick<BrierPoint, "brier" | "brier_baseline_freq">[],
): string {
  const zOdniesieniem = punkty.filter((x) => x.brier_baseline_freq !== null);
  if (zOdniesieniem.length === 0) return "Dla tych dni nie ma porównania ze zgadywaniem.";
  const lepsze = zOdniesieniem.filter((x) => x.brier < (x.brier_baseline_freq as number)).length;
  return `W ${lepsze} z ${zOdniesieniem.length} dni model miał mniejszy błąd niż zgadywanie z częstości wzrostów.`;
}
