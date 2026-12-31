/** Model widoku „Przegląd rynku”: wiersze tabeli i podsumowanie z odpowiedzi API. */
import { zmiana } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { czyAktualna } from "@/lib/ocena";
import type { Direction, DqStatus, OverviewItem, Regime, RiskLevel } from "@/lib/typy";

export type Wiersz = {
  id: string;
  symbol: string;
  nazwa: string;
  cena: string;
  ts: string;
  zmiana: number | null;
  wolumen: string | null;
  dq: DqStatus | null;
  /** dane rynkowe nieaktualne albo niedostępne: liczby wyszarzone */
  wyszarzony: boolean;
  /** ocena E9 tylko wtedy, gdy jest i nie jest starsza niż 2 h */
  ocena: {
    pUp: number | null;
    /** werdykt kierunku z API: strona tylko przy przewadze (decyzja właściciela 09.12.2026) */
    kierunek: Direction | null;
    ryzyko: RiskLevel;
    rezim: Regime | null;
    asOf: string;
  } | null;
  /** czas ostatniej oceny, gdy jest nieaktualna (do opisu „brak aktualnej oceny”) */
  ocenaWygasla: string | null;
};

export function wiersze(items: OverviewItem[], teraz: Date): Wiersz[] {
  return items.map((i) => {
    const a = i.assessment;
    const aktualna = a !== null && czyAktualna(a.as_of, teraz);
    return {
      id: i.asset.id,
      symbol: i.asset.symbol,
      nazwa: i.asset.name,
      cena: i.close,
      ts: i.ts,
      zmiana: i.change_24h,
      wolumen: i.volume_24h,
      dq: i.dq_status,
      wyszarzony: i.dq_status === "stale" || i.dq_status === "down",
      ocena:
        a !== null && aktualna
          ? {
              pUp: a.p_up,
              kierunek: a.direction,
              ryzyko: a.risk_level,
              rezim: a.regime,
              asOf: a.as_of,
            }
          : null,
      ocenaWygasla: a !== null && !aktualna ? a.as_of : null,
    };
  });
}

export type Podsumowanie = {
  pary: number;
  rosnace: number;
  spadajace: number;
  bezZmiany: number;
  bezDanychZmiany: number;
  ryzyko: Record<RiskLevel, number>;
  bezOceny: number;
  daneAktualne: number;
  ostatniaSwieca: string | null;
  rezimBtc: Regime | null;
  rezimBtcZnany: boolean;
};

export function podsumowanie(w: Wiersz[]): Podsumowanie {
  const ryzyko: Record<RiskLevel, number> = { niskie: 0, podwyższone: 0, wysokie: 0 };
  for (const x of w) if (x.ocena) ryzyko[x.ocena.ryzyko] += 1;
  const btc = w.find((x) => x.symbol === "BTC");
  // kierunek po zaokrągleniu do 0,01%, czyli ten sam co w kolumnie „Zmiana 24 h”
  const kierunki = w.flatMap((x) => (x.zmiana === null ? [] : [zmiana(x.zmiana).kierunek]));
  return {
    pary: w.length,
    rosnace: kierunki.filter((k) => k === "wzrost").length,
    spadajace: kierunki.filter((k) => k === "spadek").length,
    bezZmiany: kierunki.filter((k) => k === "neutralny").length,
    bezDanychZmiany: w.length - kierunki.length,
    ryzyko,
    bezOceny: w.filter((x) => x.ocena === null).length,
    daneAktualne: w.filter((x) => x.dq === "ok").length,
    ostatniaSwieca:
      w
        .map((x) => x.ts)
        .sort()
        .at(-1) ?? null,
    rezimBtc: btc?.ocena?.rezim ?? null,
    rezimBtcZnany: btc?.ocena != null,
  };
}

export function pasuje(w: Wiersz, fraza: string): boolean {
  const f = fraza.trim().toLowerCase();
  return f === "" || w.symbol.toLowerCase().includes(f) || w.nazwa.toLowerCase().includes(f);
}

/** Forma rzeczownika po liczebniku: 1 para, 2–4 pary, 5 par (i 12–14 par); po angielsku
 * 1 pair, 2 pairs. */
export function pary(n: number, jezyk: Jezyk = "pl"): string {
  if (jezyk === "en") return n === 1 ? "pair" : "pairs";
  if (n === 1) return "para";
  const d = n % 10;
  const s = n % 100;
  return d >= 2 && d <= 4 && (s < 12 || s > 14) ? "pary" : "par";
}

