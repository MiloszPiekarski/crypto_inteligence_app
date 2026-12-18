// @vitest-environment node
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";
import { atrapaPoczty, html, konfiguracjaPoczty, wiadomosc, wyslij } from "@/lib/poczta";

const env = (e: Record<string, string>) => e as unknown as NodeJS.ProcessEnv;

describe("konfiguracja poczty", () => {
  it("bez klucza albo nadawcy wysyłka wyłączona (rejestracja e-mailem też)", () => {
    expect(konfiguracjaPoczty(env({}))).toBeNull();
    expect(konfiguracjaPoczty(env({ RESEND_API_KEY: "re_abc" }))).toBeNull();
    expect(konfiguracjaPoczty(env({ GOATCASH_MAIL_FROM: "konto@goatcash.app" }))).toBeNull();
  });

  it("klucz w złym formacie albo same spacje = wyłączona (jak w deploy.sh)", () => {
    const from = "GoatCash <konto@goatcash.app>";
    expect(konfiguracjaPoczty(env({ RESEND_API_KEY: "   ", GOATCASH_MAIL_FROM: from }))).toBeNull();
    expect(
      konfiguracjaPoczty(env({ RESEND_API_KEY: "sk-x", GOATCASH_MAIL_FROM: from })),
    ).toBeNull();
  });

  it("nadawca z nową linią albo bez domeny odrzucony (nagłówek wiadomości)", () => {
    const k = "re_abc123";
    for (const from of ["GoatCash <konto@goatcash.app>\nBcc: x@y.pl", "konto", "<a@b>"]) {
      expect(
        konfiguracjaPoczty(env({ RESEND_API_KEY: k, GOATCASH_MAIL_FROM: from })),
        from,
      ).toBeNull();
    }
  });

  it("Resend: adres API i klucz", () => {
    const p = konfiguracjaPoczty(
      env({ RESEND_API_KEY: "re_abc123", GOATCASH_MAIL_FROM: "GoatCash <konto@goatcash.app>" }),
    );
    expect(p).toEqual({
      adres: "https://api.resend.com/emails",
      klucz: "re_abc123",
      nadawca: "GoatCash <konto@goatcash.app>",
    });
  });

  it("atrapa tylko na pętli zwrotnej i nigdy razem z kluczem Resend", () => {
    expect(atrapaPoczty(env({ GOATCASH_AUTH_TEST_MAIL: "http://127.0.0.1:4010" }))).toBe(
      "http://127.0.0.1:4010",
    );
    expect(() =>
      atrapaPoczty(env({ GOATCASH_AUTH_TEST_MAIL: "http://poczta.example.com" })),
    ).toThrow(/pętli zwrotnej/);
    expect(() =>
      atrapaPoczty(env({ GOATCASH_AUTH_TEST_MAIL: "https://127.0.0.1:4010" })),
    ).toThrow();
    expect(() =>
      atrapaPoczty(
        env({ GOATCASH_AUTH_TEST_MAIL: "http://127.0.0.1:4010", RESEND_API_KEY: "re_x" }),
      ),
    ).toThrow(/RESEND_API_KEY/);
    expect(
      konfiguracjaPoczty(env({ GOATCASH_AUTH_TEST_MAIL: "http://127.0.0.1:4010" }))?.klucz,
    ).toBeNull();
  });
});

describe("wysyłka", () => {
  it("POST w formacie Resend z kluczem w nagłówku, bez klucza w treści", async () => {
    const f = vi.fn(async () => new Response("{}", { status: 200 }));
    const p = {
      adres: "https://api.resend.com/emails",
      klucz: "re_abc",
      nadawca: "konto@goatcash.app",
    };
    await wyslij(p, { do: "a@b.pl", temat: "T", tekst: "x", html: "<p>x</p>" }, f as typeof fetch);
    const [adres, opcje] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(adres).toBe("https://api.resend.com/emails");
    expect((opcje.headers as Record<string, string>).authorization).toBe("Bearer re_abc");
    const cialo = JSON.parse(String(opcje.body));
    expect(cialo).toEqual({
      from: "konto@goatcash.app",
      to: ["a@b.pl"],
      subject: "T",
      text: "x",
      html: "<p>x</p>",
    });
    expect(String(opcje.body)).not.toContain("re_abc");
  });

  it("odmowa dostawcy to błąd bez treści odpowiedzi (może zawierać adres)", async () => {
    const f = vi.fn(async () => new Response("a@b.pl niedozwolony", { status: 403 }));
    const p = {
      adres: "https://api.resend.com/emails",
      klucz: "re_abc",
      nadawca: "konto@goatcash.app",
    };
    await expect(
      wyslij(p, { do: "a@b.pl", temat: "T", tekst: "x", html: "x" }, f as typeof fetch),
    ).rejects.toThrow(/^poczta: dostawca odpowiedział 403$/);
  });
});

