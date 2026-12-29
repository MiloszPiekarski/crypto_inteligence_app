import "server-only";
import type { paths } from "@goatcash/contracts";
import { createApiClient } from "@goatcash/contracts";
import { cache } from "react";
import type {
  AlertSettings,
  AssignableRole,
  BacktestRequest,
  ChannelInput,
  ConsentInput,
  ConsentKind,
  DeskRequestKind,
  PaperAccountInput,
  ProfileInput,
  RuleInput,
  RulePatch,
  SavedStrategyInput,
  Timeframe,
} from "@/lib/typy";

/** Wynik wywołania API: dane albo opis błędu do pokazania (RFC 9457: `title`, `detail`). */
export type Blad = {
  status: number;
  title: string;
  detail: string | null;
  /** 429: liczba sekund z nagłówka `Retry-After` (limit zapytań, G6p2) */
  ponowZa?: number;
};
export type Wynik<T> = { ok: true; data: T } | { ok: false; blad: Blad };

const BRAK_POLACZENIA: Blad = {
  status: 0,
  title: "Brak połączenia z serwerem danych",
  detail: "Serwer danych nie odpowiedział. Dane pojawią się po przywróceniu połączenia.",
};

export function adresApi(): string {
  return process.env.API_BASE_URL ?? "http://127.0.0.1:8000";
}

function klient() {
  return createApiClient(adresApi());
}

type Odpowiedz<T> = { data?: T; error?: unknown; response: Response };

function bladZ(odp: { error?: unknown; response: Response }): Blad {
  const e = odp.error as { title?: unknown; detail?: unknown } | undefined;
  const ponow = Number.parseInt(odp.response.headers.get("retry-after") ?? "", 10);
  return {
    status: odp.response.status,
    title: typeof e?.title === "string" ? e.title : "Błąd serwera danych",
    detail: typeof e?.detail === "string" ? e.detail : null,
    ...(odp.response.status === 429 && Number.isFinite(ponow) && ponow >= 0
      ? { ponowZa: ponow }
      : {}),
  };
}

async function wywolaj<T>(zapytanie: () => Promise<Odpowiedz<T>>): Promise<Wynik<T>> {
  try {
    const odp = await zapytanie();
    if (odp.data !== undefined && odp.response.ok) return { ok: true, data: odp.data };
    return { ok: false, blad: bladZ(odp) };
  } catch {
    return { ok: false, blad: BRAK_POLACZENIA };
  }
}

const bezCache = { cache: "no-store" } as const;
/** Limit czasu odczytów: API, które przyjmuje połączenie i nie odpowiada, nie może wieszać
 * stron ani zbierać otwartych żądań w procesie panelu (recenzja wdrożenia, E12b). */
const LIMIT_ODCZYTU_MS = 15_000;
const odczyt = (limit = LIMIT_ODCZYTU_MS) => ({ ...bezCache, signal: AbortSignal.timeout(limit) });

export const pobierzPrzeglad = cache(() =>
  wywolaj(() => klient().GET("/v1/market/overview", odczyt())),
);

export const pobierzAktywa = cache(() =>
  wywolaj(() => klient().GET("/v1/assets", { ...odczyt(), params: { query: { limit: 200 } } })),
);

export const pobierzAktywo = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}", { ...odczyt(), params: { path: { asset_id: id } } }),
  ),
);

export const pobierzSwiece = cache((id: string, timeframe: Timeframe, limit = 200) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/candles", {
      ...odczyt(),
      params: { path: { asset_id: id }, query: { timeframe, limit } },
    }),
  ),
);

export const pobierzWskazniki = cache((id: string, timeframe: Timeframe) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/indicators", {
      ...odczyt(),
      params: { path: { asset_id: id }, query: { timeframe, limit: 200 } },
    }),
  ),
);

export const pobierzOcene = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/assessment", {
      ...odczyt(),
      params: { path: { asset_id: id }, query: { horizon: "1d" } },
    }),
  ),
);

export const pobierzDowody = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/evidence", {
      ...odczyt(),
      params: { path: { asset_id: id }, query: { horizon: "1d", limit: 50 } },
    }),
  ),
);

export const pobierzAgentow = cache(() => wywolaj(() => klient().GET("/v1/agents", odczyt())));

