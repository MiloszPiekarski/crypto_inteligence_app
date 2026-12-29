import type { PytanieDziennika } from "@/lib/api";
import { chwila, kwota, nazwaLimitu, nazwaStrategii } from "@/lib/biurko";
import { czas, dzienPola, liczba, poczatekDnia, procent } from "@/lib/format";
import type { BrainDecision, BrainDecisions, BrainDesk } from "@/lib/typy";

// Dziennik decyzji, pogoda rynkowa i światła biurka Mózgu AI (E21b, BA8, część 4). Liczby i stany
// podaje API; tu tylko zdania i odczyt pytania z adresu strony.

export type Pokaz = NonNullable<PytanieDziennika["show"]>;

export const POKAZ: Record<Pokaz, string> = {
  chances: "okazje",
  accepted: "tylko przyjęte okazje",
  events: "zdarzenia (zamknięte pozycje, zatrzymania, limity)",
  all: "wszystko, także „nie handluję”",
};

type Parametry = Record<string, string | string[] | undefined>;

export type Szukanie = {
  dzien: string;
  waluta: string;
  pokaz: Pokaz;
  przed: number | null;
  wpis: number | null;
  /** co jest nie tak z pytaniem; wtedy panel nie pyta API */
  blad: string | null;
};

const numer = (w: string): number | null =>
  /^[1-9]\d{0,14}$/.test(w) ? Number.parseInt(w, 10) : null;

/** Pytanie z adresu strony; `null` = nikt nie szukał, więc dziennik jest zamknięty. */
export function odczytajSzukanie(p: Parametry, dzis: string): Szukanie | null {
  const jeden = (nazwa: string): string => {
    const w = p[nazwa];
    return ((Array.isArray(w) ? w[0] : w) ?? "").trim();
  };
  if (!["dzien", "waluta", "pokaz", "przed", "wpis"].some((n) => p[n] !== undefined)) return null;
  const dzien = jeden("dzien") || dzis;
  const waluta = jeden("waluta")
    .toUpperCase()
    .replace(/[-/]?USDT$/, "");
  const wybor = jeden("pokaz");
  const pokaz = (Object.keys(POKAZ) as Pokaz[]).find((k) => k === wybor) ?? "chances";
  const zlaWaluta = waluta !== "" && !/^[A-Z0-9]{1,15}$/.test(waluta);
  return {
    dzien,
    waluta: zlaWaluta ? "" : waluta,
    pokaz,
    przed: numer(jeden("przed")),
    wpis: numer(jeden("wpis")),
    blad: zlaWaluta
      ? "Waluta to skrót z liter i cyfr, na przykład ETH."
      : poczatekDnia(dzien) === null
        ? "Dzień ma postać 2026-12-25."
        : null,
  };
}

/** Doba w strefie użytkownika (23–25 h przy zmianie czasu) jako pytanie do API. */
export function pytanieDziennika(s: Szukanie, strefa: string): PytanieDziennika | null {
  const od = poczatekDnia(s.dzien, strefa);
  if (s.blad !== null || od === null) return null;
  // 26 h po północy to zawsze następny dzień, także gdy doba ma 25 h
  const nastepny = poczatekDnia(dzienPola(od + 26 * 3_600_000, strefa), strefa);
  if (nastepny === null) return null;
  return {
    from_ms: od,
    to_ms: nastepny,
    show: s.pokaz,
    ...(s.waluta ? { symbol: `${s.waluta}-USDT` } : {}),
    ...(s.przed === null ? {} : { before: s.przed }),
  };
}

export function adresDziennika(s: Szukanie, zmiana: { przed?: number; wpis?: number }): string {
  const q = new URLSearchParams({ dzien: s.dzien, pokaz: s.pokaz });
  if (s.waluta) q.set("waluta", s.waluta);
  const przed = zmiana.przed ?? s.przed;
  if (przed !== null) q.set("przed", String(przed));
  if (zmiana.wpis) q.set("wpis", String(zmiana.wpis));
  return `/mozg?${q}#${zmiana.wpis ? "biurko-wpis" : "biurko-dziennik"}`;
}

const KONCE: Record<string, string> = {
  target: "cel",
  stop: "stop",
  time: "koniec czasu",
  expired: "zlecenie bez wypełnienia",
  cancelled: "zlecenie wycofane",
  flatten: "zamknięcie na polecenie",
  gap: "brak świec z giełdy",
};

export type Wpis = BrainDecisions["entries"][number];

export const koniecTransakcji = (k: string): string => KONCE[k] ?? k;

/** Jedno zdanie o zdarzeniu, które nie jest decyzją. */
export function opisZdarzenia(w: Wpis): string {
  const e = w.event;
  const kto =
    e?.source === "panel" ? " z panelu" : e?.source === "server" ? " poleceniem na serwerze" : "";
  switch (w.kind) {
    case "start":
      return `Start: kapitał wirtualny ${kwota(e?.value ?? 0)}.`;
    case "unreadable":
      return "Nieczytelny wpis: jest uszkodzony albo pochodzi z innej wersji. Reszta dnia jest pełna.";
    case "cash":
      return `Zmiana kapitału wirtualnego o ${kwota(e?.value ?? 0)}.`;
    case "stop":
      return `Zatrzymanie${kto}${e?.close_positions ? " z zamknięciem pozycji" : ""}.`;
    case "restart":
      return `Wznowienie${kto}.`;
    case "reduce_risk":
      return `Zmniejszenie ryzyka${kto}: limity o połowę niższe.`;
    case "limit": {
      const nazwa = e?.limit ?? "";
      const ile = e?.value ?? 0;
      const wartosc = nazwa === "max_positions" ? liczba(ile, 0) : String(ile).replace(".", ",");
      return `Zmiana limitu${kto}: ${nazwaLimitu(nazwa)} = ${wartosc}. Luźniejszy działa po 24 h.`;
    }
    default:
      return e?.late ? `Opłata poznana po zamknięciu transakcji: ${kwota(e.late)}.` : "";
  }
}

