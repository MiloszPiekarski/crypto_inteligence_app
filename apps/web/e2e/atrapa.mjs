// Atrapa API v1 do testów panelu (Playwright) i podglądu lokalnego. Odpowiedzi to prawdziwe
// odpowiedzi staging z 05.12.2026 (e2e/fixtures; `indicators-*` i `brier_by_day` w `metrics-*`
// zapisane z api.goatcash.app po wdrożeniu tych punktów, 05.12.2026 ok. 15:30 UTC, wskaźniki
// tylko dla godzin świec z atrapy), przesunięte w czasie tak, żeby ostatnia
// ocena była z bieżącej godziny (panel pokazuje ocenę starszą niż 2 h jako nieaktualną).
// Scenariusz (stan widoku) ustawia test: POST /__scenariusz {"nazwa": "..."}.
import { createHash, createPublicKey, generateKeyPairSync, randomUUID, verify } from "node:crypto";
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
  // czat z włączoną pamięcią rozmów: token `context` w odpowiedzi (kontrakt rozmowy 05, #478)
  "czat-pamiec",
  // usunięcie konta przy nieświeżej sesji: zegar atrapy 25 h po `sat` (403 jak w API;
  // recenzja logowania panelu, F10)
  "konto-niesweze",
  // audyt końcowy 09.12.2026 (F3): werdykt ze stroną (BTC ▲, ETH ▼) i konto bez obserwowanych
  // aktywów i strategii
  "werdykt",
  "konto-puste",
  // pełny E6 (rozmowa 02): zalogowany ma rolę administratora (panel administratora), konto
  // zablokowane przez administratora (403 poza podglądem konta, wycofaniem zgody i usunięciem)
  // oraz magazyn kont niedostępny (503 na `/v1/me*` i `/v1/admin/*`)
  "konto-admin",
  "konto-zablokowane",
  "konto-awaria",
  // zgoda na prywatność udzielona na poprzednią wersję tekstu (recenzja panelu, R4)
  "zgoda-stara",
  // E18 (rozmowa 11): skaner Solana bez klucza RPC (503) i skan niepełny
  "skaner-brak-klucza",
  "skaner-niepelny",
  // E21b (BA8): administrator, a mózg jeszcze nie zaczął pracy, przestał działać, wpisu z decyzją
  // i z wynikiem nie da się odczytać albo baza nie odpowiada (503)
  "biurko-puste",
  "biurko-nie-dziala",
  "biurko-nieczytelne",
  "biurko-awaria",
];
const ADMINISTRATOR = [
  "konto-admin",
  "biurko-puste",
  "biurko-nie-dziala",
  "biurko-nieczytelne",
  "biurko-awaria",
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
  409: "Konflikt",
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

const TEKST_PORADY_API = plik("signal-BTC").disclaimer;

// Prognoza wahań (S27b): BTC z twierdzeniem „spokojniej” (wynik testu BTC z pliku typu
// `signals/config/wahania.json`), ETH z abstencją, reszta bez decyzji na dziś; „pusto”: brak
// decyzji. Kształt z OpenAPI (`getAssetVolatility`), zgodność: web_fixtures_check.py.
function wahania(symbol) {
  const zywo = { days: 0, statements: 0, hits: 0, status: "testowy", reason: null };
  const wspolne = {
    asset: symbol,
    target_day: null,
    made_at: null,
    side: null,
    range_yesterday: null,
    effect_median_ratio: null,
    test: null,
    live: zywo,
    model_version: "s27b-20806",
    disclaimer: TEKST_PORADY_API,
  };
  if (scenariusz === "pusto" || !["BTC", "ETH"].includes(symbol)) {
    return { ...wspolne, state: "brak_decyzji" };
  }
  const dzien = {
    target_day: "2026-12-06",
    made_at: "2026-12-06T00:05:00Z",
    range_yesterday: 0.112,
  };
  if (symbol === "ETH") return { ...wspolne, ...dzien, state: "abstencja" };
  return {
    ...wspolne,
    ...dzien,
    state: "prognoza",
    side: "spokojniej",
    effect_median_ratio: 0.6333,
    test: { period_from: "2024-01-01", period_to: "2026-12-17", n: 249, accuracy: 0.8233 },
  };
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
    // przewaga sprawdzona na historii (fuzja agentów, nie częstość): strona wzrostu albo
    // spadku; reguła awaryjna z jednym agentem spoza `DIRECTION_PROVEN` daje od decyzji S46
    // „brak przewagi”, więc scenariusz używa fuzji, jak prawdziwe API
    return {
      ...dane,
      direction: k.direction,
      p_up: k.p_up,
      method: "fusion",
      source_agent: null,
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

/** Jedno konto papierowe na użytkownika, ze stałym identyfikatorem (kontrola atrapy). */
export const ID_WIRTUALNEGO = "7b2d3c4e-5f60-4a71-8b82-c3d4e5f60718";
const kontaPapierowe = new Map();

/** `POST /v1/me/paper-accounts`: jak API, bez zysku w teście odmowa (tu: „kup i trzymaj”). */
function wlaczKontoPapierowe(sub, cialo) {
  const { name, request: r } = cialo ?? {};
  if (typeof name !== "string" || name.length < 1 || name.length > 80)
    return problem(422, "name: od 1 do 80 znaków");
  if (!SYMBOL[r?.asset_id] || typeof r.strategy?.type !== "string")
    return problem(422, "request: niepoprawna konfiguracja");
  if (r.strategy.type === "buy_and_hold")
    return problem(422, "Konto papierowe: strategia straciła w backteście.");
  const zapis = zapiszStrategie(sub, { name, strategy: r.strategy, costs: r.costs ?? {} }).cialo;
  zapis.id = ID_WIRTUALNEGO;
  const start = "2026-12-05T11:00:00Z";
  const backtest = {
    start: r.start,
    end: r.end,
    trades: 12,
    final_capital: 10900,
    final_capital_double_costs: 10300,
  };
  zapis.paper = {
    asset_id: r.asset_id,
    started_at: start,
    initial_capital: 10000,
    exits: r.exits ?? null,
    sizing: r.sizing ?? null,
    limits: r.limits ?? null,
    engine: "e11-dsl-2",
    backtest,
  };
  const costs = { taker_fee: 0.001, slippage: 0.0005 };
  const zlecenie = (ts, action, opens, price, reason) => ({
    ts,
    action,
    opens,
    quantity: price === null ? null : 0.1,
    price,
    fill: price,
    reason,
  });
  const konto = {
    id: zapis.id,
    name,
    asset: plik("assets").items.find((a) => a.id === r.asset_id),
    quote: "USDT",
    strategy: r.strategy,
    costs,
    started_at: start,
    until: "2026-12-06T11:00:00Z",
    initial_capital: 10000,
    equity: 10120,
    equity_double_costs: 10040,
    position: 0.1,
    orders: [
      zlecenie("2026-12-05T12:00:00Z", "buy", true, 100000, "entry"),
      zlecenie("2026-12-05T18:00:00Z", "sell", false, 101000, "signal"),
      zlecenie("2026-12-06T02:00:00Z", "buy", true, 100500, "entry"),
    ],
    orders_total: 3,
    pending: [zlecenie("2026-12-06T11:00:00Z", "sell", false, null, "signal")],
    curve: [{ ts: "2026-12-06T11:00:00Z", equity: 10120, drawdown: 0 }],
    backtest,
    ended: false,
    notes: [],
    label: "wirtualne, bez dowodu przewagi",
    disclaimer: "To nie jest porada inwestycyjna.",
  };
  kontaPapierowe.set(sub, konto);
  return { status: 201, cialo: konto };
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

// Scenariusz „czat-pamiec”: API z włączoną pamięcią rozmów (kontrakt rozmowy 05, PR #478).
// Token n-tej tury ma kształt z kontraktu; odpowiedź mówi, jaki token przyszedł z pytaniem.
const MAC = "m".repeat(43);
function czatZPamiecia(kontekst) {
  const tura = /^tura(\d+)\./.exec(kontekst ?? "");
  const n = tura ? Number(tura[1]) + 1 : 1;
  const wzor = plik("chat-answered");
  const przyszlo = typeof kontekst === "string" ? kontekst : "brak";
  return { ...wzor, answer: `${wzor.answer} [pamięć: ${przyszlo}]`, context: `tura${n}.${MAC}` };
}

function czat(pytanie, kontekst) {
  if (scenariusz === "ai-niedostepne") return plik("chat-unavailable");
  if (scenariusz === "czat-pamiec") return czatZPamiecia(kontekst);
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
  // okres spoza listy generatora (rozmowa 05, #496): podgląd z okresem domyślnym i `period_skipped`
  if (/przez \d+ dni/.test(zdanie ?? "")) return plik("draft-period-skipped");
  return plik("draft-ready");
}

// --- Pełny E6 (rozmowa 02): profil, zgody i panel administratora --------------------------
// Jak w API (`http_api/account.py`, `admin.py`): stan per konto (`sub` z tokena), rola
// administratora w scenariuszu „konto-admin”, blokada w „konto-zablokowane”. Wersje tekstów
// zgód jak `users._impl.store.CONSENTS` (zgodność: scripts/tests/test_web_checks.py).
const WERSJE_ZGOD = { prywatnosc: "2026-12-17", powiadomienia: "2026-12-17" };
const ZABLOKOWANE = problem(403, "Konto zablokowane przez administratora.");
const BEZ_ROLI = problem(403, "Brak uprawnień do tego zasobu.");
// jak `auth.STRONG_LOGIN_REQUIRED` w API: rola administratora tylko z sesji silnego logowania
// (`amr` w tokenie: totp, passkey, google; ADR-0004 pkt 6, audyt 19.12.2026, A1)
const SILNE_LOGOWANIE = problem(
  403,
  "Panel administratora wymaga silnego logowania: hasło z kodem z aplikacji, klucz passkey albo konto Google. Zaloguj się ponownie jednym z tych sposobów.",
);
const SILNE_AMR = new Set(["totp", "passkey", "google"]);
const KONTA_NIEDOSTEPNE = problem(503, "Dane kont nie są skonfigurowane.");
const LOGOWANIE_NIEDOSTEPNE = problem(503, "Logowanie nie jest skonfigurowane.");
const NIE_MA_KONTA = problem(404, "Nie ma konta o tym identyfikatorze.");
const KONTO_ADMINA = problem(
  409,
  "Konta administratora nie zmienia się przez API (krok właściciela w bazie).",
);
const profileKont = new Map();
const zgodyKont = new Map();
// dziennik audytu widziany przez konto (wpisy z plików + własne zmiany konta i jego zmiany
// jako administratora); identyfikatory rosną jak `audit_id` w bazie
const audytKont = new Map();
let nastepnyWpis = 1000;
// zmiany ról i blokad wykonane przez administratora (per konto administratora, żeby testy
// nie wpływały na siebie)
const zmianyAdmina = new Map();

const OD = "2026-12-01T09:00:00Z";
const idKonta = (n) => `a0000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
// 25 zwykłych kont (dwie strony po 20), konto administratora oraz dwa konta zmienione
// równolegle przez innego administratora: awansowane na administratora (zapis: 409) i usunięte
// (zapis: 404). Kolejność jak w API: rosnąco po identyfikatorze.
const KONTA = [
  ...Array.from({ length: 25 }, (_, i) => ({
    id: idKonta(i + 1),
    email: `uzytkownik.${String(i + 1).padStart(2, "0")}@example.com`,
    role: i === 1 ? "pro_tester" : "user",
    blocked: i === 2,
    created_at: OD,
  })),
  { id: idKonta(90), email: "admin@example.com", role: "admin", blocked: false, created_at: OD },
  {
    id: idKonta(91),
    email: "awans.rownolegly@example.com",
    role: "user",
    blocked: false,
    created_at: OD,
  },
  {
    id: idKonta(92),
    email: "usuniete.rownolegle@example.com",
    role: "user",
    blocked: false,
    created_at: OD,
  },
];
const AWANSOWANE = idKonta(91);
const USUNIETE = idKonta(92);
// jak w API: `actor` i `target` to publiczne identyfikatory kont (jak na liście kont),
// `actor_email` i `target_email` to bieżące adresy z tabeli kont (dziennik ich nie przechowuje)
const ADMIN_ATRAPY = KONTA.find((k) => k.role === "admin");
const WPISY = [
  {
    id: 1,
    at: "2026-12-04T10:00:00Z",
    actor: ADMIN_ATRAPY.id,
    action: "rola_zmieniona",
    target: idKonta(2),
    details: { z: "user", na: "pro_tester" },
    actor_email: ADMIN_ATRAPY.email,
    target_email: "uzytkownik.02@example.com",
  },
  {
    id: 2,
    at: "2026-12-04T10:05:00Z",
    actor: ADMIN_ATRAPY.id,
    action: "konto_zablokowane",
    target: idKonta(3),
    details: {},
    actor_email: ADMIN_ATRAPY.email,
    target_email: "uzytkownik.03@example.com",
  },
  {
    id: 3,
    at: "2026-12-04T11:00:00Z",
    // konto usunięte: sam identyfikator, bez e-maila
    actor: idKonta(93),
    action: "profil_zmieniony",
    target: idKonta(93),
    details: { pola: ["language", "timezone"] },
    actor_email: null,
    target_email: null,
  },
];

/** Publiczny identyfikator konta zalogowanego (`/v1/me` → `id`, `actor` w dzienniku): stały
 * dla `sub` z tokena, jak `profiles.public_id`. */
function publicznyId(sub) {
  const h = createHash("sha256").update(`profil:${sub}`).digest("hex");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-8${h.slice(17, 20)}-${h.slice(20, 32)}`;
}

function profil(sub) {
  return {
    ...plik("me"),
    id: publicznyId(sub),
    ...(profileKont.get(sub) ?? {}),
    role: ADMINISTRATOR.includes(scenariusz) ? "admin" : "user",
    blocked: scenariusz === "konto-zablokowane",
  };
}

function wpisz(sub, action, target, details, zmienione) {
  // własne wpisy konta (profil, zgody, zmiany jako administrator): jak w API publiczny
  // identyfikator; e-maila zalogowanego atrapa nie zna (token go nie ma), więc brak
  const wpis = {
    id: nastepnyWpis++,
    at: new Date().toISOString(),
    actor: publicznyId(sub),
    action,
    target: target === sub ? publicznyId(sub) : target,
    details,
    actor_email: null,
    target_email: zmienione?.email ?? null,
  };
  audytKont.set(sub, [...(audytKont.get(sub) ?? []), wpis]);
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const STREFY = new Set(Intl.supportedValuesOf("timeZone"));

function zmienProfil(sub, cialo) {
  const pola = Object.keys(cialo ?? {});
  if (!pola.length) return problem(422, "body: niepoprawna wartość");
  const nieznane = pola.filter(
    (p) => !["display_name", "language", "timezone", "risk_profile"].includes(p),
  );
  if (nieznane.length) return problem(422, `body.${nieznane[0]}: nieznane pole`);
  const n = cialo.display_name;
  if (n !== undefined && n !== null && (typeof n !== "string" || n.length < 1 || n.length > 60))
    return problem(422, "body.display_name: tekst najwyżej 60 znaków");
  if (pola.includes("language") && !["pl", "en"].includes(cialo.language))
    return problem(422, "body.language: dozwolone wartości: 'pl' albo 'en'");
  if (pola.includes("timezone") && !STREFY.has(cialo.timezone))
    return problem(422, "body.timezone: niepoprawna wartość");
  const r = cialo.risk_profile;
  if (r !== undefined && r !== null && !["ostrozny", "zrownowazony", "dynamiczny"].includes(r))
    return problem(422, "body.risk_profile: niepoprawna wartość");
  profileKont.set(sub, { ...(profileKont.get(sub) ?? {}), ...cialo });
  wpisz(sub, "profil_zmieniony", sub, { pola: pola.toSorted() });
  return { status: 200, cialo: profil(sub) };
}

// scenariusz „zgoda-stara”: zgoda na prywatność udzielona na poprzednią wersję tekstu (panel
// pokazuje wtedy i ponowne udzielenie, i wycofanie; recenzja panelu, R4)
const STARA_ZGODA = { version: "2026-06-01", granted: true, at: "2026-06-01T10:00:00Z" };

function zgody(sub) {
  const zapis = {
    ...(scenariusz === "zgoda-stara" ? { prywatnosc: STARA_ZGODA } : {}),
    ...(zgodyKont.get(sub) ?? {}),
  };
  return {
    items: Object.entries(WERSJE_ZGOD).map(([kind, wersja]) => {
      const z = zapis[kind];
      return {
        kind,
        version: z ? z.version : wersja,
        current_version: wersja,
        granted: Boolean(z?.granted),
        current: Boolean(z?.granted && z.version === wersja),
        at: z ? z.at : null,
      };
    }),
  };
}

function ustawZgode(sub, kind, cialo) {
  if (!(kind in WERSJE_ZGOD))
    return problem(422, "kind: dozwolone wartości: 'prywatnosc' albo 'powiadomienia'");
  if (typeof cialo?.granted !== "boolean") return problem(422, "body.granted: pole wymagane");
  if (typeof cialo?.version !== "string" || cialo.version.length < 1)
    return problem(422, "body.version: pole wymagane");
  if (cialo.granted && scenariusz === "konto-zablokowane") return ZABLOKOWANE;
  if (cialo.version !== WERSJE_ZGOD[kind])
    return problem(409, `Tekst zgody zmienił się (wersja ${WERSJE_ZGOD[kind]}); odśwież.`);
  const at = new Date().toISOString();
  zgodyKont.set(sub, {
    ...(zgodyKont.get(sub) ?? {}),
    [kind]: { version: cialo.version, granted: cialo.granted, at },
  });
  wpisz(sub, cialo.granted ? "zgoda_udzielona" : "zgoda_wycofana", sub, {
    rodzaj: kind,
    wersja: cialo.version,
  });
  return { status: 200, cialo: zgody(sub) };
}

function kontaAdmina(sub) {
  const zmiany = zmianyAdmina.get(sub) ?? new Map();
  return KONTA.map((k) => ({ ...k, ...(zmiany.get(k.id) ?? {}) }));
}

function limitStrony(url) {
  const tekst = url.searchParams.get("limit");
  if (tekst === null) return 50;
  const n = Number(tekst);
  if (!Number.isInteger(n)) return "limit: wartość musi być liczbą całkowitą";
  if (n < 1) return "limit: wartość co najmniej 1";
  if (n > 100) return "limit: wartość najwyżej 100";
  return n;
}

function zmienKonto(sub, id, zmiana, akcja, szczegoly) {
  if (!UUID_RE.test(id)) return problem(422, "user_id: niepoprawny identyfikator (UUID)");
  const konto = kontaAdmina(sub).find((k) => k.id === id);
  if (!konto || id === USUNIETE) return NIE_MA_KONTA;
  if (konto.role === "admin" || id === AWANSOWANE) return KONTO_ADMINA;
  const zmiany = zmianyAdmina.get(sub) ?? new Map();
  zmiany.set(id, { ...(zmiany.get(id) ?? {}), ...zmiana });
  zmianyAdmina.set(sub, zmiany);
  wpisz(sub, akcja(konto), id, szczegoly(konto), konto);
  return { status: 200, cialo: kontaAdmina(sub).find((k) => k.id === id) };
}

/** Teksty stanów jak w `status_of` (brain/_impl/screen.py). */
function biurko(dane) {
  const swiatla = dane.lights.map((l) => ({
    ...l,
    state: "unknown",
    text: "Nie wiadomo: mózg nie działa.",
  }));
  if (scenariusz === "biurko-puste")
    return {
      ...dane,
      lights: swiatla,
      weather: { now: null, history: [] },
      status: "empty",
      text: "Mózg jeszcze nie zaczął pracy.",
      last_cycle_ms: null,
      money: null,
      idle: [],
      chances: [],
      team: [],
      limits: [],
      requests: [],
    };
  if (scenariusz === "biurko-nie-dziala")
    return {
      ...dane,
      status: "down",
      text: "Mózg nie działa: od ponad 5 minut nie zapisał żadnej decyzji.",
      last_cycle_ms: dane.now_ms - 3_600_000,
      idle: [],
      lights: swiatla,
      weather: { ...dane.weather, now: null },
    };
  if (scenariusz === "biurko-nieczytelne")
    return {
      ...dane,
      money: { ...dane.money, all: null, strategies: [] },
      idle: [],
      lights: swiatla.map((s) => ({
        ...s,
        text: "Nie wiadomo: ostatniej decyzji nie da się odczytać.",
      })),
      weather: { ...dane.weather, now: null },
    };
  return dane;
}

/** oczekujące prośby do Mózgu AI per konto administratora */
const prosby = new Map();

function trasaAdmina(metoda, url, cialo, sub, amr) {
  const s = url.pathname;
  if (scenariusz === "konto-awaria") return LOGOWANIE_NIEDOSTEPNE;
  if (scenariusz === "konto-zablokowane") return ZABLOKOWANE;
  if (!ADMINISTRATOR.includes(scenariusz)) return BEZ_ROLI;
  if (!SILNE_AMR.has(amr)) return SILNE_LOGOWANIE;
  const limit = limitStrony(url);
  if (s === "/v1/admin/users" && metoda === "GET") {
    if (typeof limit === "string") return problem(422, limit);
    const po = url.searchParams.get("after");
    if (po !== null && !UUID_RE.test(po))
      return problem(422, "after: niepoprawny identyfikator (UUID)");
    const strona = kontaAdmina(sub)
      .filter((k) => po === null || k.id > po)
      .slice(0, limit);
    const dalej = strona.length === limit ? (strona.at(-1)?.id ?? null) : null;
    return { status: 200, cialo: { items: strona, next_cursor: dalej } };
  }
  // podgląd DQ (karta E6 pkt 9): jak API, najgorsze najpierw, z liczbą wpisów według stanu
  if (s === "/v1/admin/dq" && metoda === "GET") {
    const wpis = (exchange, symbol, pair, status, completeness) => ({
      exchange,
      symbol,
      kind: "spot",
      pair,
      dataset: "candles_1h",
      status,
      completeness,
      last_ts: "2026-12-21T11:00:00Z",
      updated_at: "2026-12-21T11:05:00Z",
    });
    const items = [
      wpis("bybit", "ETHUSDT", "ETH/USDT", "down", null),
      wpis("okx", "SOL-USDT", "SOL/USDT", "stale", 0.5),
      wpis("bybit", "BTCUSDT", "BTC/USDT", "degraded", 0.97),
      wpis("okx", "BTC-USDT", "BTC/USDT", "ok", 1),
    ];
    return {
      status: 200,
      cialo: { items, counts: { down: 1, stale: 1, degraded: 1, ok: 1 } },
    };
  }
  // Biurko Mózgu AI (E21b): prośba zostaje „czeka”, dopóki nie wykona jej mózg, jak w API
  if (s === "/v1/admin/brain/desk" && metoda === "GET") {
    if (scenariusz === "biurko-awaria")
      return problem(503, "Ekran Mózgu AI jest chwilowo niedostępny.");
    const dane = biurko(plik("brain-desk"));
    return {
      status: 200,
      cialo: { ...dane, requests: [...(prosby.get(sub) ?? []), ...dane.requests].slice(0, 5) },
    };
  }
  // Dziennik decyzji (część 4): wpisy z prawdziwego silnika, strona po 6 wierszy
  if (s === "/v1/admin/brain/decisions" && metoda === "GET") {
    const q = Object.fromEntries(url.searchParams);
    const od = Number(q.from_ms);
    const koniec = Number(q.to_ms);
    if (!(koniec > od && koniec - od <= 25 * 3_600_000))
      return problem(400, "Dziennik pokazuje najwyżej jedną dobę naraz.");
    const rodzaj = q.show ?? "chances";
    const pasuje = (x) => !q.symbol || x.symbol === q.symbol;
    const wiersze = plik("brain-decisions")
      .entries.filter((w) => w.at_ms >= od && w.at_ms < koniec)
      .filter((w) => !q.before || w.seq < Number(q.before))
      .map((w) => ({
        ...w,
        chances: w.chances.filter((c) => pasuje(c) && (rodzaj !== "accepted" || c.accepted)),
        closed: w.closed.filter(pasuje),
      }))
      .filter((w) => {
        if (w.kind !== "cycle")
          return ["events", "all"].includes(rodzaj) && (!q.symbol || w.closed.length > 0);
        return w.chances.length > 0 ? rodzaj !== "events" : rodzaj === "all" && !q.symbol;
      });
    const strona = wiersze.slice(0, 6);
    return {
      status: 200,
      cialo: { entries: strona, next: wiersze.length > 6 ? strona[5].seq : null },
    };
  }
  // Raport tygodnia (część 5): dwa tygodnie z prawdziwego silnika, wcześniej mózgu nie było
  if (s === "/v1/admin/brain/week" && metoda === "GET") {
    const wstecz = Number(url.searchParams.get("back") ?? 0);
    if (!(Number.isInteger(wstecz) && wstecz >= 0 && wstecz <= 520))
      return problem(
        422,
        wstecz > 520 ? "back: wartość najwyżej 520" : "back: wartość co najmniej 0",
      );
    return {
      status: 200,
      cialo: { ...plik("brain-week")[Math.min(wstecz, 2)], weeks_ago: wstecz },
    };
  }
  const decyzja = s.match(/^\/v1\/admin\/brain\/decisions\/(\d+)$/);
  if (decyzja && metoda === "GET") {
    const wpis = plik("brain-decision");
    if (Number(decyzja[1]) !== wpis.seq) return problem(404, "Nie ma decyzji z tym numerem.");
    return { status: 200, cialo: wpis };
  }
  if (s === "/v1/admin/brain/requests" && metoda === "POST") {
    if (!["stop", "stop_flatten", "reduce_risk"].includes(cialo?.kind))
      return problem(
        422,
        "body.kind: dozwolone wartości: 'stop', 'stop_flatten' albo 'reduce_risk'",
      );
    const moje = prosby.get(sub) ?? [];
    if (moje.some((p) => p.kind === cialo.kind))
      return problem(409, "Taka prośba już czeka na wykonanie.");
    prosby.set(sub, [
      { kind: cialo.kind, at_ms: plik("brain-desk").now_ms, done_ms: null, outcome: null },
      ...moje,
    ]);
    return { status: 202, cialo: { saved: true } };
  }
  if (s === "/v1/admin/audit" && metoda === "GET") {
    if (typeof limit === "string") return problem(422, limit);
    const przed = url.searchParams.get("before");
    const granica = przed === null ? null : Number(przed);
    if (granica !== null && !(Number.isInteger(granica) && granica >= 1))
      return problem(422, "before: wartość co najmniej 1");
    const strona = [...WPISY, ...(audytKont.get(sub) ?? [])]
      .filter((w) => granica === null || w.id < granica)
      .sort((a, b) => b.id - a.id)
      .slice(0, limit);
    const dalej = strona.length === limit ? (strona.at(-1)?.id ?? null) : null;
    return { status: 200, cialo: { items: strona, next_cursor: dalej } };
  }
  const zmiana = /^\/v1\/admin\/users\/([^/]+)\/(role|block)$/.exec(s);
  if (zmiana && metoda === "PUT") {
    if (zmiana[2] === "role") {
      if (!["user", "pro_tester"].includes(cialo?.role))
        return problem(422, "body.role: dozwolone wartości: 'user' albo 'pro_tester'");
      return zmienKonto(
        sub,
        zmiana[1],
        { role: cialo.role },
        () => "rola_zmieniona",
        (k) => ({ z: k.role, na: cialo.role }),
      );
    }
    if (typeof cialo?.blocked !== "boolean") return problem(422, "body.blocked: pole wymagane");
    return zmienKonto(
      sub,
      zmiana[1],
      { blocked: cialo.blocked },
      () => (cialo.blocked ? "konto_zablokowane" : "konto_odblokowane"),
      () => ({}),
    );
  }
  return NIE_MA;
}

async function trasaKonta(metoda, s, cialo, naglowki, url) {
  const c = await sprawdzToken(naglowki.authorization);
  if (!c) return BEZ_TOKENA;
  if (s.startsWith("/v1/admin/")) return trasaAdmina(metoda, url, cialo, c.sub, c.amr);
  if (scenariusz === "konto-awaria" && (s === "/v1/me" || s.startsWith("/v1/me/")))
    return KONTA_NIEDOSTEPNE;
  if (s === "/v1/me" && metoda === "GET") return { status: 200, cialo: profil(c.sub) };
  if (s === "/v1/me/consents" && metoda === "GET") return { status: 200, cialo: zgody(c.sub) };
  const zgoda = /^\/v1\/me\/consents\/([^/]+)$/.exec(s);
  // wycofanie zgody, odczyt obserwowanych i strategii (kopia danych) oraz usunięcie konta
  // działają także dla konta zablokowanego (jak API, RODO)
  if (zgoda && metoda === "PUT") return ustawZgode(c.sub, zgoda[1], cialo);
  const zablokowane = scenariusz === "konto-zablokowane";
  const odczytDanych = metoda === "GET" && (s === "/v1/me/watchlist" || s === "/v1/me/strategies");
  if (zablokowane && !odczytDanych && !(s === "/v1/me" && metoda === "DELETE")) return ZABLOKOWANE;
  if (s === "/v1/me" && metoda === "PATCH") return zmienProfil(c.sub, cialo);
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
  if (s === "/v1/me/paper-accounts" && metoda === "POST") return wlaczKontoPapierowe(c.sub, cialo);
  const papier = /^\/v1\/me\/strategies\/([0-9a-f-]{36})\/paper$/.exec(s);
  if (papier && metoda === "GET") {
    const konto = kontaPapierowe.get(c.sub);
    return konto?.id === papier[1]
      ? { status: 200, cialo: konto }
      : problem(404, "Strategia nie działa na koncie papierowym.");
  }
  if (s === "/v1/me" && metoda === "DELETE") {
    // jak API (`account.delete_me`): sesja utworzona najwyżej 24 h temu (claim `sat`)
    const teraz = Date.now() / 1000 + (scenariusz === "konto-niesweze" ? 25 * 3600 : 0);
    if (typeof c.sat !== "number" || teraz - c.sat > 24 * 3600) return NIESWIEZA;
    usuniete.add(c.sub);
    return { status: 204, cialo: null };
  }
  if (scenariusz === "ai-limit") return LIMIT;
  if (s === "/v1/chat" && metoda === "POST")
    return { status: 200, cialo: czat(cialo?.question, cialo?.context) };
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

// Alerty użytkownika (E13, rozmowa 08): stan per konto (`sub` z tokena) jak w API
// (`http_api/alerts.py`, `InMemoryAlertUserStore`): reguły, kanały (adresy zamaskowane),
// ustawienia i skrzynka (23 alerty: dwie strony po 20). Cudza albo nieistniejąca reguła
// i kanał: 404. „konto-puste”: bez reguł, kanałów i alertów; „konto-zablokowane”: 403;
// „konto-awaria”: 503 (magazyn alertów nieskonfigurowany). Czasy w czasie odniesienia
// atrapy (przesuwane jak reszta danych). Wypisanie z e-maili bez logowania: token
// `atrapa-wypisz` (kanał jeszcze nie wypisany), `atrapa-podrobiony` (403), inny token (400).
const NIE_MA_ZASOBU = problem(404, "Nie znaleziono zasobu na tym koncie.");
const ALERTY_NIEDOSTEPNE = problem(503, "Alerty nie są skonfigurowane.");
export const REGULA_ATRAPY = "c0000000-0000-4000-8000-000000000001";
export const REGULA_ATRAPY_2 = "c0000000-0000-4000-8000-000000000002";
export const KANAL_EMAIL = "d0000000-0000-4000-8000-000000000001";
export const KANAL_TELEGRAM = "d0000000-0000-4000-8000-000000000002";
export const KANAL_PUSH = "d0000000-0000-4000-8000-000000000003";
const OD_ALERTOW = "2026-12-01T09:00:00Z";
const HOSTY_PUSH = [
  "fcm.googleapis.com",
  "updates.push.services.mozilla.com",
  "web.push.apple.com",
];
const SYMBOLE_AKTYWOW = new Set(plik("assets").items.map((a) => a.symbol));
// klucz publiczny VAPID jak z `vapid_public_key` (punkt P-256 bez kompresji, base64url)
const KLUCZ_PUSH = (() => {
  const { publicKey } = generateKeyPairSync("ec", { namedCurve: "prime256v1" });
  const jwk = publicKey.export({ format: "jwk" });
  const xy = Buffer.concat([
    Buffer.from([4]),
    Buffer.from(jwk.x, "base64url"),
    Buffer.from(jwk.y, "base64url"),
  ]);
  return xy.toString("base64url");
})();
const alertyKont = new Map();
const wypisaneTokeny = new Set();

/** Chwila „teraz” w czasie odniesienia atrapy (po przesunięciu odpowiedzi to bieżąca godzina). */
function terazAtrapy() {
  return new Date(Date.now() - przesuniecie()).toISOString().replace(/\.\d{3}Z$/, "Z");
}

const TYPY_REGUL = new Set(["price", "regime", "flip", "disagreement", "anomaly", "news", "depeg"]);

/** Opis reguły jak w API; `switch` zamiast wywołania funkcji po kluczu z żądania (CodeQL). */
function opisReguly(a, c) {
  switch (c.type) {
    case "price":
      return `${a}: cena ${c.op === "above" ? "powyżej" : "poniżej"} ${c.value}`;
    case "regime":
      return `${a}: zmiana reżimu${c.to ? ` na ${c.to}` : ""}`;
    case "flip":
      return `${a}: odwrócenie kierunku oceny`;
    case "disagreement":
      return `${a}: niezgoda agentów powyżej ${c.value}`;
    case "anomaly":
      return `${a}: anomalia danych albo rynku`;
    case "news":
      return `${a}: ważny news (waga ≥ ${c.min_importance ?? 3})`;
    case "depeg":
      return `${a}: odejście od 1 USD o więcej niż ${100 * c.value}%`;
    default:
      return `${a}: reguła`;
  }
}

function regula(id, asset, condition, active, cooldown_s = 3600) {
  return {
    id,
    asset,
    condition,
    cooldown_s,
    active,
    description: opisReguly(asset ?? "watchlista", condition),
    created_at: OD_ALERTOW,
    updated_at: OD_ALERTOW,
  };
}

function kanal(id, kind, address, disabled_reason = null) {
  return {
    id,
    kind,
    address,
    verified: true,
    disabled: disabled_reason !== null,
    disabled_reason,
    language: "pl",
    created_at: OD_ALERTOW,
  };
}

function skrzynkaAtrapy() {
  // 23 alerty od id 101 (najstarszy) do 123; dwa najnowsze nieprzeczytane
  return Array.from({ length: 23 }, (_, n) => {
    const id = 123 - n;
    const czas = new Date(Date.parse("2026-12-05T10:00:00Z") - n * GODZINA).toISOString();
    return {
      id,
      kind: "rule",
      triggered_at: czas.replace(".000Z", "Z"),
      read_at: n < 2 ? null : czas.replace(".000Z", "Z"),
      title: `GoatCash: BTC: cena powyżej ${100000 - n * 100}`,
      body: `BTC: cena ${100000 - n * 100 + 12},00, powyżej ${100000 - n * 100},00\nTo nie jest porada inwestycyjna.`,
      link: n === 0 ? `/aktywa/${BTC}` : `/alerty?zdarzenie=r:${id}`,
    };
  });
}

function alertyKonta(sub) {
  if (!alertyKont.has(sub)) {
    const puste = scenariusz === "konto-puste";
    alertyKont.set(sub, {
      reguly: puste
        ? []
        : [
            regula(REGULA_ATRAPY, "BTC", { type: "price", op: "above", value: 100000 }, true),
            regula(REGULA_ATRAPY_2, "ETH", { type: "regime", to: "crisis" }, false, 900),
          ],
      kanaly: puste
        ? []
        : [
            kanal(KANAL_EMAIL, "email", "k•••@example.com"),
            kanal(KANAL_TELEGRAM, "telegram", "•••4321", "wypisany"),
            kanal(
              KANAL_PUSH,
              "web_push",
              "fcm.googleapis.com",
              "kanał już nie istnieje (HTTP 410)",
            ),
          ],
      ustawienia: {
        timezone: "Europe/Warsaw",
        quiet_from: 22,
        quiet_to: 7,
        hourly_limit: 10,
        digest: false,
        digest_hour: 7,
      },
      skrzynka: puste ? [] : skrzynkaAtrapy(),
    });
  }
  return alertyKont.get(sub);
}

function nowaRegula(stan, cialo) {
  const { asset = null, condition, cooldown_s = 3600, active = true } = cialo ?? {};
  if (typeof condition?.type !== "string" || !TYPY_REGUL.has(condition.type))
    return problem(422, "asset: wymagany symbol aktywa (bez aktywa tylko reguła news)");
  if (asset === null && condition.type !== "news")
    return problem(422, "asset: wymagany symbol aktywa (bez aktywa tylko reguła news)");
  if (asset !== null && !SYMBOLE_AKTYWOW.has(asset))
    return problem(422, `asset: nieznane aktywo ${asset}`);
  if (stan.reguly.length >= 100) return problem(409, "Najwyżej 100 reguł alertów.");
  const r = regula(randomUUID(), asset, condition, active, cooldown_s);
  r.created_at = r.updated_at = terazAtrapy();
  stan.reguly.push(r);
  return { status: 201, cialo: r, naglowki: { location: `/v1/alerts/rules/${r.id}` } };
}

function nowyKanal(stan, cialo) {
  if (cialo?.kind === "email") {
    const e = stan.kanaly.find((k) => k.kind === "email");
    if (e) return { status: 201, cialo: e };
    const k = { ...kanal(randomUUID(), "email", "k•••@example.com"), created_at: terazAtrapy() };
    stan.kanaly.push(k);
    return { status: 201, cialo: k };
  }
  let host = null;
  try {
    const u = new URL(cialo?.endpoint ?? "");
    if (u.protocol === "https:" && HOSTY_PUSH.includes(u.hostname)) host = u.hostname;
  } catch {}
  if (cialo?.kind !== "web_push" || host === null)
    return problem(422, "endpoint: adres spoza znanych usług push (tylko HTTPS)");
  if (stan.kanaly.length >= 10) return problem(409, "Najwyżej 10 kanałów powiadomień.");
  const k = { ...kanal(randomUUID(), "web_push", host), created_at: terazAtrapy() };
  stan.kanaly.push(k);
  return { status: 201, cialo: k };
}

function wypisanie(metoda, url) {
  const token = url.searchParams.get("token") ?? "";
  if (token === "") return problem(422);
  if (token === "atrapa-podrobiony") return problem(403, "Link wypisania jest nieważny.");
  if (token !== "atrapa-wypisz" && token !== "atrapa-wypisane")
    return problem(400, "Niepoprawny link wypisania.");
  if (metoda === "POST") wypisaneTokeny.add(token);
  const wypisany = token === "atrapa-wypisane" || wypisaneTokeny.has(token);
  return { status: 200, cialo: { unsubscribed: wypisany } };
}

async function trasaAlertow(metoda, url, cialo, naglowki) {
  const s = url.pathname;
  if (s === "/v1/alerts/unsubscribe" && (metoda === "GET" || metoda === "POST"))
    return wypisanie(metoda, url);
  const c = await sprawdzToken(naglowki.authorization);
  if (!c) return BEZ_TOKENA;
  if (scenariusz === "konto-awaria") return ALERTY_NIEDOSTEPNE;
  if (scenariusz === "konto-zablokowane") return ZABLOKOWANE;
  const stan = alertyKonta(c.sub);
  if (s === "/v1/alerts/rules" && metoda === "GET")
    return { status: 200, cialo: { items: stan.reguly } };
  if (s === "/v1/alerts/rules" && metoda === "POST") return nowaRegula(stan, cialo);
  const r = /^\/v1\/alerts\/rules\/([0-9a-f-]{36})$/.exec(s);
  if (r) {
    const i = stan.reguly.findIndex((x) => x.id === r[1]);
    if (i < 0) return NIE_MA_ZASOBU;
    if (metoda === "DELETE") {
      stan.reguly.splice(i, 1);
      return { status: 204, cialo: null };
    }
    if (metoda === "PATCH") {
      const zmiana = {};
      if (typeof cialo?.active === "boolean") zmiana.active = cialo.active;
      if (typeof cialo?.cooldown_s === "number") zmiana.cooldown_s = cialo.cooldown_s;
      stan.reguly[i] = { ...stan.reguly[i], ...zmiana, updated_at: terazAtrapy() };
      return { status: 200, cialo: stan.reguly[i] };
    }
  }
  if (s === "/v1/alerts/channels" && metoda === "GET")
    return { status: 200, cialo: { items: stan.kanaly } };
  if (s === "/v1/alerts/channels" && metoda === "POST") return nowyKanal(stan, cialo);
  const k = /^\/v1\/alerts\/channels\/([0-9a-f-]{36})(\/enable)?$/.exec(s);
  if (k) {
    const i = stan.kanaly.findIndex((x) => x.id === k[1]);
    if (i < 0) return NIE_MA_ZASOBU;
    if (k[2] && metoda === "POST") {
      stan.kanaly[i] = { ...stan.kanaly[i], disabled: false, disabled_reason: null };
      return { status: 200, cialo: stan.kanaly[i] };
    }
    if (!k[2] && metoda === "DELETE") {
      stan.kanaly.splice(i, 1);
      return { status: 204, cialo: null };
    }
  }
  if (s === "/v1/alerts/telegram/link-code" && metoda === "POST") {
    const wazny = new Date(Date.parse(terazAtrapy()) + 10 * 60_000).toISOString();
    return {
      status: 201,
      cialo: {
        code: "KOZA2345",
        expires_at: wazny.replace(".000Z", "Z"),
        link: "https://t.me/goatcash_bot?start=KOZA2345",
      },
    };
  }
  if (s === "/v1/alerts/push-key" && metoda === "GET")
    return { status: 200, cialo: { key: KLUCZ_PUSH } };
  if (s === "/v1/alerts/settings" && metoda === "GET")
    return { status: 200, cialo: stan.ustawienia };
  if (s === "/v1/alerts/settings" && metoda === "PUT") {
    stan.ustawienia = { ...stan.ustawienia, ...cialo };
    return { status: 200, cialo: stan.ustawienia };
  }
  if (s === "/v1/alerts/inbox" && metoda === "GET") {
    const limit = Number(url.searchParams.get("limit") ?? 50);
    const przed = Number(url.searchParams.get("before") ?? Number.MAX_SAFE_INTEGER);
    const items = stan.skrzynka.filter((x) => x.id < przed).slice(0, limit);
    const dalej = items.length === limit ? (items.at(-1)?.id ?? null) : null;
    return { status: 200, cialo: { items, next_before: dalej } };
  }
  if (s === "/v1/alerts/inbox/read" && metoda === "POST") {
    let n = 0;
    const teraz = terazAtrapy();
    for (const x of stan.skrzynka) {
      if (x.read_at === null && (cialo?.all === true || cialo?.ids?.includes(x.id))) {
        x.read_at = teraz;
        n++;
      }
    }
    return { status: 200, cialo: { updated: n } };
  }
  return NIE_MA;
}

/** Scenariusz „konto-puste”: konto bez obserwowanych aktywów i strategii (stany pustych list). */
async function kontoPuste(metoda, s, naglowki) {
  if (scenariusz !== "konto-puste" || metoda !== "GET") return null;
  if (!(await sprawdzToken(naglowki.authorization))) return null;
  if (s === "/v1/me/watchlist") return { status: 200, cialo: { assets: [] } };
  if (s === "/v1/me/strategies") return { status: 200, cialo: { items: [] } };
  return null;
}

// --- E18 (rozmowa 11): skaner tokenów Solana ----------------------------------------------
// Jak `http_api/onchain.py`: tylko z tokenem (401), bez klucza RPC 503, dzienny limit 429
// z Retry-After (scenariusz „ai-limit”), skan niepełny w „skaner-niepelny”. Pliki z prawdziwej
// aplikacji API na atrapie łańcucha z testów `services/platform/tests/onchain`.
const MINT = /^\/v1\/onchain\/tokens\/([1-9A-HJ-NP-Za-km-z]{32,44})$/;
const SKANER_BEZ_KLUCZA = problem(503, "Skaner Solana nie jest skonfigurowany.");
const SKANER_LIMIT = {
  ...problem(429, "Dzienny limit skanów (20, konto) wyczerpany."),
  naglowki: { "retry-after": "3600" },
};

async function skaner(s, naglowki) {
  const m = MINT.exec(s);
  if (!m) return NIE_MA;
  if (!(await sprawdzToken(naglowki.authorization))) return BEZ_TOKENA;
  // jak `auth.current_user`: magazyn kont niedostępny i konto zablokowane przed skanem
  if (scenariusz === "konto-awaria") return LOGOWANIE_NIEDOSTEPNE;
  if (scenariusz === "konto-zablokowane") return ZABLOKOWANE;
  if (scenariusz === "blad") return AWARIA;
  if (scenariusz === "skaner-brak-klucza") return SKANER_BEZ_KLUCZA;
  if (scenariusz === "ai-limit") return SKANER_LIMIT;
  const dane = plik(scenariusz === "skaner-niepelny" ? "onchain-token-niepelny" : "onchain-token");
  return {
    status: 200,
    cialo: { ...dane, mint: m[1], evidence: { ...dane.evidence, mint: m[1] } },
  };
}

async function trasa(metoda, url, cialo, naglowki) {
  const s = url.pathname;
  if (s === "/v1/health") return { status: 200, cialo: { status: "ok", version: "atrapa" } };
  // lista agentów pochodzi z konfiguracji, nie z bazy: prawdziwe API nie zwraca tu 503
  if (s === "/v1/agents") return { status: 200, cialo: plik("agents") };
  if (
    s === "/v1/me" ||
    s.startsWith("/v1/me/") ||
    s.startsWith("/v1/admin/") ||
    s === "/v1/chat" ||
    s === "/v1/strategy-drafts"
  )
    return (await kontoPuste(metoda, s, naglowki)) ?? trasaKonta(metoda, s, cialo, naglowki, url);
  if (s.startsWith("/v1/alerts/")) return trasaAlertow(metoda, url, cialo, naglowki);
  if (s.startsWith("/v1/onchain/tokens/") && metoda === "GET") return skaner(s, naglowki);
  if (scenariusz === "blad") return AWARIA;
  if (s === "/v1/market/overview") return { status: 200, cialo: przeglad() };
  if (s === "/v1/assets") return { status: 200, cialo: plik("assets") };
  if (s === "/v1/backtests" && metoda === "POST") return backtest(cialo);
  if (s === "/v1/signals") return { status: 200, cialo: sygnaly("signals") };
  if (s === "/v1/signals/history") return { status: 200, cialo: sygnaly("signals-history") };
  if (s === "/v1/signals/shadow") return { status: 200, cialo: sygnaly("shadow") };
  // S26b: dziennik kontraktów z datą wygaśnięcia (pliki = wynik API z test_api_quarterly_ledger.py)
  if (s === "/v1/signals/quarterly-ledger")
    return { status: 200, cialo: sygnaly("quarterly-ledger") };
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
    /^\/v1\/assets\/([0-9a-f-]{36})(?:\/(assessment|outlook|evidence|candles|indicators|explanation|narrative|signal|future|volatility))?$/,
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
      case "volatility":
        return { status: 200, cialo: wahania(symbol) };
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
        alertyKont.clear();
        wypisaneTokeny.clear();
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
