// @vitest-environment node
import { betterAuth } from "better-auth";
import { memoryAdapter } from "better-auth/adapters/memory";
import { expect, it } from "vitest";
import { bezIdTokenu, opcje, sprzatnij } from "@/lib/auth";

/** Audyt końcowy (K5, recenzja R1 i R3): sprzątanie przy nowej sesji usuwa wygasłe sesje
 * i linki, zostawia ważne, czyści `idToken` tylko zalogowanego konta; konto OAuth zapisuje się
 * bez `idToken`. Ten sam zapis na Postgresie kontem panelu: `auth.panel-db.test.ts`. */
const PRODUKCJA = {
  BETTER_AUTH_URL: "https://app.goatcash.app",
  BETTER_AUTH_SECRET: "test-sekret-panelu-0123456789-0123456789",
  AUTH_DATABASE_URL: "postgresql://nikt@127.0.0.1:1/brak",
  GOOGLE_CLIENT_ID: "klient",
  GOOGLE_CLIENT_SECRET: "sekret",
} as unknown as NodeJS.ProcessEnv;

async function kontekst() {
  const auth = betterAuth({
    baseURL: "http://127.0.0.1:3210",
    secret: "test-sprzatania-0123456789-0123456789",
    database: memoryAdapter({ user: [], session: [], account: [], verification: [], jwks: [] }),
  });
  return auth.$context;
}

it("sprzatnij: wygasłe sesje i linki znikają, ważne zostają; idToken tylko tego konta", async () => {
  const ctx = await kontekst();
  const a = ctx.internalAdapter;
  const teraz = new Date();
  const za = (s: number) => new Date(teraz.getTime() + s * 1000);
  const nowy = (id: string) =>
    a.createOAuthUser(
      { email: `${id}@example.test`, name: id, emailVerified: true, image: null },
      { providerId: "google", accountId: `g-${id}`, accessToken: "a", idToken: "jwt" },
    );
  const ja = (await nowy("ja")).user;
  const ktos = (await nowy("ktos")).user;
  const stara = await a.createSession(ktos.id);
  await a.updateSession(stara.token, { expiresAt: za(-60) });
  const wazna = await a.createSession(ktos.id);
  await a.createVerificationValue({ identifier: "stary", value: "x", expiresAt: za(-1) });
  await a.createVerificationValue({ identifier: "wazny", value: "y", expiresAt: za(600) });

  await sprzatnij(ctx.adapter, ja.id, teraz);

  expect(await a.findSession(stara.token)).toBeNull();
  expect((await a.findSession(wazna.token))?.session.id).toBe(wazna.id);
  expect(await a.findVerificationValue("stary")).toBeNull();
  expect(await a.findVerificationValue("wazny")).not.toBeNull();
  expect((await a.findAccounts(ja.id))[0]?.idToken ?? null).toBeNull();
  expect((await a.findAccounts(ktos.id))[0]?.idToken).toBe("jwt");
});

it("bezIdTokenu i haki w opcjach panelu", async () => {
  expect(await bezIdTokenu({ accountId: "g", idToken: "jwt" })).toEqual({
    data: { accountId: "g", idToken: null },
  });
  const haki = opcje(PRODUKCJA).databaseHooks;
  expect(haki.account.create.before).toBe(bezIdTokenu);
  expect(await haki.account.update.before({ idToken: "jwt" })).toEqual({
    data: { idToken: null },
  });
  // aktualizacja bez idToken (np. tylko tokeny dostępu) niczego nie dopisuje
  expect(await haki.account.update.before({})).toBeUndefined();
  expect(typeof haki.session.create.after).toBe("function");
});
