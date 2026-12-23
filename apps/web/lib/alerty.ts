/**
 * Widok „Alerty” (E13, rozmowa 08 ścieżki produktu): logika bez wywołań API, z testami
 * w `lib/alerty.test.ts`. Typy i pola reguł jak w API (`goatcash/alerts/_impl/rules.py`,
 * `parse_condition`); panel sprawdza formularz przed wysłaniem, a API i tak waliduje warunek
 * (jedno źródło prawdy dla API i workera). Alert to fakt („cena przekroczyła próg”), nie
 * rekomendacja: teksty tutaj nie mówią, co zrobić.
 */
import type { Blad } from "@/lib/api";
import { rezim } from "@/lib/etykiety";
import { cenaZLiczby, liczba } from "@/lib/format";
import { KONTO_ZABLOKOWANE } from "@/lib/profil";
import type {
  AlertRule,
  AlertSettings,
  ChannelKind,
  NotificationChannel,
  RuleInput,
} from "@/lib/typy";

/** Typy reguł z `RULE_TYPES` w API. `level` i `index` czekają na dane (agent poziomów
 * i Indeks Gotowości nie mają jeszcze wyników zapisywanych dla alertów), więc panel pokazuje
 * je jako niedostępne. */
export type TypReguly =
  | "price"
  | "level"
  | "regime"
  | "flip"
  | "index"
  | "disagreement"
  | "anomaly"
  | "news"
  | "depeg";

export const TYPY_REGUL: readonly {
  typ: TypReguly;
  nazwa: string;
  opis: string;
  dostepny: boolean;
}[] = [
  { typ: "price", nazwa: "Cena", opis: "cena przekracza próg w górę albo w dół", dostepny: true },
  {
    typ: "regime",
    nazwa: "Stan rynku",
    opis: "zmienia się stan rynku (dowolny albo wybrany)",
    dostepny: true,
  },
  {
    typ: "flip",
    nazwa: "Odwrócenie oceny",
    opis: "ocena zmienia kierunek ze wzrostu na spadek albo odwrotnie",
    dostepny: true,
  },
  {
    typ: "disagreement",
    nazwa: "Niezgoda modeli",
    opis: "modele oceniające aktywo różnią się bardziej niż próg",
    dostepny: true,
  },
  {
    typ: "anomaly",
    nazwa: "Anomalia",
    opis: "dane są niedostępne albo słabej jakości, albo na rynku jest panika",
    dostepny: true,
  },
  {
    typ: "news",
    nazwa: "Ważny news",
    opis: "pojawia się ważna wiadomość o aktywie",
    dostepny: true,
  },
  {
    typ: "depeg",
    nazwa: "Odejście od 1 USD",
    opis: "cena stablecoina odchodzi od 1 USD bardziej niż próg",
    dostepny: true,
  },
  {
    typ: "level",
    nazwa: "Wsparcie i opór",
    opis: "cena przebija wsparcie albo opór (czeka na dane)",
    dostepny: false,
  },
  {
    typ: "index",
    nazwa: "Indeks Gotowości",
    opis: "Indeks Gotowości przekracza próg (czeka na dane)",
    dostepny: false,
  },
];

/** Stany rynku z `REGIMES` w API (`agents` Regime), nazwy jak w reszcie panelu. */
export const REZIMY = ["trend_up", "trend_down", "range", "high_volatility", "crisis"] as const;

/** Okres wyciszenia po alercie (sekundy; API: 60 s – 7 dni). */
export const WYCISZENIA: readonly { s: number; nazwa: string }[] = [
  { s: 900, nazwa: "15 minut" },
  { s: 3600, nazwa: "1 godzina" },
  { s: 4 * 3600, nazwa: "4 godziny" },
  { s: 24 * 3600, nazwa: "1 dzień" },
  { s: 7 * 24 * 3600, nazwa: "7 dni" },
];
export const WYCISZENIE_DOMYSLNE = 3600;

/** Pola formularza reguły (wartości z `FormData`; brak pola = `null`). */
export type PolaReguly = {
  typ: string | null;
  aktywo: string | null;
  kierunek: string | null;
  prog: string | null;
  rezim: string | null;
  niezgoda: string | null;
  waga: string | null;
  odchylenie: string | null;
  wyciszenie: string | null;
};

type Odczyt = { ok: true; body: RuleInput } | { ok: false; blad: string };

/** Liczba z pola formularza: przecinek albo kropka dziesiętna, spacje jako separator tysięcy. */
export function liczbaZPola(w: string | null): number | null {
  if (w === null) return null;
  const t = w
    .trim()
    .replace(/[\s\u00a0]/g, "")
    .replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(t)) return null;
  const x = Number(t);
  return Number.isFinite(x) ? x : null;
}

