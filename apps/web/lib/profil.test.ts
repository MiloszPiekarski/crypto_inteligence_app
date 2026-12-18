import { describe, expect, it } from "vitest";
import {
  KONTO_ZABLOKOWANE,
  komunikatAdmina,
  komunikatKonta,
  kontoZFormularza,
  kursorAudytu,
  kursorKont,
  opisWpisu,
  type PolaProfilu,
  profilZFormularza,
  rodzajZgody,
  rolaNadawana,
  strefyCzasowe,
  zmianyProfilu,
} from "@/lib/profil";
import type { AuditItem, Me } from "@/lib/typy";

const STREFY = new Set(["Europe/Warsaw", "UTC", "America/New_York"]);
const POLA: PolaProfilu = {
  nazwa: "  Koza  ",
  jezyk: "pl",
  strefa: "Europe/Warsaw",
  ryzyko: "ostrozny",
};
const ME: Me = {
  role: "user",
  created_at: "2026-12-05T11:00:00Z",
  display_name: null,
  language: "pl",
  timezone: "Europe/Warsaw",
  risk_profile: null,
  blocked: false,
};

describe("profil z formularza", () => {
  it("przycina nazwę i zwraca pełny profil", () => {
    expect(profilZFormularza(POLA, STREFY)).toEqual({
      ok: true,
      profil: {
        display_name: "Koza",
        language: "pl",
        timezone: "Europe/Warsaw",
        risk_profile: "ostrozny",
      },
    });
  });

  it("pusta nazwa i brak profilu ryzyka czyszczą pola (null)", () => {
    const w = profilZFormularza({ ...POLA, nazwa: "   ", ryzyko: "" }, STREFY);
    expect(w.ok && w.profil.display_name).toBeNull();
    expect(w.ok && w.profil.risk_profile).toBeNull();
  });

  it("granica długości nazwy: 60 znaków tak, 61 nie", () => {
    expect(profilZFormularza({ ...POLA, nazwa: "k".repeat(60) }, STREFY).ok).toBe(true);
    const w = profilZFormularza({ ...POLA, nazwa: "k".repeat(61) }, STREFY);
    expect(w).toEqual({ ok: false, blad: "Nazwa wyświetlana może mieć najwyżej 60 znaków." });
  });

  it.each([
    ["znak sterujący", "Ko\u0007za"],
    ["nowa linia w środku", "Ko\nza"],
    ["odstęp niełamliwy", "Ko\u00a0za"],
    ["znak formatujący", "Ko\u200bza"],
  ])("odrzuca nazwę z niedrukowalnym znakiem (%s), jak isprintable() w API", (_, nazwa) => {
    expect(profilZFormularza({ ...POLA, nazwa }, STREFY).ok).toBe(false);
  });

  it.each([
    [{ jezyk: "de" }, "Nieznany język."],
    [{ jezyk: null }, "Nieznany język."],
    [{ strefa: "Europe/Atlantyda" }, "Nieznana strefa czasowa."],
    [{ ryzyko: "hazard" }, "Nieznany profil ryzyka."],
    [{ jezyk: "constructor" }, "Nieznany język."],
  ])("odrzuca nieznaną wartość %o", (zmiana, blad) => {
    expect(profilZFormularza({ ...POLA, ...zmiana }, STREFY)).toEqual({ ok: false, blad });
  });
});

describe("zmiany profilu", () => {
  it("bez zmian: pusty obiekt", () => {
    expect(
      zmianyProfilu(ME, {
        display_name: null,
        language: "pl",
        timezone: "Europe/Warsaw",
        risk_profile: null,
      }),
    ).toEqual({});
  });

  it("tylko zmienione pola, także wyczyszczenie nazwy", () => {
    const obecny: Me = { ...ME, display_name: "Koza", risk_profile: "dynamiczny" };
    expect(
      zmianyProfilu(obecny, {
        display_name: null,
        language: "en",
        timezone: "Europe/Warsaw",
        risk_profile: "dynamiczny",
      }),
    ).toEqual({ display_name: null, language: "en" });
  });

  it("brak pola w profilu API traktuje jak null", () => {
    const { display_name: _, risk_profile: __, ...bez } = ME;
    expect(zmianyProfilu(bez, { display_name: null, risk_profile: null })).toEqual({});
  });
});

