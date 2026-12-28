import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

// Formularze widoku „Alerty” (E13, rozmowa 08): akcje serwera są atrapami (sesja, Better Auth
// i API działają tylko w Next.js); sprawdzamy pola zależne od rodzaju reguły i przebieg
// subskrypcji Web Push w przeglądarce.
const dodajPush = vi.fn();
vi.mock("@/app/alerty/akcje", () => ({
  dodajPush: (...a: unknown[]) => dodajPush(...a),
  dodajRegule: vi.fn(),
  kodTelegramu: vi.fn(),
}));

const { PolaReguly, WlaczPush, KodTelegramu } = await import("@/components/AlertyPanelFormularze");

const AKTYWA = [
  { symbol: "BTC", nazwa: "Bitcoin" },
  { symbol: "USDT", nazwa: "Tether" },
];
const KLUCZ = Buffer.from(new Uint8Array(65).fill(4)).toString("base64url");

afterEach(() => {
  vi.unstubAllGlobals();
  dodajPush.mockReset();
});

describe("PolaReguly", () => {
  it("pola zależą od rodzaju alertu", () => {
    render(<PolaReguly aktywa={AKTYWA} />);
    const typ = screen.getByLabelText("Rodzaj alertu") as HTMLSelectElement;
    expect(typ.value).toBe("price");
    expect(screen.getByLabelText("Próg ceny (USDT)")).toBeTruthy();
    expect(screen.getByLabelText("Kiedy")).toBeTruthy();

    fireEvent.change(typ, { target: { value: "regime" } });
    expect(screen.queryByLabelText("Próg ceny (USDT)")).toBeNull();
    const rezim = screen.getByLabelText("Stan rynku") as HTMLSelectElement;
    expect([...rezim.options].map((o) => o.text)).toContain("zmiana na „skrajne wahania”");

    fireEvent.change(typ, { target: { value: "depeg" } });
    expect(screen.getByLabelText("Odejście od 1 USD (%)")).toBeTruthy();

    fireEvent.change(typ, { target: { value: "disagreement" } });
    expect((screen.getByLabelText(/Próg niezgody/) as HTMLInputElement).value).toBe("0,3");

    fireEvent.change(typ, { target: { value: "flip" } });
    expect(screen.queryByLabelText("Stan rynku")).toBeNull();
    expect(screen.getByLabelText("Przerwa po alercie")).toBeTruthy();
  });

  it("„wszystkie obserwowane” tylko przy newsach", () => {
    render(<PolaReguly aktywa={AKTYWA} />);
    const aktywa = () =>
      [...(screen.getByLabelText("Aktywo") as HTMLSelectElement).options].map((o) => o.value);
    expect(aktywa()).toEqual(["BTC", "USDT"]);
    fireEvent.change(screen.getByLabelText("Rodzaj alertu"), { target: { value: "news" } });
    expect(aktywa()).toEqual(["", "BTC", "USDT"]);
    expect(screen.getByLabelText("Najmniejsza waga newsa")).toBeTruthy();
  });

  it("wsparcie i opór oraz Indeks Gotowości są niedostępne (czeka na dane)", () => {
    render(<PolaReguly aktywa={AKTYWA} />);
    const opcje = [...(screen.getByLabelText("Rodzaj alertu") as HTMLSelectElement).options];
    const wylaczone = opcje.filter((o) => o.disabled).map((o) => o.value);
    expect(wylaczone.sort()).toEqual(["index", "level"]);
    for (const o of opcje.filter((x) => x.disabled)) expect(o.text).toContain("czeka na dane");
  });
});

describe("WlaczPush", () => {
  it("bez klucza z API: powód zamiast przycisku", () => {
    render(<WlaczPush klucz={null} powod="Powiadomienia w przeglądarce są wyłączone." />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("Powiadomienia w przeglądarce są wyłączone.")).toBeTruthy();
  });

  it("przeglądarka bez Push API: komunikat, bez zapisu kanału", async () => {
    render(<WlaczPush klucz={KLUCZ} powod={null} />);
    const przycisk = screen.getByRole("button", { name: "Włącz powiadomienia w tej przeglądarce" });
    await waitFor(() => expect((przycisk as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(przycisk);
    expect((await screen.findByRole("alert")).textContent).toContain("nie obsługuje");
    expect(dodajPush).not.toHaveBeenCalled();
  });

  it("zgoda i subskrypcja: adres subskrypcji trafia do akcji serwera", async () => {
    const subscribe = vi.fn(async () => ({ endpoint: "https://fcm.googleapis.com/fcm/send/x" }));
    const rejestracja = {
      pushManager: { getSubscription: vi.fn(async () => null), subscribe },
    };
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", { requestPermission: vi.fn(async () => "granted") });
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { getRegistration: vi.fn(async () => rejestracja) },
    });
    dodajPush.mockResolvedValue({
      rodzaj: "ok",
      tekst: "Powiadomienia w tej przeglądarce włączone.",
    });
    try {
      render(<WlaczPush klucz={KLUCZ} powod={null} />);
      const przycisk = screen.getByRole("button");
      await waitFor(() => expect((przycisk as HTMLButtonElement).disabled).toBe(false));
      fireEvent.click(przycisk);
      expect((await screen.findByRole("status")).textContent).toContain("włączone");
      expect(dodajPush).toHaveBeenCalledWith("https://fcm.googleapis.com/fcm/send/x");
      const opcje = (subscribe.mock.calls[0] as unknown as [PushSubscriptionOptionsInit])[0];
      expect(opcje.userVisibleOnly).toBe(true);
      expect((opcje.applicationServerKey as Uint8Array).length).toBe(65);
    } finally {
      Reflect.deleteProperty(navigator, "serviceWorker");
    }
  });

  it("odmowa zgody w przeglądarce: komunikat, bez subskrypcji", async () => {
    const subscribe = vi.fn();
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", { requestPermission: vi.fn(async () => "denied") });
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: {
        getRegistration: vi.fn(async () => ({
          pushManager: { getSubscription: vi.fn(), subscribe },
        })),
      },
    });
    try {
      render(<WlaczPush klucz={KLUCZ} powod={null} />);
      const przycisk = screen.getByRole("button");
      await waitFor(() => expect((przycisk as HTMLButtonElement).disabled).toBe(false));
      fireEvent.click(przycisk);
      expect((await screen.findByRole("alert")).textContent).toContain("nie zezwoliła");
      expect(subscribe).not.toHaveBeenCalled();
      expect(dodajPush).not.toHaveBeenCalled();
    } finally {
      Reflect.deleteProperty(navigator, "serviceWorker");
    }
  });
});

describe("KodTelegramu", () => {
  it("przed kliknięciem tylko przycisk, bez kodu", () => {
    render(<KodTelegramu />);
    const f = screen.getByTestId("kod-telegramu");
    expect(within(f).getByRole("button", { name: "Pokaż kod powiązania" })).toBeTruthy();
    expect(within(f).queryByTestId("kod")).toBeNull();
  });
});