export const pobierzMetryki = cache((name: string) =>
  wywolaj(() =>
    klient().GET("/v1/agents/{name}/metrics", { ...odczyt(), params: { path: { name } } }),
  ),
);

const LIMIT_TESTU_MS = 60_000;
const ZA_DLUGO: Blad = {
  status: 0,
  title: "Test trwał za długo",
  detail: "Serwer nie zdążył policzyć wyniku w 60 s. Krótszy okres testu liczy się szybciej.",
};

export async function uruchomBacktest(body: BacktestRequest, ip: string | null = null) {
  const limit = AbortSignal.timeout(LIMIT_TESTU_MS);
  // limit backtestu jest per IP (G6p2): bez adresu klienta API widziałoby adres panelu
  const headers = ip ? { "X-GoatCash-Client-IP": ip } : undefined;
  const wynik = await wywolaj(() =>
    klient().POST("/v1/backtests", { ...bezCache, body, headers, signal: limit }),
  );
  return !wynik.ok && limit.aborted ? { ok: false as const, blad: ZA_DLUGO } : wynik;
}

/** Nagłówki wywołania w imieniu zalogowanego (JWT z Better Auth, adres klienta dla limitu). */
export function naglowkiKonta(dane: { token: string; ip: string | null }): Record<string, string> {
  return {
    Authorization: `Bearer ${dane.token}`,
    ...(dane.ip ? { "X-GoatCash-Client-IP": dane.ip } : {}),
  };
}

const LIMIT_AI_MS = 90_000;
const AI_ZA_DLUGO: Blad = {
  status: 0,
  title: "Odpowiedź trwała za długo",
  detail: "Funkcja AI nie odpowiedziała w 90 s. Ponowna próba jest możliwa później.",
};

async function zLimitem<T>(ms: number, za: Blad, f: (s: AbortSignal) => Promise<Wynik<T>>) {
  const limit = AbortSignal.timeout(ms);
  const wynik = await f(limit);
  return !wynik.ok && limit.aborted ? { ok: false as const, blad: za } : wynik;
}

export function zapytajRynek(
  pytanie: string,
  konto: { token: string; ip: string | null },
  kontekst: string | null = null,
) {
  return zLimitem(LIMIT_AI_MS, AI_ZA_DLUGO, (signal) =>
    wywolaj(() =>
      klient().POST("/v1/chat", {
        ...bezCache,
        body: kontekst === null ? { question: pytanie } : { question: pytanie, context: kontekst },
        headers: naglowkiKonta(konto),
        signal,
      }),
    ),
  );
}

export function opiszStrategie(zdanie: string, konto: { token: string; ip: string | null }) {
  return zLimitem(LIMIT_AI_MS, AI_ZA_DLUGO, (signal) =>
    wywolaj(() =>
      klient().POST("/v1/strategy-drafts", {
        ...bezCache,
        body: { sentence: zdanie },
        headers: naglowkiKonta(konto),
        signal,
      }),
    ),
  );
}

export function pobierzKonto(konto: { token: string; ip: string | null }) {
  return wywolaj(() => klient().GET("/v1/me", { ...odczyt(), headers: naglowkiKonta(konto) }));
}

