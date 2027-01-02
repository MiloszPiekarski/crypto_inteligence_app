import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StanBledu } from "@/components/Stany";
import { SuroweLiczby } from "@/components/SuroweLiczby";
import { liczba } from "@/lib/format";
import { surowe } from "@/lib/quant";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";
import { DOWODY, DOWODY_WSZYSTKICH, dowod, OCENA } from "@/test/dane";

const N = pl.aktywo.quant;
const DANE = surowe(OCENA, DOWODY);

function panel(
  tryb: "zwykly" | "zaawansowany",
  dane = DANE,
  bladDowodow: React.ReactNode = null,
  napisy = N,
  jezyk: "pl" | "en" = "pl",
) {
  return render(
    <SuroweLiczby
      tryb={tryb}
      symbol="BTC"
      dane={dane}
      bladDowodow={bladDowodow}
      zastrzezenie={pl.porada.tekst}
      strefa="Europe/Warsaw"
      jezyk={jezyk}
      napisy={napisy}
    />,
  );
}

function danePliku(href: string | null): string {
  const h = String(href);
  const bajty = Uint8Array.from(atob(h.slice(h.indexOf(",") + 1)), (z) => z.charCodeAt(0));
  return new TextDecoder().decode(bajty);
}

describe("panel „Surowe liczby” (E12-2, persona quant)", () => {
  it("tryb zwykły: jedno zdanie i przełącznik do trybu zaawansowanego, bez tabel i plików", () => {
    const { container } = panel("zwykly");
    const sekcja = screen.getByTestId("surowe-liczby");
    expect(sekcja.id).toBe("tryb-zaawansowany");
    expect(sekcja.dataset.tryb).toBe("zwykly");
    expect(screen.getByRole("heading", { level: 2, name: N.tytul })).toBeTruthy();
    expect(sekcja.textContent).toContain(N.zacheta);
    expect(container.querySelectorAll("table")).toHaveLength(0);
    expect(screen.queryByTestId("pobierz-csv")).toBeNull();
    const przycisk = screen.getByTestId("przelacznik-trybu");
    expect(przycisk.textContent).toBe(N.wlacz);
    expect(przycisk.getAttribute("aria-label")).toBe(N.opisWlacz);
    const formularz = przycisk.closest("form");
    expect(formularz?.getAttribute("method")).toBe("post");
    expect(formularz?.getAttribute("action")).toBe("/tryb");
    expect(formularz?.querySelector<HTMLInputElement>('input[name="tryb"]')?.value).toBe(
      "zaawansowany",
    );
  });

  it("tryb zaawansowany: ocena, kwantyle (log i prosty), dowody, fakty; przełącznik wyłącza", () => {
    panel("zaawansowany");
    expect(screen.getByTestId("surowe-liczby").dataset.tryb).toBe("zaawansowany");
    const ocena = screen.getByTestId("surowa-ocena");
    const wiersz = (tabela: HTMLElement, klucz: string) =>
      within(tabela).getByText(klucz, { selector: "code" }).closest("tr") as HTMLElement;
    expect(wiersz(ocena, "method").textContent).toContain("best_agent");
    expect(wiersz(ocena, "direction").textContent).toContain("no_edge");
    // szansa 51,9%: bez liczby, z powodem (ADR-0011 pkt 2)
    expect(wiersz(ocena, "p_up").textContent).toContain(N.ukryte.no_edge);
    expect(wiersz(ocena, "p_up").textContent).not.toMatch(/\d/);
    expect(wiersz(ocena, "disagreement.n").textContent).toContain("4");
    expect(wiersz(ocena, "disagreement.js").textContent).toContain("0,0206");
    expect(wiersz(ocena, "missing_agents").textContent).toContain(N.pusto);

    // kwantyle: q05 oceny −0,10263… log → −0,1026 i exp(x) − 1 = −9,75% (policzone w Pythonie)
    const kwantyle = screen.getByTestId("surowe-kwantyle");
    const rzadOceny = wiersz(kwantyle, N.ocenaWiersz);
    expect(rzadOceny.textContent).toContain("−0,1026");
    expect(rzadOceny.textContent).toContain("−9,75%");
    const rzadHist = wiersz(kwantyle, "historical");
    expect(rzadHist.textContent).toContain("−0,0812");
    expect(rzadHist.textContent).toContain("−7,80%");
    expect(rzadHist.textContent).toContain("11,39%");
    // wiersze tylko dla źródeł z kwantylami: ocena, historical, ml_forecaster, risk
    expect(within(kwantyle).getAllByRole("row")).toHaveLength(1 + 4);

    const dowody = screen.getByTestId("surowe-dowody");
    expect(within(dowody).getAllByRole("row")).toHaveLength(1 + DOWODY.length);
    expect(wiersz(dowody, "ml_forecaster").textContent).toContain(N.ukryte.no_edge);
    expect(wiersz(dowody, "ml_forecaster").textContent).toContain("0.1.0");
    expect(within(dowody).getAllByRole("row")[1]?.querySelectorAll("time")).toHaveLength(2);

    const fakty = screen.getByTestId("surowe-fakty");
    const liczbaFaktow = DOWODY.reduce((n, d) => n + Object.keys(d.facts).length, 0);
    expect(within(fakty).getAllByRole("row")).toHaveLength(1 + liczbaFaktow);
    expect(wiersz(fakty, "prob_crisis").textContent).toContain(N.ukryte.unverified);
    expect(wiersz(fakty, "logit").textContent).toContain(N.ukryte.no_edge);
    expect(wiersz(fakty, "var_95").textContent).toContain("0,1013");
    expect(wiersz(fakty, "adx_14").textContent).toContain("51,4018");

    const przycisk = screen.getByTestId("przelacznik-trybu");
    expect(przycisk.textContent).toBe(N.wylacz);
    expect(
      przycisk.closest("form")?.querySelector<HTMLInputElement>('input[name="tryb"]')?.value,
    ).toBe("zwykly");
    expect(screen.getByRole("link", { name: N.trafnoscLink }).getAttribute("href")).toBe("/metody");
  });

  it("pliki: CSV i JSON z tych samych danych, nazwy z symbolu i chwili oceny", () => {
    panel("zaawansowany");
    const csv = screen.getByTestId("pobierz-csv");
    expect(csv.getAttribute("download")).toBe("goatcash-BTC-202612051100.csv");
    expect(csv.getAttribute("href")?.startsWith("data:text/csv;charset=utf-8;base64,")).toBe(true);
    expect(csv.getAttribute("aria-label")).toBe(N.opisCsv);
    const tekst = danePliku(csv.getAttribute("href"));
    expect(tekst.split("\r\n")[0]).toBe(
      "source,agent_version,id,as_of,data_cutoff,field,value,note",
    );
    expect(tekst).toContain("To nie jest porada inwestycyjna");
    const json = screen.getByTestId("pobierz-json");
    expect(json.getAttribute("download")).toBe("goatcash-BTC-202612051100.json");
    expect(JSON.parse(danePliku(json.getAttribute("href"))).assessment.hidden).toEqual({
      p_up: "no_edge",
    });
  });

  it("stany: brak oceny (same dowody), błąd dowodów (ocena zostaje), brak wszystkiego", () => {
    const { unmount } = panel("zaawansowany", surowe(null, DOWODY));
    expect(screen.queryByTestId("surowa-ocena")).toBeNull();
    expect(screen.getByText(N.brakOceny)).toBeTruthy();
    expect(screen.getByTestId("surowe-dowody")).toBeTruthy();
    unmount();

    const blad = (
      <StanBledu blad={{ status: 503, title: "API niedostępne", detail: null }} sekcja="Dowody" />
    );
    const drugi = panel("zaawansowany", surowe(OCENA, []), blad);
    expect(screen.getByTestId("surowa-ocena")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("API niedostępne");
    expect(screen.queryByTestId("surowe-dowody")).toBeNull();
    drugi.unmount();

    panel("zaawansowany", surowe(null, []));
    expect(screen.getByText(N.brakTytul)).toBeTruthy();
    expect(screen.queryByTestId("pobierz-csv")).toBeNull();
    // przełącznik zostaje, żeby dało się wrócić do trybu zwykłego
    expect(screen.getByTestId("przelacznik-trybu").textContent).toBe(N.wylacz);
  });

  it("po angielsku: napisy z messages/en.json i liczby z kropką", () => {
    panel("zaawansowany", DANE, null, en.aktywo.quant, "en");
    expect(screen.getByRole("heading", { level: 2, name: "Raw numbers" })).toBeTruthy();
    expect(screen.getByTestId("przelacznik-trybu").textContent).toBe("Turn off advanced mode");
    expect(screen.getByTestId("surowe-kwantyle").textContent).toContain("−0.1026");
    expect(screen.getByTestId("surowa-ocena").textContent).toContain("hidden: no edge");
  });

  it("wszyscy agenci: liczby, z których szansa wynika wprost, nie trafiają do tabeli (B1)", () => {
    panel("zaawansowany", surowe(null, DOWODY_WSZYSTKICH));
    const fakty = screen.getByTestId("surowe-fakty");
    const wiersze = within(fakty).getAllByRole("row").slice(1);
    const wiersz = (agent: string, klucz: string) =>
      wiersze.find(
        (w) =>
          w.querySelector("th code")?.textContent === agent &&
          w.querySelector("td code")?.textContent === klucz,
      );
    for (const [agent, klucz] of [
      ["baseline_persistence", "p_same_direction"],
      ["baseline_persistence", "n_same_direction"],
      ["baseline_persistence", "n_windows"],
      ["derivatives", "bucket_up"],
      ["derivatives", "bucket_n"],
      ["levels", "support_bounces"],
      ["levels", "support_touches"],
      ["levels", "resistance_rejections"],
      ["levels", "resistance_touches"],
      ["ml_forecaster_7d", "shap_dir_base"],
    ] as const) {
      const w = wiersz(agent, klucz);
      const wartosc = DOWODY_WSZYSTKICH.find((d) => d.agent.name === agent)?.facts[klucz];
      expect(typeof wartosc, `${agent}.${klucz}`).toBe("number");
      const komorka = w?.querySelector("td.liczby")?.textContent;
      expect(komorka, `${agent}.${klucz}`).toBe(N.ukryte.no_edge);
      // liczba nie stoi nigdzie w tabeli (format strony: liczby całkowite bez miejsc)
      const napis = liczba(wartosc as number, Number.isInteger(wartosc) ? 0 : 4, false, "pl");
      expect(
        wiersze.some(
          (x) =>
            x.querySelector("th code")?.textContent === agent &&
            x.querySelector("td.liczby")?.textContent === napis,
        ),
        `${agent}.${klucz}=${napis}`,
      ).toBe(false);
    }
    // liczby z listy dozwolonych zostają (np. odległość wsparcia w σ i funding)
    expect(wiersz("levels", "support_distance_sigma")?.textContent).toContain("0,0675");
    expect(wiersz("derivatives", "funding_z")?.textContent).toContain("3,5164");
  });

  it("klucz spoza listy dozwolonych: napis z powodem zamiast liczby", () => {
    const nowy = { ...dowod("risk"), facts: { ...dowod("risk").facts, hit_rate: 0.52 } };
    panel("zaawansowany", surowe(null, [nowy]));
    const w = within(screen.getByTestId("surowe-fakty"))
      .getByText("hit_rate", { selector: "code" })
      .closest("tr") as HTMLElement;
    expect(w.querySelector("td.liczby")?.textContent).toBe(N.ukryte.unreviewed);
    expect(w.textContent).not.toMatch(/0,52/);
  });

  it("tekst z API z HTML zostaje tekstem (bez elementu, recenzja E12-2, D4)", () => {
    const zly = "<img src=x onerror=alert(1)>";
    const d = {
      ...dowod("risk"),
      invalidation: zly,
      facts: { ...dowod("risk").facts, model: zly },
    };
    const { container } = panel("zaawansowany", surowe(null, [d]));
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
    const w = within(screen.getByTestId("surowe-fakty"))
      .getByText("model", { selector: "code" })
      .closest("tr") as HTMLElement;
    expect(w.querySelector("td.liczby")?.textContent).toBe(zly);
  });

  it("słownik EN ma te same klucze co PL", () => {
    const klucze = (o: object): string[] =>
      Object.entries(o).flatMap(([k, v]) =>
        typeof v === "object" && v !== null ? klucze(v).map((x) => `${k}.${x}`) : [k],
      );
    expect(klucze(en.aktywo.quant).sort()).toEqual(klucze(pl.aktywo.quant).sort());
  });
});
