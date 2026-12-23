import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  adresPush,
  kluczAplikacji,
  komunikatAlertow,
  komunikatWypisania,
  kursorSkrzynki,
  liczbaZPola,
  nieprzeczytane,
  odnosnikAlertu,
  opisCiszy,
  opisReguly,
  opisWyciszenia,
  type PolaReguly,
  REZIMY,
  regulaZFormularza,
  stanKanalu,
  TYPY_REGUL,
  tokenWypisania,
  ustawieniaZFormularza,
  WYCISZENIA,
} from "@/lib/alerty";

// Widok „Alerty” (E13, rozmowa 08): odczyt formularzy, opisy i kontrola zgodności z API.
// Typy reguł, stany rynku i dozwolone pola są czytane wprost z kodu API
// (`services/platform/src/goatcash/alerts/_impl/rules.py`), więc zmiana API bez zmiany panelu
// kładzie ten test.

const RULES = readFileSync(
  path.join(
    __dirname,
    "..",
    "..",
    "..",
    "services",
    "platform",
    "src",
    "goatcash",
    "alerts",
    "_impl",
    "rules.py",
  ),
  "utf8",
);

function krotka(nazwa: string): string[] {
  const m = new RegExp(`${nazwa}[^=]*= \\(([^)]*)\\)`, "s").exec(RULES);
  return [...(m?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((x) => x[1] as string);
}

function dozwolone(): Record<string, string[]> {
  const blok = /_ALLOWED[^=]*= \{([^}]*(?:\}[^}]*)*?)\n\}/s.exec(RULES)?.[1] ?? "";
  const out: Record<string, string[]> = {};
  for (const m of blok.matchAll(/"([a-z]+)": (set\(\)|\{[^}]*\})/g)) {
    out[m[1] as string] = [...(m[2] ?? "").matchAll(/"([a-z_]+)"/g)].map((x) => x[1] as string);
  }
  return out;
}

const SYMBOLE = new Set(["BTC", "ETH", "USDT"]);
const pola = (p: Partial<PolaReguly>): PolaReguly => ({
  typ: null,
  aktywo: "BTC",
  kierunek: null,
  prog: null,
  rezim: null,
  niezgoda: null,
  waga: null,
  odchylenie: null,
  wyciszenie: "3600",
  ...p,
});

describe("zgodność z API (rules.py)", () => {
  it("panel zna dokładnie typy reguł z RULE_TYPES", () => {
    const api = krotka("RULE_TYPES");
    expect(api).toHaveLength(9);
    expect(TYPY_REGUL.map((t) => t.typ).sort()).toEqual([...api].sort());
  });

  it("level i index są niedostępne (czekają na dane), reszta dostępna", () => {
    const niedostepne = TYPY_REGUL.filter((t) => !t.dostepny).map((t) => t.typ);
    expect(niedostepne.sort()).toEqual(["index", "level"]);
  });

  it("stany rynku jak REGIMES w API", () => {
    expect([...REZIMY]).toEqual(krotka("REGIMES"));
  });

  it("wyciszenia w granicach API (60 s – 7 dni)", () => {
    for (const w of WYCISZENIA) {
      expect(w.s).toBeGreaterThanOrEqual(60);
      expect(w.s).toBeLessThanOrEqual(7 * 24 * 3600);
    }
  });

  it("każdy warunek z formularza ma tylko pola dozwolone dla typu (_ALLOWED)", () => {
    const api = dozwolone();
    expect(Object.keys(api)).toHaveLength(9);
    const przyklady: Partial<PolaReguly>[] = [
      { typ: "price", kierunek: "below", prog: "0,52" },
      { typ: "regime", rezim: "crisis" },
      { typ: "regime", rezim: "" },
      { typ: "flip" },
      { typ: "disagreement", niezgoda: "0,3" },
      { typ: "anomaly" },
      { typ: "news", waga: "4", aktywo: "" },
      { typ: "depeg", odchylenie: "1", aktywo: "USDT" },
    ];
    for (const p of przyklady) {
      const w = regulaZFormularza(pola(p), SYMBOLE);
      expect(w.ok, JSON.stringify(p)).toBe(true);
      if (!w.ok) continue;
      const { type, ...reszta } = w.body.condition as { type: string };
      expect(type).toBe(p.typ);
      for (const k of Object.keys(reszta)) expect(api[type], `${type}.${k}`).toContain(k);
    }
  });
});

