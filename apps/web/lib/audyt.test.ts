// @vitest-environment node
import { createHmac } from "node:crypto";
import { betterAuth } from "better-auth";
import { APIError, createEmailVerificationToken } from "better-auth/api";
import { describe, expect, it, vi } from "vitest";
import {
  AKCJE,
  type Dziennik,
  dziennikPg,
  dziennikWPamieci,
  type PunktKoncowy,
  udany,
  type WpisAudytu,
  wpisNowegoKonta,
  wpisOdlaczenia,
  wpisPunktu,
  wpisUsunieciaSesji,
  zapiszBezpiecznie,
} from "@/lib/audyt";
import { opcje } from "@/lib/auth";

/** E6-7: zdarzenia bezpieczeństwa panelu w `audit_log`. Najpierw mapowanie (ścieżki Better Auth
 * 1.7.27 z `node_modules`), potem prawdziwy Better Auth z opcjami panelu (baza w pamięci, jak
 * w e2e): wpis przy powodzeniu, brak przy błędzie i przy logowaniu czekającym na kod TOTP. */

const JA = "u-ja";
const sesja = { user: { id: JA } };
const punkt = (p: Partial<PunktKoncowy>): PunktKoncowy => ({
  path: undefined,
  returned: { status: true },
  newSession: null,
  session: null,
  ...p,
});
const przekierowanie = (adres: string) =>
  new APIError("FOUND", undefined, new Headers({ location: adres }));

describe("udany", () => {
  it.each([
    [{ status: true }, true],
    [null, true],
    [new APIError("BAD_REQUEST", { code: "INVALID_PASSWORD" }), false],
    [new APIError("UNAUTHORIZED"), false],
    [przekierowanie("/konto"), true],
    [przekierowanie("http://127.0.0.1:3210/konto?sekcja=bezpieczenstwo"), true],
    [przekierowanie("/konto?blad=logowanie&error=state_not_found"), false],
    [new APIError("FOUND"), false],
  ])("%o → %s", (wynik, oczekiwany) => {
    expect(udany(wynik)).toBe(oczekiwany);
  });
});

