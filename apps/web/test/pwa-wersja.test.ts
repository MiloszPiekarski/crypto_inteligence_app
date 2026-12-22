import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// E12-7 (recenzja PWA, uwaga 3): `offline.html` trafia do pamięci workera przy instalacji, więc
// jego zmiana musi zmienić nazwę pamięci w `sw.js`; inaczej użytkownicy zostają przy starej kopii.
const PUBLIC = path.join(__dirname, "..", "public");

describe("service worker PWA", () => {
  it("nazwa pamięci zawiera skrót bieżącego offline.html", () => {
    const skrot = createHash("sha256")
      .update(readFileSync(path.join(PUBLIC, "offline.html")))
      .digest("hex")
      .slice(0, 12);
    const sw = readFileSync(path.join(PUBLIC, "sw.js"), "utf8");
    expect(sw).toMatch(new RegExp(`const WERSJA = "goatcash-\\d+-${skrot}";`));
  });
});