describe("regulaZFormularza", () => {
  it("cena: próg z przecinkiem i separatorem tysięcy", () => {
    expect(
      regulaZFormularza(pola({ typ: "price", kierunek: "above", prog: "100 000,5" }), SYMBOLE),
    ).toEqual({
      ok: true,
      body: {
        asset: "BTC",
        condition: { type: "price", op: "above", value: 100000.5 },
        cooldown_s: 3600,
        active: true,
      },
    });
  });

  it.each([
    [{ typ: "price", kierunek: "above", prog: "0" }, "Próg ceny"],
    [{ typ: "price", kierunek: "above", prog: "-5" }, "Próg ceny"],
    [{ typ: "price", kierunek: "above", prog: "1e5" }, "Próg ceny"],
    [{ typ: "price", kierunek: "w bok", prog: "5" }, "kierunek"],
    [{ typ: "disagreement", niezgoda: "0" }, "Próg niezgody"],
    [{ typ: "disagreement", niezgoda: "1,5" }, "Próg niezgody"],
    [{ typ: "news", waga: "6" }, "waga"],
    [{ typ: "news", waga: "2.5" }, "waga"],
    [{ typ: "depeg", odchylenie: "0,05" }, "1 USD"],
    [{ typ: "depeg", odchylenie: "51" }, "1 USD"],
    [{ typ: "regime", rezim: "trend_bok" }, "stan rynku"],
    [{ typ: "level" }, "czeka na dane"],
    [{ typ: "index" }, "czeka na dane"],
    [{ typ: "cokolwiek" }, "rodzaj"],
    [{ typ: "flip", aktywo: "" }, "aktywo"],
    [{ typ: "flip", aktywo: "DOGE" }, "Nieznane aktywo"],
    [{ typ: "flip", aktywo: "btc; DROP" }, "Nieznane aktywo"],
    [{ typ: "flip", wyciszenie: "59" }, "wyciszenia"],
  ] as [Partial<PolaReguly>, string][])("%o → błąd „%s”", (p, fragment) => {
    const w = regulaZFormularza(pola(p), SYMBOLE);
    expect(w.ok).toBe(false);
    if (!w.ok) expect(w.blad.toLowerCase()).toContain(fragment.toLowerCase());
  });

  it("aktywo małymi literami jest zamieniane na symbol", () => {
    const w = regulaZFormularza(pola({ typ: "flip", aktywo: " eth " }), SYMBOLE);
    expect(w.ok && w.body.asset).toBe("ETH");
  });

  it("news bez aktywa dotyczy obserwowanych (asset null)", () => {
    const w = regulaZFormularza(pola({ typ: "news", aktywo: "", waga: "3" }), SYMBOLE);
    expect(w.ok && w.body.asset).toBeNull();
    expect(w.ok && w.body.condition).toEqual({ type: "news", min_importance: 3 });
  });

  it("depeg: procent na ułamek bez błędu zaokrąglenia (1,1% → 0,011)", () => {
    const w = regulaZFormularza(pola({ typ: "depeg", odchylenie: "1,1" }), SYMBOLE);
    expect(w.ok && w.body.condition).toEqual({ type: "depeg", value: 0.011 });
  });
});

describe("liczbaZPola", () => {
  it.each([
    ["100000", 100000],
    ["0,52", 0.52],
    ["1 234,5", 1234.5],
    ["1\u00a0000", 1000],
    [" 7 ", 7],
  ])("„%s” → %d", (w, x) => expect(liczbaZPola(w)).toBe(x));

  it.each(["", "abc", "1,2,3", "1e3", "-1", "Infinity", "0x10"])("„%s” → null", (w) =>
    expect(liczbaZPola(w)).toBeNull(),
  );
  it("brak pola → null", () => expect(liczbaZPola(null)).toBeNull());
});