describe("wpisPunktu: ścieżki endpointów i akcje", () => {
  const logowanie = (sposob: string) => ({
    actor: JA,
    action: "logowanie",
    target: JA,
    details: { sposob },
  });
  it.each<[string, Partial<PunktKoncowy>, WpisAudytu | null]>([
    ["/sign-in/email", { newSession: sesja }, logowanie("haslo") as WpisAudytu],
    // konto z TOTP: hak `twoFactor` usunął sesję, wpis dopiero po kodzie
    ["/sign-in/email", { newSession: null, returned: { twoFactorRedirect: true } }, null],
    [
      "/sign-in/email",
      { newSession: sesja, returned: new APIError("UNAUTHORIZED", { code: "X" }) },
      null,
    ],
    ["/sign-in/social", { newSession: sesja }, logowanie("google") as WpisAudytu],
    [
      "/callback/:id",
      { newSession: sesja, returned: przekierowanie("/konto") },
      logowanie("google") as WpisAudytu,
    ],
    ["/callback/:id", { newSession: null, returned: przekierowanie("/konto") }, null],
    [
      "/callback/:id",
      { newSession: sesja, returned: przekierowanie("/konto?error=access_denied") },
      null,
    ],
    ["/passkey/verify-authentication", { newSession: sesja }, logowanie("passkey") as WpisAudytu],
    ["/two-factor/verify-totp", { newSession: sesja }, logowanie("totp") as WpisAudytu],
    [
      "/two-factor/verify-totp",
      { newSession: sesja, session: sesja },
      { actor: JA, action: "totp_wlaczony", target: JA, details: {} },
    ],
    // sprawdzenie kodu przy zalogowanym koncie (np. przed dodaniem passkey): bez wpisu
    ["/two-factor/verify-totp", { newSession: null, session: sesja }, null],
    [
      "/two-factor/verify-backup-code",
      { newSession: sesja },
      logowanie("kod_zapasowy") as WpisAudytu,
    ],
    ["/two-factor/verify-backup-code", { newSession: null, session: sesja }, null],
    [
      "/two-factor/disable",
      { session: sesja },
      { actor: JA, action: "totp_wylaczony", target: JA, details: {} },
    ],
    [
      "/two-factor/generate-backup-codes",
      { session: sesja },
      { actor: JA, action: "kody_zapasowe_wygenerowane", target: JA, details: {} },
    ],
    [
      "/change-password",
      { session: sesja },
      { actor: JA, action: "haslo_zmienione", target: JA, details: {} },
    ],
    [
      "/change-password",
      { session: sesja, returned: new APIError("BAD_REQUEST", { code: "INVALID_PASSWORD" }) },
      null,
    ],
    [
      "/passkey/verify-registration",
      { session: sesja },
      { actor: JA, action: "passkey_dodany", target: JA, details: {} },
    ],
    [
      "/passkey/delete-passkey",
      { session: sesja },
      { actor: JA, action: "passkey_usuniety", target: JA, details: {} },
    ],
    [
      "/revoke-session",
      { session: sesja },
      { actor: JA, action: "sesje_uniewaznione", target: JA, details: { zakres: "jedna" } },
    ],
    [
      "/revoke-other-sessions",
      { session: sesja },
      { actor: JA, action: "sesje_uniewaznione", target: JA, details: { zakres: "inne" } },
    ],
    [
      "/revoke-sessions",
      { session: sesja },
      { actor: JA, action: "sesje_uniewaznione", target: JA, details: { zakres: "wszystkie" } },
    ],
    // bez sesji nie ma kogo zapisać
    ["/two-factor/disable", { session: null }, null],
    ["/get-session", { session: sesja }, null],
    ["/two-factor/enable", { session: sesja }, null],
    ["/update-user", { session: sesja }, null],
  ])("%s %o", (path, p, oczekiwany) => {
    expect(wpisPunktu(punkt({ path, ...p }))).toEqual(oczekiwany);
  });

  it("zmiana adresu e-mail: wpis tylko po linku z nowego adresu, bez adresów w details", async () => {
    const sekret = "test-sekret-panelu-0123456789-0123456789";
    const token = (requestType?: string) =>
      createEmailVerificationToken(sekret, "stary@example.test", "nowy@example.test", 3600, {
        userId: JA,
        ...(requestType ? { requestType } : {}),
      });
    const zmiana = wpisPunktu(
      punkt({
        path: "/verify-email",
        query: { token: await token("change-email-verification") },
      }),
    );
    expect(zmiana).toEqual({ actor: JA, action: "email_zmieniony", target: JA, details: {} });
    expect(JSON.stringify(zmiana)).not.toContain("example.test");
    const potwierdzenie = await token("change-email-confirmation");
    expect(wpisPunktu(punkt({ path: "/verify-email", query: { token: potwierdzenie } }))).toBe(
      null,
    );
    const zwykle = await createEmailVerificationToken(sekret, "ja@example.test");
    expect(wpisPunktu(punkt({ path: "/verify-email", query: { token: zwykle } }))).toBe(null);
    expect(wpisPunktu(punkt({ path: "/verify-email", query: { token: "zly" } }))).toBe(null);
  });

  it("haki bazy: nowe konto logowania, odłączenie, wylogowanie", () => {
    const google = { userId: JA, providerId: "google" };
    const haslo = { userId: JA, providerId: "credential" };
    expect(wpisNowegoKonta(google, 1)).toBe(null);
    expect(wpisNowegoKonta(google, 2)?.action).toBe("google_polaczone");
    expect(wpisNowegoKonta(haslo, 2)?.action).toBe("haslo_ustawione");
    expect(wpisOdlaczenia(google, "/unlink-account")).toEqual({
      actor: JA,
      action: "google_odlaczone",
      target: JA,
      details: { dostawca: "google" },
    });
    expect(wpisOdlaczenia(google, "/delete-user")).toBe(null);
    expect(wpisUsunieciaSesji({ userId: JA }, "/sign-out")?.action).toBe("wylogowanie");
    expect(wpisUsunieciaSesji({ userId: JA }, "/two-factor/disable")).toBe(null);
    expect(wpisUsunieciaSesji({ userId: JA }, undefined)).toBe(null);
  });

  it("nazwy akcji: polskie, snake_case, bez powtórzeń", () => {
    for (const a of AKCJE) expect(a).toMatch(/^[a-z]+(_[a-z]+)*$/);
    expect(new Set(AKCJE).size).toBe(AKCJE.length);
  });
});

