// @vitest-environment node
import { betterAuth } from "better-auth";
import { makeSignature } from "better-auth/crypto";
import { expect, it } from "vitest";
import { opcje } from "@/lib/auth";

/** G6p2: konto bazy panelu `goatcash_panel` (ensure-writer-role.sh panel) wystarcza Better Auth.
 * Uruchamia go `scripts/auth_schema_drift.py` z adresem Postgresa tym kontem
 * (`AUTH_PANEL_DB_URL`); bez zmiennej (zwykły `pnpm test`) test jest pomijany. Ścieżka jak przy
 * logowaniu przez Google i wylogowaniu: stan OAuth (weryfikacja: zapis, odczyt, usunięcie),
 * nowy użytkownik z kontem OAuth (szyfrowane tokeny), drugie logowanie (aktualizacja tokenów
 * i użytkownika), sesja (zapis, odczyt, przedłużenie, usunięcie), klucz JWKS (pierwszy zapis
 * przy podpisie JWT dla API). Ograniczenie (recenzja wdrożenia logowania, R9): kroki idą przez
 * `internalAdapter`, nie przez prawdziwą trasę `/callback/google` (ta wymaga Google albo atrapy
 * OIDC; tę ścieżkę sprawdza Playwright `auth-e2e-test` na koncie właściciela bazy). Uprawnienia
 * konta są na całych tabelach, więc trasa nie potrzebuje innych praw niż te same operacje. */
const url = process.env.AUTH_PANEL_DB_URL;

it.skipIf(!url)("Better Auth działa kontem goatcash_panel", async () => {
  const o = opcje({
    ...process.env,
    BETTER_AUTH_URL: "https://app.goatcash.app",
    BETTER_AUTH_SECRET: "kontrola-konta-panelu-bez-sekretu-0123456789",
    AUTH_DATABASE_URL: url,
    GOOGLE_CLIENT_ID: "kontrola-konta-panelu",
    GOOGLE_CLIENT_SECRET: "kontrola-konta-panelu",
    GOATCASH_AUTH_TEST_OIDC: undefined,
  });
  const auth = betterAuth(o);
  const ctx = await auth.$context;
  const a = ctx.internalAdapter;
  const id = `panel-${Date.now()}`;

  // stan OAuth przed przekierowaniem do Google i jego zużycie po powrocie
  await a.createVerificationValue({
    identifier: `stan-${id}`,
    value: "{}",
    expiresAt: new Date(Date.now() + 600_000),
  });
  expect(await a.findVerificationValue(`stan-${id}`)).not.toBeNull();
  await a.deleteVerificationByIdentifier(`stan-${id}`);
  expect(await a.findVerificationValue(`stan-${id}`)).toBeNull();

  // pierwsze logowanie: użytkownik i konto OAuth
  const { user, account } = await a.createOAuthUser(
    { email: `${id}@example.test`, name: "Koza", emailVerified: true, image: null },
    { providerId: "google", accountId: id, accessToken: "a", refreshToken: "r", idToken: "i" },
  );
  // drugie logowanie: nowe tokeny i dane profilu
  await a.updateAccount(account.id, { accessToken: "a2", refreshToken: "r2" });
  await a.updateUser(user.id, { name: "Koza 2" });
  expect((await a.findAccounts(user.id)).map((k) => k.accountId)).toEqual([id]);
  expect((await a.findUserById(user.id))?.name).toBe("Koza 2");

  // sesja: zapis, odczyt, przedłużenie, wylogowanie
  const sesja = await a.createSession(user.id);
  expect((await a.findSession(sesja.token))?.user.id).toBe(user.id);
  await a.updateSession(sesja.token, { expiresAt: new Date(Date.now() + 86_400_000) });
  await a.deleteSession(sesja.token);
  expect(await a.findSession(sesja.token)).toBeNull();

  // JWT dla API: pierwszy podpis zapisuje klucz w jwks, drugi go odczytuje
  const druga = await a.createSession(user.id);
  for (let i = 0; i < 2; i++) {
    // ciasteczko sesji jak z przeglądarki: podpisane sekretem (wartość.podpis), nazwa
    // z przedrostkiem __Secure- (useSecureCookies poza atrapą)
    const podpis = await makeSignature(druga.token, ctx.secret);
    const wartosc = encodeURIComponent(`${druga.token}.${podpis}`);
    const h = new Headers({ cookie: `${ctx.authCookies.sessionToken.name}=${wartosc}` });
    expect((await auth.api.getSession({ headers: h }))?.user.id).toBe(user.id);
    const { token } = await auth.api.getToken({ headers: h });
    expect(token.split(".")).toHaveLength(3);
  }
  await (o.database as { end: () => Promise<void> }).end();
});
