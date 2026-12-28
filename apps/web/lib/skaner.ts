/**
 * Skaner tokenów Solana (E18): formatowanie wyniku `GET /v1/onchain/tokens/{mint}` do strony
 * `/skaner`. Ocena ryzyka 0–100 ma jawne wagi; nie jest prawdopodobieństwem ani pewnością,
 * a skan niepełny nigdy nie jest pokazany jako niskie ryzyko.
 */
import { procent } from "@/lib/format";

/** Adres mintu Solana: base58 (bez 0, O, I, l), 32–44 znaki; jak wzorzec ścieżki w API. */
export const WZOR_MINTU = "[1-9A-HJ-NP-Za-km-z]{32,44}";
const MINT = new RegExp(`^${WZOR_MINTU}$`);

export function poprawnyMint(tekst: string): boolean {
  return MINT.test(tekst);
}

export type Przedzial = "niskie" | "średnie" | "wysokie" | "niepełny";

export type Dowod = {
  ocena: number;
  przedzial: Przedzial;
  pelny: boolean;
  skalibrowany: boolean;
  wersjaWag: string;
  skladowe: Record<string, number | null>;
  flagi: string[];
  fakty: string[];
  powodyNiepelnego: string[];
  chwila: string;
};

const PRZEDZIALY: readonly Przedzial[] = ["niskie", "średnie", "wysokie", "niepełny"];

function napisy(x: unknown): string[] {
  return Array.isArray(x) ? x.filter((v): v is string => typeof v === "string") : [];
}

/** Dowód OnChainRisk z odpowiedzi API (pole `evidence` ma w kontrakcie typ słownika);
 * `null`, gdy nie ma kształtu schematu `onchain_risk.v1`. */
export function odczytajDowod(e: Record<string, unknown>): Dowod | null {
  const ocena = e.risk_score;
  const przedzial = e.band;
  if (typeof ocena !== "number" || !Number.isInteger(ocena) || ocena < 0 || ocena > 100)
    return null;
  if (typeof przedzial !== "string" || !PRZEDZIALY.includes(przedzial as Przedzial)) return null;
  if (typeof e.complete !== "boolean" || typeof e.calibrated !== "boolean") return null;
  if (typeof e.as_of !== "string") return null;
  // niepełny skan nigdy jako niskie ryzyko, także gdy dane przyszłyby niespójne
  if (!e.complete && przedzial !== "niepełny") return null;
  const skladowe: Record<string, number | null> = {};
  const surowe = typeof e.components === "object" && e.components !== null ? e.components : {};
  for (const [k, v] of Object.entries(surowe)) {
    skladowe[k] = typeof v === "number" && Number.isFinite(v) ? v : null;
  }
  return {
    ocena,
    przedzial: przedzial as Przedzial,
    pelny: e.complete,
    skalibrowany: e.calibrated,
    wersjaWag: typeof e.weights_version === "string" ? e.weights_version : "",
    skladowe,
    flagi: napisy(e.flags),
    fakty: napisy(e.facts),
    powodyNiepelnego: napisy(e.incomplete_reasons),
    chwila: e.as_of,
  };
}

/** Jeden wniosek zwykłymi słowami na górę strony (zasada spójności 12). */
export function wniosek(d: Dowod): string {
  if (d.przedzial === "niepełny") {
    return `Skan niepełny: ocena ryzyka co najmniej ${d.ocena}/100. Brak części danych to nie dowód bezpieczeństwa.`;
  }
  return `Ocena ryzyka tego tokenu: ${d.ocena}/100, ryzyko ${d.przedzial}.`;
}

export const NAZWY_SKLADOWYCH: Record<string, string> = {
  largest_operator: "Największa grupa powiązanych portfeli (udział w podaży)",
  fresh_wallets: "Świeże portfele wśród największych posiadaczy",
  transferred_supply: "Podaż otrzymana transferem, a nie kupiona",
  unsold_snipers: "Podaż, którą pierwsi kupujący nadal trzymają",
  top20_concentration: "20 największych posiadaczy (udział w podaży)",
};

export const NAZWY_FLAG: Record<string, string> = {
  mint_authority: "Uprawnienie emisji nieodwołane: twórca może dodrukować tokeny",
  freeze_authority: "Uprawnienie zamrażania nieodwołane: twórca może zablokować sprzedaż",
  unknown_program_holder: "Duży posiadacz to nieznane konto programu (np. skarbiec multisig)",
  serial_creator: "Seryjny twórca: wiele premier, mało ukończonych krzywych",
};

const POWIAZANIA: Record<string, string> = {
  same_tx: "zakup w jednej transakcji",
  common_funder: "wspólne źródło SOL",
  transfer: "transfer tokena między portfelami",
};

export function opisPowiazan(rodzaje: string[]): string {
  const opis = rodzaje.map((r) => POWIAZANIA[r] ?? r);
  return opis.length > 0 ? opis.join(", ") : "pojedynczy portfel";
}

export function sposobOtrzymania(x: string | null): string {
  if (x === "buy") return "zakup";
  if (x === "transfer") return "transfer";
  return "nie sprawdzono";
}

export function swiezosc(x: boolean | null): string {
  if (x === true) return "tak";
  if (x === false) return "nie";
  return "nie sprawdzono";
}

export function udzial(x: number): string {
  return procent(x, 1);
}

/** Spadek ceny przy sprzedaży grupy naraz: znak ▼ i procent (kolor i znak, zasada 4). */
export function spadek(x: number | null): string {
  return x === null ? "nie policzono (brak rezerw puli)" : `▼ ${procent(x, 1)}`;
}

export function skrotAdresu(a: string): string {
  return a.length > 12 ? `${a.slice(0, 4)}…${a.slice(-4)}` : a;
}

export type StanBleduSkanu = "niezalogowany" | "brak-klucza" | "limit" | "zly-adres" | "blad";

/** Rodzaj stanu strony z kodu błędu API. */
export function stanBledu(status: number): StanBleduSkanu {
  if (status === 401) return "niezalogowany";
  if (status === 503) return "brak-klucza";
  if (status === 429) return "limit";
  if (status === 422) return "zly-adres";
  return "blad";
}

/** Dzienny limit skanów: kiedy kolejny skan będzie możliwy (z nagłówka `Retry-After`). */
export function opisLimitu(sekundy: number | undefined): string {
  const poczatek = "Dzienny limit nowych skanów na koncie jest wyczerpany. Kolejny skan";
  if (sekundy === undefined) return `${poczatek} będzie możliwy jutro.`;
  const minuty = Math.max(1, Math.ceil(sekundy / 60));
  if (minuty < 60) return `${poczatek} za ${minuty} min.`;
  return `${poczatek} za ${Math.ceil(minuty / 60)} h. Wyniki już sprawdzonych tokenów są dostępne bez limitu.`;
}

function mnogaDoCztery(n: number): boolean {
  const d = n % 10;
  const s = n % 100;
  return d >= 2 && d <= 4 && !(s >= 12 && s <= 14);
}

/** „1 portfel”, „2–4 portfele” (bez 12–14), inaczej „portfeli”. */
export function portfele(n: number): string {
  if (n === 1) return "1 portfel";
  return `${n} ${mnogaDoCztery(n) ? "portfele" : "portfeli"}`;
}

/** Podmiot z orzeczeniem: „3 portfele trzymają”, „5 portfeli trzyma”, „1 portfel trzyma”. */
export function portfeleTrzymaja(n: number): string {
  return `${portfele(n)} ${n !== 1 && mnogaDoCztery(n) ? "trzymają" : "trzyma"}`;
}