describe("opisReguly (słowa panelu, bez surowych kodów)", () => {
  it.each([
    [
      { asset: "BTC", condition: { type: "price", op: "above", value: 100000 } },
      /^BTC: cena powyżej 100.000/,
    ],
    [
      { asset: "ETH", condition: { type: "price", op: "below", value: 0.5 } },
      /^ETH: cena poniżej 0,5/,
    ],
    [
      { asset: "BTC", condition: { type: "regime", to: "crisis" } },
      /^BTC: stan rynku zmienia się na „skrajne wahania”$/,
    ],
    [{ asset: "BTC", condition: { type: "regime" } }, /^BTC: zmiana stanu rynku$/],
    [{ asset: "BTC", condition: { type: "flip" } }, /^BTC: ocena zmienia kierunek$/],
    [
      { asset: "BTC", condition: { type: "disagreement", value: 0.3 } },
      /niezgoda modeli powyżej 0,30$/,
    ],
    [
      { asset: null, condition: { type: "news", min_importance: 4 } },
      /^obserwowane aktywa: ważny news \(waga co najmniej 4 z 5\)$/,
    ],
    [{ asset: "USDT", condition: { type: "depeg", value: 0.011 } }, /więcej niż 1,10%$/],
    [{ asset: "BTC", condition: { type: "level", which: "resistance" } }, /przebija opór$/],
    [
      { asset: "BTC", condition: { type: "index", op: "below", value: 30 } },
      /Indeks Gotowości poniżej 30$/,
    ],
    [{ asset: "BTC", condition: { type: "anomaly" } }, /anomalia danych albo rynku$/],
  ] as [Parameters<typeof opisReguly>[0], RegExp][])("%o", (r, wzor) => {
    const opis = opisReguly(r);
    expect(opis).toMatch(wzor);
    expect(opis).not.toMatch(/trend_up|trend_down|high_volatility|crisis|range\b/);
  });
});

describe("kanały i ustawienia", () => {
  it("stan kanału: wypisany e-mail i Telegram, błędy wysyłki, niepotwierdzony", () => {
    const k = { kind: "email" as const, verified: true, disabled: false, disabled_reason: null };
    expect(stanKanalu(k)).toBe("Włączony.");
    expect(stanKanalu({ ...k, verified: false })).toContain("niepotwierdzony");
    expect(stanKanalu({ ...k, disabled: true, disabled_reason: "wypisany" })).toContain(
      "linkiem z wiadomości",
    );
    expect(
      stanKanalu({ ...k, kind: "telegram", disabled: true, disabled_reason: "wypisany" }),
    ).toContain("/stop");
    expect(
      stanKanalu({
        ...k,
        disabled: true,
        disabled_reason: "5 nieudanych wysyłek z rzędu (HTTP 500)",
      }),
    ).toBe("Wyłączony: 5 nieudanych wysyłek z rzędu (HTTP 500).");
  });

  const STREFY = new Set(["Europe/Warsaw", "UTC"]);
  const u = {
    strefa: "Europe/Warsaw",
    ciszaOd: "22",
    ciszaDo: "7",
    limit: "10",
    podsumowanie: "tak",
    godzinaPodsumowania: "8",
  };

  it("ustawienia z formularza w kształcie API", () => {
    expect(ustawieniaZFormularza(u, STREFY)).toEqual({
      ok: true,
      body: {
        timezone: "Europe/Warsaw",
        quiet_from: 22,
        quiet_to: 7,
        hourly_limit: 10,
        digest: true,
        digest_hour: 8,
      },
    });
    const bez = ustawieniaZFormularza(
      { ...u, ciszaOd: "", ciszaDo: "", podsumowanie: null },
      STREFY,
    );
    expect(bez.ok && [bez.body.quiet_from, bez.body.quiet_to, bez.body.digest]).toEqual([
      null,
      null,
      false,
    ]);
  });

  it.each([
    [{ strefa: "Mars/Olympus" }, "strefa"],
    [{ ciszaOd: "22", ciszaDo: "" }, "obie"],
    [{ ciszaOd: "", ciszaDo: "7" }, "obie"],
    [{ ciszaOd: "24", ciszaDo: "7" }, "od 0 do 23"],
    [{ ciszaOd: "5", ciszaDo: "5" }, "różnić"],
    [{ limit: "0" }, "Limit"],
    [{ limit: "61" }, "Limit"],
    [{ limit: "2,5" }, "Limit"],
    [{ godzinaPodsumowania: "25" }, "podsumowania"],
  ])("%o → błąd „%s”", (zmiana, fragment) => {
    const w = ustawieniaZFormularza({ ...u, ...zmiana }, STREFY);
    expect(w.ok).toBe(false);
    if (!w.ok) expect(w.blad.toLowerCase()).toContain(fragment.toLowerCase());
  });

  it("opisy ciszy i wyciszenia", () => {
    expect(opisCiszy(22, 7)).toBe("22:00–07:00");
    expect(opisCiszy(null, null)).toBe("wyłączone");
    expect(opisWyciszenia(3600)).toBe("1 godzina");
    expect(opisWyciszenia(600)).toBe("10 min");
  });
});

