// Atrapa API v1 do testów panelu (Playwright) i podglądu lokalnego. Odpowiedzi to prawdziwe
// odpowiedzi staging z 05.12.2026 (e2e/fixtures; `indicators-*` i `brier_by_day` w `metrics-*`
// zapisane z api.goatcash.app po wdrożeniu tych punktów, 05.12.2026 ok. 15:30 UTC, wskaźniki
// tylko dla godzin świec z atrapy), przesunięte w czasie tak, żeby ostatnia
// ocena była z bieżącej godziny (panel pokazuje ocenę starszą niż 2 h jako nieaktualną).
// Scenariusz (stan widoku) ustawia test: POST /__scenariusz {"nazwa": "..."}.
import { createPublicKey, randomUUID, verify } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";

const KATALOG = path.join(import.meta.dirname, "fixtures");
const ODNIESIENIE = Date.parse("2026-12-05T11:00:00Z");
const GODZINA = 3_600_000;
const BTC = "2aa59170-4043-1bce-2e3f-7dec46717990";
const ETH = "5748fec5-6da9-cc4a-d82b-e5065796569c";
const SYMBOL = { [BTC]: "BTC", [ETH]: "ETH" };
export const SCENARIUSZE = [
  "dane",
  "braki",
  "pusto",
  "blad",
  "ocena-stara",
  "wolno",
  "backtest-blad",
  "backtest-bez-transakcji",
  "backtest-brak-danych",
  "backtest-zajety",
  // celowo niezgodny z OpenAPI (cena nie jest liczbą): tylko do widoku błędu aplikacji
  // (`app/error.tsx`, drugi audyt E12b, U9); poza kontrolą scripts/web_fixtures_check.py
  "awaria-widoku",
  // funkcje AI i konto (E12c, G12p2): limit wyczerpany (429) i model niedostępny
  "ai-limit",
  "ai-niedostepne",
  // usunięcie konta przy nieświeżej sesji: zegar atrapy 25 h po `sat` (403 jak w API;
  // recenzja logowania panelu, F10)
  "konto-niesweze",
  // audyt końcowy 09.12.2026 (F3): werdykt ze stroną (BTC ▲, ETH ▼) i konto bez obserwowanych
  // aktywów i strategii
  "werdykt",
  "konto-puste",
];

let scenariusz = "dane";
// Atrapa poczty (rejestracja e-mailem, G6p2): panel z `GOATCASH_AUTH_TEST_MAIL` wysyła tu
// wiadomości w formacie Resend (`POST /emails`); test czyta je z `GET /__poczta` (i czyści
// `DELETE /__poczta`). Poza dziennikiem zadań API (to nie są wywołania API).
const poczta = [];
// najdłuższe opóźnienie odpowiedzi w scenariuszu „wolno” (stany.spec.ts czeka na dane 15 s)
const WOLNO_MAKS_MS = 12_000;
const zadania = [];

function plik(nazwa) {
  return JSON.parse(readFileSync(path.join(KATALOG, `${nazwa}.json`), "utf-8"));
}

function przesuniecie() {
  return Math.floor(Date.now() / GODZINA) * GODZINA - ODNIESIENIE;
}

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$/;

export function przesun(wartosc, ms) {
  if (typeof wartosc === "string" && ISO.test(wartosc)) {
    return new Date(Date.parse(wartosc) + ms).toISOString().replace(".000Z", "Z");
  }
  if (Array.isArray(wartosc)) return wartosc.map((w) => przesun(w, ms));
  if (wartosc && typeof wartosc === "object") {
    return Object.fromEntries(Object.entries(wartosc).map(([k, w]) => [k, przesun(w, ms)]));
  }
  return wartosc;
}

// Tytuły i treści błędów jak w prawdziwym API (services/platform/.../http_api/errors.py
// i trasy); zgodność sprawdza scripts/web_fixtures_check.py (drugi audyt E12b, U2).
const TYTULY = {
  400: "Niepoprawne zapytanie",
  404: "Nie znaleziono",
  405: "Metoda niedozwolona",
  413: "Zbyt duże zapytanie",
  401: "Wymagane zalogowanie",
  403: "Brak dostępu",
  422: "Niepoprawne parametry zapytania",
  429: "Za dużo zapytań",
  500: "Błąd serwera",
  501: "Jeszcze nie zaimplementowane",
  503: "Usługa chwilowo niedostępna",
};