describe("treść wiadomości", () => {
  it("link w tekście i w HTML (z encjami), bez wstrzyknięcia znaczników", () => {
    const link = "https://app.goatcash.app/konto?potwierdz=a.b.c&x=<y>";
    const w = wiadomosc("zmiana-adresu", "stary@b.pl", link, 'nowy"<script>@b.pl');
    expect(w.do).toBe("stary@b.pl");
    expect(w.tekst).toContain(link);
    expect(w.html).toContain(html(link));
    expect(w.html).not.toContain("<script>");
    expect(w.html).not.toContain("<y>");
    expect(w.tekst).toContain("ważny przez godzinę");
  });

  it("każdy rodzaj ma temat z nazwą serwisu", () => {
    for (const r of [
      "potwierdzenie",
      "reset",
      "zmiana-adresu",
      "nowy-adres",
      "konto-istnieje",
      "nowy-sposob",
      "totp-wylaczony",
    ] as const) {
      expect(wiadomosc(r, "a@b.pl", "https://app.goatcash.app/konto").temat).toMatch(/^GoatCash: /);
    }
  });
});

describe("wyłączenie weryfikacji dwuetapowej (E6)", () => {
  it("informacja na adres konta: link do strony konta bez ważności i bez tokenu", () => {
    const link = "https://app.goatcash.app/konto?sekcja=bezpieczenstwo";
    const w = wiadomosc("totp-wylaczony", "ja@b.pl", link);
    expect(w.do).toBe("ja@b.pl");
    expect(w.temat).toBe("GoatCash: wyłączono weryfikację dwuetapową");
    expect(w.tekst).toContain("wyłączono weryfikację dwuetapową (TOTP)");
    expect(w.tekst).toContain(`Sesje i sposoby logowania: ${link}`);
    expect(w.tekst).not.toContain("ważny");
    expect(w.tekst).toContain("Jeśli to nie Ty");
    expect(w.html).toContain(html(link));
  });
});

describe("zgodność z deploy.sh (recenzja „Moje konto”, R8)", () => {
  // deploy.sh włącza nakładkę compose.mail.yaml tymi samymi regułami, którymi panel włącza
  // pocztę: inaczej log wdrożenia mówiłby „włączone”, a panel po cichu by ją wyłączył
  const deploy = readFileSync(
    path.join(__dirname, "..", "..", "..", "infra", "compose", "staging", "deploy.sh"),
    "utf-8",
  );
  const funkcja = deploy.match(/^has_format\(\) \{[\s\S]*?^\}$/m)?.[0] ?? "";
  const regula = (zmienna: string) =>
    deploy.match(new RegExp(`has_format env/mail\\.env ${zmienna} '([^']+)'`))?.[1] ?? "";
  const katalog = mkdtempSync(path.join(tmpdir(), "poczta-"));

  function wdrozenie(klucz: string, nadawca: string): boolean {
    const plik = path.join(katalog, "mail.env");
    writeFileSync(plik, `RESEND_API_KEY=${klucz}\nGOATCASH_MAIL_FROM=${nadawca}\n`);
    const skrypt = `${funkcja}\nhas_format "$1" RESEND_API_KEY '${regula("RESEND_API_KEY")}' && has_format "$1" GOATCASH_MAIL_FROM '${regula("GOATCASH_MAIL_FROM")}' && echo tak || echo nie`;
    return (
      execFileSync("bash", ["-c", skrypt, "bash", plik], { encoding: "utf-8" }).trim() === "tak"
    );
  }

  it.each([
    ["re_abc_123", "GoatCash <konto@goatcash.app>"],
    ["re_abc_123", "konto@goatcash.app"],
    ["re_abc_123", "GoatCash <konto@goatcash.APP>"],
    ["re_abc_123", `${"x".repeat(64)} <konto@goatcash.app>`],
    ["re_abc_123", `${"x".repeat(65)} <konto@goatcash.app>`],
    ["re_abc_123", "GoatCash <konto@goatcash.a>"],
    ["re_abc_123", 'Goat"Cash <konto@goatcash.app>'],
    ["re_abc_123", "GoatCash <konto goatcash.app>"],
    ["re_abc_123", "zly"],
    ["re_abc-123", "konto@goatcash.app"],
    ["sk_abc", "konto@goatcash.app"],
  ])("klucz %s, nadawca %s: panel i deploy.sh zgodnie", (klucz, nadawca) => {
    expect(funkcja).toContain("has_format()");
    const panel =
      konfiguracjaPoczty(env({ RESEND_API_KEY: klucz, GOATCASH_MAIL_FROM: nadawca })) !== null;
    expect(wdrozenie(klucz, nadawca)).toBe(panel);
  });
});