describe("skrzynka, odnośniki i wypisanie", () => {
  it("odnośnik alertu tylko w obrębie panelu, bez powrotu do Alertów", () => {
    expect(odnosnikAlertu("/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990")).toBe(
      "/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990",
    );
    for (const zly of [
      "https://zly.example/",
      "//zly.example/",
      "javascript:alert(1)",
      "/\\zly.example",
      "/alerty?zdarzenie=r:1",
      "/alerty",
      null,
      "",
    ])
      expect(odnosnikAlertu(zly), String(zly)).toBeNull();
  });

  it("kursor skrzynki: dodatnia liczba całkowita", () => {
    expect(kursorSkrzynki("120")).toBe(120);
    for (const w of [undefined, "", "0", "-3", "1.5", "abc", "9".repeat(19)])
      expect(kursorSkrzynki(w), String(w)).toBeUndefined();
  });

  it("token wypisania: znaki base64url i kropka, do 200 znaków", () => {
    expect(tokenWypisania("AbC-_9.xyz")).toBe("AbC-_9.xyz");
    for (const w of [undefined, "", "a b", "<script>", "a".repeat(201), "a/b"])
      expect(tokenWypisania(w), String(w)).toBeNull();
  });

  it("liczba nieprzeczytanych z polską odmianą", () => {
    expect(nieprzeczytane(0)).toContain("przeczytane");
    expect(nieprzeczytane(1)).toBe("1 nieprzeczytany alert na tej stronie.");
    expect(nieprzeczytane(3)).toBe("3 nieprzeczytane alerty na tej stronie.");
    expect(nieprzeczytane(5)).toBe("5 nieprzeczytanych alertów na tej stronie.");
    expect(nieprzeczytane(12)).toBe("12 nieprzeczytanych alertów na tej stronie.");
    expect(nieprzeczytane(22)).toBe("22 nieprzeczytane alerty na tej stronie.");
  });

  it("komunikaty błędów API po polsku", () => {
    const b = (status: number, detail: string | null = null) => ({ status, title: "T", detail });
    expect(komunikatAlertow(b(403))).toContain("zablokowane");
    expect(komunikatAlertow(b(409, "Najwyżej 100 reguł alertów."))).toBe(
      "Najwyżej 100 reguł alertów.",
    );
    expect(komunikatAlertow(b(422, "asset: nieznane aktywo X"))).toBe(
      "Niepoprawne dane: asset: nieznane aktywo X",
    );
    expect(komunikatAlertow(b(500))).toContain("błąd serwera");
    expect(komunikatWypisania(b(403))).toContain("nieważny");
    expect(komunikatWypisania(b(400))).toContain("nieważny");
    expect(komunikatWypisania(b(404))).toContain("już nie ma");
  });
});

describe("Web Push", () => {
  function b64url(bajty: Uint8Array): string {
    return Buffer.from(bajty).toString("base64url");
  }

  it("klucz aplikacji: 65 bajtów punktu bez kompresji (losowe klucze, w obie strony)", () => {
    for (let n = 0; n < 50; n++) {
      const punkt = new Uint8Array(65);
      crypto.getRandomValues(punkt);
      punkt[0] = 4;
      expect(kluczAplikacji(b64url(punkt))).toEqual(punkt);
    }
  });

  it("klucz aplikacji: zła długość, kompresja albo znaki → null", () => {
    const punkt = new Uint8Array(65).fill(7);
    expect(kluczAplikacji(b64url(punkt))).toBeNull(); // pierwszy bajt nie 0x04
    expect(kluczAplikacji(b64url(new Uint8Array(33).fill(4)))).toBeNull();
    expect(kluczAplikacji("ab+c/")).toBeNull();
    expect(kluczAplikacji("")).toBeNull();
  });

  it("adres subskrypcji: tylko HTTPS, do 1024 znaków", () => {
    expect(adresPush("https://fcm.googleapis.com/fcm/send/abc")).toBe(
      "https://fcm.googleapis.com/fcm/send/abc",
    );
    for (const zly of [
      "http://fcm.googleapis.com/x",
      "javascript:alert(1)",
      "nie adres",
      `https://fcm.googleapis.com/${"a".repeat(1024)}`,
      42,
      null,
    ])
      expect(adresPush(zly), String(zly)).toBeNull();
  });
});