function problem(status, detail) {
  const cialo = { type: "about:blank", title: TYTULY[status], status };
  return {
    status,
    cialo: detail === undefined ? cialo : { ...cialo, detail },
    typ: "application/problem+json",
  };
}

const NIE_MA = problem(404);
const NIE_MA_AKTYWA = problem(404, "Nie ma aktywa o tym identyfikatorze.");
const NIE_MA_AGENTA = problem(404, "Nie ma agenta o tej nazwie.");
const BRAK_OCENY = problem(404, "Brak aktualnej oceny tego aktywa dla horyzontu.");
const AWARIA = problem(503, "Dane rynkowe są chwilowo niedostępne.");
const MALO_HISTORII = problem(404, "Za mało historii cen tej pary (potrzeba 30 dni).");

// Sygnały E19 (ADR-0011): w „dane” przykładowy aktywny sygnał BTC i dwa rozliczone (ETH),
// w „pusto” stan po S0: wszystkie typy wyłączone, „Brak sygnału” z powodem. Pliki z
// prawdziwej aplikacji API (scripts/web_signal_fixtures.py), zgodność: web_fixtures_check.py.
function sygnaly(rodzaj) {
  return plik(scenariusz === "pusto" ? `${rodzaj}-brak` : rodzaj);
}

function sygnalAktywa(symbol) {
  if (scenariusz === "pusto" || !["BTC", "ETH"].includes(symbol)) {
    return { ...plik("signal-BTC-brak"), asset: symbol };
  }
  return plik(`signal-${symbol}`);
}

function przeglad() {
  const dane = plik("overview");
  if (scenariusz === "pusto") return { ...dane, items: [] };
  if (scenariusz === "awaria-widoku") {
    const [a, ...reszta] = dane.items;
    return { ...dane, items: [{ ...a, close: "nie-liczba" }, ...reszta] };
  }
  if (scenariusz === "braki") {
    const [a, b, c, d, ...reszta] = dane.items;
    return {
      ...dane,
      items: [
        { ...a, change_24h: null, volume_24h: null },
        { ...b, dq_status: "stale" },
        { ...c, dq_status: "down" },
        { ...d, assessment: null },
        ...reszta,
      ],
    };
  }
  if (scenariusz === "werdykt") {
    return {
      ...dane,
      items: dane.items.map((i) => {
        const k = KIERUNEK[i.asset.symbol];
        return k && i.assessment
          ? { ...i, assessment: { ...i.assessment, direction: k.direction, p_up: k.p_up } }
          : i;
      }),
    };
  }
  // API nie zwraca oceny starszej niż 2 h: w przeglądzie jest wtedy `assessment: null`
  if (scenariusz === "ocena-stara") {
    return { ...dane, items: dane.items.map((i) => ({ ...i, assessment: null })) };
  }
  return dane;
}

function ocena(symbol) {
  const dane = plik(`assessment-${symbol}`);
  // API odpowiada wtedy 404 „Brak aktualnej oceny…”, a nie starą oceną z kodem 200
  if (scenariusz === "pusto" || scenariusz === "ocena-stara") return null;
  if (scenariusz === "braki") {
    return {
      ...dane,
      quantiles: null,
      missing_agents: ["historical"],
      messages: [
        ...dane.messages.filter((m) => m.id !== "scenariusze"),
        {
          id: "brak_agenta",
          kind: "podpowiedź",
          text: "Ocena bez agenta: historical (brak dowodu).",
        },
      ],
    };
  }
  const k = KIERUNEK[symbol];
  if (scenariusz === "werdykt" && k) {
    // przewaga sprawdzona na historii (agent ML, nie częstość): strona wzrostu albo spadku
    return {
      ...dane,
      direction: k.direction,
      p_up: k.p_up,
      method: "best_agent",
      source_agent: "ml_forecaster",
      messages: dane.messages.filter((m) => m.id !== "metoda_czestosc"),
    };
  }
  return dane;
}

const KIERUNEK = {
  BTC: { direction: "up", p_up: 0.6123 },
  ETH: { direction: "down", p_up: 0.3871 },
};

