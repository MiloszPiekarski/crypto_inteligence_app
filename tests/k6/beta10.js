// k6: profil obciążenia beta × 10 (E15-5, bramka G15; NF-02, roadmapa E15 zakres 4).
// Ruch jak panel: lista aktywów i przegląd rynku (z cache), strona aktywa (świece, ocena,
// prognoza, sygnał: część bez cache) i kolejka backtestów. Każdy wirtualny użytkownik ma
// własny adres klienta (X-GoatCash-Client-IP), żeby limit odczytu per IP liczył użytkownika,
// a nie całe obciążenie jak jednego klienta.
//
// Profile (__ENV.PROFILE):
//   smoke   10 użytkowników przez 20 s i 5 backtestów: sprawdzenie skryptu (make load-smoke-test,
//           lokalny serwer testowy API, bez znaczenia dla NF-02);
//   beta10  500 równoczesnych użytkowników przez 10 min i 50 backtestów w kolejce
//           (karta E15: „500 równoczesnych użytkowników, 50 backtestów w kolejce”);
//   soak    beta10 przez 24 h (test wytrzymałościowy): 48 porcji po 30 min uruchamia
//           tests/k6/soak.sh (__ENV.SOAK_PORCJA = numer porcji; pierwsza z pełnym rozbiegiem
//           i 50 backtestami, kolejne z rozbiegiem 30 s i 5 backtestami).
// beta10 i soak tylko na stagingu po 24.12.2026 16:00 UTC, w oknie od rozmowy 01
// (docs/produkt/stan/09.md); 2000 połączeń WebSocket: po scaleniu /v1/stream (E6-8, #439).
//
// Progi (NF-02 i tabela „Testy” karty E15): p95 ≤ 300 ms dla odpowiedzi z cache, ≤ 1 s bez
// cache; odpowiedzi 5xx ≤ 0,1%; 100% sprawdzeń treści; 0 odpowiedzi 429 (użytkownik z czasem
// namysłu mieści się w limicie odczytu, więc 429 oznacza błąd profilu albo limitu).

import { check, sleep } from "k6";
import http from "k6/http";
import { Counter, Rate } from "k6/metrics";

const BASE = __ENV.API_URL || "http://127.0.0.1:8767";
const PROFILE = __ENV.PROFILE || "smoke";
const ASSET = __ENV.ASSET_ID;
const server5xx = new Rate("server_5xx");
const limited = new Counter("limited_429");
// Rozbicie 5xx na kody (beta10 28.12.2026: 67 odpowiedzi 5xx bez rozróżnienia, czy to
// obsłużone 503 z Retry-After przy wyczerpanej puli, czy 500/502/504): osobny licznik na klasę,
// bo podsumowanie k6 nie pokazuje tagów bez progów.
const kody5xx = {
  "503_z_retry_after": new Counter("http_503_z_retry_after"),
  "503_bez_retry_after": new Counter("http_503_bez_retry_after"),
  500: new Counter("http_500"),
  502: new Counter("http_502"),
  504: new Counter("http_504"),
  inne: new Counter("http_5xx_inne"),
};

function count5xx(res) {
  if (res.status < 500) return;
  if (res.status === 503) {
    const ra = Number(res.headers["Retry-After"]) >= 1;
    kody5xx[ra ? "503_z_retry_after" : "503_bez_retry_after"].add(1);
  } else {
    (kody5xx[res.status] || kody5xx.inne).add(1);
  }
}
// Backtest: najwyżej 2 naraz w procesie api, kolejne od razu 503 z Retry-After
// (`http_api/backtests.py`, MAX_CONCURRENT); API nie ma kolejki, więc „50 backtestów
// w kolejce” odtwarza klient: ponawia po Retry-After. Takie 503 to zamierzone odrzucenie
// (liczone w `backtest_busy_503`), nie błąd serwera; każdy backtest musi się skończyć.
const busy = new Counter("backtest_busy_503");
const done = new Counter("backtest_done");