describe("zapis", () => {
  it("dziennikPg: zapytanie parametryzowane, details jako JSON", async () => {
    const query = vi.fn(async () => ({}));
    await dziennikPg({ query }).zapisz({
      actor: JA,
      action: "logowanie",
      target: JA,
      details: { sposob: "haslo" },
    });
    expect(query).toHaveBeenCalledWith(
      "INSERT INTO audit_log (actor, action, target, details) VALUES ($1, $2, $3, $4)",
      [JA, "logowanie", JA, '{"sposob":"haslo"}'],
    );
  });

  it("zapiszBezpiecznie: błąd zapisu nie rzuca, log bez identyfikatora konta", async () => {
    const blad = vi.spyOn(console, "error").mockImplementation(() => {});
    const zepsuty: Dziennik = {
      zapisz: async () => {
        throw new Error(`permission denied for table audit_log (${JA})`);
      },
    };
    await expect(
      zapiszBezpiecznie(zepsuty, { actor: JA, action: "wylogowanie", target: JA, details: {} }),
    ).resolves.toBeUndefined();
    expect(blad).toHaveBeenCalledTimes(1);
    expect(String(blad.mock.calls[0])).not.toContain(JA);
    await zapiszBezpiecznie(zepsuty, null);
    expect(blad).toHaveBeenCalledTimes(1);
  });

  it("dziennik w pamięci ma górny limit wpisów", async () => {
    const d = dziennikWPamieci();
    for (let i = 0; i < 1005; i++) {
      await d.zapisz({ actor: `u${i}`, action: "logowanie", target: null, details: {} });
    }
    expect(d.wpisy).toHaveLength(1000);
    expect(d.wpisy[0]?.actor).toBe("u5");
  });
});

// --- prawdziwy Better Auth z opcjami panelu (atrapa OIDC i poczty, baza w pamięci) ----------

const SEKRET = "test-sekret-panelu-0123456789-0123456789";
const HASLO = "kozia grań 2026 mgła";

/** Kod TOTP (RFC 6238) liczony niezależnie od Better Auth. */
function kodTotp(sekret: string): string {
  const alfabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bity = "";
  for (const z of sekret.replace(/=+$/, "").toUpperCase()) {
    bity += alfabet.indexOf(z).toString(2).padStart(5, "0");
  }
  const bajty = Buffer.from((bity.match(/.{8}/g) ?? []).map((b) => Number.parseInt(b, 2)));
  const licznik = Buffer.alloc(8);
  licznik.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 1000 / 30)));
  const hmac = createHmac("sha1", bajty).update(licznik).digest();
  const o = (hmac.at(-1) ?? 0) & 0xf;
  return ((hmac.readUInt32BE(o) & 0x7fffffff) % 1_000_000).toString().padStart(6, "0");
}

function ciasteczka(h: Headers | null | undefined, poprzednie = ""): Headers {
  const mapa = new Map(
    poprzednie
      .split("; ")
      .filter(Boolean)
      .map((c) => [c.slice(0, c.indexOf("=")), c] as const),
  );
  for (const c of h?.getSetCookie() ?? []) {
    const para = c.split(";")[0] ?? "";
    const nazwa = para.slice(0, para.indexOf("="));
    if (/max-age=0/i.test(c) || para.endsWith("=")) mapa.delete(nazwa);
    else mapa.set(nazwa, para);
  }
  return new Headers({ cookie: [...mapa.values()].join("; ") });
}

async function panel(dziennik: Dziennik = dziennikWPamieci()) {
  const env = {
    BETTER_AUTH_URL: "http://127.0.0.1:3210",
    GOATCASH_AUTH_TEST_OIDC: "http://127.0.0.1:9",
    GOATCASH_AUTH_TEST_MAIL: "http://127.0.0.1:9",
    BETTER_AUTH_SECRET: SEKRET,
  } as unknown as NodeJS.ProcessEnv;
  const auth = betterAuth(opcje(env, dziennik));
  const ctx = await auth.$context;
  const zalozKonto = async (id: string, { haslo = true, google = true } = {}) => {
    const { user } = await ctx.internalAdapter.createOAuthUser(
      { email: `${id}@example.test`, name: id, emailVerified: true, image: null },
      { providerId: "google", accountId: `g-${id}`, accessToken: "a" },
    );
    if (haslo) {
      await ctx.internalAdapter.linkAccount({
        userId: user.id,
        providerId: "credential",
        accountId: user.id,
        password: await ctx.password.hash(HASLO),
      });
    }
    if (!google) {
      const g = (await ctx.internalAdapter.findAccounts(user.id)).find(
        (k) => k.providerId === "google",
      );
      if (g) await ctx.internalAdapter.deleteAccount(g.id);
    }
    return user;
  };
  const zaloguj = async (email: string, haslo = HASLO) => {
    const { headers, response } = await auth.api.signInEmail({
      body: { email, password: haslo },
      returnHeaders: true,
    });
    return { h: ciasteczka(headers), odp: response as Record<string, unknown> };
  };
  return { auth, ctx, zalozKonto, zaloguj };
}