function dowody(symbol) {
  const dane = plik(`evidence-${symbol}`);
  if (scenariusz === "pusto") return { items: [], next_cursor: null };
  if (scenariusz === "braki") {
    return {
      ...dane,
      items: dane.items.map((e) =>
        e.agent.name === "historical" ? { ...przesun(e, -27 * GODZINA), status: "expired" } : e,
      ),
    };
  }
  return dane;
}

/** Perspektywa 24 h (poprawki interfejsu 10.12.2026): plik policzony przez API
 * (`goatcash.http_api.outlook.build`) z atrapy oceny, dowodu Ryzyka i świec dziennych; czas
 * i identyfikator z bieżącej oceny. Bez kwantyli (scenariusz „braki”): bez zakresu i szans. */
function perspektywa(symbol) {
  const o = ocena(symbol);
  if (!o) return null;
  const dane = plik(`outlook-${symbol}`);
  const bez = o.quantiles === null ? { range_80: null, drop: null, rise: null } : {};
  return { ...dane, as_of: o.as_of, assessment_id: o.assessment_id, ...bez };
}

function swiece(symbol, interwal) {
  const dane = plik(`candles-${symbol}-${interwal}`);
  if (scenariusz === "pusto") return { items: [], next_cursor: null };
  // luka: brak świec nr 20–22 od końca (lista jest od najnowszej)
  if (scenariusz === "braki")
    return { ...dane, items: dane.items.filter((_, i) => i < 20 || i > 22) };
  return dane;
}

function wskazniki(symbol, interwal) {
  const dane = plik(`indicators-${symbol}-${interwal}`);
  if (scenariusz === "pusto") return { ...dane, items: [] };
  if (scenariusz === "braki")
    return { ...dane, items: dane.items.filter((_, i) => i < 20 || i > 22) };
  return dane;
}

const PUSTY_BLOK = {
  n: 0,
  enough: false,
  brier: null,
  log_loss: null,
  ece: null,
  pinball: null,
  coverage_90: null,
  coverage_50: null,
  brier_baseline_50: null,
  brier_baseline_freq: null,
  experimental: null,
  calibration: [],
  by_regime: [],
};

function metryki(nazwa) {
  const dane = plik(`metrics-${nazwa}`);
  if (scenariusz === "pusto") {
    return {
      ...dane,
      live: PUSTY_BLOK,
      live_all_hours: PUSTY_BLOK,
      walk_forward: null,
      walk_forward_period: null,
      brier_by_day: [],
    };
  }
  if (scenariusz === "braki" && nazwa === "trend") {
    return {
      ...dane,
      live: { ...PUSTY_BLOK, n: 12 },
      walk_forward: null,
      walk_forward_period: null,
      brier_by_day: [],
    };
  }
  return dane;
}

function backtest(cialo) {
  if (scenariusz === "backtest-blad") {
    // treść błędu nie jest przesuwana w czasie: bieżąca ostatnia pełna godzina
    const godzina = new Date(Math.floor(Date.now() / GODZINA) * GODZINA);
    const iso = godzina.toISOString().replace(".000Z", "+00:00");
    return problem(422, `end: najpóźniej ostatnia pełna godzina (${iso}).`);
  }
  if (scenariusz === "backtest-zajety") {
    return problem(503, "Trwają już 2 backtesty; ponowna próba możliwa za 10 s.");
  }
  if (scenariusz === "backtest-brak-danych") {
    return problem(422, "Brak świec referencyjnych aktywa w zakresie testu.");
  }
  const typ = cialo?.strategy?.type;
  const nazwa =
    typ === "ema_cross"
      ? "backtest-ema"
      : typ === "assessment_threshold"
        ? "backtest-thr"
        : "backtest-buy";
  const dane = plik(nazwa);
  if (scenariusz === "backtest-bez-transakcji") {
    const metrics = {
      ...dane.result.metrics,
      trades: 0,
      win_rate: null,
      profit_factor: null,
      total_return: 0,
      cagr: 0,
      sharpe: null,
      sortino: null,
      max_drawdown: 0,
      max_drawdown_duration_hours: 0,
      exposure: 0,
      volatility: 0,
    };
    const equity = dane.result.equity.map((p) => ({
      ...p,
      equity: dane.initial_capital,
      drawdown: 0,
    }));
    return {
      status: 200,
      cialo: {
        ...dane,
        result: {
          ...dane.result,
          final_capital: dane.initial_capital,
          metrics,
          equity,
          trades: [],
        },
      },
    };
  }
  return { status: 200, cialo: dane };
}

