/** Model widoku „Metody i wiarygodność”: wiersze porównania agentów z metryk API. */
import { czyOdniesienie } from "@/lib/etykiety";
import type { Agent, AgentMetrics, MetricsBlock } from "@/lib/typy";

export type Zrodlo = "historia" | "zywo";
export const ZRODLA: Record<Zrodlo, string> = {
  historia: "test historyczny (walk-forward)",
  zywo: "prognozy rozliczone na żywo",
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
