/** Formatowanie liczb i czasu po polsku (design-system.md, „Liczby i jednostki”).
 *
 * Zaokrąglanie działa na zapisie dziesiętnym, nie na liczbach binarnych: dla liczb z API
 * (`number`) bierzemy dokładne rozwinięcie dziesiętne wartości i zaokrąglamy do parzystej,
 * czyli tak samo jak formatowanie w Pythonie (`f"{x:.2f}"` w `fusion/_impl/messages.py`).
 * Dzięki temu „52%” w komunikacie z API i „52%” policzone w panelu to zawsze ta sama liczba
 * (test zgodności: `lib/format.test.ts` z wektorami z `scripts/web_format_vectors.py`). */

const MINUS = "−";
const NBSP = " ";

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

function grupuj(calosc: string): string {
  return calosc.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
}

function poPolsku(zapis: string, grupy: boolean): string {
  const ujemna = zapis.startsWith("-");
  const [calosc = "0", ulamek] = zapis.replace("-", "").split(".");
  const lewa = grupy ? grupuj(calosc) : calosc;
  return (ujemna ? MINUS : "") + (ulamek === undefined ? lewa : `${lewa},${ulamek}`);
}

/** Liczba po polsku, jak `number()` w Pythonie: przecinek, minus U+2212, bez „−0”. */
export function liczba(x: number, digits: number, grupy = false): string {
  return poPolsku(zaokraglijZapis(dokladnyZapis(x), digits), grupy);
}

/** Ułamek jako procent, jak `percent()` w Pythonie: 0,0321 → „3,2%”. */
export function procent(x: number, digits = 1): string {
  return `${liczba(100 * x, digits)}%`;
}

/** Szansa wzrostu: procent bez miejsc po przecinku (karta oceny). */
export function szansa(p: number): string {
  return procent(p, 0);
}

function miejscaCeny(zapis: string): number {
  const wartosc = Math.abs(Number(zapis));
  if (wartosc >= 1) return 2;
  if (wartosc >= 0.01) return 4;
  return 6;
}

/** Cena z API (zapis dziesiętny jako napis): „96 432,10”; poniżej 1 więcej miejsc. */
export function cena(zapis: string): string {
  return poPolsku(zaokraglijZapis(zapis, miejscaCeny(zapis)), true);
}

export function cenaZLiczby(x: number): string {
  return cena(dokladnyZapis(x));
}

const SKALE: [number, string][] = [
  [1e9, "mld"],
  [1e6, "mln"],
  [1e3, "tys."],
];

/** Wolumen w skrócie: „1,2 mln”, „512,3 tys.”, poniżej tysiąca bez skrótu. */
export function wolumen(zapis: string): string {
  const wartosc = Number(zapis);
  for (const [prog, nazwa] of SKALE) {
    if (wartosc >= prog) return `${liczba(wartosc / prog, 1)}${NBSP}${nazwa}`;
  }
  return poPolsku(zaokraglijZapis(zapis, 0), true);
}

export type Kierunek = "wzrost" | "spadek" | "neutralny";
export type Zmiana = { kierunek: Kierunek; tekst: string; czytnik: string };
const ZNAK: Record<Kierunek, string> = { wzrost: "▲", spadek: "▼", neutralny: "■" };

/** Zmiana procentowa: kierunek po zaokrągleniu (−0,004% to „bez zmiany”, nie spadek). */
export function zmiana(x: number, digits = 2): Zmiana {
  const zapis = zaokraglijZapis(dokladnyZapis(100 * x), digits);
  const modul = poPolsku(zapis.replace("-", ""), true);
  const zero = Number(zapis) === 0;
  const kierunek: Kierunek = zero ? "neutralny" : zapis.startsWith("-") ? "spadek" : "wzrost";
  const prefiks = zero ? "±" : kierunek === "spadek" ? MINUS : "+";
  const slowo = zero ? "bez zmiany" : `${kierunek} o ${modul} procent`;
  return { kierunek, tekst: `${ZNAK[kierunek]} ${prefiks}${modul}%`, czytnik: slowo };
}

function dwie(n: number): string {
  return n.toString().padStart(2, "0");
}

/** Czas zawsze w UTC z podaną strefą: „05.12.2026, 11:00 UTC”. */
export function czasUTC(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "czas nieznany";
  return `${dataUTC(iso)}, ${dwie(d.getUTCHours())}:${dwie(d.getUTCMinutes())} UTC`;
}

export function dataUTC(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "data nieznana";
  return `${dwie(d.getUTCDate())}.${dwie(d.getUTCMonth() + 1)}.${d.getUTCFullYear()}`;
}

/** Koniec świecy o początku `iso` (API podaje czas otwarcia świecy): świeca 15:00 trwa
 * 15:00–16:00, więc dane są „do 16:00” (audyt E12b, nr 13: czas otwarcia obok czasu oceny
 * 16:00 wyglądał na niezgodność). */
export function koniecSwiecy(iso: string, godzin = 1): string {
  const t = new Date(iso).getTime();
  return Number.isNaN(t) ? iso : new Date(t + godzin * 3_600_000).toISOString();
}

export function godzinaUTC(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "czas nieznany";
  return `${dwie(d.getUTCHours())}:${dwie(d.getUTCMinutes())} UTC`;
}

/** Czas trwania w godzinach słownie: 30 → „1 d 6 h”. */
export function czasTrwania(godziny: number): string {
  const dni = Math.floor(godziny / 24);
  const h = godziny % 24;
  if (dni === 0) return `${h} h`;
  return h === 0 ? `${dni} d` : `${dni} d ${h} h`;
}
