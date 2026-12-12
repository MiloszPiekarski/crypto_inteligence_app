/**
 * Cechy modelu ML (zbiór fs-1p, services/platform/src/goatcash/features/_impl/definitions.py)
 * po ludzku: nazwa, jedno zdanie objaśnienia i wartość w zrozumiałej formie (poprawki
 * interfejsu 10.12.2026, punkt 6). Wzór z API zostaje w „Szczegółach dla zaawansowanych”.
 */
import { liczba, procent } from "@/lib/format";

type Opis = {
  nazwa: string;
  objasnienie: string;
  /** Wartość cechy słowami (procent, „wysoka/niska”); `null` = pokaż liczbę. */
  wartosc: (x: number) => string;
};

const zmianaProc = (x: number) => {
  const p = Math.expm1(x);
  return `${p > 0 ? "+" : ""}${procent(p, 1)}`;
};
const proc = (x: number) => procent(x, 1);
const poziom = (
  x: number,
  niski: number,
  wysoki: number,
  slowa = ["niska", "średnia", "wysoka"],
) => (x < niski ? slowa[0] : x > wysoki ? slowa[2] : slowa[1]);

export const CECHY: Record<string, Opis> = {
  ret_log_1h: {
    nazwa: "Zmiana ceny w ostatniej godzinie",
    objasnienie: "O ile procent zmieniła się cena w ciągu ostatniej godziny.",
    wartosc: zmianaProc,
  },
  ret_log_4h: {
    nazwa: "Zmiana ceny w 4 godziny",
    objasnienie: "O ile procent zmieniła się cena w ciągu ostatnich 4 godzin.",
    wartosc: zmianaProc,
  },
  ret_log_24h: {
    nazwa: "Zmiana ceny w 24 h",
    objasnienie: "O ile procent zmieniła się cena w ciągu ostatniej doby.",
    wartosc: zmianaProc,
  },
  ret_log_168h: {
    nazwa: "Zmiana ceny w tygodniu",
    objasnienie: "O ile procent zmieniła się cena w ciągu ostatnich 7 dni.",
    wartosc: zmianaProc,
  },
  vol_realized_24h: {
    nazwa: "Wahania ceny w ostatniej dobie",
    objasnienie: "Jak mocno cena skakała z godziny na godzinę w ciągu ostatniej doby.",
    wartosc: proc,
  },
  vol_parkinson_24h: {
    nazwa: "Rozpiętość ceny w ostatniej dobie",
    objasnienie: "Jak daleko od siebie były najwyższe i najniższe ceny w godzinach ostatniej doby.",
    wartosc: proc,
  },
  atr_14_rel: {
    nazwa: "Typowy ruch w godzinie",
    objasnienie: "Średnia rozpiętość świecy godzinowej z ostatnich 14 godzin, jako procent ceny.",
    wartosc: (x) => proc(x),
  },
  rsi_14: {
    nazwa: "Siła ostatnich wzrostów (RSI)",
    objasnienie:
      "Powyżej 70 cena rosła ostatnio wyjątkowo mocno, poniżej 30 wyjątkowo mocno spadała.",
    wartosc: (x) => `${liczba(x, 0)} z 100 (${poziom(x, 30, 70, ["niska", "średnia", "wysoka"])})`,
  },
  macd_rel: {
    nazwa: "Rozpęd ceny (MACD)",
    objasnienie: "Czy krótka średnia ceny jest nad długą (rozpęd w górę) czy pod nią (w dół).",
    wartosc: (x) => (x > 0 ? `w górę (${proc(x)})` : x < 0 ? `w dół (${proc(x)})` : "brak"),
  },
  macd_hist_rel: {
    nazwa: "Zmiana rozpędu ceny",
    objasnienie: "Czy rozpęd ceny ostatnio rośnie, czy słabnie.",
    wartosc: (x) => (x > 0 ? "rośnie" : x < 0 ? "słabnie" : "bez zmiany"),
  },
  adx_14: {
    nazwa: "Siła trendu (ADX)",
    objasnienie: "Jak wyraźny jest obecny trend, bez względu na kierunek: powyżej 25 wyraźny.",
    wartosc: (x) =>
      `${liczba(x, 0)} z 100 (${x > 25 ? "trend wyraźny" : x < 20 ? "trend słaby" : "trend umiarkowany"})`,
  },
  ema_20_dist: {
    nazwa: "Cena względem średniej z 20 godzin",
    objasnienie:
      "O ile procent cena jest powyżej (plus) albo poniżej (minus) swojej krótkiej średniej.",
    wartosc: (x) => `${x > 0 ? "+" : ""}${proc(x)}`,
  },
  ema_50_slope_24h: {
    nazwa: "Kierunek średniej z 50 godzin",
    objasnienie: "Czy dłuższa średnia ceny w ciągu doby rosła, czy spadała, i o ile procent.",
    wartosc: (x) =>
      `${x > 0 ? "rośnie" : x < 0 ? "spada" : "płasko"} (${x > 0 ? "+" : ""}${proc(x)})`,
  },
  bb_pctb_20: {
    nazwa: "Pozycja ceny w zwykłym zakresie",
    objasnienie:
      "Gdzie jest cena w paśmie typowych wahań z 20 godzin: 0% to dół pasma, 100% to góra.",
    wartosc: (x) => `${proc(x)} (${poziom(x, 0.2, 0.8, ["przy dole", "w środku", "przy górze"])})`,
  },
  bb_width_20: {
    nazwa: "Szerokość zwykłego zakresu",
    objasnienie: "Jak szerokie jest pasmo typowych wahań ceny z ostatnich 20 godzin.",
    wartosc: (x) => proc(x),
  },
  zscore_close_168h: {
    nazwa: "Cena na tle tygodnia",
    objasnienie:
      "Jak daleko cena jest od średniej z tygodnia, w jednostkach typowych wahań: powyżej 2 nietypowo wysoko.",
    wartosc: (x) =>
      `${x > 0 ? "+" : ""}${liczba(x, 1)} (${Math.abs(x) >= 2 ? "nietypowo" : "zwykle"} ${x >= 0 ? "wysoko" : "nisko"})`,
  },
  donchian_pos_168h: {
    nazwa: "Pozycja ceny w zakresie tygodnia",
    objasnienie: "Gdzie jest cena między najniższą (0%) a najwyższą (100%) ceną z ostatnich 7 dni.",
    wartosc: (x) => proc(x),
  },
  volume_rel_168h: {
    nazwa: "Obroty względem tygodnia",
    objasnienie:
      "Ile handlu było w ostatniej godzinie w porównaniu ze średnią z tygodnia (1 = tyle samo).",
    wartosc: (x) =>
      `${liczba(x, 2)} razy średnia (${poziom(x, 0.95, 1.05, ["mniej niż zwykle", "tyle co zwykle", "więcej niż zwykle"])})`,
  },
  corr_btc_168h: {
    nazwa: "Powiązanie z BTC",
    objasnienie:
      "Jak bardzo ruchy ceny tej pary szły w tygodniu razem z BTC: 1 = zawsze razem, 0 = niezależnie.",
    wartosc: (x) => `${liczba(x, 2)} (${poziom(x, 0.3, 0.7, ["słabe", "średnie", "silne"])})`,
  },
};