/**
 * Podsumowanie rynku zwykłym językiem (poprawki interfejsu 10.12.2026, punkt 3), np. „Dziś
 * większość par spada: 16 z 20. Wysokie ryzyko mają 2 pary. BTC jest w trendzie spadkowym.”
 * Liczby z `podsumowanie` (te same co w kaflach i tabeli).
 */
export function zdaniaRynku(
  p: Podsumowanie,
  rezimBtcSlowo: string | null,
  jezyk: Jezyk = "pl",
): string[] {
  if (jezyk === "en") return zdaniaRynkuEn(p, rezimBtcSlowo);
  const z: string[] = [];
  const zDanymi = p.rosnace + p.spadajace + p.bezZmiany;
  if (zDanymi > 0) {
    if (p.spadajace > zDanymi / 2)
      z.push(`W ostatnich 24 h większość par spada: ${p.spadajace} z ${zDanymi}.`);
    else if (p.rosnace > zDanymi / 2)
      z.push(`W ostatnich 24 h większość par rośnie: ${p.rosnace} z ${zDanymi}.`);
    else {
      // „2 pary rosną”, ale „5 par rośnie” i „1 para rośnie”
      const cz = (n: number, poj: string, mn: string) => (pary(n) === "pary" ? mn : poj);
      z.push(
        `W ostatnich 24 h rynek jest podzielony: ${p.rosnace} ${pary(p.rosnace)} ${cz(p.rosnace, "rośnie", "rosną")}, ${p.spadajace} ${cz(p.spadajace, "spada", "spadają")}.`,
      );
    }
  }
  const zOcena = p.pary - p.bezOceny;
  if (zOcena > 0) {
    const w = p.ryzyko.wysokie;
    const pw = p.ryzyko.podwyższone;
    if (w > 0) z.push(`Wysokie ryzyko ${w === 1 ? "ma" : "mają"} ${w} ${pary(w)}.`);
    else if (pw > 0)
      z.push(
        `Żadna para nie ma wysokiego ryzyka; podwyższone ${pw === 1 ? "ma" : "mają"} ${pw} ${pary(pw)}.`,
      );
    else z.push("Wszystkie pary z oceną mają niskie ryzyko.");
  }
  if (rezimBtcSlowo) z.push(`Stan rynku BTC: ${rezimBtcSlowo}.`);
  return z;
}

/** Te same zdania po angielsku (E12, EN część 2): te same warunki i liczby co wersja polska. */
function zdaniaRynkuEn(p: Podsumowanie, rezimBtcSlowo: string | null): string[] {
  const z: string[] = [];
  const zDanymi = p.rosnace + p.spadajace + p.bezZmiany;
  if (zDanymi > 0) {
    if (p.spadajace > zDanymi / 2)
      z.push(`In the last 24 h most pairs are falling: ${p.spadajace} of ${zDanymi}.`);
    else if (p.rosnace > zDanymi / 2)
      z.push(`In the last 24 h most pairs are rising: ${p.rosnace} of ${zDanymi}.`);
    else
      z.push(
        `In the last 24 h the market is split: ${p.rosnace} ${pary(p.rosnace, "en")} rising, ${p.spadajace} falling.`,
      );
  }
  const zOcena = p.pary - p.bezOceny;
  if (zOcena > 0) {
    const w = p.ryzyko.wysokie;
    const pw = p.ryzyko.podwyższone;
    if (w > 0) z.push(`${w} ${pary(w, "en")} ${w === 1 ? "has" : "have"} high risk.`);
    else if (pw > 0)
      z.push(
        `No pair has high risk; ${pw} ${pary(pw, "en")} ${pw === 1 ? "has" : "have"} elevated risk.`,
      );
    else z.push("All rated pairs have low risk.");
  }
  if (rezimBtcSlowo) z.push(`BTC market state: ${rezimBtcSlowo}.`);
  return z;
}

export type RuchyRynku = { wzrosty: Wiersz[]; spadki: Wiersz[]; ryzyko: Wiersz[] };

const WAGA_RYZYKA: Record<RiskLevel, number> = { wysokie: 2, podwyższone: 1, niskie: 0 };