export function pobierzObserwowane(konto: { token: string; ip: string | null }) {
  return wywolaj(() =>
    klient().GET("/v1/me/watchlist", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

export function pobierzStrategie(konto: { token: string; ip: string | null }) {
  return wywolaj(() =>
    klient().GET("/v1/me/strategies", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

/** Zapis listy obserwowanych (całej; API zastępuje listę, najwyżej 20 aktywów). */
export function ustawObserwowane(assets: string[], konto: { token: string; ip: string | null }) {
  return wywolaj(() =>
    klient().PUT("/v1/me/watchlist", {
      ...odczyt(),
      body: { assets },
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Zapis strategii na koncie (konfiguracja i koszty jak w zapytaniu backtestu). */
export function zapiszStrategieApi(
  body: SavedStrategyInput,
  konto: { token: string; ip: string | null },
) {
  return wywolaj(() =>
    klient().POST("/v1/me/strategies", { ...odczyt(), body, headers: naglowkiKonta(konto) }),
  );
}

/** Włączenie strategii na koncie papierowym; API najpierw liczy backtest, więc limity jak tam. */
export function wlaczKontoPapierowe(body: PaperAccountInput, konto: DaneKonta) {
  return zLimitem(LIMIT_TESTU_MS, ZA_DLUGO, (signal) =>
    wywolaj(() =>
      klient().POST("/v1/me/paper-accounts", {
        ...bezCache,
        body,
        headers: naglowkiKonta(konto),
        signal,
      }),
    ),
  );
}

export function pobierzKontoPapierowe(id: string, konto: DaneKonta) {
  return zLimitem(LIMIT_TESTU_MS, ZA_DLUGO, (signal) =>
    wywolaj(() =>
      klient().GET("/v1/me/strategies/{strategy_id}/paper", {
        ...bezCache,
        params: { path: { strategy_id: id } },
        headers: naglowkiKonta(konto),
        signal,
      }),
    ),
  );
}

/** Usunięcie zapisanej strategii (204); cudza albo nieistniejąca daje 404, jak w API. */
export async function usunStrategieApi(id: string, konto: { token: string; ip: string | null }) {
  try {
    const odp = await klient().DELETE("/v1/me/strategies/{strategy_id}", {
      ...odczyt(),
      params: { path: { strategy_id: id } },
      headers: naglowkiKonta(konto),
    });
    return odp.response.status === 204
      ? { ok: true as const }
      : { ok: false as const, blad: bladZ(odp) };
  } catch {
    return { ok: false as const, blad: BRAK_POLACZENIA };
  }
}

export type DaneKonta = { token: string; ip: string | null };

// Pełny E6 (rozmowa 02): profil, zgody i panel administratora. Uprawnienia sprawdza zawsze
// API (rola z bazy przy każdym zapytaniu); panel tylko ukrywa sekcję administratora.

/** Zmiana profilu: tylko podane pola (`null` czyści nazwę albo profil ryzyka). */
export function zmienProfilApi(body: ProfileInput, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PATCH("/v1/me", { ...odczyt(), body, headers: naglowkiKonta(konto) }),
  );
}

export function pobierzZgody(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/me/consents", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

/** Udzielenie albo wycofanie zgody na wersję tekstu (inna niż bieżąca: 409). */
export function ustawZgodeApi(kind: ConsentKind, body: ConsentInput, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PUT("/v1/me/consents/{kind}", {
      ...odczyt(),
      params: { path: { kind } },
      body,
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Strona listy kont (administrator); `po` = kursor `after` z poprzedniej strony. */
export function pobierzKontaAdmin(po: string | undefined, limit: number, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/users", {
      ...odczyt(),
      params: { query: { limit, ...(po ? { after: po } : {}) } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function ustawRoleApi(id: string, role: AssignableRole, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PUT("/v1/admin/users/{user_id}/role", {
      ...odczyt(),
      params: { path: { user_id: id } },
      body: { role },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function ustawBlokadeApi(id: string, blocked: boolean, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PUT("/v1/admin/users/{user_id}/block", {
      ...odczyt(),
      params: { path: { user_id: id } },
      body: { blocked },
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Status jakości danych giełd (administrator; karta E6 pkt 9). */
export function pobierzDqAdmin(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/dq", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

/** Biurko Mózgu AI (administrator, E21b): stan, pozycje, okazje z głosami, limity, prośby. */
export function pobierzBiurko(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/brain/desk", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

export type PytanieDziennika = paths["/v1/admin/brain/decisions"]["get"]["parameters"]["query"];

/** Dziennik decyzji mózgu z jednej doby (administrator). */
export function pobierzDziennik(p: PytanieDziennika, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/brain/decisions", {
      ...odczyt(),
      headers: naglowkiKonta(konto),
      params: { query: p },
    }),
  );
}

/** Raport tygodnia mózgu z dziennika (administrator): 0 = ten tydzień, 1 = poprzedni. */
export function pobierzTydzien(wstecz: number, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/brain/week", {
      ...odczyt(30_000), // pierwszy odczyt po wdrożeniu liczy cały tydzień
      headers: naglowkiKonta(konto),
      params: { query: { back: wstecz } },
    }),
  );
}

/** Jedna decyzja mózgu policzona od nowa z zapisanego wejścia. */
export function pobierzDecyzje(seq: number, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/brain/decisions/{seq}", {
      ...odczyt(),
      headers: naglowkiKonta(konto),
      params: { path: { seq } },
    }),
  );
}

/** Prośba do mózgu (202 = zapisana, wykona ją mózg). */
export function wyslijProsbeApi(kind: DeskRequestKind, konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/admin/brain/requests", {
      ...odczyt(),
      body: { kind },
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Strona dziennika audytu (najnowsze najpierw); `przed` = kursor `before`. */
export function pobierzAudyt(przed: number | undefined, limit: number, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/admin/audit", {
      ...odczyt(),
      params: { query: { limit, ...(przed ? { before: przed } : {}) } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export async function usunKontoApi(konto: { token: string; ip: string | null }) {
  try {
    const odp = await klient().DELETE("/v1/me", { ...odczyt(), headers: naglowkiKonta(konto) });
    return odp.response.status === 204
      ? { ok: true as const }
      : { ok: false as const, blad: bladZ(odp) };
  } catch {
    return { ok: false as const, blad: BRAK_POLACZENIA };
  }
}

export const pobierzPerspektywe = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/outlook", {
      ...odczyt(),
      params: { path: { asset_id: id } },
    }),
  ),
);

/** Prognoza wahań na dzień UTC (S27b, decyzja S47). */
export const pobierzWahania = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/volatility", {
      ...odczyt(),
      params: { path: { asset_id: id } },
    }),
  ),
);

export const pobierzWyjasnienie = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/explanation", {
      ...odczyt(),
      params: { path: { asset_id: id } },
    }),
  ),
);

export const pobierzNarracje = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/narrative", {
      ...odczyt(),
      params: { path: { asset_id: id } },
    }),
  ),
);

// Sygnały transakcyjne (E19, ADR-0011): plan albo „Brak sygnału”, dziennik, ścieżki ceny
export const pobierzSygnaly = cache(() => wywolaj(() => klient().GET("/v1/signals", odczyt())));

// Tryb cienia (S16, decyzja S34): hipotezy kierunkowe w obserwacji, bez sygnałów
export const pobierzTrybCienia = cache(() =>
  wywolaj(() => klient().GET("/v1/signals/shadow", odczyt())),
);

// Dziennik kontraktów z datą wygaśnięcia (S26b): sygnały zapisane przed faktem i rozliczone
export const pobierzDziennikKwartalny = cache(() =>
  wywolaj(() => klient().GET("/v1/signals/quarterly-ledger", odczyt())),
);

// Mózg AI, krok M1 (decyzja M39): stan zbierania danych z giełd na żywo
export const pobierzDaneMozgu = cache(() =>
  wywolaj(() => klient().GET("/v1/brain/data-status", odczyt())),
);

export const pobierzDziennikSygnalow = cache(() =>
  wywolaj(() =>
    klient().GET("/v1/signals/history", { ...odczyt(), params: { query: { limit: 100 } } }),
  ),
);

export const pobierzSygnalAktywa = cache((id: string) =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/signal", {
      ...odczyt(),
      params: { path: { asset_id: id } },
    }),
  ),
);

