// k6: limity zapytań API z nagłówkami RateLimit-* (pełny E6, bramka G6, F-11; rozmowa 02).
// Serwer: scripts/api_test_server.py z prawdziwym Valkey (scripts/api_k6_test.sh).
// Scenariusze po kolei (jeden wirtualny użytkownik, deterministycznie):
//   1. odczyt: limit `read` per IP; dokładnie LIMIT odpowiedzi 200 z RateLimit-Policy
//      i RateLimit, potem 429 z Retry-After; inny adres dalej 200;
//   2. zapisy konta: limit `account` per użytkownik; po wyczerpaniu 429 z Retry-After;
//   3. backtest gościa: limit `backtest` per IP.
// Każde sprawdzenie musi przejść w 100% (próg checks: rate==1.0).

import { check } from "k6";
import http from "k6/http";

const BASE = __ENV.API_URL || "http://127.0.0.1:8765";
const TOKENS = JSON.parse(open(__ENV.TOKENS_FILE));
const READ_LIMIT = Number(__ENV.READ_LIMIT || 300);
const ACCOUNT_LIMIT = Number(__ENV.ACCOUNT_LIMIT || 300);
const BACKTEST_LIMIT = Number(__ENV.BACKTEST_LIMIT || 60);
const ASSET = __ENV.ASSET_ID;

export const options = {
  vus: 1,
  iterations: 1,
  thresholds: { checks: ["rate==1.0"] },
};

function ip(n) {
  return { "X-GoatCash-Client-IP": `198.51.100.${n}` };
}

function limited(res) {
  return (
    res.status === 429 &&
    Number(res.headers["Retry-After"]) >= 1 &&
    /r=0;/.test(res.headers.Ratelimit || "") &&
    (res.headers["Content-Type"] || "").startsWith("application/problem+json")
  );
}

export default function () {
  // 1. odczyt per IP
  for (let i = 0; i < READ_LIMIT; i++) {
    const res = http.get(`${BASE}/v1/assets`, { headers: ip(1) });
    check(res, {
      "odczyt w limicie: 200": (r) => r.status === 200,
      "odczyt: RateLimit-Policy": (r) =>
        (r.headers["Ratelimit-Policy"] || "").includes('"read-ip"'),
      "odczyt: RateLimit pozostało": (r) =>
        (r.headers.Ratelimit || "").includes(`r=${READ_LIMIT - i - 1};`),
    });
  }
  check(http.get(`${BASE}/v1/market/overview`, { headers: ip(1) }), {
    "odczyt ponad limit: 429 z nagłówkami": limited,
  });
  check(http.get(`${BASE}/v1/assets`, { headers: ip(2) }), {
    "inny adres: 200": (r) => r.status === 200,
  });

  // 2. zapisy konta per użytkownik (różne adresy: liczy się limit użytkownika)
  const auth = { Authorization: `Bearer ${TOKENS.user}`, "Content-Type": "application/json" };
  const body = JSON.stringify({ assets: [ASSET] });
  for (let i = 0; i < ACCOUNT_LIMIT; i++) {
    const res = http.put(`${BASE}/v1/me/watchlist`, body, {
      headers: { ...auth, ...ip(10 + (i % 50)) },
    });
    check(res, {
      "zapis konta w limicie: 200": (r) => r.status === 200,
      "zapis konta: RateLimit": (r) => (r.headers.Ratelimit || "").includes('"account-user"'),
    });
  }
  check(http.put(`${BASE}/v1/me/watchlist`, body, { headers: { ...auth, ...ip(99) } }), {
    "zapis konta ponad limit: 429 z nagłówkami": limited,
  });

  // 3. backtest gościa per IP
  const bt = JSON.stringify({
    asset_id: ASSET,
    start: "2026-01-05T00:00:00Z",
    end: "2026-01-06T00:00:00Z",
    strategy: { type: "buy_and_hold" },
  });
  const json = { "Content-Type": "application/json" };
  for (let i = 0; i < BACKTEST_LIMIT; i++) {
    const res = http.post(`${BASE}/v1/backtests`, bt, { headers: { ...json, ...ip(200) } });
    check(res, { "backtest w limicie: nie 429": (r) => r.status !== 429 });
  }
  check(http.post(`${BASE}/v1/backtests`, bt, { headers: { ...json, ...ip(200) } }), {
    "backtest ponad limit: 429 z nagłówkami": limited,
  });
}
