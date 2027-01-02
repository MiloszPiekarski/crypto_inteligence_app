/** Formatowanie liczb i czasu po polsku (design-system.md, „Liczby i jednostki”), a przy
 * `jezyk = "en"` po angielsku (E12, EN część 6): kropka dziesiętna, przecinek tysięcy, daty
 * „8 Dec 2026” i zegar 24-godzinny (decyzja w docs/produkt/stan/07.md). Język jest ostatnim
 * parametrem z domyślnym „pl”, więc wywołania bez niego (inne rozmowy) wyglądają jak dotąd.
 *
 * Zaokrąglanie działa na zapisie dziesiętnym, nie na liczbach binarnych: dla liczb z API
 * (`number`) bierzemy dokładne rozwinięcie dziesiętne wartości i zaokrąglamy do parzystej,
 * czyli tak samo jak formatowanie w Pythonie (`f"{x:.2f}"` w `fusion/_impl/messages.py`).
 * Dzięki temu „52%” w komunikacie z API i „52%” policzone w panelu to zawsze ta sama liczba
 * (test zgodności: `lib/format.test.ts` z wektorami z `scripts/web_format_vectors.py`). */

const MINUS = "−";
/** NaN albo nieskończoność (np. dzielenie przez 0): tekst zamiast błędu całej strony
 * (drugi audyt E12b, U8); liczby nie pokazujemy. */
export const BRAK_LICZBY = "brak danych";
const NBSP = " ";

/** Język formatu: ten sam kod co język interfejsu (`lib/jezyk.ts`). */
export type JezykFormatu = "pl" | "en";
/** Język bez podania (`undefined`) = polski: wszystkie warunki sprawdzają tylko `"en"`. */
const brak = (j?: JezykFormatu) => (j === "en" ? "no data" : BRAK_LICZBY);
const bezCzasu = (j?: JezykFormatu) => (j === "en" ? "unknown time" : "czas nieznany");
const MIESIACE_EN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");

/** Zaokrąglenie zapisu dziesiętnego (np. "-12.3450") do `digits` miejsc, połówki do parzystej. */
export function zaokraglijZapis(zapis: string, digits: number): string {
  const ujemna = zapis.startsWith("-");
  const [calosc = "0", ulamek = ""] = zapis.replace(/^[-+]/, "").split(".");
  const cyfry = (calosc + ulamek.padEnd(digits, "0").slice(0, digits)).replace(/^0+(?=\d)/, "");
  const reszta = ulamek.slice(digits);
  let n = BigInt(cyfry === "" ? "0" : cyfry);
  if (reszta !== "") {
    const pierwsza = reszta.charCodeAt(0) - 48;
    const dalej = /[1-9]/.test(reszta.slice(1));
    if (pierwsza > 5 || (pierwsza === 5 && (dalej || n % 2n === 1n))) n += 1n;
  }
  const tekst = n.toString().padStart(digits + 1, "0");
  const wynik =
    digits === 0 ? tekst : `${tekst.slice(0, tekst.length - digits)}.${tekst.slice(-digits)}`;
  return ujemna && n !== 0n ? `-${wynik}` : wynik;
}

/** Dokładny zapis dziesiętny liczby binarnej (jak `Decimal(x)` w Pythonie). */
function dokladnyZapis(x: number): string {
  if (!Number.isFinite(x)) throw new RangeError("liczba nieskończona albo NaN");
  if (Math.abs(x) >= 1e21) throw new RangeError("liczba poza zakresem formatowania");
  return x.toFixed(100);
}

/** Zapis dziesiętny po polsku (przecinek, grupy spacją) albo po angielsku
 * (kropka, grupy przecinkiem); minus U+2212 w obu. */
function poLudzku(zapis: string, grupy: boolean, j?: JezykFormatu): string {
  const en = j === "en";
  const ujemna = zapis.startsWith("-");
  const [calosc = "0", ulamek] = zapis.replace("-", "").split(".");
  const lewa = grupy ? calosc.replace(/\B(?=(\d{3})+(?!\d))/g, en ? "," : NBSP) : calosc;
  return (ujemna ? MINUS : "") + (ulamek === undefined ? lewa : lewa + (en ? "." : ",") + ulamek);
}

/** Liczba po polsku, jak `number()` w Pythonie: przecinek, minus U+2212, bez „−0”. */
export function liczba(x: number, digits: number, grupy = false, j?: JezykFormatu): string {
  if (!Number.isFinite(x)) return brak(j);
  return poLudzku(zaokraglijZapis(dokladnyZapis(x), digits), grupy, j);
}

/** Ułamek jako procent, jak `percent()` w Pythonie: 0,0321 → „3,2%”. */
export function procent(x: number, digits = 1, j?: JezykFormatu): string {
  if (!Number.isFinite(x)) return brak(j);
  return `${liczba(100 * x, digits, false, j)}%`;
}

