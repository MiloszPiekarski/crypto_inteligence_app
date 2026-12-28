/** Formularz Laboratorium: wartości domyślne, walidacja i zamiana na żądanie API. */
import type { BacktestRequest } from "@/lib/typy";

export const POCZATEK_DANYCH = "2023-01-01";
export const MAKS_DNI = 1096;
const DZIEN_MS = 24 * 3_600_000;

export type Strategia = "buy_and_hold" | "ema_cross" | "assessment_threshold";

/** Nazwy typów strategii dla użytkownika (generator, zapis na koncie, „Moje konto”). */
export const NAZWA_STRATEGII: Record<BacktestRequest["strategy"]["type"], string> = {
  buy_and_hold: "Kup i trzymaj",
  ema_cross: "Przecięcie EMA",
  assessment_threshold: "Sygnał oceny łącznej",
  rsi: "RSI",
  rebalance: "Rebalans",
};
export type Pola = {
  aktywo: string;
  od: string;
  do: string;
  strategia: string;
  emaSzybka: string;
  emaWolna: string;
  progStart: string;
  progKoniec: string;
  sl: string;
  tp: string;
  prowizja: string;
  poslizg: string;
};
export type BledyPol = Partial<Record<keyof Pola, string>>;

function dzien(d: Date): string {
  return d.toISOString().slice(0, 10);
}

/** Domyślnie: ostatnie 2 lata do dzisiejszej północy UTC, kup i trzymaj. */
export function domyslne(aktywo: string, teraz: Date): Pola {
  const koniec = new Date(
    Date.UTC(teraz.getUTCFullYear(), teraz.getUTCMonth(), teraz.getUTCDate()),
  );
  const start = new Date(koniec.getTime() - 730 * DZIEN_MS);
  const najwczesniej = new Date(`${POCZATEK_DANYCH}T00:00:00Z`);
  return {
    aktywo,
    od: dzien(start < najwczesniej ? najwczesniej : start),
    do: dzien(koniec),
    strategia: "buy_and_hold",
    emaSzybka: "20",
    emaWolna: "50",
    progStart: "55",
    progKoniec: "50",
    sl: "",
    tp: "",
    prowizja: "0,1",
    poslizg: "0,05",
  };
}

/** Liczba z pola formularza: przecinek albo kropka, bez innych znaków. */
export function liczbaZPola(tekst: string): number | null {
  const t = tekst.trim().replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(t)) return null;
  return Number(t);
}

function data(tekst: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(tekst)) return null;
  const d = new Date(`${tekst}T00:00:00Z`);
  return Number.isNaN(d.getTime()) || dzien(d) !== tekst ? null : d;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export function sprawdz(
  p: Pola,
  teraz: Date,
): { ok: true; zadanie: BacktestRequest } | { ok: false; bledy: BledyPol } {
  const bledy: BledyPol = {};
  if (!UUID.test(p.aktywo)) bledy.aktywo = "Wybór aktywa z listy jest wymagany.";
  const od = data(p.od);
  const koniec = data(p.do);
  if (!od) bledy.od = "Data w formacie RRRR-MM-DD jest wymagana.";
  else if (p.od < POCZATEK_DANYCH) bledy.od = "Dane są dostępne od 01.01.2023.";
  if (!koniec) bledy.do = "Data w formacie RRRR-MM-DD jest wymagana.";
  else if (koniec.getTime() > teraz.getTime())
    bledy.do = "Koniec okresu nie może być w przyszłości.";
  if (od && koniec && !bledy.od && !bledy.do) {
    const dni = (koniec.getTime() - od.getTime()) / DZIEN_MS;
    if (dni < 1) bledy.do = "Koniec okresu musi być późniejszy niż początek.";
    else if (dni > MAKS_DNI) bledy.do = "Okres testu to najwyżej 3 lata (1096 dni).";
  }
  const ulamek = (pole: "prowizja" | "poslizg") => {
    const x = liczbaZPola(p[pole]);
    if (x === null || x > 1) {
      bledy[pole] = "Wartość od 0 do 1 (procent).";
      return 0;
    }
    return x / 100;
  };
  const costs = { taker_fee: ulamek("prowizja"), slippage: ulamek("poslizg") };

  let strategy: BacktestRequest["strategy"] = { type: "buy_and_hold" };
  if (p.strategia === "ema_cross") {
    const szybka = liczbaZPola(p.emaSzybka);
    const wolna = liczbaZPola(p.emaWolna);
    if (szybka === null || !Number.isInteger(szybka) || szybka < 2 || szybka > 500)
      bledy.emaSzybka = "Liczba całkowita od 2 do 500.";
    if (wolna === null || !Number.isInteger(wolna) || wolna < 3 || wolna > 1000)
      bledy.emaWolna = "Liczba całkowita od 3 do 1000.";
    if (!bledy.emaSzybka && !bledy.emaWolna && (szybka as number) >= (wolna as number))
      bledy.emaWolna = "Okres wolnej EMA musi być większy niż szybkiej.";
    const opcjonalny = (pole: "sl" | "tp", maks: number) => {
      if (p[pole].trim() === "") return null;
      const x = liczbaZPola(p[pole]);
      if (x === null || x <= 0 || x >= maks) {
        bledy[pole] = `Wartość większa od 0 i mniejsza od ${maks} (procent) albo puste pole.`;
        return null;
      }
      return x / 100;
    };
    strategy = {
      type: "ema_cross",
      fast: szybka ?? 0,
      slow: wolna ?? 0,
      stop_loss: opcjonalny("sl", 100),
      take_profit: opcjonalny("tp", 1000),
      direction: "long",
    };
  } else if (p.strategia === "assessment_threshold") {
    const start = liczbaZPola(p.progStart);
    const stop = liczbaZPola(p.progKoniec);
    if (start === null || start <= 0 || start >= 100)
      bledy.progStart = "Wartość między 0 a 100 (procent).";
    if (stop === null || stop <= 0 || stop >= 100)
      bledy.progKoniec = "Wartość między 0 a 100 (procent).";
    if (!bledy.progStart && !bledy.progKoniec && (stop as number) > (start as number))
      bledy.progKoniec = "Próg końca nie może być wyższy niż próg początku.";
    strategy = {
      type: "assessment_threshold",
      enter_above: (start ?? 0) / 100,
      exit_below: (stop ?? 0) / 100,
      direction: "long",
    };
  } else if (p.strategia !== "buy_and_hold") {
    bledy.strategia = "Wybór strategii jest wymagany.";
  }
  if (Object.keys(bledy).length > 0) return { ok: false, bledy };
  return {
    ok: true,
    zadanie: {
      asset_id: p.aktywo,
      start: `${p.od}T00:00:00Z`,
      end: `${p.do}T00:00:00Z`,
      initial_capital: 10000,
      costs,
      strategy,
    },
  };
}
