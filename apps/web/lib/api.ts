import "server-only";
import { createApiClient } from "@goatcash/contracts";
import { cache } from "react";
import type { BacktestRequest, Timeframe } from "@/lib/typy";

/** Wynik wywołania API: dane albo opis błędu do pokazania (RFC 9457: `title`, `detail`). */
export type Blad = { status: number; title: string; detail: string | null };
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
  return {
    status: odp.response.status,
    title: typeof e?.title === "string" ? e.title : "Błąd serwera danych",
    detail: typeof e?.detail === "string" ? e.detail : null,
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
const odczyt = () => ({ ...bezCache, signal: AbortSignal.timeout(LIMIT_ODCZYTU_MS) });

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

export async function uruchomBacktest(body: BacktestRequest) {
  const limit = AbortSignal.timeout(LIMIT_TESTU_MS);
  const wynik = await wywolaj(() =>
    klient().POST("/v1/backtests", { ...bezCache, body, signal: limit }),
  );
  return !wynik.ok && limit.aborted ? { ok: false as const, blad: ZA_DLUGO } : wynik;
}