const akcje = (d: { wpisy: WpisAudytu[] }) => d.wpisy.map((w) => w.action);

describe("Better Auth z opcjami panelu", () => {
  it("logowanie hasłem, zmiana hasła, sesje, wylogowanie; błędy bez wpisu", async () => {
    const d = dziennikWPamieci();
    const { auth, zalozKonto, zaloguj } = await panel(d);
    const ja = await zalozKonto("ja");
    // konto założone poza endpointem (adapter wprost): bez wpisu
    expect(d.wpisy).toEqual([]);

    await expect(zaloguj("ja@example.test", "złe hasło 2026 xx")).rejects.toBeInstanceOf(APIError);
    expect(d.wpisy).toEqual([]);
    const { h } = await zaloguj("ja@example.test");
    expect(d.wpisy).toEqual([
      { actor: ja.id, action: "logowanie", target: ja.id, details: { sposob: "haslo" } },
    ]);

    await expect(
      auth.api.changePassword({
        body: { currentPassword: "złe hasło 2026 xx", newPassword: `${HASLO} 2` },
        headers: h,
      }),
    ).rejects.toBeInstanceOf(APIError);
    expect(akcje(d)).toEqual(["logowanie"]);
    const zmiana = await auth.api.changePassword({
      body: { currentPassword: HASLO, newPassword: `${HASLO} 2`, revokeOtherSessions: true },
      headers: h,
      returnHeaders: true,
    });
    const h2 = ciasteczka(zmiana.headers, h.get("cookie") ?? "");
    expect(akcje(d)).toEqual(["logowanie", "haslo_zmienione"]);

    await auth.api.revokeOtherSessions({ headers: h2 });
    await auth.api.signOut({ headers: h2 });
    expect(akcje(d)).toEqual(["logowanie", "haslo_zmienione", "sesje_uniewaznione", "wylogowanie"]);
    expect(d.wpisy.at(-2)?.details).toEqual({ zakres: "inne" });
    // wylogowanie bez sesji (ciasteczko już nieważne): bez wpisu
    await auth.api.signOut({ headers: h2 });
    expect(d.wpisy).toHaveLength(4);
    // bez danych osobowych: ani adresu, ani nazwy konta
    for (const w of d.wpisy) {
      expect(w.actor).toBe(ja.id);
      expect(JSON.stringify(w)).not.toMatch(/example\.test|127\.0\.0\.1/);
    }
  });

  it("TOTP: włączenie po kodzie, logowanie czeka na drugi składnik, wyłączenie", async () => {
    const d = dziennikWPamieci();
    const { auth, zalozKonto, zaloguj } = await panel(d);
    const ja = await zalozKonto("totp");
    const { h } = await zaloguj("totp@example.test");
    const wlacz = await auth.api.enableTwoFactor({ body: { password: HASLO }, headers: h });
    if (wlacz.method !== "totp") throw new Error("oczekiwano TOTP");
    const sekret = new URL(wlacz.totpURI).searchParams.get("secret") ?? "";
    expect(akcje(d)).toEqual(["logowanie"]);
    await expect(
      auth.api.verifyTOTP({
        body: { code: kodTotp(sekret) === "000000" ? "1" : "000000" },
        headers: h,
      }),
    ).rejects.toBeInstanceOf(APIError);
    expect(akcje(d)).toEqual(["logowanie"]);
    const potwierdz = await auth.api.verifyTOTP({
      body: { code: kodTotp(sekret) },
      headers: h,
      returnHeaders: true,
    });
    expect(akcje(d)).toEqual(["logowanie", "totp_wlaczony"]);
    const hWlaczone = ciasteczka(potwierdz.headers, h.get("cookie") ?? "");
    await auth.api.signOut({ headers: hWlaczone });

    // logowanie hasłem: bez kodu nie ma sesji i nie ma wpisu logowania
    const krok = await zaloguj("totp@example.test");
    expect(krok.odp.twoFactorRedirect).toBe(true);
    expect(akcje(d)).toEqual(["logowanie", "totp_wlaczony", "wylogowanie"]);
    await expect(
      auth.api.verifyTOTP({ body: { code: "12345" }, headers: krok.h }),
    ).rejects.toBeInstanceOf(APIError);
    expect(d.wpisy).toHaveLength(3);
    const kod = await auth.api.verifyTOTP({
      body: { code: kodTotp(sekret) },
      headers: krok.h,
      returnHeaders: true,
    });
    expect(d.wpisy.at(-1)).toEqual({
      actor: ja.id,
      action: "logowanie",
      target: ja.id,
      details: { sposob: "totp" },
    });
    const hPoKodzie = ciasteczka(kod.headers, krok.h.get("cookie") ?? "");
    await expect(
      auth.api.disableTwoFactor({ body: { password: "złe hasło 2026 xx" }, headers: hPoKodzie }),
    ).rejects.toBeInstanceOf(APIError);
    await auth.api.disableTwoFactor({ body: { password: HASLO }, headers: hPoKodzie });
    expect(akcje(d).at(-1)).toBe("totp_wylaczony");
    expect(akcje(d)).not.toContain("kody_zapasowe_wygenerowane");
  });

  it("ustawienie hasła, odłączenie Google, nowe hasło z linku, zmiana adresu", async () => {
    const d = dziennikWPamieci();
    const { auth, ctx, zalozKonto, zaloguj } = await panel(d);
    // konto tylko z Google: sesja wprost z adaptera (logowanie Google wymaga atrapy OIDC)
    const g = await zalozKonto("google", { haslo: false });
    const s = await ctx.internalAdapter.createSession(g.id);
    const h = await ciasteczkoSesji(ctx, s.token);
    await auth.api.setPassword({ body: { newPassword: HASLO }, headers: h });
    expect(d.wpisy).toEqual([
      { actor: g.id, action: "haslo_ustawione", target: g.id, details: {} },
    ]);
    const google = (await auth.api.listUserAccounts({ headers: h })).find(
      (k) => k.providerId === "google",
    );
    await expect(
      auth.api.unlinkAccount({ body: { accountId: "nie-ma" }, headers: h }),
    ).rejects.toBeInstanceOf(APIError);
    expect(d.wpisy).toHaveLength(1);
    await auth.api.unlinkAccount({ body: { accountId: google?.id ?? "" }, headers: h });
    expect(d.wpisy.at(-1)).toEqual({
      actor: g.id,
      action: "google_odlaczone",
      target: g.id,
      details: { dostawca: "google" },
    });

    // nowe hasło z linku: zły token bez wpisu, dobry z wpisem
    await ctx.internalAdapter.createVerificationValue({
      identifier: "reset-password:tok-1",
      value: g.id,
      expiresAt: new Date(Date.now() + 600_000),
    });
    await expect(
      auth.api.resetPassword({ body: { newPassword: `${HASLO} 3`, token: "zly" } }),
    ).rejects.toBeInstanceOf(APIError);
    expect(d.wpisy).toHaveLength(2);
    await auth.api.resetPassword({ body: { newPassword: `${HASLO} 3`, token: "tok-1" } });
    expect(akcje(d).at(-1)).toBe("haslo_zresetowane");

    // zmiana adresu: link z nowego adresu (podpisany sekretem panelu)
    const token = await createEmailVerificationToken(
      SEKRET,
      "google@example.test",
      "nowy@example.test",
      3600,
      { userId: g.id, requestType: "change-email-verification" },
    );
    await auth.api.verifyEmail({ query: { token } });
    expect(d.wpisy.at(-1)).toEqual({
      actor: g.id,
      action: "email_zmieniony",
      target: g.id,
      details: {},
    });
    expect(JSON.stringify(d.wpisy)).not.toContain("example.test");
    await zaloguj("nowy@example.test", `${HASLO} 3`);
    expect(akcje(d).at(-1)).toBe("logowanie");
  });

  it("błąd zapisu dziennika nie psuje logowania", async () => {
    const blad = vi.spyOn(console, "error").mockImplementation(() => {});
    const zepsuty: Dziennik = {
      zapisz: async () => {
        throw new Error("permission denied for table audit_log");
      },
    };
    const { zalozKonto, zaloguj } = await panel(zepsuty);
    const ja = await zalozKonto("blad");
    const { odp } = await zaloguj("blad@example.test");
    expect(odp.token).toBeTruthy();
    expect(blad).toHaveBeenCalled();
    for (const wywolanie of blad.mock.calls) {
      expect(String(wywolanie)).not.toContain(ja.id);
      expect(String(wywolanie)).not.toContain("example.test");
    }
  });
});

/** Ciasteczko sesji jak z przeglądarki (wartość.podpis), dla sesji z adaptera. */
async function ciasteczkoSesji(
  ctx: Awaited<ReturnType<typeof panel>>["ctx"],
  token: string,
): Promise<Headers> {
  const { makeSignature } = await import("better-auth/crypto");
  const podpis = await makeSignature(token, ctx.secret);
  const wartosc = encodeURIComponent(`${token}.${podpis}`);
  return new Headers({ cookie: `${ctx.authCookies.sessionToken.name}=${wartosc}` });
}
