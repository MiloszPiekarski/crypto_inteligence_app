import type { Reporter, TestCase, TestResult } from "@playwright/test/reporter";

// Reporter dla raportów bramek (G12): raport `scripts/gate.py` przepuszcza z wyjścia tylko
// wiersze z „✘”, „Error” itp., więc przyczyna błędu (lokator, wartość oczekiwana i otrzymana,
// różnica pikseli zrzutu) z kolejnych wierszy Playwright do niego nie trafiała, a artefakty
// CI nie zawsze są dostępne. Tu każdy błąd daje jeden wiersz „✘ … — przyczyna”.
// wiersze różnic (`+   "…"`): np. lista naruszeń axe w porównaniu z pustą tablicą
const WAZNE = /Locator:|Expected|Received|pixels \(ratio|Timeout|violations|toEqual|Error:|^\+\s+"/;
const ANSI = new RegExp(`${String.fromCharCode(27)}\\[[0-9;?]*[A-Za-z]`, "g");

class RaportBledow implements Reporter {
  onTestEnd(test: TestCase, wynik: TestResult): void {
    if (wynik.status === "passed" || wynik.status === "skipped") return;
    const tekst = (wynik.errors[0]?.message ?? wynik.status).replace(ANSI, "");
    const wiersze = tekst
      .split("\n")
      .map((w) => w.trim())
      .filter((w) => WAZNE.test(w));
    const przyczyna = (wiersze.length > 0 ? wiersze : tekst.split("\n").slice(0, 3))
      .join(" | ")
      .slice(0, 600);
    const projekt = test.parent.project()?.name ?? "";
    console.log(`✘ przyczyna [${projekt}] ${test.title} — ${przyczyna}`);
  }
}

export default RaportBledow;