export function nazwaCechy(klucz: string, opisApi: string): string {
  return CECHY[klucz]?.nazwa ?? opisApi;
}

export function wartoscCechy(klucz: string, x: number | null): string {
  if (x === null) return "brak danych";
  if (!Number.isFinite(x)) return "brak danych";
  return CECHY[klucz]?.wartosc(x) ?? liczba(x, 4);
}

/**
 * Udział cechy w logicie kierunku przeliczony na przybliżone punkty procentowe szansy wzrostu:
 * Δp ≈ p(1 − p) · udział (pochodna funkcji logistycznej w obecnym p). To przybliżenie
 * pierwszego rzędu: dobre dla małych udziałów, a model kierunku jest jeszcze kalibrowany po
 * logicie, więc punkty nie sumują się dokładnie do pokazanej szansy. Wynik w punktach
 * procentowych (0,013 → 1,3 pkt proc.).
 */
export function punktyProcentowe(udzialLogit: number, p: number): number {
  if (!Number.isFinite(udzialLogit) || !(p > 0 && p < 1)) return Number.NaN;
  return 100 * p * (1 - p) * udzialLogit;
}

type Udzial = { feature: string; contribution: number; value: number | null };

/** 2–3 zdania podsumowania: które cechy najmocniej podnoszą, a które obniżają szansę wzrostu. */
export function podsumowanieShap(top: Udzial[]): string[] {
  const opis = (u: Udzial) => `„${CECHY[u.feature]?.nazwa ?? u.feature}”`;
  const posortowane = [...top].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
  const glowna = posortowane[0];
  if (!glowna || glowna.contribution === 0) return [];
  const reszta = posortowane.slice(1);
  const podnosi = reszta
    .filter((u) => u.contribution > 0)
    .slice(0, 2)
    .map(opis);
  const obniza = reszta
    .filter((u) => u.contribution < 0)
    .slice(0, 2)
    .map(opis);
  const zdania = [
    `Najmocniej na wynik modelu wpływa cecha ${opis(glowna)}: ${glowna.contribution > 0 ? "podnosi" : "obniża"} szansę wzrostu.`,
  ];
  // „też” tylko przy cechach działających w tę samą stronę co najmocniejsza: po „obniża”
  // zdanie „podnoszą też” sugerowałoby, że najmocniejsza cecha też podnosi szansę.
  const glownaPodnosi = glowna.contribution > 0;
  if (podnosi.length > 0)
    zdania.push(
      `Szansę wzrostu ${podnosi.length > 1 ? "podnoszą" : "podnosi"}${glownaPodnosi ? " też" : ""} ${podnosi.join(" i ")}.`,
    );
  if (obniza.length > 0)
    zdania.push(
      `${obniza.length > 1 ? "Obniżają" : "Obniża"} ją${glownaPodnosi ? "" : " też"} ${obniza.join(" i ")}.`,
    );
  return zdania;
}