// Konto i funkcje AI (E12c): token z panelu (Better Auth, wtyczka jwt) sprawdzany jak
// w API: EdDSA z JWKS panelu, `aud`, `iss`, `exp`, `sub`, `sat`. Bez poprawnego tokena 401.
const JWKS = process.env.ATRAPA_JWKS ?? "http://127.0.0.1:3210/api/auth/jwks";
const WYSTAWCA = process.env.ATRAPA_ISSUER ?? "http://127.0.0.1:3210";
let klucze = new Map();
let dokumentJwks = null;
// Ostatni przyjęty token i JWKS panelu: `scripts/auth_token_check.py` sprawdza nimi, że
// prawdziwy weryfikator API (`goatcash.users.api.Verifier`) przyjmuje token z Better Auth
// (klucz testowy z pamięci panelu, ważny 15 min; plik w katalogu wyników testów).
const ZAPIS_JWT =
  process.env.ATRAPA_ZAPIS_JWT ?? path.join(import.meta.dirname, ".out", "zgodnosc-jwt.json");
const usuniete = new Set();
// zapisy kont w pamięci (jak API: lista obserwowanych zastępowana w całości, strategie
// dopisywane); konto bez zapisu widzi dane z plików
const obserwowaneKont = new Map();
const strategieKont = new Map();
// usunięte strategie per konto (także z danych atrapy), jak `DELETE /v1/me/strategies/{id}`
const usunieteStrategie = new Map();

function zapiszObserwowane(sub, cialo) {
  const lista = cialo?.assets;
  if (!Array.isArray(lista) || lista.length > 20 || lista.some((id) => !SYMBOL[id]))
    return problem(422, "assets: nieznane aktywo albo więcej niż 20 pozycji");
  obserwowaneKont.set(sub, [...new Set(lista)]);
  return { status: 200, cialo: { assets: obserwowaneKont.get(sub) } };
}

function strategieKonta(sub) {
  const usuniete = usunieteStrategie.get(sub) ?? new Set();
  return [...plik("strategies").items, ...(strategieKont.get(sub) ?? [])].filter(
    (x) => !usuniete.has(x.id),
  );
}

function zapiszStrategie(sub, cialo) {
  const { name, strategy, costs } = cialo ?? {};
  if (typeof name !== "string" || name.length < 1 || name.length > 80)
    return problem(422, "name: od 1 do 80 znaków");
  if (typeof strategy?.type !== "string" || typeof costs !== "object" || costs === null)
    return problem(422, "strategy: niepoprawna konfiguracja");
  const zapis = { id: randomUUID(), name, strategy, costs, created_at: new Date().toISOString() };
  strategieKont.set(sub, [...(strategieKont.get(sub) ?? []), zapis]);
  return { status: 201, cialo: zapis };
}

async function kluczPubliczny(kid) {
  if (!klucze.has(kid)) {
    const odp = await fetch(JWKS);
    dokumentJwks = await odp.json();
    const { keys } = dokumentJwks;
    klucze = new Map(keys.map((k) => [k.kid, createPublicKey({ key: k, format: "jwk" })]));
  }
  return klucze.get(kid) ?? null;
}

export async function sprawdzToken(naglowek) {
  const token = /^Bearer ([\w-]+\.[\w-]+\.[\w-]+)$/.exec(naglowek ?? "")?.[1];
  if (!token) return null;
  const [h, p, podpis] = token.split(".");
  try {
    const glowa = JSON.parse(Buffer.from(h, "base64url").toString("utf-8"));
    if (glowa.alg !== "EdDSA") return null;
    const klucz = await kluczPubliczny(glowa.kid);
    if (!klucz || !verify(null, Buffer.from(`${h}.${p}`), klucz, Buffer.from(podpis, "base64url")))
      return null;
    const c = JSON.parse(Buffer.from(p, "base64url").toString("utf-8"));
    const aud = Array.isArray(c.aud) ? c.aud : [c.aud];
    const teraz = Date.now() / 1000;
    if (!aud.includes("goatcash-api") || c.iss !== WYSTAWCA || !(c.exp > teraz)) return null;
    if (typeof c.sub !== "string" || typeof c.sat !== "number" || usuniete.has(c.sub)) return null;
    mkdirSync(path.dirname(ZAPIS_JWT), { recursive: true });
    writeFileSync(
      ZAPIS_JWT,
      JSON.stringify({ token, jwks: dokumentJwks, issuer: WYSTAWCA, sub: c.sub }),
    );
    return c;
  } catch {
    return null;
  }
}