/**
 * Ruchy rynku na stronę główną (fala 2, 11.12.2026): najwyżej `n` par, które najbardziej
 * rosną i najbardziej spadają w 24 h (kierunek po zaokrągleniu, jak w kolumnie „Zmiana 24 h”,
 * więc para „0,00%” nie trafia do żadnej listy), oraz pary z najwyższym ryzykiem z aktualnej
 * oceny (wysokie przed podwyższonym, niskie pominięte). Pary z nieaktualnymi danymi
 * (wyszarzone) pomijamy: ich zmiana nie opisuje rynku teraz. Przy remisie kolejność z API.
 */
export function ruchyRynku(w: Wiersz[], n: number): RuchyRynku {
  const zZmiana = w.filter((x) => !x.wyszarzony && x.zmiana !== null);
  const kierunek = (x: Wiersz) => zmiana(x.zmiana as number).kierunek;
  const wzrosty = zZmiana
    .filter((x) => kierunek(x) === "wzrost")
    .sort((a, b) => (b.zmiana as number) - (a.zmiana as number))
    .slice(0, n);
  const spadki = zZmiana
    .filter((x) => kierunek(x) === "spadek")
    .sort((a, b) => (a.zmiana as number) - (b.zmiana as number))
    .slice(0, n);
  const ryzyko = w
    .filter((x) => !x.wyszarzony && x.ocena !== null && x.ocena.ryzyko !== "niskie")
    .sort(
      (a, b) =>
        WAGA_RYZYKA[(b.ocena as NonNullable<Wiersz["ocena"]>).ryzyko] -
        WAGA_RYZYKA[(a.ocena as NonNullable<Wiersz["ocena"]>).ryzyko],
    )
    .slice(0, n);
  return { wzrosty, spadki, ryzyko };
}

/** Pary karty „Rynek teraz” na stronie głównej: najpierw najbardziej znane (stała lista
 * produktu, jak „popularne” na dużych giełdach), potem reszta w kolejności z API. */
export const PARY_KARTY = ["BTC", "ETH", "SOL", "XRP", "DOGE"] as const;

export function paryKarty(w: Wiersz[], n: number): Wiersz[] {
  const znane = PARY_KARTY.flatMap((s) => w.filter((x) => x.symbol === s));
  const reszta = w.filter((x) => !(PARY_KARTY as readonly string[]).includes(x.symbol));
  return [...znane, ...reszta].slice(0, n);
}

/**
 * Zakładki tabeli „Rynki teraz” na stronie głównej (fala 4, 12.12.2026, układ dużych giełd):
 * popularne (kolejność karty, potem API), rosnące, spadające i najwyższe ryzyko, każda z tych
 * samych reguł co `ruchyRynku` (bez par z nieaktualnymi danymi). Adres `?rynki=<id>`.
 */
export const RYNKI = [
  {
    id: "popularne",
    nazwa: "Popularne",
    opis: "Najbardziej znane pary: cena, zmiana w 24 h i ryzyko.",
    pusto: "Brak par z danymi.",
  },
  {
    id: "rosna",
    nazwa: "Rosną",
    opis: "Pary, które najbardziej rosną w ostatnich 24 h.",
    pusto: "Żadna para nie rośnie w ostatnich 24 h.",
  },
  {
    id: "spadaja",
    nazwa: "Spadają",
    opis: "Pary, które najbardziej spadają w ostatnich 24 h.",
    pusto: "Żadna para nie spada w ostatnich 24 h.",
  },
  {
    id: "ryzyko",
    nazwa: "Najwyższe ryzyko",
    opis: "Pary z najwyższym ryzykiem z ostatniej oceny modeli.",
    pusto: "Żadna para nie ma teraz podwyższonego ani wysokiego ryzyka.",
  },
] as const;

export type ZakladkaRynkow = (typeof RYNKI)[number]["id"];

/** Zakładka z adresu; nieznana albo podana kilka razy: popularne. */
export function zakladkaRynkow(param: string | string[] | undefined): ZakladkaRynkow {
  const z = RYNKI.find((r) => r.id === param);
  return z ? z.id : "popularne";
}

export function rynkiStrony(w: Wiersz[], z: ZakladkaRynkow, n: number): Wiersz[] {
  if (z === "popularne") return paryKarty(w, n);
  const r = ruchyRynku(w, n);
  return z === "rosna" ? r.wzrosty : z === "spadaja" ? r.spadki : r.ryzyko;
}
