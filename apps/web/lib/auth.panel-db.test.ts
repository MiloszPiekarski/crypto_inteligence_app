// @vitest-environment node
import { betterAuth } from "better-auth";
import { makeSignature } from "better-auth/crypto";
import { expect, it } from "vitest";
import { dziennikPg } from "@/lib/audyt";
import { opcje, sprzatnij, usunLinkiKonta } from "@/lib/auth";

/** G6p2: konto bazy panelu `goatcash_panel` (ensure-writer-role.sh panel) wystarcza Better Auth.
 * Uruchamia go `scripts/auth_schema_drift.py` z adresem Postgresa tym kontem
 * (`AUTH_PANEL_DB_URL`); bez zmiennej (zwykły `pnpm test`) test jest pomijany. Ścieżka jak przy
 * logowaniu przez Google i wylogowaniu: stan OAuth (weryfikacja: zapis, odczyt, usunięcie),
 * nowy użytkownik z kontem OAuth (szyfrowane tokeny), drugie logowanie (aktualizacja tokenów
 * i użytkownika), sesja (zapis, odczyt, przedłużenie, usunięcie), klucz JWKS (pierwszy zapis
 * przy podpisie JWT dla API), a od 08.12.2026 „Moje konto”: hasło (konto `credential`:
 * zapis, zmiana), token nowego hasła (weryfikacja: zapis i zużycie), potwierdzenie adresu,
 * wylogowanie pozostałych sesji, odłączenie Google (usunięcie wiersza konta) i usunięcie linków
 * nowego hasła przy usuwaniu konta (K4), a od E6-7 wpis dziennika audytu. Ograniczenie (recenzja wdrożenia logowania, R9): kroki idą przez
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
    RESEND_API_KEY: "re_kontrola_konta_panelu",
    GOATCASH_MAIL_FROM: "GoatCash <konto@goatcash.app>",
    GOATCASH_AUTH_TEST_OIDC: undefined,
    GOATCASH_AUTH_TEST_MAIL: undefined,
  });
  expect(o.emailAndPassword.enabled).toBe(true);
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

  // „Moje konto” (08.12.2026): hasło, nowe hasło z linku, potwierdzenie adresu, sesje, Google
  const haslo = await a.linkAccount({
    userId: user.id,
    providerId: "credential",
    accountId: user.id,
    password: "skrot-1",
  });
  await a.updatePassword(user.id, "skrot-2");
  expect((await a.findCredentialAccount(user.id))?.password).toBe("skrot-2");
  await a.createVerificationValue({
    identifier: `reset-password:${id}`,
    value: user.id,
    expiresAt: new Date(Date.now() + 3_600_000),
  });
  expect(await a.consumeVerificationValue(`reset-password:${id}`)).toBeTruthy();
  // usunięcie konta kasuje jego niezużyte linki nowego hasła (K4, `usunKonto`)
  await a.createVerificationValue({
    identifier: `reset-password:${id}-2`,
    value: user.id,
    expiresAt: new Date(Date.now() + 3_600_000),
  });
  await a.createVerificationValue({
    identifier: `reset-password:${id}-obcy`,
    value: `${user.id}-obcy`,
    expiresAt: new Date(Date.now() + 3_600_000),
  });
  await usunLinkiKonta(ctx, user.id);
  expect(await a.findVerificationValue(`reset-password:${id}-2`)).toBeNull();
  // cudzy link zostaje (recenzja K4, R6)
  expect((await a.findVerificationValue(`reset-password:${id}-obcy`))?.value).toBe(
    `${user.id}-obcy`,
  );
  await a.deleteVerificationByIdentifier(`reset-password:${id}-obcy`);
  await a.updateUser(user.id, { emailVerified: true, email: `nowy-${id}@example.test` });
  await a.createSession(user.id);
  await a.deleteUserSessions(user.id);
  expect(await a.listSessions(user.id)).toHaveLength(0);
  // sprzątanie przy nowej sesji (audyt K5): wygasła sesja i wygasły link znikają (operator
  // `lt` na `timestamptz`), ważny link zostaje, idToken wyczyszczony; idToken wpisany z
  // pominięciem haków (hak `account.update.before` sam by go wyzerował; recenzja K5, R1)
  const wygasla = await a.createSession(user.id);
  await a.updateSession(wygasla.token, { expiresAt: new Date(Date.now() - 60_000) });
  await a.createVerificationValue({
    identifier: `stary-${id}`,
    value: "x",
    expiresAt: new Date(Date.now() - 60_000),
  });
  await a.createVerificationValue({
    identifier: `wazny-${id}`,
    value: "y",
    expiresAt: new Date(Date.now() + 600_000),
  });
  await ctx.adapter.update({
    model: "account",
    where: [{ field: "id", value: account.id }],
    update: { idToken: "jwt" },
  });
  expect((await a.findAccounts(user.id)).find((k) => k.id === account.id)?.idToken).toBe("jwt");
  await sprzatnij(ctx.adapter, user.id, new Date());
  expect(await a.findSession(wygasla.token)).toBeNull();
  const linki = await ctx.adapter.findMany<{ identifier: string }>({
    model: "verification",
    where: [{ field: "identifier", operator: "in", value: [`stary-${id}`, `wazny-${id}`] }],
  });
  expect(linki.map((l) => l.identifier)).toEqual([`wazny-${id}`]);
  expect((await a.findAccounts(user.id)).every((k) => !k.idToken)).toBe(true);
  await a.deleteAccount(account.id);
  expect((await a.findAccounts(user.id)).map((k) => k.id)).toEqual([haslo.id]);
  // dziennik audytu (E6-7): konto panelu dopisuje do `audit_log` tą samą pulą (tylko INSERT
  // czterech kolumn; odczyt, zmiana i usunięcie: test_panel_role_db.py)
  const pula = o.database as unknown as Parameters<typeof dziennikPg>[0];
  await dziennikPg(pula).zapisz({
    actor: user.id,
    action: "logowanie",
    target: user.id,
    details: { sposob: "google" },
  });
  await (o.database as { end: () => Promise<void> }).end();
});