const BEZ_TOKENA = problem(401, "Wymagane zalogowanie (token Bearer z panelu GoatCash).");
const NIESWIEZA = problem(
  403,
  "Usunięcie konta wymaga świeżej sesji: wyloguj się i zaloguj ponownie.",
);
const LIMIT = {
  ...problem(429, "Limit zapytań wyczerpany. Spróbuj ponownie za 2 min."),
  naglowki: {
    "retry-after": "120",
    "ratelimit-policy": '"uzytkownik";q=20;w=3600',
    ratelimit: '"uzytkownik";r=0;t=120',
  },
};

function czat(pytanie) {
  if (scenariusz === "ai-niedostepne") return plik("chat-unavailable");
  const p = pytanie ?? "";
  if (/porad|kupi|sprzeda/i.test(p)) return plik("chat-declined");
  // pojęcia ze świata kryptowalut: odpowiedź z wiedzy ogólnej (source "general")
  if (/czym jest|co to jest|na czym polega/i.test(p)) return plik("chat-general");
  return plik("chat-answered");
}

function szkic(zdanie) {
  if (scenariusz === "ai-niedostepne") return plik("draft-unavailable");
  if (/porad|kupi|sprzeda/i.test(zdanie ?? "")) return plik("draft-declined");
  if (/5000/.test(zdanie ?? "")) return plik("draft-invalid");
  return plik("draft-ready");
}

async function trasaKonta(metoda, s, cialo, naglowki) {
  const c = await sprawdzToken(naglowki.authorization);
  if (!c) return BEZ_TOKENA;
  if (s === "/v1/me" && metoda === "GET") return { status: 200, cialo: plik("me") };
  if (s === "/v1/me/watchlist" && metoda === "GET") {
    const zapis = obserwowaneKont.get(c.sub);
    return { status: 200, cialo: zapis ? { assets: zapis } : plik("watchlist") };
  }
  if (s === "/v1/me/watchlist" && metoda === "PUT") return zapiszObserwowane(c.sub, cialo);
  if (s === "/v1/me/strategies" && metoda === "GET")
    return { status: 200, cialo: { items: strategieKonta(c.sub) } };
  const strategia = /^\/v1\/me\/strategies\/([0-9a-f-]{36})$/.exec(s);
  if (strategia && metoda === "DELETE") {
    // jak API: cudza albo już usunięta strategia daje 404
    if (!strategieKonta(c.sub).some((x) => x.id === strategia[1]))
      return problem(404, "Nie ma takiej strategii.");
    usunieteStrategie.set(c.sub, new Set([...(usunieteStrategie.get(c.sub) ?? []), strategia[1]]));
    return { status: 204, cialo: null };
  }
  if (s === "/v1/me/strategies" && metoda === "POST") return zapiszStrategie(c.sub, cialo);
  if (s === "/v1/me" && metoda === "DELETE") {
    // jak API (`account.delete_me`): sesja utworzona najwyżej 24 h temu (claim `sat`)
    const teraz = Date.now() / 1000 + (scenariusz === "konto-niesweze" ? 25 * 3600 : 0);
    if (typeof c.sat !== "number" || teraz - c.sat > 24 * 3600) return NIESWIEZA;
    usuniete.add(c.sub);
    return { status: 204, cialo: null };
  }
  if (scenariusz === "ai-limit") return LIMIT;
  if (s === "/v1/chat" && metoda === "POST") return { status: 200, cialo: czat(cialo?.question) };
  if (s === "/v1/strategy-drafts" && metoda === "POST")
    return { status: 200, cialo: szkic(cialo?.sentence) };
  return NIE_MA;
}