/** Szansa wzrostu: procent bez miejsc po przecinku (karta oceny). */
export function szansa(p: number, j?: JezykFormatu): string {
  return procent(p, 0, j);
}

function miejscaCeny(zapis: string): number {
  const wartosc = Math.abs(Number(zapis));
  if (wartosc >= 1) return 2;
  if (wartosc >= 0.01) return 4;
  return 6;
}

/** Cena z API (zapis dziesiętny jako napis): „96 432,10”; poniżej 1 więcej miejsc. */
export function cena(zapis: string, j?: JezykFormatu): string {
  return poLudzku(zaokraglijZapis(zapis, miejscaCeny(zapis)), true, j);
}

export function cenaZLiczby(x: number, j?: JezykFormatu): string {
  if (!Number.isFinite(x)) return brak(j);
  return cena(dokladnyZapis(x), j);
}

/** Próg, skrót po polsku, skrót po angielsku. */
const SKALE: [number, string, string][] = [
  [1e9, "mld", "B"],
  [1e6, "mln", "M"],
  [1e3, "tys.", "K"],
  [1, "", ""],
];

/** Wolumen w skrócie: „1,2 mln”, „512,3 tys.”, poniżej tysiąca bez skrótu. Skala po
 * zaokrągleniu: 999 950 to „1,0 mln”, nie „1000,0 tys.” (drugi audyt E12b, U17). */
export function wolumen(zapis: string, j?: JezykFormatu): string {
  const wartosc = Number(zapis);
  const zaokraglona = (k: number): string => {
    const [prog] = SKALE[k] as [number, string, string];
    return prog === 1
      ? zaokraglijZapis(zapis, 0)
      : zaokraglijZapis(dokladnyZapis(wartosc / prog), 1);
  };
  let k = SKALE.findIndex(([prog]) => wartosc >= prog);
  if (k === -1) k = SKALE.length - 1;
  if (k > 0 && Number(zaokraglona(k)) >= 1000) k -= 1;
  const [prog, nazwa, nazwaEn] = SKALE[k] as [number, string, string];
  return prog === 1
    ? poLudzku(zaokraglona(k), true, j)
    : `${poLudzku(zaokraglona(k), false, j)}${NBSP}${j === "en" ? nazwaEn : nazwa}`;
}

export type Kierunek = "wzrost" | "spadek" | "neutralny";
export type Zmiana = { kierunek: Kierunek; tekst: string; czytnik: string };
const ZNAK: Record<Kierunek, string> = { wzrost: "▲", spadek: "▼", neutralny: "■" };

/** Zmiana procentowa: kierunek po zaokrągleniu (−0,004% to „bez zmiany”, nie spadek). */
export function zmiana(x: number, digits = 2, j?: JezykFormatu): Zmiana {
  if (!Number.isFinite(x)) {
    return { kierunek: "neutralny", tekst: brak(j), czytnik: brak(j) };
  }
  const zapis = zaokraglijZapis(dokladnyZapis(100 * x), digits);
  const modul = poLudzku(zapis.replace("-", ""), true, j);
  const zero = Number(zapis) === 0;
  const kierunek: Kierunek = zero ? "neutralny" : zapis.startsWith("-") ? "spadek" : "wzrost";
  const prefiks = zero ? "±" : kierunek === "spadek" ? MINUS : "+";
  const slowo =
    j === "en"
      ? zero
        ? "no change"
        : `${kierunek === "spadek" ? "down" : "up"} ${modul} percent`
      : zero
        ? "bez zmiany"
        : `${kierunek} o ${modul} procent`;
  return { kierunek, tekst: `${ZNAK[kierunek]} ${prefiks}${modul}%`, czytnik: slowo };
}

/** Strefa domyślna: na serwerze bez ciasteczka strefy (pierwsza wizyta) i w testach. */
export const STREFA_DOMYSLNA = "UTC";

type Czesci = {
  dzien: string;
  miesiac: string;
  rok: string;
  godz: string;
  min: string;
  strefa: string;
};

const formaty = new Map<string, Intl.DateTimeFormat>();

/** Części daty w strefie `strefa` (IANA, np. „Europe/Warsaw”); nazwa strefy krótka, po
 * polsku („CET”, „UTC”, „GMT-8”). Zła strefa = UTC (strefa przychodzi z ciasteczka). */
function czesci(d: Date, strefa: string): Czesci {
  let f = formaty.get(strefa);
  if (!f) {
    try {
      f = new Intl.DateTimeFormat("pl-PL", {
        timeZone: strefa,
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
        timeZoneName: "short",
      });
    } catch {
      return czesci(d, STREFA_DOMYSLNA);
    }
    formaty.set(strefa, f);
  }
  const p = Object.fromEntries(f.formatToParts(d).map((x) => [x.type, x.value]));
  return {
    dzien: p.day ?? "",
    miesiac: p.month ?? "",
    rok: p.year ?? "",
    godz: p.hour ?? "",
    min: p.minute ?? "",
    strefa: p.timeZoneName ?? strefa,
  };
}

