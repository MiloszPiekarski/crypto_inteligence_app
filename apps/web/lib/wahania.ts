import { liczba, procent } from "@/lib/format";
import { dataDnia } from "@/lib/sygnaly";
import type { VolatilityForecast } from "@/lib/typy";

/**
 * Prognoza wahań słowami (S27b, decyzja S47; `docs/praca/raport-sygnaly-s27b.md`). Twierdzenie
 * tylko w stanie „prognoza” (para i strona przeszły preregistrowany test, model aktualny,
 * strażnik nie wyłączył); w innych stanach powód bez liczby. Zawsze z dopiskiem, że to
 * prognoza wahań, nie kierunku ceny.
 */
export const NIE_KIERUNEK =
  "To prognoza wahań (rozpiętości ceny w ciągu dnia), nie kierunku: nie mówi, czy cena wzrośnie. " +
  "Model wahań HAR: wahania wracają do średniej z ostatnich dni, z poprawką na dzień tygodnia.";

const POWOD: Record<Exclude<VolatilityForecast["state"], "prognoza">, string> = {
  abstencja: "Dziś bez prognozy wahań: model nie widzi wyraźnej zmiany względem wczoraj.",
  // recenzja S27b, W3: część par miała ≥ 78%, a odpadła na korekcie na wiele hipotez
  para_bez_zaliczenia:
    "Dziś bez prognozy wahań dla tej waluty: jej twierdzenie nie przeszło preregistrowanego testu " +
    "(trafność co najmniej 78% z korektą na sprawdzanie wielu par naraz).",
  brak_decyzji:
    "Prognoza wahań na dziś jeszcze nie powstała (decyzja do 00:15 UTC) albo zabrakło świec.",
  model_nieaktualny: "Prognoza wahań wstrzymana: model wymaga ponownego dopasowania.",
  wylaczona: "Prognoza wahań wyłączona przez strażnika: na żywo trafiała rzadziej niż w teście.",
};

export function wahaniaSlowami(w: VolatilityForecast, asset: string): string[] {
  if (w.state !== "prognoza" || !w.side || !w.test || w.target_day === null) {
    const out = [POWOD[w.state as keyof typeof POWOD] ?? POWOD.brak_decyzji];
    if (w.live.reason) out.push(`Powód: ${w.live.reason}.`);
    return out;
  }
  // recenzja S27b, W5: decyzja dotyczy bieżącego dnia UTC (zapis do 00:15), więc „dziś”
  const dzien = dataDnia(w.target_day);
  const godzina = w.made_at ? `, decyzja o ${w.made_at.slice(11, 16)} UTC` : "";
  const ruch = w.side === "spokojniej" ? "mniej" : "bardziej";
  const zdanie = `Dziś (${dzien}, dzień UTC${godzina}) ceny ${asset} będą prawdopodobnie wahać się ${ruch} niż wczoraj.`;
  const wczoraj =
    w.range_yesterday !== null
      ? ` Wczoraj od najniższej do najwyższej ceny: ${procent(Math.expm1(w.range_yesterday), 1)}.`
      : "";
  const efekt =
    w.effect_median_ratio !== null
      ? ` W teście zakres dnia wynosił wtedy typowo ${liczba(w.effect_median_ratio, 2)}× wczorajszego (wszystkie pary).`
      : "";
  const test =
    w.test.accuracy !== null
      ? `W teście (${dataDnia(w.test.period_from)}–${dataDnia(w.test.period_to)}) takie ` +
        `twierdzenie dla ${asset} trafiało w ${procent(w.test.accuracy, 1)} przypadków ` +
        `(n = ${w.test.n}).`
      : "";
  const zywo =
    w.live.statements > 0
      ? ` Na żywo (wszystkie pary): ${w.live.hits} z ${w.live.statements} w ${w.live.days} ` +
        `${w.live.days === 1 ? "dniu" : "dniach"}.`
      : " Na żywo: jeszcze bez rozliczonych dni.";
  const status =
    w.live.status === "potwierdzony"
      ? " Potwierdzone na żywo."
      : " Status: testowy do co najmniej 100 dni na żywo.";
  return [zdanie + wczoraj + efekt, test + zywo + status];
}
