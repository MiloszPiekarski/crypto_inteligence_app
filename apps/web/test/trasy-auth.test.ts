// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { GET, POST } from "@/app/api/auth/[...all]/route";

/** Trasy Better Auth przez HTTP (recenzja logowania panelu, F1): tylko powrót od Google i JWKS;
 * token, sesja i tokeny Google tylko w procesie serwera panelu. Tryb atrapy (sesje w pamięci),
 * żeby test nie potrzebował bazy. */
const PANEL = "http://127.0.0.1:3210";

afterEach(() => {
  vi.unstubAllEnvs();
});

function zLogowaniem() {
  vi.stubEnv("BETTER_AUTH_URL", PANEL);
  vi.stubEnv("BETTER_AUTH_SECRET", "test-sekret-panelu-0123456789-0123456789");
  vi.stubEnv("GOATCASH_AUTH_TEST_OIDC", "http://127.0.0.1:4020");
}

describe("route /api/auth/*", () => {
  it.each(["token", "get-session", "get-access-token", "list-sessions", "list-accounts", "ok"])(
    "GET /api/auth/%s → 404",
    async (trasa) => {
      zLogowaniem();
      const odp = await GET(new Request(`${PANEL}/api/auth/${trasa}`));
      expect(odp.status).toBe(404);
      expect(odp.headers.get("set-auth-jwt")).toBeNull();
    },
  );

  it.each(["sign-in/social", "sign-out", "update-user", "revoke-sessions", "callback/google"])(
    "POST /api/auth/%s → 404",
    async (trasa) => {
      zLogowaniem();
      const odp = await POST();
      expect(odp.status, trasa).toBe(404);
    },
  );

  it("GET /api/auth/jwks: klucz publiczny Ed25519 bez części prywatnej", async () => {
    zLogowaniem();
    const odp = await GET(new Request(`${PANEL}/api/auth/jwks`));
    expect(odp.status).toBe(200);
    const { keys } = (await odp.json()) as { keys: Record<string, unknown>[] };
    expect(keys.length).toBeGreaterThan(0);
    for (const k of keys) {
      expect(k).toMatchObject({ kty: "OKP", crv: "Ed25519" });
      expect(k).not.toHaveProperty("d");
    }
  });

  it("bez konfiguracji logowania każda trasa → 404", async () => {
    const odp = await GET(new Request(`${PANEL}/api/auth/jwks`));
    expect(odp.status).toBe(404);
  });
});
