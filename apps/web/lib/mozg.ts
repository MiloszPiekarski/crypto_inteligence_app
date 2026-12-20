/**
 * Mózg AI, krok M1 (decyzja M39): liczby i zdania zakładki „Mózg AI” z odpowiedzi
 * `GET /v1/brain/data-status`. Każda liczba pokazana w panelu pochodzi z API albo stąd
 * (zasada spójności 12), z testem w `lib/mozg.test.ts`.
 */
import { BRAK_LICZBY, liczba } from "@/lib/format";
import type { BrainDataStatus } from "@/lib/typy";

export type Gielda = "okx" | "bybit";

export const NAZWA_GIELDY: Record<Gielda, string> = { okx: "OKX", bybit: "Bybit" };

export const ZRODLA_NEWSOW: Record<string, string> = {
  coindesk: "CoinDesk",
  cointelegraph: "Cointelegraph",
  theblock: "The Block",
  decrypt: "Decrypt",
  "okx-announcements": "Ogłoszenia OKX",
  "bybit-announcements": "Ogłoszenia Bybit",
  "okx-status": "Przerwy techniczne OKX",
};

export function nazwaZrodla(zrodlo: string): string {
  return ZRODLA_NEWSOW[zrodlo] ?? zrodlo;
}

/** Wiadomości z giełd w ostatniej minucie: suma i na giełdę. */
export function wiadomosciNaMinute(s: BrainDataStatus): {
  razem: number;
  okx: number;
  bybit: number;
} {
  const wynik = { razem: 0, okx: 0, bybit: 0 };
  for (const c of s.connections) {
    wynik.razem += c.messages_last_minute;
    wynik[c.exchange] += c.messages_last_minute;
  }
  return wynik;
}

const DLUGI_CIAG = 32;

/** Tytuł z RSS na części do łamania: ciąg bez spacji dłuższy niż 32 znaki (np. bardzo długi
 * adres) rozpychałby telefon, więc dzielimy go co 32 znaki; strona wstawia między części
 * `<wbr>` (bez znaków niewidocznych w tekście, których nie przepuszcza kontrola języka). */
export function czesciTytulu(tytul: string): string[] {
  const czesci: string[] = [];
  let reszta = "";
  for (const slowo of tytul.split(/(\s+)/u)) {
    if (/^\S+$/u.test(slowo) && [...slowo].length > DLUGI_CIAG) {
      const znaki = [...slowo];
      for (let i = 0; i < znaki.length; i += DLUGI_CIAG) {
        reszta += znaki.slice(i, i + DLUGI_CIAG).join("");
        if (i + DLUGI_CIAG < znaki.length) {
          czesci.push(reszta);
          reszta = "";
        }
      }
    } else {
      reszta += slowo;
    }
  }
  czesci.push(reszta);
  return czesci;
}

/** Duża liczba czytelnie: 1 234 567 → „1,23 mln”, 12 345 → „12 345”. */
export function duzaLiczba(x: number): string {
  if (!Number.isFinite(x)) return BRAK_LICZBY;
  if (Math.abs(x) >= 1_000_000) return `${liczba(x / 1_000_000, 2)} mln`;
  return liczba(x, 0, true);
}

/** Czas działania procesu zbierania słowami: „2 h 05 min”, „3 dni 4 h”. */
export function czasDzialania(odIso: string | null | undefined, teraz: Date): string | null {
  if (!odIso) return null;
  const ms = teraz.getTime() - new Date(odIso).getTime();
  if (!Number.isFinite(ms) || ms < 0) return null;
  const minuty = Math.floor(ms / 60_000);
  const dni = Math.floor(minuty / 1440);
  const godz = Math.floor((minuty % 1440) / 60);
  const min = minuty % 60;
  if (dni > 0) return `${dni} ${dni === 1 ? "dzień" : "dni"} ${godz} h`;
  return `${godz} h ${String(min).padStart(2, "0")} min`;
}

/** Funding na 8 h w procentach z czterema miejscami (stawki rzędu 0,01%). */
export function funding(x: number | null | undefined): string {
  if (x === null || x === undefined) return "—";
  return `${liczba(100 * x, 4)}%`;
}

/** Jedno zdanie na górze zakładki (zasada spójności 12: wniosek zwykłymi słowami). */
export function wniosekMozgu(s: BrainDataStatus): string {
  if (!s.available) {
    return "Zbieranie danych jeszcze nie zapisało stanu: proces startuje albo nie działa.";
  }
  const m = wiadomosciNaMinute(s);
  const gieldy = (["okx", "bybit"] as const).filter((g) => m[g] > 0).map((g) => NAZWA_GIELDY[g]);
  if (!s.fresh) {
    return "Uwaga: stan zbierania jest starszy niż 3 minuty, więc liczby poniżej mogą być nieaktualne.";
  }
  if (gieldy.length === 0)
    return "Proces zbierania działa, ale w ostatniej minucie nic nie przyszło.";
  return (
    `Mózg AI zbiera teraz dane z ${gieldy.join(" i ")}: ${duzaLiczba(m.razem)} wiadomości ` +
    `na minutę dla ${s.pairs.length} par. To dane, na których będzie szukał przewagi; ` +
    "sygnałów jeszcze nie ma."
  );
}

/** Wiersze tabeli rynków: para z obu giełd obok siebie (OKX, Bybit), w kolejności par. */
export function wierszeRynkow(s: BrainDataStatus): {
  para: string;
  okx: BrainDataStatus["markets"][number] | null;
  bybit: BrainDataStatus["markets"][number] | null;
}[] {
  const pary = s.pairs.length > 0 ? s.pairs : [...new Set(s.markets.map((m) => m.symbol))];
  const znajdz = (g: Gielda, para: string) =>
    s.markets.find((m) => m.exchange === g && m.symbol === para) ?? null;
  return pary
    .map((para) => ({ para, okx: znajdz("okx", para), bybit: znajdz("bybit", para) }))
    .filter((w) => w.okx !== null || w.bybit !== null);
}