const PORCJA = Number(__ENV.SOAK_PORCJA || 1);
const PROFILES = {
  smoke: { users: 10, duration: "20s", backtests: 5, ramp: "5s" },
  beta10: { users: 500, duration: "10m", backtests: 50, ramp: "2m" },
  soak: {
    users: 500,
    duration: "30m",
    backtests: PORCJA === 1 ? 50 : 5,
    ramp: PORCJA === 1 ? "5m" : "30s",
  },
};
const P = PROFILES[PROFILE];
if (!P) throw new Error(`nieznany profil ${PROFILE}`);
if (!ASSET) throw new Error("brak ASSET_ID");

export const options = {
  scenarios: {
    panel: {
      executor: "ramping-vus",
      exec: "panel",
      startVUs: 0,
      stages: [
        { duration: P.ramp, target: P.users },
        { duration: P.duration, target: P.users },
        { duration: "10s", target: 0 },
      ],
    },
    backtesty: {
      executor: "per-vu-iterations",
      exec: "backtest",
      vus: P.backtests,
      iterations: 1,
      startTime: P.ramp,
      maxDuration: "5m",
    },
  },
  thresholds: {
    "http_req_duration{cache:tak}": ["p(95)<=300"],
    "http_req_duration{cache:nie}": ["p(95)<=1000"],
    server_5xx: ["rate<=0.001"],
    // użytkownik z czasem namysłu (≤ 120 zapytań/min) nie trafia na limit odczytu
    // (300/min per IP, `http_api/auth.py`); 429 = błąd profilu albo limitu
    limited_429: ["count==0"],
    backtest_done: [`count==${P.backtests}`],
    checks: ["rate==1.0"],
    // bez progu: wpisy tylko po to, żeby summary.json miało p95 każdego endpointu osobno;
    // nie w soak, bo każda podmetryka trzyma własną kopię próbek w pamięci k6
    ...(PROFILE === "soak"
      ? {}
      : Object.fromEntries(
          ["aktywa", "przeglad", "swiece", "ocena", "prognoza", "sygnal"].map((n) => [
            `http_req_duration{name:${n}}`,
            ["p(95)<600000"],
          ]),
        )),
  },
};

function client(n) {
  // adresy z bloku dokumentacyjnego 198.18.0.0/15 (RFC 2544), po jednym na użytkownika
  return { "X-GoatCash-Client-IP": `198.18.${(n >> 8) & 255}.${n & 255}` };
}

function get(name, path, cached, headers) {
  const tags = { cache: cached ? "tak" : "nie", name };
  const res = http.get(`${BASE}${path}`, { headers, tags });
  server5xx.add(res.status >= 500);
  count5xx(res);
  if (res.status === 429) limited.add(1);
  check(res, { [`${name} 200`]: (r) => r.status === 200 });
  return res;
}

export function panel() {
  const h = client(__VU);
  get("aktywa", "/v1/assets", true, h);
  get("przeglad", "/v1/market/overview", true, h);
  get("swiece", `/v1/assets/${ASSET}/candles?timeframe=1h&limit=200`, true, h);
  get("ocena", `/v1/assets/${ASSET}/assessment`, false, h);
  get("prognoza", `/v1/assets/${ASSET}/outlook`, false, h);
  get("sygnal", `/v1/assets/${ASSET}/signal`, false, h);
  sleep(3 + Math.random() * 5); // czas namysłu: kolejna strona po 3–8 s
}

export function backtest() {
  const h = Object.assign({ "Content-Type": "application/json" }, client(10000 + __VU));
  const body = JSON.stringify({
    asset_id: ASSET,
    start: "2026-01-05T00:00:00Z",
    end: "2026-01-06T00:00:00Z",
    strategy: { type: "buy_and_hold" },
  });
  for (let attempt = 0; attempt < 60; attempt++) {
    const res = http.post(`${BASE}/v1/backtests`, body, { headers: h, tags: { cache: "nie" } });
    const shed = res.status === 503 && Number(res.headers["Retry-After"]) >= 1;
    if (shed) {
      busy.add(1);
      sleep(Number(res.headers["Retry-After"]) * (0.5 + Math.random()));
      continue;
    }
    server5xx.add(res.status >= 500);
    count5xx(res);
    if (check(res, { "backtest 200": (r) => r.status === 200 })) done.add(1);
    return;
  }
}
