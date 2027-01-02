import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { KartaAgenta } from "@/components/KartaAgenta";
import { opisaneFakty } from "@/lib/fakty";
import { liczba, procent } from "@/lib/format";
import { faktUkryty } from "@/lib/quant";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";
import { DOWODY, DOWODY_WSZYSTKICH } from "@/test/dane";

/** Recenzja E12-2, W1 (pkt 20 stanu 07): tryb zwykły (fakty karty agenta i jej „szczegóły
 * techniczne”) ukrywa te same liczby co tryb zaawansowany (`faktUkryty` z lib/quant.ts),
 * na dowodach wszystkich 13 agentów wygenerowanych prawdziwym kodem agentów. */

const powody = (e: typeof pl.etykiety) =>
  new Set([e.bezPrzewagi, e.bezPotwierdzonejPrzewagi, e.bezSprawdzonejTrafnosci, e.bezPrzegladu]);

/** Zapisy liczby, jakie karta pokazywała przed W1 (szczegóły techniczne: 0 albo 4 miejsca,
 * fakty opisane: liczba całkowita z grupami albo procent). */
function zapisy(w: number): string[] {
  return Number.isInteger(w)
    ? [liczba(w, 0, false, "pl"), liczba(w, 0, true, "pl")]
    : [liczba(w, 4, false, "pl"), procent(w, 1, "pl"), procent(w, 2, "pl")];
}

const wRegex = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/** Liczba jako osobny zapis: nie część dłuższej liczby (np. „865” w „0,8656”). */
const zawieraLiczbe = (tekst: string, zapis: string) =>
  new RegExp(`(?<![\\d,])${wRegex(zapis)}(?![\\d,])`).test(tekst);

describe("tryb zwykły: fakty agentów według reguły trybu zaawansowanego (W1)", () => {
  it("każdy fakt ukryty regułą ma powód zamiast liczby, po polsku i po angielsku", () => {
    let ukryte = 0;
    for (const d of [...DOWODY_WSZYSTKICH, ...DOWODY]) {
      for (const [jezyk, e] of [
        ["pl", pl.etykiety],
        ["en", en.etykiety],
      ] as const) {
        const { glowne, techniczne } = opisaneFakty(d.facts, "UTC", d.agent.name, jezyk);
        const wszystkie = [...glowne, ...techniczne];
        // nic nie znika po cichu: każdy klucz dowodu jest w faktach
        expect(new Set(wszystkie.map((f) => f.klucz))).toEqual(new Set(Object.keys(d.facts)));
        for (const f of wszystkie) {
          const u = faktUkryty(f.klucz, d.facts, d.agent.name);
          const id = `${d.agent.name}.${f.klucz} (${jezyk})`;
          if (u) {
            ukryte++;
            expect(powody(e).has(f.wartosc), id).toBe(true);
          } else {
            expect(powody(e).has(f.wartosc), id).toBe(false);
          }
        }
      }
    }
    expect(ukryte).toBeGreaterThanOrEqual(40);
  });

  it("liczniki, próby, szanse i logity z recenzji bez liczby w trybie zwykłym", () => {
    const wartosc = (agent: string, klucz: string) => {
      const d = DOWODY_WSZYSTKICH.find((x) => x.agent.name === agent);
      if (!d) throw new Error(agent);
      const { glowne, techniczne } = opisaneFakty(d.facts, "UTC", agent);
      return [...glowne, ...techniczne].find((f) => f.klucz === klucz)?.wartosc;
    };
    const bezPrzewagi = pl.etykiety.bezPotwierdzonejPrzewagi;
    for (const [agent, klucz, oczekiwane] of [
      ["trend", "logit", bezPrzewagi],
      ["baseline_persistence", "p_same_direction", bezPrzewagi],
      ["baseline_persistence", "n_same_direction", bezPrzewagi],
      ["baseline_persistence", "n_windows", bezPrzewagi],
      ["baseline_freq", "n_up", bezPrzewagi],
      ["baseline_freq", "n_windows", bezPrzewagi],
      ["historical", "n_up", bezPrzewagi],
      ["historical", "k", bezPrzewagi],
      ["derivatives", "bucket_up", bezPrzewagi],
      ["derivatives", "bucket_n", bezPrzewagi],
      ["levels", "support_bounces", bezPrzewagi],
      ["levels", "support_touches", bezPrzewagi],
      ["levels", "resistance_rejections", bezPrzewagi],
      ["levels", "resistance_touches", bezPrzewagi],
      ["ml_forecaster", "shap_dir_base", bezPrzewagi],
      ["regime", "prob_crisis", pl.etykiety.bezSprawdzonejTrafnosci],
      ["regime", "p_up_state_range", pl.etykiety.bezSprawdzonejTrafnosci],
    ] as const) {
      expect(wartosc(agent, klucz), `${agent}.${klucz}`).toBe(oczekiwane);
    }
    // liczby z listy dozwolonych zostają: próba kwantyli baseline_vol, rozmiar biblioteki
    expect(wartosc("baseline_vol", "n_windows")).toBe(liczba(1176, 0, true, "pl"));
    expect(wartosc("historical", "library_size")).toBe("336");
    // klucz liczbowy bez przeglądu reguł: bez liczby
    expect(opisaneFakty({ nowy_klucz: 0.51 }, "UTC", "trend").techniczne).toEqual([
      { klucz: "nowy_klucz", opis: "nowy_klucz", wartosc: pl.etykiety.bezPrzegladu },
    ]);
  });

  it("karta agenta (fakty i szczegóły techniczne) nie pokazuje żadnej liczby ukrytej regułą", () => {
    let sprawdzone = 0;
    for (const d of DOWODY_WSZYSTKICH) {
      const { unmount } = render(
        <KartaAgenta nazwa={d.agent.name} opis={null} dowod={d} metryki={null} strefa="UTC" />,
      );
      const karta = screen.getByTestId(`agent-${d.agent.name}`);
      const tekst = karta.textContent ?? "";
      // liczby widoczne w karcie (fakty dozwolone, wersje, czasy): zapis ukrytej liczby może
      // się z nimi zbiegać, wtedy nie jest dowodem wycieku
      const widoczne = new Set(
        Object.entries(d.facts)
          .filter(([k, w]) => typeof w === "number" && !faktUkryty(k, d.facts, d.agent.name))
          .flatMap(([, w]) => zapisy(w as number)),
      );
      const wiersze = new Map(
        [...karta.querySelectorAll("dl.fakty > div")].map((w) => [
          w.querySelector("dt")?.textContent ?? "",
          w.querySelector("dd")?.textContent ?? "",
        ]),
      );
      const opisy = opisaneFakty(d.facts, "UTC", d.agent.name);
      for (const [klucz, w] of Object.entries(d.facts)) {
        if (!faktUkryty(klucz, d.facts, d.agent.name)) continue;
        const f = [...opisy.glowne, ...opisy.techniczne].find((x) => x.klucz === klucz);
        const id = `${d.agent.name}.${klucz}`;
        expect(powody(pl.etykiety).has(wiersze.get(f?.opis ?? klucz) ?? ""), id).toBe(true);
        if (typeof w !== "number") continue;
        for (const z of zapisy(w)) {
          if (widoczne.has(z)) continue;
          sprawdzone++;
          expect(zawieraLiczbe(tekst, z), `${id}: ${z}`).toBe(false);
        }
      }
      unmount();
    }
    expect(sprawdzone).toBeGreaterThanOrEqual(60);
  });
});