const SYMBOL = /^[A-Z0-9]{1,15}$/;

/** Reguła z formularza w kształcie zapytania API albo opis błędu po polsku. `symbole`:
 * aktywa obsługiwane przez platformę (lista z API), żeby literówka nie dała 422 z API. */
export function regulaZFormularza(p: PolaReguly, symbole: ReadonlySet<string>): Odczyt {
  const typ = TYPY_REGUL.find((t) => t.typ === p.typ);
  if (!typ) return { ok: false, blad: "Wybierz rodzaj alertu." };
  if (!typ.dostepny) return { ok: false, blad: `${typ.nazwa}: ten rodzaj alertu czeka na dane.` };
  const aktywo = (p.aktywo ?? "").trim().toUpperCase();
  if (aktywo === "") {
    if (typ.typ !== "news")
      return { ok: false, blad: "Wybierz aktywo (bez aktywa tylko alert o newsach)." };
  } else if (!SYMBOL.test(aktywo) || !symbole.has(aktywo)) {
    return { ok: false, blad: "Nieznane aktywo; wybierz je z listy." };
  }
  const wyciszenie = Number(p.wyciszenie ?? WYCISZENIE_DOMYSLNE);
  if (!WYCISZENIA.some((w) => w.s === wyciszenie))
    return { ok: false, blad: "Wybierz okres wyciszenia z listy." };
  const warunek = warunekZFormularza(typ.typ, p);
  if ("blad" in warunek) return { ok: false, blad: warunek.blad };
  return {
    ok: true,
    body: {
      asset: aktywo === "" ? null : aktywo,
      condition: warunek.warunek,
      cooldown_s: wyciszenie,
      active: true,
    },
  };
}

function warunekZFormularza(
  typ: TypReguly,
  p: PolaReguly,
): { warunek: Record<string, unknown> } | { blad: string } {
  switch (typ) {
    case "price": {
      if (p.kierunek !== "above" && p.kierunek !== "below")
        return { blad: "Wybierz kierunek: powyżej albo poniżej progu." };
      const prog = liczbaZPola(p.prog);
      if (prog === null || prog <= 0 || prog > 1e12)
        return { blad: "Próg ceny: liczba większa od zera (np. 100000 albo 0,52)." };
      return { warunek: { type: "price", op: p.kierunek, value: prog } };
    }
    case "regime": {
      const r = p.rezim ?? "";
      if (r === "") return { warunek: { type: "regime" } };
      if (!(REZIMY as readonly string[]).includes(r)) return { blad: "Nieznany stan rynku." };
      return { warunek: { type: "regime", to: r } };
    }
    case "disagreement": {
      const v = liczbaZPola(p.niezgoda);
      if (v === null || v < 0.01 || v > 1)
        return { blad: "Próg niezgody: liczba od 0,01 do 1 (np. 0,3)." };
      return { warunek: { type: "disagreement", value: v } };
    }
    case "news": {
      const w = Number(p.waga ?? "3");
      if (!Number.isInteger(w) || w < 1 || w > 5)
        return { blad: "Najmniejsza waga newsa: od 1 do 5." };
      return { warunek: { type: "news", min_importance: w } };
    }
    case "depeg": {
      const v = liczbaZPola(p.odchylenie);
      if (v === null || v < 0.1 || v > 50)
        return { blad: "Odejście od 1 USD: od 0,1% do 50% (np. 1)." };
      // API: ułamek (0,01 = 1%); zaokrąglenie usuwa błąd dzielenia (1,1 / 100)
      return { warunek: { type: "depeg", value: Math.round(v * 1000) / 100000 } };
    }
    case "flip":
    case "anomaly":
      return { warunek: { type: typ } };
    default:
      return { blad: "Ten rodzaj alertu czeka na dane." };
  }
}

const liczbaPola = (c: Record<string, unknown>, k: string): number | null =>
  typeof c[k] === "number" && Number.isFinite(c[k]) ? (c[k] as number) : null;

/** Opis reguły po polsku w słowach panelu (nazwy stanów rynku jak na stronach aktywów;
 * `description` z API ma surowe kody stanów). */
