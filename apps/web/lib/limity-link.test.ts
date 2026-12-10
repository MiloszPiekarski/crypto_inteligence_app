import { describe, expect, it } from "vitest";
import { kluczLinku, Limiter, REGULY } from "@/lib/limity";

// Audyt końcowy rozszerzenia, K2: link potwierdzenia zmiany adresu działa raz w oknie ważności
// tokenu (godzina); zwolniony po nieudanym potwierdzeniu działa ponownie.
describe("REGULY.linkZmianyAdresu", () => {
  it("jedno użycie na godzinę, potem odmowa do końca ważności tokenu", () => {
    let t = 0;
    const l = new Limiter(() => t);
    expect(l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"]])).toBeNull();
    expect(l.wyczerpana(REGULY.linkZmianyAdresu, "token-a")).toBe(true);
    expect(l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"]])).toBe(3600);
    // inny link działa niezależnie
    expect(l.sprawdz([[REGULY.linkZmianyAdresu, "token-b"]])).toBeNull();
    t += 3600 * 1000;
    expect(l.wyczerpana(REGULY.linkZmianyAdresu, "token-a")).toBe(false);
  });

  it("odmowa linku nie zużywa limitów poczty z tej samej próby", () => {
    const l = new Limiter(() => 0);
    l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"]]);
    const para = [REGULY.pocztaEmail, "nowy@example.com"] as const;
    expect(l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"], para])).not.toBeNull();
    expect(l.wyczerpana(...para)).toBe(false);
    expect(l.rozmiar).toBe(1);
  });

  it("zwolnienie po nieudanym potwierdzeniu przywraca link", () => {
    const l = new Limiter(() => 0);
    l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"]]);
    l.wyczysc(REGULY.linkZmianyAdresu, "token-a");
    expect(l.sprawdz([[REGULY.linkZmianyAdresu, "token-a"]])).toBeNull();
  });
});

describe("kluczLinku", () => {
  // nagłówek.treść.podpis; warianty, które weryfikacja JWT (jose, `atob`) przyjmuje jako ten sam
  // ważny token (recenzja K2, R1), dają ten sam klucz
  // budowany w teście (bez dosłownego JWT w repo, który zgłasza gitleaks)
  const czesc = (o: object) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const token = [czesc({ alg: "HS256" }), czesc({ email: "a@b.c" }), "c2lnbmF0dXJlLWJ5dGVz"].join(
    ".",
  );
  it.each([
    ["dopełnienie", `${token}=`],
    ["spacja w podpisie", token.replace("bnF0", "bnF 0")],
    ["nowa linia w podpisie", token.replace("bnF0", "bnF\n0")],
    ["inny ostatni znak podpisu", `${token.slice(0, -1)}t`],
    ["białe znaki na brzegach", ` ${token}\n`],
  ])("%s: ten sam klucz", (_nazwa, wariant) => {
    expect(kluczLinku(wariant)).toBe(kluczLinku(token));
  });

  it("inna treść albo nagłówek: inny klucz", () => {
    const [n, t, p] = token.split(".");
    expect(kluczLinku(`${n}.${t}x.${p}`)).not.toBe(kluczLinku(token));
    expect(kluczLinku(`${n}x.${t}.${p}`)).not.toBe(kluczLinku(token));
  });
});