/** Dzień i miesiąc: „08.12” po polsku, „8 Dec” po angielsku; `rok` dopisuje rok
 * („08.12.2026”, „8 Dec 2026”). */
function dzienMiesiac(c: Czesci, j?: JezykFormatu, rok = false): string {
  return j === "en"
    ? `${+c.dzien} ${MIESIACE_EN[+c.miesiac - 1]}${rok ? ` ${c.rok}` : ""}`
    : `${c.dzien}.${c.miesiac}${rok ? `.${c.rok}` : ""}`;
}

/** Chwila w strefie użytkownika z jej nazwą: „08.12.2026, 13:00 CET” (decyzja właściciela
 * 08.12.2026: czas w strefie przeglądarki, z datą; wcześniej zawsze UTC). */
export function czas(iso: string, strefa: string = STREFA_DOMYSLNA, j?: JezykFormatu): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return bezCzasu(j);
  const c = czesci(d, strefa);
  return `${dzienMiesiac(c, j, true)}, ${c.godz}:${c.min} ${c.strefa}`;
}

/** Data chwili w strefie użytkownika: „08.12.2026”. */
export function data(iso: string, strefa: string = STREFA_DOMYSLNA, j?: JezykFormatu): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return j === "en" ? "unknown date" : "data nieznana";
  return dzienMiesiac(czesci(d, strefa), j, true);
}

/** Dzień w strefie użytkownika jako wartość pola daty: „2026-12-08”. */
export function dzienPola(ms: number, strefa: string = STREFA_DOMYSLNA): string {
  const c = czesci(new Date(ms), strefa);
  return `${c.rok}-${c.miesiac}-${c.dzien}`;
}

/** Chwila, w której w strefie użytkownika zaczyna się dzień „2026-12-08”; `null` = zła data. */
export function poczatekDnia(dzien: string, strefa: string = STREFA_DOMYSLNA): number | null {
  const cel = /^\d{4}-\d{2}-\d{2}$/.test(dzien) ? Date.parse(`${dzien}T00:00:00Z`) : Number.NaN;
  if (Number.isNaN(cel) || new Date(cel).toISOString().slice(0, 10) !== dzien) return null;
  let t = cel;
  for (let i = 0; i < 2; i += 1) {
    const c = czesci(new Date(t), strefa);
    t += cel - Date.parse(`${c.rok}-${c.miesiac}-${c.dzien}T${c.godz}:${c.min}:00Z`);
  }
  return t;
}

/** Dzień danych dziennych (agregat dnia UTC, np. Brier dnia, okres testu): data bez
 * przeliczania strefy, bo dzień jest identyfikatorem danych, nie chwilą. */
export function dzienDanych(iso: string, j?: JezykFormatu): string {
  return data(iso, STREFA_DOMYSLNA, j);
}

/** Koniec świecy o początku `iso` (API podaje czas otwarcia świecy): świeca 15:00 trwa
 * 15:00–16:00, więc dane są „do 16:00” (audyt E12b, nr 13: czas otwarcia obok czasu oceny
 * 16:00 wyglądał na niezgodność). */
export function koniecSwiecy(iso: string, godzin = 1): string {
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? iso : new Date(t + godzin * 3_600_000).toISOString();
}

/** Godzina w strefie użytkownika: „13:00 CET”. */
export function godzina(iso: string, strefa: string = STREFA_DOMYSLNA, j?: JezykFormatu): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return bezCzasu(j);
  const c = czesci(d, strefa);
  return `${c.godz}:${c.min} ${c.strefa}`;
}

/** Krótka etykieta osi czasu wykresu w strefie użytkownika: „08.12 13:00” (nazwa strefy
 * stoi raz, w opisie wykresu, a nie przy każdej etykiecie). */
export function etykietaOsi(
  ms: number,
  strefa: string = STREFA_DOMYSLNA,
  j?: JezykFormatu,
): string {
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return "";
  const c = czesci(d, strefa);
  return `${dzienMiesiac(c, j)} ${c.godz}:${c.min}`;
}

/** Sama nazwa strefy („CET”, „GMT-8”, „UTC”) w chwili `ms` (z czasem letnim: „CEST”). */
export function nazwaStrefy(ms: number, strefa: string = STREFA_DOMYSLNA): string {
  return czesci(new Date(ms), strefa).strefa;
}

/** Czas trwania w godzinach słownie: 30 → „1 d 6 h”. */
export function czasTrwania(godziny: number): string {
  const dni = Math.floor(godziny / 24);
  const h = godziny % 24;
  if (dni === 0) return `${h} h`;
  return h === 0 ? `${dni} d` : `${dni} d ${h} h`;
}