export function opisReguly(r: Pick<AlertRule, "asset" | "condition">): string {
  const a = r.asset ?? "obserwowane aktywa";
  const c = r.condition;
  const v = liczbaPola(c, "value");
  switch (c.type) {
    case "price":
      return `${a}: cena ${c.op === "below" ? "poniżej" : "powyżej"} ${v === null ? "—" : cenaZLiczby(v)}`;
    case "level":
      return `${a}: cena przebija ${c.which === "resistance" ? "opór" : "wsparcie"}`;
    case "regime":
      return typeof c.to === "string"
        ? `${a}: stan rynku zmienia się na „${rezim(c.to)}”`
        : `${a}: zmiana stanu rynku`;
    case "flip":
      return `${a}: ocena zmienia kierunek`;
    case "index":
      return `${a}: Indeks Gotowości ${c.op === "below" ? "poniżej" : "powyżej"} ${v === null ? "—" : liczba(v, 0)}`;
    case "disagreement":
      return `${a}: niezgoda modeli powyżej ${v === null ? "—" : liczba(v, 2)}`;
    case "anomaly":
      return `${a}: anomalia danych albo rynku`;
    case "news": {
      const w = liczbaPola(c, "min_importance") ?? 3;
      return `${a}: ważny news (waga co najmniej ${w} z 5)`;
    }
    case "depeg":
      return `${a}: odejście od 1 USD o więcej niż ${v === null ? "—" : liczba(100 * v, 2)}%`;
    default:
      return `${a}: reguła ${String(c.type)}`;
  }
}

/** Wyciszenie po alercie słowami („1 godzina”; nietypowe wartości z API w minutach). */
export function opisWyciszenia(s: number): string {
  const znana = WYCISZENIA.find((w) => w.s === s);
  if (znana) return znana.nazwa;
  return `${liczba(s / 60, 0)} min`;
}

export const NAZWY_KANALOW: Readonly<Record<ChannelKind, string>> = {
  email: "E-mail",
  telegram: "Telegram",
  web_push: "Powiadomienia w przeglądarce",
};

/** Stan kanału w jednym zdaniu (włączony, niepotwierdzony, wyłączony z powodem). */
export function stanKanalu(
  k: Pick<NotificationChannel, "kind" | "verified" | "disabled" | "disabled_reason">,
): string {
  if (k.disabled) {
    if (k.disabled_reason === "wypisany")
      return k.kind === "telegram"
        ? "Wyłączony: wypisanie komendą /stop w Telegramie."
        : "Wyłączony: wypisanie linkiem z wiadomości.";
    return k.disabled_reason ? `Wyłączony: ${k.disabled_reason}.` : "Wyłączony.";
  }
  if (!k.verified)
    return "Włączony, adres niepotwierdzony: wiadomości wyjdą po potwierdzeniu adresu konta.";
  return "Włączony.";
}

/** Ustawienia powiadomień z formularza; ciche godziny obie albo żadna (jak API). */
export type PolaUstawien = {
  strefa: string | null;
  ciszaOd: string | null;
  ciszaDo: string | null;
  limit: string | null;
  podsumowanie: string | null;
  godzinaPodsumowania: string | null;
};

const godzina = (w: string | null): number | null => {
  if (w === null || !/^\d{1,2}$/.test(w)) return null;
  const g = Number(w);
  return g >= 0 && g <= 23 ? g : null;
};

export function ustawieniaZFormularza(
  p: PolaUstawien,
  strefy: ReadonlySet<string>,
): { ok: true; body: AlertSettings } | { ok: false; blad: string } {
  if (!p.strefa || !strefy.has(p.strefa)) return { ok: false, blad: "Nieznana strefa czasowa." };
  const brakOd = (p.ciszaOd ?? "") === "";
  const brakDo = (p.ciszaDo ?? "") === "";
  if (brakOd !== brakDo)
    return { ok: false, blad: "Ciche godziny: wybierz obie godziny (od i do) albo żadnej." };
  const od = brakOd ? null : godzina(p.ciszaOd);
  const do_ = brakDo ? null : godzina(p.ciszaDo);
  if ((!brakOd && od === null) || (!brakDo && do_ === null))
    return { ok: false, blad: "Ciche godziny: pełne godziny od 0 do 23." };
  if (od !== null && od === do_)
    return { ok: false, blad: "Ciche godziny: początek i koniec muszą się różnić." };
  const limit = liczbaZPola(p.limit);
  if (limit === null || !Number.isInteger(limit) || limit < 1 || limit > 60)
    return { ok: false, blad: "Limit: od 1 do 60 alertów na godzinę." };
  const g = godzina(p.godzinaPodsumowania ?? "7");
  if (g === null) return { ok: false, blad: "Godzina podsumowania: od 0 do 23." };
  return {
    ok: true,
    body: {
      timezone: p.strefa,
      quiet_from: od,
      quiet_to: do_,
      hourly_limit: limit,
      digest: p.podsumowanie === "tak",
      digest_hour: g,
    },
  };
}

const dwie = (g: number) => `${String(g).padStart(2, "0")}:00`;