describe("dane z formularzy i adresu", () => {
  it("rodzaj zgody tylko z listy (bez kluczy prototypu)", () => {
    expect(rodzajZgody("prywatnosc")).toBe("prywatnosc");
    expect(rodzajZgody("powiadomienia")).toBe("powiadomienia");
    expect(rodzajZgody("toString")).toBeNull();
    expect(rodzajZgody(null)).toBeNull();
  });

  it("panel nie nadaje roli administratora", () => {
    expect(rolaNadawana("user")).toBe("user");
    expect(rolaNadawana("pro_tester")).toBe("pro_tester");
    expect(rolaNadawana("admin")).toBeNull();
    expect(rolaNadawana(undefined)).toBeNull();
  });

  it("kursory z adresu: UUID listy kont i dodatnia liczba dziennika", () => {
    const id = "a0000000-0000-4000-8000-000000000020";
    expect(kursorKont(id)).toBe(id);
    expect(kursorKont("abc")).toBeUndefined();
    expect(kursorKont(undefined)).toBeUndefined();
    expect(kursorAudytu("1001")).toBe(1001);
    for (const zly of ["0", "-1", "1.5", "1e3", "x", "1".repeat(16), undefined]) {
      expect(kursorAudytu(zly), String(zly)).toBeUndefined();
    }
  });

  it("lista stref: posortowana, z UTC i bieżącą strefą spoza środowiska", () => {
    const strefy = strefyCzasowe("Etc/Nieznana");
    expect(strefy).toContain("Europe/Warsaw");
    expect(strefy).toContain("UTC");
    expect(strefy).toContain("Etc/Nieznana");
    expect(new Set(strefy).size).toBe(strefy.length);
    expect(strefy).toEqual([...strefy].sort((a, b) => a.localeCompare(b, "en")));
  });
});

const wpis = (action: string, details: AuditItem["details"]): AuditItem => ({
  id: 1,
  at: "2026-12-17T10:00:00Z",
  actor: "konto",
  action,
  target: null,
  details,
});

describe("wpis dziennika audytu zwykłymi słowami", () => {
  it.each([
    [
      wpis("profil_zmieniony", { pola: ["language", "timezone"] }),
      "Zmiana profilu: język, strefa czasowa",
    ],
    [wpis("profil_zmieniony", {}), "Zmiana profilu"],
    [
      wpis("zgoda_udzielona", { rodzaj: "prywatnosc", wersja: "2026-12-17" }),
      "Zgoda udzielona: Przetwarzanie danych konta (wersja tekstu 2026-12-17)",
    ],
    [wpis("zgoda_wycofana", { rodzaj: "powiadomienia" }), "Zgoda wycofana: Powiadomienia e-mail"],
    [
      wpis("rola_zmieniona", { z: "user", na: "pro_tester" }),
      "Zmiana roli: z „użytkownik” na „tester Pro”",
    ],
    [wpis("konto_zablokowane", {}), "Konto zablokowane"],
    [wpis("konto_odblokowane", {}), "Konto odblokowane"],
    [wpis("konto_usuniete", {}), "Konto usunięte"],
    // zdarzenia bezpieczeństwa z panelu (E6-7, `lib/audyt.ts`)
    [wpis("logowanie", { sposob: "haslo" }), "Logowanie (e-mail i hasło)"],
    [wpis("logowanie", { sposob: "google" }), "Logowanie (Google)"],
    [wpis("logowanie", { sposob: "passkey" }), "Logowanie (klucz passkey)"],
    [wpis("logowanie", { sposob: "totp" }), "Logowanie (hasło i kod z aplikacji)"],
    [wpis("logowanie", { sposob: "kod_zapasowy" }), "Logowanie (hasło i kod zapasowy)"],
    [wpis("logowanie", { sposob: "toString" }), "Logowanie"],
    [wpis("logowanie", {}), "Logowanie"],
    [wpis("wylogowanie", {}), "Wylogowanie"],
    [wpis("haslo_zmienione", {}), "Zmiana hasła"],
    [wpis("haslo_zresetowane", {}), "Nowe hasło z linku e-mail"],
    [wpis("haslo_ustawione", {}), "Ustawienie hasła (nowy sposób logowania)"],
    [wpis("haslo_usuniete", {}), "Usunięcie hasła jako sposobu logowania"],
    [wpis("email_zmieniony", {}), "Zmiana adresu e-mail"],
    [wpis("totp_wlaczony", {}), "Weryfikacja dwuetapowa (TOTP) włączona"],
    [wpis("totp_wylaczony", {}), "Weryfikacja dwuetapowa (TOTP) wyłączona"],
    [wpis("kody_zapasowe_wygenerowane", {}), "Nowe kody zapasowe weryfikacji dwuetapowej"],
    [wpis("passkey_dodany", {}), "Klucz passkey dodany"],
    [wpis("passkey_usuniety", {}), "Klucz passkey usunięty"],
    [wpis("sesje_uniewaznione", { zakres: "jedna" }), "Zakończenie jednej z pozostałych sesji"],
    [wpis("sesje_uniewaznione", { zakres: "inne" }), "Zakończenie wszystkich pozostałych sesji"],
    [wpis("sesje_uniewaznione", { zakres: "wszystkie" }), "Zakończenie wszystkich sesji"],
    [wpis("sesje_uniewaznione", {}), "Zakończenie sesji"],
    [wpis("google_polaczone", { dostawca: "google" }), "Połączenie z kontem Google"],
    [wpis("google_odlaczone", { dostawca: "google" }), "Odłączenie konta Google"],
    [wpis("cos_nowego", { metoda: "x" }), 'cos_nowego {"metoda":"x"}'],
    [wpis("cos_nowego", {}), "cos_nowego"],
  ])("%o", (w, opis) => {
    expect(opisWpisu(w)).toBe(opis);
  });
});

