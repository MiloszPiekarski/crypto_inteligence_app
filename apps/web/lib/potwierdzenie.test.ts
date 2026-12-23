import { beforeEach, describe, expect, it, vi } from "vitest";

// Strażnik zmian drugiego składnika (recenzja silnego logowania R2; audyt końcowy rozmowy 02,
// F6): każda gałąź decyzji z atrapą Better Auth i API, bez sieci i bazy.

type Stan = {
  sesja: { amr: unknown; createdAt: Date } | null;
  sesjaBlad?: boolean;
  kontaBlad?: boolean;
  kluczeBlad?: boolean;
  totp: boolean;
  klucze: number;
  konta: { providerId: string }[];
  token: { token: string; ip: null } | null;
  profil: { ok: true; data: { role: string } } | { ok: false } | null;
};

const stan: Stan = {
  sesja: null,
  totp: false,
  klucze: 0,
  konta: [],
  token: { token: "t", ip: null },
  profil: { ok: true, data: { role: "user" } },
};

vi.mock("@/lib/auth", () => ({
  DOSTAWCA: "google",
  auth: () => ({
    api: {
      getSession: async () => {
        if (stan.sesjaBlad) throw new Error("baza");
        return stan.sesja
          ? { session: stan.sesja, user: { id: "u1", twoFactorEnabled: stan.totp } }
          : null;
      },
    },
    $context: Promise.resolve({
      internalAdapter: {
        findAccounts: async () => {
          if (stan.kontaBlad) throw new Error("baza");
          return stan.konta;
        },
      },
      adapter: {
        count: async () => {
          if (stan.kluczeBlad) throw new Error("baza");
          return stan.klucze;
        },
      },
    }),
  }),
}));
vi.mock("@/lib/sesja", () => ({ daneDlaApi: async () => stan.token }));
vi.mock("@/lib/api", () => ({ pobierzKonto: async () => stan.profil }));
vi.mock("@/lib/limity", () => ({ limiter: () => ({ sprawdz: () => null }), REGULY: {} }));

const { strazSkladnikow, WYMAGA_SILNEJ_SESJI } = await import("@/lib/potwierdzenie");
const h = new Headers();
const godzinTemu = (n: number) => new Date(Date.now() - n * 3_600_000);

beforeEach(() => {
  Object.assign(stan, {
    sesja: { amr: "haslo", createdAt: godzinTemu(0) },
    sesjaBlad: false,
    kontaBlad: false,
    kluczeBlad: false,
    totp: false,
    klucze: 0,
    konta: [{ providerId: "credential" }],
    token: { token: "t", ip: null },
    profil: { ok: true, data: { role: "user" } },
  });
});

describe("strazSkladnikow", () => {
  it.each(["totp", "passkey", "google"])(
    "silna sesja (%s) z ostatnich 12 h: zgoda",
    async (amr) => {
      stan.sesja = { amr, createdAt: godzinTemu(11.9) };
      stan.totp = true;
      stan.klucze = 2;
      stan.profil = { ok: true, data: { role: "admin" } };
      expect(await strazSkladnikow(h)).toBeNull();
    },
  );

  it("silna sesja starsza niż 12 h liczy się jak słaba", async () => {
    stan.sesja = { amr: "totp", createdAt: godzinTemu(12.1) };
    stan.totp = true;
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it.each([
    ["TOTP", () => (stan.totp = true)],
    ["klucz passkey", () => (stan.klucze = 1)],
    ["konto Google", () => (stan.konta = [{ providerId: "credential" }, { providerId: "google" }])],
  ])("słaba sesja, konto z silnym składnikiem (%s): odmowa", async (_nazwa, ustaw) => {
    ustaw();
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it("słaba sesja, zwykłe konto bez silnego składnika: zgoda (pierwszy składnik)", async () => {
    expect(await strazSkladnikow(h)).toBeNull();
  });

  it("słaba sesja, administrator bez silnego składnika: odmowa", async () => {
    stan.profil = { ok: true, data: { role: "admin" } };
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it("rola nieznana (API niedostępne albo brak tokenu): odmowa jak dla administratora", async () => {
    stan.profil = { ok: false };
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
    stan.profil = { ok: true, data: { role: "user" } };
    stan.token = null;
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it.each([null, undefined, "TOTP", "inne", "link", 1])("sposób %s to słaba sesja", async (amr) => {
    stan.sesja = { amr, createdAt: godzinTemu(0) };
    stan.klucze = 1;
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it("brak sesji i błąd odczytu: odmowa z komunikatem", async () => {
    stan.sesja = null;
    expect(await strazSkladnikow(h)).toContain("Sesja wygasła");
    stan.sesjaBlad = true;
    expect(await strazSkladnikow(h)).toContain("nie udała");
  });

  it("błąd odczytu kont albo kluczy: odmowa (awaria), nie zgoda", async () => {
    stan.kontaBlad = true;
    expect(await strazSkladnikow(h)).toContain("nie udała");
    stan.kontaBlad = false;
    stan.kluczeBlad = true;
    expect(await strazSkladnikow(h)).toContain("nie udała");
  });

  it("granica 12 h: tuż przed zgoda, tuż po odmowa", async () => {
    stan.totp = true;
    stan.sesja = { amr: "passkey", createdAt: new Date(Date.now() - 12 * 3_600_000 + 5_000) };
    expect(await strazSkladnikow(h)).toBeNull();
    stan.sesja = { amr: "passkey", createdAt: new Date(Date.now() - 12 * 3_600_000 - 5_000) };
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });

  it("słaba sesja bez silnych składników: pro_tester jak użytkownik (zgoda)", async () => {
    stan.profil = { ok: true, data: { role: "pro_tester" } };
    expect(await strazSkladnikow(h)).toBeNull();
  });

  it("słaby sposób przy koncie bez składników nie jest brany za silny (sesja istnieje)", async () => {
    stan.sesja = { amr: "TOTP", createdAt: godzinTemu(0) };
    stan.profil = { ok: true, data: { role: "admin" } };
    expect(await strazSkladnikow(h)).toBe(WYMAGA_SILNEJ_SESJI);
  });
});
