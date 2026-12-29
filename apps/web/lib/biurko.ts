import type { Blad } from "@/lib/api";
import { cenaZLiczby, liczba, procent } from "@/lib/format";
import type { BrainDesk, DeskRequestKind } from "@/lib/typy";

// Biurko Mózgu AI (E21b, BA8): nazwy i zdania ekranu. Liczby liczy API tymi samymi funkcjami,
// których używa mózg; tu tylko zapis.

const AGENCI: Record<string, string> = {
  trend: "Trend",
  bitcoin: "Bitcoin",
  vwap: "Średnia cena z obrotu",
  regime: "Stan rynku",
  book: "Arkusz zleceń",
  flow: "Kupujący i sprzedający",
  spread: "Koszt wejścia",
  funding: "Opłaty na kontraktach",
  open_interest: "Otwarte kontrakty",
  basis: "Cena kontraktu",
  liquidations: "Likwidacje",
  macro: "Publikacje gospodarcze",
  news: "Newsy",
  mood: "Nastroje rynku",
  stablecoins: "Podaż stablecoinów",
};

const RODZINY: Record<string, string> = {
  breakout: "wybicie",
  mean_reversion: "powrót do średniej",
  squeeze: "ściśnięcie",
  carry: "opłaty finansowania",
};

const LIMITY: Record<string, string> = {
  daily_loss: "Strata od początku dnia",
  drawdown_stop: "Spadek od szczytu kapitału",
  max_positions: "Otwarte pozycje",
  open_risk: "Ryzyko otwartych pozycji",
  coin_exposure: "Największa pozycja na jednej walucie",
  group_exposure: "Najwięcej w walutach, które chodzą razem",
  market_exposure: "Najwięcej w jedną stronę rynku",
  leverage: "Wartość wszystkich pozycji",
};

export const PROSBY: Record<DeskRequestKind, string> = {
  stop: "Zatrzymaj",
  stop_flatten: "Zatrzymaj i zamknij pozycje",
  reduce_risk: "Zmniejsz ryzyko",
};

const LISTA_PROSB = Object.keys(PROSBY) as DeskRequestKind[];

export const nazwaAgenta = (a: string): string => AGENCI[a] ?? a;
export const nazwaLimitu = (l: string): string => LIMITY[l] ?? l;
export const para = (symbol: string): string => symbol.replace("-USDT", "");
export const chwila = (ms: number): string => new Date(ms).toISOString();

/** „breakout/1h” → „wybicie, 1 h”. */
export function nazwaStrategii(nazwa: string): string {
  const [rodzina = "", horyzont] = nazwa.split("/");
  const opis = RODZINY[rodzina] ?? rodzina;
  return horyzont ? `${opis}, ${horyzont.replace(/(\d)([hd])$/, "$1 $2")}` : opis;
}

export function rodzajProsby(w: FormDataEntryValue | null): DeskRequestKind | null {
  return LISTA_PROSB.find((r) => r === w) ?? null;
}

/** Kwota w USD wirtualnych. */
export function kwota(x: number): string {
  return `${liczba(x, 2, true)} USD`;
}

export function wierszLimitu(l: BrainDesk["limits"][number]): {
  nazwa: string;
  zajete: string;
  limit: string;
  udzial: number;
} {
  const zapis = (x: number) => (l.name === "max_positions" ? liczba(x, 0) : procent(x, 1));
  return {
    nazwa: nazwaLimitu(l.name),
    zajete: zapis(l.used),
    limit: zapis(l.cap),
    udzial: l.cap > 0 ? Math.min(Math.max(l.used / l.cap, 0), 1) : 1,
  };
}

export type Glosy = NonNullable<BrainDesk["chances"][number]["votes"]>;

/** Głosy podzielone na za, przeciw i neutralne (kolejność agentów z API). */
export function podzialGlosow(g: Glosy): {
  za: Glosy["votes"];
  przeciw: Glosy["votes"];
  obok: Glosy["votes"];
} {
  return {
    za: g.votes.filter((v) => v.stance === "supports"),
    przeciw: g.votes.filter((v) => v.stance === "opposes"),
    obok: g.votes.filter((v) => v.stance === "neutral"),
  };
}

/** Co stało się z prośbą. „Wysłana” to jeszcze nie „wykonana” (zespol-i-ekran.md, pkt 5). */
export function stanProsby(
  p: BrainDesk["requests"][number],
  dziala: boolean,
): "czeka" | "czeka, mózg nie działa" | "wykonana" | "wygasła" | "unieważniona wznowieniem" {
  if (p.outcome === "done") return "wykonana";
  if (p.outcome === "expired") return "wygasła";
  if (p.outcome === "superseded") return "unieważniona wznowieniem";
  return dziala ? "czeka" : "czeka, mózg nie działa";
}

export function poziomy(c: { entry: number; stop: number; target: number }): string {
  return `wejście ${cenaZLiczby(c.entry)}, stop ${cenaZLiczby(c.stop)}, cel ${cenaZLiczby(c.target)}`;
}

/** Komunikat, gdy prośba się nie zapisała: zawsze mówi, że mózg jej nie dostał. */
export function komunikatProsby(blad: Blad): string {
  if (blad.status === 409 && blad.detail) return blad.detail;
  if (blad.status === 401)
    return "Sesja wygasła; prośba nie została zapisana. Zaloguj się ponownie.";
  if (blad.status === 403)
    return "Prośba nie została zapisana: potrzebna jest rola administratora i silne logowanie.";
  if (blad.status === 429) return blad.detail ?? "Za dużo próśb w krótkim czasie.";
  return "Prośba nie została zapisana (błąd serwera). Gdy to pilne, zatrzymaj mózg poleceniem na serwerze.";
}