export const pobierzPrzyszlosc = cache((id: string, horyzont: "24h" | "7d") =>
  wywolaj(() =>
    klient().GET("/v1/assets/{asset_id}/future", {
      ...odczyt(),
      params: { path: { asset_id: id }, query: { horizon: horyzont } },
    }),
  ),
);

// Alerty użytkownika (E13, rozmowa 08): reguły, kanały, kod Telegrama, ustawienia i skrzynka
// z tokenem zalogowanego; wypisanie z e-maili bez logowania (token z linku, RFC 8058).

/** Odpowiedź 204 (usunięcie): bez treści, błąd jak przy innych wywołaniach. */
async function bezTresci(zapytanie: () => Promise<Odpowiedz<unknown>>) {
  try {
    const odp = await zapytanie();
    return odp.response.status === 204
      ? { ok: true as const }
      : { ok: false as const, blad: bladZ(odp) };
  } catch {
    return { ok: false as const, blad: BRAK_POLACZENIA };
  }
}

export function pobierzRegulyAlertow(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/rules", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

export function dodajReguleAlertu(body: RuleInput, konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/rules", { ...odczyt(), body, headers: naglowkiKonta(konto) }),
  );
}

export function zmienReguleAlertu(id: string, body: RulePatch, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PATCH("/v1/alerts/rules/{rule_id}", {
      ...odczyt(),
      params: { path: { rule_id: id } },
      body,
      headers: naglowkiKonta(konto),
    }),
  );
}

