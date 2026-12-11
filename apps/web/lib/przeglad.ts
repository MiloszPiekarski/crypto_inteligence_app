/** Model widoku „Przegląd rynku”: wiersze tabeli i podsumowanie z odpowiedzi API. */
import { zmiana } from "@/lib/format";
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

/** Forma rzeczownika po liczebniku: 1 para, 2–4 pary, 5 par (i 12–14 par). */
export function pary(n: number): string {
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
export function zdaniaRynku(p: Podsumowanie, rezimBtcSlowo: string | null): string[] {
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