/** Ciche godziny słowami: „22:00–07:00” albo „wyłączone”. */
export function opisCiszy(od: number | null | undefined, do_: number | null | undefined): string {
  if (od == null || do_ == null) return "wyłączone";
  return `${dwie(od)}–${dwie(do_)}`;
}

export const GODZINY = Array.from({ length: 24 }, (_, g) => ({ g, nazwa: dwie(g) }));

/** Odnośnik z alertu tylko w obrębie panelu (ścieżka od „/”, bez „//” i schematu); alerty
 * prowadzące do tego widoku nie dostają odnośnika. */
export function odnosnikAlertu(link: string | null | undefined): string | null {
  if (!link?.startsWith("/") || link.startsWith("//") || link.includes("\\")) return null;
  if (link === "/alerty" || link.startsWith("/alerty?") || link.startsWith("/alerty/")) return null;
  return link;
}

/** Kursor strony skrzynki z adresu (`?przed=`): dodatnia liczba całkowita albo brak. */
export function kursorSkrzynki(w: string | undefined): number | undefined {
  if (!w || !/^\d{1,18}$/.test(w)) return undefined;
  const n = Number(w);
  return Number.isSafeInteger(n) && n > 0 ? n : undefined;
}

/** Token wypisania z adresu: znaki base64url i kropka, długość jak w API (1–200). */
export function tokenWypisania(w: string | undefined): string | null {
  if (!w || w.length > 200 || !/^[A-Za-z0-9_.-]+$/.test(w)) return null;
  return w;
}

/** `applicationServerKey` z klucza base64url z API (punkt P-256 bez kompresji, 65 bajtów). */
export function kluczAplikacji(b64: string): Uint8Array<ArrayBuffer> | null {
  if (!/^[A-Za-z0-9_-]+$/.test(b64)) return null;
  const zwykly = b64.replace(/-/g, "+").replace(/_/g, "/");
  let bin: string;
  try {
    bin = atob(zwykly + "=".repeat((4 - (zwykly.length % 4)) % 4));
  } catch {
    return null;
  }
  const out = new Uint8Array(new ArrayBuffer(bin.length));
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.length === 65 && out[0] === 4 ? out : null;
}

/** Adres subskrypcji Web Push do zapisania w API: tylko HTTPS (API dodatkowo sprawdza znane
 * usługi push), najwyżej 1024 znaki. */
export function adresPush(w: unknown): string | null {
  if (typeof w !== "string" || w.length > 1024) return null;
  try {
    const u = new URL(w);
    return u.protocol === "https:" ? w : null;
  } catch {
    return null;
  }
}

/** Liczba nieprzeczytanych na stronie skrzynki słowami. */
export function nieprzeczytane(n: number): string {
  if (n === 0) return "Wszystkie alerty na tej stronie są przeczytane.";
  if (n === 1) return "1 nieprzeczytany alert na tej stronie.";
  const d = n % 10;
  const s = n % 100;
  const forma =
    d >= 2 && d <= 4 && (s < 12 || s > 14) ? "nieprzeczytane alerty" : "nieprzeczytanych alertów";
  return `${n} ${forma} na tej stronie.`;
}

/** Komunikat błędu API alertów po polsku (przy formularzu; bez danych innych kont). */
export function komunikatAlertow(b: Blad): string {
  if (b.status === 0) return b.detail ?? b.title;
  if (b.status === 401) return "Sesja wygasła; po ponownym zalogowaniu zmiana będzie możliwa.";
  if (b.status === 403) return KONTO_ZABLOKOWANE;
  if (b.status === 404)
    return "Tego elementu już nie ma (usunięty w międzyczasie); lista została odświeżona.";
  if (b.status === 409) return b.detail ?? "Osiągnięty limit na koncie.";
  if (b.status === 422 && b.detail) return `Niepoprawne dane: ${b.detail}`;
  if (b.status === 429) return b.detail ?? "Za dużo zmian w krótkim czasie.";
  if (b.status === 503)
    return "Alerty są chwilowo niedostępne; ponowna próba jest możliwa później.";
  return "Zmiana się nie udała (błąd serwera); ponowna próba jest możliwa od razu.";
}

/** Komunikat błędu wypisania z e-maili (strona bez logowania). */
export function komunikatWypisania(b: Blad): string {
  if (b.status === 400 || b.status === 403 || b.status === 422)
    return "Ten link wypisania jest nieważny. Kanał e-mail można też wyłączyć po zalogowaniu, w zakładce Alerty.";
  if (b.status === 404) return "Tego kanału e-mail już nie ma; alerty nie są na niego wysyłane.";
  if (b.status === 503)
    return "Wypisanie jest chwilowo niedostępne; ponowna próba jest możliwa później.";
  return komunikatAlertow(b);
}