const BRAK_WYJASNIENIA = problem(
  404,
  "Brak aktualnego wyjaśnienia prognozy modelu dla tego aktywa.",
);
const BRAK_NARRACJI = problem(404, "Brak aktualnej narracji tego aktywa.");

function aiAktywa(symbol, rodzaj) {
  const brak = rodzaj === "explanation" ? BRAK_WYJASNIENIA : BRAK_NARRACJI;
  if (symbol !== "BTC" || scenariusz === "pusto" || scenariusz === "ocena-stara") return brak;
  if (rodzaj === "explanation") return { status: 200, cialo: plik("explanation-BTC") };
  const nazwa = scenariusz === "ai-niedostepne" ? "narrative-BTC-szablon" : "narrative-BTC";
  return { status: 200, cialo: plik(nazwa) };
}

/** Scenariusz „konto-puste”: konto bez obserwowanych aktywów i strategii (stany pustych list). */
async function kontoPuste(metoda, s, naglowki) {
  if (scenariusz !== "konto-puste" || metoda !== "GET") return null;
  if (!(await sprawdzToken(naglowki.authorization))) return null;
  if (s === "/v1/me/watchlist") return { status: 200, cialo: { assets: [] } };
  if (s === "/v1/me/strategies") return { status: 200, cialo: { items: [] } };
  return null;
}

async function trasa(metoda, url, cialo, naglowki) {
  const s = url.pathname;
  if (s === "/v1/health") return { status: 200, cialo: { status: "ok", version: "atrapa" } };
  // lista agentów pochodzi z konfiguracji, nie z bazy: prawdziwe API nie zwraca tu 503
  if (s === "/v1/agents") return { status: 200, cialo: plik("agents") };
  if (s === "/v1/me" || s.startsWith("/v1/me/") || s === "/v1/chat" || s === "/v1/strategy-drafts")
    return (await kontoPuste(metoda, s, naglowki)) ?? trasaKonta(metoda, s, cialo, naglowki);
  if (scenariusz === "blad") return AWARIA;
  if (s === "/v1/market/overview") return { status: 200, cialo: przeglad() };
  if (s === "/v1/assets") return { status: 200, cialo: plik("assets") };
  if (s === "/v1/backtests" && metoda === "POST") return backtest(cialo);
  if (s === "/v1/signals") return { status: 200, cialo: sygnaly("signals") };
  if (s === "/v1/signals/history") return { status: 200, cialo: sygnaly("signals-history") };
  if (s === "/v1/signals/shadow") return { status: 200, cialo: sygnaly("shadow") };
  // Mózg AI, krok M1 (decyzja M39): stan zbierania danych na żywo; „pusto” = proces jeszcze
  // nie zapisał stanu. Pliki z prawdziwej aplikacji API na danych z test_api_brain.py.
  if (s === "/v1/brain/data-status")
    return {
      status: 200,
      cialo: plik(scenariusz === "pusto" ? "brain-data-status-brak" : "brain-data-status"),
    };
  const m = s.match(/^\/v1\/agents\/([a-z0-9_]+)\/metrics$/);
  if (m) {
    try {
      return { status: 200, cialo: metryki(m[1]) };
    } catch {
      return NIE_MA_AGENTA;
    }
  }
  const a = s.match(
    /^\/v1\/assets\/([0-9a-f-]{36})(?:\/(assessment|outlook|evidence|candles|indicators|explanation|narrative|signal|future))?$/,
  );
  if (a) {
    const symbol = SYMBOL[a[1]];
    if (!symbol) return NIE_MA_AKTYWA;
    const interwal = url.searchParams.get("timeframe");
    switch (a[2]) {
      case undefined:
        return { status: 200, cialo: plik(`asset-${symbol}`) };
      case "assessment": {
        const o = ocena(symbol);
        return o ? { status: 200, cialo: o } : BRAK_OCENY;
      }
      case "outlook": {
        const o = perspektywa(symbol);
        return o ? { status: 200, cialo: o } : BRAK_OCENY;
      }
      case "evidence":
        return { status: 200, cialo: dowody(symbol) };
      case "signal":
        return { status: 200, cialo: sygnalAktywa(symbol) };
      case "future": {
        const h = url.searchParams.get("horizon") ?? "24h";
        if (!["24h", "7d"].includes(h))
          return problem(422, "horizon: dozwolone wartości: '24h' albo '7d'");
        if (!["BTC", "ETH"].includes(symbol) || scenariusz === "pusto") return MALO_HISTORII;
        return { status: 200, cialo: plik(`future-${symbol}-${h}`) };
      }
      case "explanation":
      case "narrative":
        return aiAktywa(symbol, a[2]);
      case "candles":
      case "indicators":
        if (!["1h", "4h", "1d"].includes(interwal))
          return problem(422, "timeframe: dozwolone wartości: '1h', '4h' albo '1d'");
        return {
          status: 200,
          cialo: a[2] === "candles" ? swiece(symbol, interwal) : wskazniki(symbol, interwal),
        };
    }
  }
  return NIE_MA;
}

