// @vitest-environment node
import { betterAuth } from "better-auth";
import { memoryAdapter } from "better-auth/adapters/memory";
import { expect, it } from "vitest";
import { usunLinkiKonta } from "@/lib/auth";

/** Usunięcie konta kasuje jego linki nowego hasła (`verification` z identyfikatorem konta
 * jako wartością; audyt końcowy rozszerzenia, K4), a cudze linki i stan OAuth zostają. Ten sam
 * zapis na Postgresie kontem panelu sprawdza `auth.panel-db.test.ts`. */
it("usunLinkiKonta kasuje tylko linki nowego hasła usuwanego konta", async () => {
  const baza = { user: [], session: [], account: [], verification: [], jwks: [] };
  const auth = betterAuth({
    baseURL: "http://127.0.0.1:3210",
    secret: "test-linkow-konta-0123456789-0123456789",
    database: memoryAdapter(baza),
  });
  const ctx = await auth.$context;
  const a = ctx.internalAdapter;
  const za = (s: number) => new Date(Date.now() + s * 1000);
  await a.createVerificationValue({
    identifier: "reset-password:t1",
    value: "konto-a",
    expiresAt: za(3600),
  });
  await a.createVerificationValue({
    identifier: "reset-password:t2",
    value: "konto-a",
    expiresAt: za(3600),
  });
  await a.createVerificationValue({
    identifier: "reset-password:t3",
    value: "konto-b",
    expiresAt: za(3600),
  });
  await a.createVerificationValue({
    identifier: "stan-oauth",
    value: '{"x":"konto-a"}',
    expiresAt: za(600),
  });

  await usunLinkiKonta(ctx, "konto-a");

  expect(await a.findVerificationValue("reset-password:t1")).toBeNull();
  expect(await a.findVerificationValue("reset-password:t2")).toBeNull();
  expect((await a.findVerificationValue("reset-password:t3"))?.value).toBe("konto-b");
  expect(await a.findVerificationValue("stan-oauth")).not.toBeNull();
});

/** Linki z prawdziwego `requestPasswordReset` (audyt końcowy rozszerzenia 12.12.2026, macierz
 * kont, poz. 32): test wyżej wstawia wiersze w założonym formacie; ten łapie zmianę formatu
 * zapisu linku przy aktualizacji Better Auth (link usuniętego konta nie może zadziałać). */
it("usunLinkiKonta kasuje link z requestPasswordReset, a link innego konta działa", async () => {
  const baza = { user: [], session: [], account: [], verification: [], jwks: [] };
  const tokeny = new Map<string, string>();
  const auth = betterAuth({
    baseURL: "http://127.0.0.1:3210",
    secret: "test-linkow-konta-0123456789-0123456789",
    database: memoryAdapter(baza),
    emailAndPassword: {
      enabled: true,
      sendResetPassword: async ({ user, token }) => {
        tokeny.set(user.email, token);
      },
    },
  });
  const haslo = "dlugie-haslo-testowe-1";
  const a = await auth.api.signUpEmail({
    body: { email: "a@example.com", password: haslo, name: "A" },
  });
  await auth.api.signUpEmail({ body: { email: "b@example.com", password: haslo, name: "B" } });
  for (const email of ["a@example.com", "b@example.com"]) {
    await auth.api.requestPasswordReset({ body: { email, redirectTo: "/konto" } });
  }
  expect(tokeny.size).toBe(2);

  await usunLinkiKonta(await auth.$context, a.user.id);

  const nowe = "inne-dlugie-haslo-2";
  await expect(
    auth.api.resetPassword({
      body: { token: tokeny.get("a@example.com") ?? "", newPassword: nowe },
    }),
  ).rejects.toThrow();
  await expect(
    auth.api.resetPassword({
      body: { token: tokeny.get("b@example.com") ?? "", newPassword: nowe },
    }),
  ).resolves.toMatchObject({ status: true });
});