it("każda akcja panelu (lib/audyt.ts) ma opis zwykłymi słowami", async () => {
  const { AKCJE } = await import("@/lib/audyt");
  for (const a of AKCJE) {
    const opis = opisWpisu(wpis(a, {}));
    expect(opis, a).not.toContain(a);
    expect(opis, a).toMatch(/^[A-ZŁŚŻ]/);
  }
});

describe("komunikaty błędów API", () => {
  const blad = (status: number, detail: string | null = null) => ({
    status,
    title: "Tytuł",
    detail,
  });

  it("profil i zgody", () => {
    expect(komunikatKonta(blad(403, "Konto zablokowane przez administratora."))).toBe(
      KONTO_ZABLOKOWANE,
    );
    expect(komunikatKonta(blad(409))).toContain("Tekst zgody zmienił się");
    expect(komunikatKonta(blad(422, "body.timezone: niepoprawna wartość"))).toBe(
      "Niepoprawne dane: body.timezone: niepoprawna wartość",
    );
    expect(komunikatKonta(blad(429, "Limit zapytań wyczerpany."))).toBe(
      "Limit zapytań wyczerpany.",
    );
    expect(komunikatKonta(blad(401))).toContain("Sesja wygasła");
    expect(komunikatKonta(blad(503, "Dane kont nie są skonfigurowane."))).toContain("błąd serwera");
    expect(komunikatKonta({ status: 0, title: "Brak połączenia", detail: "Serwer…" })).toBe(
      "Serwer…",
    );
  });

  it("panel administratora", () => {
    expect(komunikatAdmina(blad(404))).toContain("Tego konta już nie ma");
    expect(komunikatAdmina(blad(409))).toContain("kontem administratora");
    expect(komunikatAdmina(blad(403))).toContain("Brak uprawnień administratora");
    expect(komunikatAdmina(blad(400, "Niepoprawne zapytanie"))).toBe("Niepoprawne zapytanie");
  });
});

describe("kontoZFormularza (identyfikator konta w adresie API administratora)", () => {
  const z = (w: string) => {
    const d = new FormData();
    d.set("uzytkownik", w);
    return kontoZFormularza(d);
  };
  it("przyjmuje UUID", () => {
    expect(z("a0000000-0000-4000-8000-000000000001")).toBe("a0000000-0000-4000-8000-000000000001");
  });
  it.each([
    "",
    "../admin/audit",
    "a0000000-0000-4000-8000-000000000001/role",
    "a0000000-0000-4000-8000-000000000001?x=1",
    "a0000000-0000-4000-8000-00000000000",
    "konto-0001",
  ])("odrzuca %j", (w) => {
    expect(z(w)).toBeNull();
  });
  it("odrzuca brak pola i plik", () => {
    expect(kontoZFormularza(new FormData())).toBeNull();
    const d = new FormData();
    d.set("uzytkownik", new Blob(["x"]));
    expect(kontoZFormularza(d)).toBeNull();
  });
});