export function uruchom(port) {
  const serwer = createServer((req, res) => {
    const url = new URL(req.url ?? "/", "http://atrapa");
    const kawalki = [];
    req.on("data", (k) => kawalki.push(k));
    req.on("end", async () => {
      const tekst = Buffer.concat(kawalki).toString("utf-8");
      const cialo = tekst ? JSON.parse(tekst) : undefined;
      const odpowiedz = (status, dane, typ = "application/json") => {
        res.writeHead(status, { "content-type": typ });
        res.end(JSON.stringify(dane));
      };
      if (url.pathname === "/__scenariusz") {
        if (!SCENARIUSZE.includes(cialo?.nazwa))
          return odpowiedz(400, { blad: "nieznany scenariusz" });
        scenariusz = cialo.nazwa;
        zadania.length = 0;
        usuniete.clear();
        return odpowiedz(200, { nazwa: scenariusz });
      }
      if (url.pathname === "/__zadania") return odpowiedz(200, zadania);
      if (url.pathname === "/emails" && req.method === "POST") {
        if (req.headers.authorization) return odpowiedz(400, { blad: "atrapa bez klucza" });
        const ok =
          typeof cialo?.from === "string" &&
          Array.isArray(cialo?.to) &&
          cialo.to.length === 1 &&
          typeof cialo?.subject === "string" &&
          typeof cialo?.text === "string" &&
          typeof cialo?.html === "string";
        if (!ok) return odpowiedz(422, { blad: "niepoprawna wiadomość" });
        poczta.push({ do: cialo.to[0], temat: cialo.subject, tekst: cialo.text, html: cialo.html });
        return odpowiedz(200, { id: `atrapa-${poczta.length}` });
      }
      if (url.pathname === "/__poczta") {
        if (req.method === "DELETE") poczta.length = 0;
        return odpowiedz(200, poczta);
      }
      zadania.push({
        metoda: req.method,
        sciezka: url.pathname + url.search,
        cialo,
        // tylko czy był token i adres klienta (bez wartości tokena w dzienniku atrapy)
        token: Boolean(req.headers.authorization),
        ip: req.headers["x-goatcash-client-ip"] ?? null,
      });
      const wynik = await trasa(req.method, url, cialo, req.headers);
      const wyslij = () => {
        if (wynik.status === 204) {
          res.writeHead(204);
          return res.end();
        }
        for (const [k, w] of Object.entries(wynik.naglowki ?? {})) res.setHeader(k, w);
        odpowiedz(wynik.status, przesun(wynik.cialo, przesuniecie()), wynik.typ);
      };
      // „wolno”: odpowiedź czeka, aż test zmieni scenariusz, najdłużej 12 s, więc szkielet
      // ładowania stoi przez całe kontrole banera, axe i tekstu (U9). Stałe 6 s nie
      // wystarczało na macOS w CI: axe kończył się po zniknięciu szkieletu (E12d, PR 3).
      if (scenariusz === "wolno") {
        const od = Date.now();
        const czekaj = () => {
          if (scenariusz !== "wolno" || Date.now() - od >= WOLNO_MAKS_MS) wyslij();
          else setTimeout(czekaj, 100);
        };
        setTimeout(czekaj, 100);
      } else wyslij();
    });
  });
  serwer.listen(port, "127.0.0.1");
  return serwer;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.env.ATRAPA_PORT ?? 4010);
  uruchom(port);
  console.log(`atrapa API: http://127.0.0.1:${port}`);
}