/** Kiedy: jedna chwila albo zakres minut z liczbą decyzji. */
export function kiedy(w: Wpis, strefa: string): string {
  const koniec = czas(chwila(w.at_ms), strefa);
  return w.minutes === 1
    ? koniec
    : `${czas(chwila(w.from_ms), strefa)} – ${koniec} (decyzji: ${liczba(w.minutes, 0)})`;
}

export const ODTWORZENIE: Record<BrainDecision["replay"], string> = {
  same: "Policzona od nowa z zapisanych danych: wynik jest ten sam.",
  other_version:
    "Tę decyzję podjęła inna wersja silnika, więc obecna jej nie liczy od nowa. Odtwarza ją polecenie na serwerze w tamtej wersji.",
  different:
    "Uwaga: tej decyzji nie da się potwierdzić. Wpis zmieniono po zapisaniu albo silnik ma błąd.",
};

// --- pogoda rynkowa -----------------------------------------------------------------------

type Pogoda = BrainDesk["weather"];
export type Odcinek = Pogoda["history"][number];

const STANY: Record<Odcinek["name"], string> = {
  calm_up: "spokojny wzrost",
  hot_up: "przegrzany wzrost",
  range: "rynek boczny",
  down: "spadek",
  panic: "panika",
  unknown: "stan nieznany",
  off: "mózg nie działał",
};

export const nazwaStanu = (n: Odcinek["name"]): string => STANY[n];

/** Zdanie o stanie rynku teraz i o tym, co w nim wolno. Gdy ostatniej decyzji nie ma albo nie da
 * się jej odczytać, mówi to samo co światło „stan rynku”. */
export function zdaniePogody(
  p: Pogoda,
  swiatlo: BrainDesk["lights"][number] | undefined,
  strefa: string,
): string {
  if (!p.now)
    return swiatlo?.state === "unknown"
      ? swiatlo.text
      : "Mózg nie zna teraz stanu rynku, więc odrzuca każdą okazję.";
  const { name, since_ms, from_start, steady, allowed } = p.now;
  const od = from_start
    ? `co najmniej od ${czas(chwila(since_ms), strefa)}`
    : `od ${czas(chwila(since_ms), strefa)}`;
  const chwiejny = steady ? "" : " Stan jest chwiejny, więc mózg ryzykuje o połowę mniej.";
  const wolno =
    allowed.length === 0
      ? "Mózg nie otwiera teraz niczego nowego."
      : `Mózg może szukać: ${allowed
          .map(
            (a) =>
              `${nazwaStrategii(a.family)} ${a.direction === "long" ? "na wzrost" : "na spadek"}`,
          )
          .join(", ")}.`;
  return `Rynek: ${STANY[name]}, ${od}.${chwiejny} ${wolno}`;
}

export const godziny = (o: Odcinek): number => (o.to_ms - o.from_ms) / 3_600_000;

/** Ile czasu rynek spędził w każdym stanie, od najdłuższego. */
export function podsumowaniePogody(
  historia: Odcinek[],
): { stan: string; godziny: number; udzial: number }[] {
  const suma = new Map<Odcinek["name"], number>();
  for (const o of historia) suma.set(o.name, (suma.get(o.name) ?? 0) + godziny(o));
  const razem = [...suma.values()].reduce((a, b) => a + b, 0);
  return [...suma]
    .map(([n, g]) => ({ stan: STANY[n], godziny: g, udzial: razem > 0 ? g / razem : 0 }))
    .sort((a, b) => b.godziny - a.godziny);
}

// --- światła ------------------------------------------------------------------------------

type Swiatlo = BrainDesk["lights"][number];

export const NAZWY_SWIATEL: Record<Swiatlo["name"], string> = {
  data: "Dane",
  regime: "Stan rynku",
  exchange: "Giełda",
  risk: "Ryzyko",
};

/** Słowo i znane już barwy ryzyka; „nie wiadomo” bez barwy. */
export const SWIATLA: Record<Swiatlo["state"], { slowo: string; klasa: string }> = {
  ok: { slowo: "w porządku", klasa: "plakietka plakietka--ryzyko-niskie" },
  warn: { slowo: "uwaga", klasa: "plakietka plakietka--ryzyko-podwyzszone" },
  bad: { slowo: "stoi", klasa: "plakietka plakietka--ryzyko-wysokie" },
  unknown: { slowo: "nie wiadomo", klasa: "plakietka" },
};

/** Dane wejściowe decyzji jako pary nazwa–wartość. */
export function daneDecyzji(d: BrainDecision): [string, string][] {
  const brak = "brak";
  return [
    ["Stan rynku", d.regime === null ? "nieznany" : STANY[d.regime]],
    ["Wiek ceny BTC", d.data_age_ms === null ? brak : `${liczba(d.data_age_ms / 1000, 0)} s`],
    ["Ruch BTC w 15 min", d.btc_move_15m === null ? brak : procent(d.btc_move_15m, 2)],
    ["Kurs USDC do USDT", d.stablecoin_price === null ? brak : liczba(d.stablecoin_price, 4)],
    [
      "Giełda",
      d.exchange_ok === null ? "nie wiadomo" : d.exchange_ok ? "odpowiadała" : "nie odpowiadała",
    ],
    ["Kapitał wirtualny", kwota(d.equity)],
    ["Otwarte pozycje i zlecenia", liczba(d.open_positions, 0)],
    ["Okazje w tej minucie", liczba(d.opportunities, 0)],
  ];
}
