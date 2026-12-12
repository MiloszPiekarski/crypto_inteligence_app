// @vitest-environment node
import { describe, expect, it } from "vitest";
import odpowiedz from "@/e2e/fixtures/chat-answered.json";
import { wymianaPoprawna } from "@/lib/ai";

/** Historia czatu od klienta (recenzja logowania panelu, F6): tylko wymiany o kształcie
 * odpowiedzi API, adresy dowodów tylko jako ścieżki stron aktywów. */
const dobra = {
  id: "3f2b8c1e-7d4a-4c9b-9e1f-2a6b5c8d0e7f",
  pytanie: "Jak wygląda ocena BTC?",
  odpowiedz,
  adresy: { BTC: "/aktywa/0f6c3d1e-btc" },
};

describe("wymianaPoprawna", () => {
  it("przyjmuje wymianę z odpowiedzią API", () => {
    expect(wymianaPoprawna(dobra)).toBe(true);
  });

  it.each([
    ["javascript: w adresie", { ...dobra, adresy: { BTC: "javascript:alert(1)" } }],
    ["obcy adres", { ...dobra, adresy: { BTC: "https://evil.example/aktywa/x" } }],
    ["ścieżka poza aktywami", { ...dobra, adresy: { BTC: "/api/auth/token" } }],
    ["nieznany status", { ...dobra, odpowiedz: { ...odpowiedz, status: "buy" } }],
    ["odpowiedź nie tekstem", { ...dobra, odpowiedz: { ...odpowiedz, answer: { html: "<b>" } } }],
    ["zbyt długie pytanie", { ...dobra, pytanie: "x".repeat(501) }],
    ["krok bez pól", { ...dobra, odpowiedz: { ...odpowiedz, steps: [{}] } }],
    [
      "dowód bez identyfikatora",
      { ...dobra, odpowiedz: { ...odpowiedz, evidence: [{ agent: "x" }] } },
    ],
    ["bez identyfikatora", { ...dobra, id: undefined }],
    ["identyfikator spoza UUID", { ...dobra, id: '1" onmouseover="x' }],
    ["nie obiekt", "tekst"],
    ["null", null],
  ])("odrzuca: %s", (_opis, w) => {
    expect(wymianaPoprawna(w)).toBe(false);
  });
});
