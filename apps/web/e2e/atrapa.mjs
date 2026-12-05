// Atrapa API v1 do testów panelu (Playwright) i podglądu lokalnego. Odpowiedzi to prawdziwe
// odpowiedzi staging z 05.12.2026 (e2e/fixtures; `indicators-*` i `brier_by_day` w `metrics-*`
// zapisane z api.goatcash.app po wdrożeniu tych punktów, 05.12.2026 ok. 15:30 UTC, wskaźniki
// tylko dla godzin świec z atrapy), przesunięte w czasie tak, żeby ostatnia
// ocena była z bieżącej godziny (panel pokazuje ocenę starszą niż 2 h jako nieaktualną).
// Scenariusz (stan widoku) ustawia test: POST /__scenariusz {"nazwa": "..."}.
import { readFileSync } from "node:fs";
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
];

let scenariusz = "dane";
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

function problem(status, title, detail) {
  return {
    status,
    cialo: { type: "about:blank", title, status, detail },
    typ: "application/problem+json",
  };
}

const NIE_MA = problem(404, "Nie znaleziono", "Nie ma takiego zasobu.");
const AWARIA = problem(503, "Usługa chwilowo niedostępna", "Baza danych nie odpowiada.");

function przeglad() {
  const dane = plik("overview");
  if (scenariusz === "pusto") return { ...dane, items: [] };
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
  if (scenariusz === "ocena-stara") {
    return {
      ...dane,
      items: dane.items.map((i) =>
        i.assessment ? { ...i, assessment: przesun(i.assessment, -3 * GODZINA) } : i,
      ),
    };
  }
  return dane;
}

function ocena(symbol) {
  const dane = plik(`assessment-${symbol}`);
  if (scenariusz === "pusto") return null;
  if (scenariusz === "ocena-stara") return przesun(dane, -3 * GODZINA);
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
  return dane;
}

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
    return problem(
      422,
      "Niepoprawne dane wejściowe",
      "Zakres testu: koniec nie później niż ostatnia pełna godzina.",
    );
  }
  if (scenariusz === "backtest-brak-danych") {
    return problem(
      422,
      "Brak danych w wybranym okresie",
      "W wybranym okresie nie ma świec dla tego aktywa.",
    );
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

function trasa(metoda, url, cialo) {
  const s = url.pathname;
  if (s === "/v1/health") return { status: 200, cialo: { status: "ok", version: "atrapa" } };
  // lista agentów pochodzi z konfiguracji, nie z bazy: prawdziwe API nie zwraca tu 503
  if (s === "/v1/agents") return { status: 200, cialo: plik("agents") };
  if (scenariusz === "blad") return AWARIA;
  if (s === "/v1/market/overview") return { status: 200, cialo: przeglad() };
  if (s === "/v1/assets") return { status: 200, cialo: plik("assets") };
  if (s === "/v1/backtests" && metoda === "POST") return backtest(cialo);
  const m = s.match(/^\/v1\/agents\/([a-z0-9_]+)\/metrics$/);
  if (m) {
    try {
      return { status: 200, cialo: metryki(m[1]) };
    } catch {
      return NIE_MA;
    }
  }
  const a = s.match(
    /^\/v1\/assets\/([0-9a-f-]{36})(?:\/(assessment|evidence|candles|indicators))?$/,
  );
  if (a) {
    const symbol = SYMBOL[a[1]];
    if (!symbol) return NIE_MA;
    const interwal = url.searchParams.get("timeframe");
    switch (a[2]) {
      case undefined:
        return { status: 200, cialo: plik(`asset-${symbol}`) };
      case "assessment": {
        const o = ocena(symbol);
        return o
          ? { status: 200, cialo: o }
          : problem(404, "Brak oceny", "Dla tego aktywa nie ma jeszcze oceny łącznej.");
      }
      case "evidence":
        return { status: 200, cialo: dowody(symbol) };
      case "candles":
      case "indicators":
        if (!["1h", "4h", "1d"].includes(interwal))
          return problem(422, "Niepoprawne dane wejściowe", "timeframe");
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
    req.on("end", () => {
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
        return odpowiedz(200, { nazwa: scenariusz });
      }
      if (url.pathname === "/__zadania") return odpowiedz(200, zadania);
      zadania.push({ metoda: req.method, sciezka: url.pathname + url.search, cialo });
      const wynik = trasa(req.method, url, cialo);
      const wyslij = () => odpowiedz(wynik.status, przesun(wynik.cialo, przesuniecie()), wynik.typ);
      if (scenariusz === "wolno") setTimeout(wyslij, 1500);
      else wyslij();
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