export function usunReguleAlertu(id: string, konto: DaneKonta) {
  return bezTresci(() =>
    klient().DELETE("/v1/alerts/rules/{rule_id}", {
      ...odczyt(),
      params: { path: { rule_id: id } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function pobierzKanalyAlertow(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/channels", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

/** Nowy kanał (e-mail konta albo Web Push); ten sam adres drugi raz tylko odświeża kanał. */
export function dodajKanalAlertow(body: ChannelInput, konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/channels", { ...odczyt(), body, headers: naglowkiKonta(konto) }),
  );
}

export function wlaczKanalAlertow(id: string, konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/channels/{channel_id}/enable", {
      ...odczyt(),
      params: { path: { channel_id: id } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function usunKanalAlertow(id: string, konto: DaneKonta) {
  return bezTresci(() =>
    klient().DELETE("/v1/alerts/channels/{channel_id}", {
      ...odczyt(),
      params: { path: { channel_id: id } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function kodTelegramuApi(konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/telegram/link-code", {
      ...odczyt(),
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Klucz publiczny VAPID do `PushManager.subscribe` (503: Web Push nieskonfigurowany). */
export function pobierzKluczPush(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/push-key", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

export function pobierzUstawieniaAlertow(konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/settings", { ...odczyt(), headers: naglowkiKonta(konto) }),
  );
}

export function zapiszUstawieniaAlertow(body: AlertSettings, konto: DaneKonta) {
  return wywolaj(() =>
    klient().PUT("/v1/alerts/settings", { ...odczyt(), body, headers: naglowkiKonta(konto) }),
  );
}

/** Strona skrzynki (najnowsze najpierw); `przed` = kursor `before` (`next_before`). */
export function pobierzSkrzynkeAlertow(przed: number | undefined, limit: number, konto: DaneKonta) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/inbox", {
      ...odczyt(),
      params: { query: { limit, ...(przed ? { before: przed } : {}) } },
      headers: naglowkiKonta(konto),
    }),
  );
}

export function oznaczAlertyApi(konto: DaneKonta) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/inbox/read", {
      ...odczyt(),
      body: { all: true },
      headers: naglowkiKonta(konto),
    }),
  );
}

/** Sprawdzenie linku wypisania (bez zmian; bez logowania). */
export function sprawdzWypisanie(token: string) {
  return wywolaj(() =>
    klient().GET("/v1/alerts/unsubscribe", { ...odczyt(), params: { query: { token } } }),
  );
}

/** Wypisanie z alertów e-mail (bez logowania); `ip` dla limitu per IP w API. */
export function wypiszApi(token: string, ip: string | null) {
  return wywolaj(() =>
    klient().POST("/v1/alerts/unsubscribe", {
      ...odczyt(),
      params: { query: { token } },
      headers: ip ? { "X-GoatCash-Client-IP": ip } : undefined,
    }),
  );
}

// E18 (rozmowa 11): skan tokenu Solana tylko dla zalogowanych (koszt kredytów RPC, dzienny
// limit na konto); skan na żywo trwa do kilkunastu sekund, więc dłuższy limit niż odczyt.
const LIMIT_SKANU_MS = 45_000;
const SKAN_ZA_DLUGO: Blad = {
  status: 504,
  title: "Skan trwał za długo",
  detail: "Skaner nie odpowiedział w 45 s. Ponowna próba jest możliwa za chwilę.",
};

export function pobierzSkanTokenu(mint: string, konto: { token: string; ip: string | null }) {
  return zLimitem(LIMIT_SKANU_MS, SKAN_ZA_DLUGO, (signal) =>
    wywolaj(() =>
      klient().GET("/v1/onchain/tokens/{mint}", {
        ...bezCache,
        params: { path: { mint } },
        headers: naglowkiKonta(konto),
        signal,
      }),
    ),
  );
}
