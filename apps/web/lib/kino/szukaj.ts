/** Podpowiedzi wyszukiwarki w nagłówku sceny (prośba właściciela 08.12.2026: lista
 * propozycji przy pisaniu, wybór prowadzi od razu na stronę aktywa). */
export type AktywoSzukane = { id: string; symbol: string; name: string };

/** Najwięcej podpowiedzi naraz: lista ma się mieścić pod polem także na telefonie. */
export const MAKS_PODPOWIEDZI = 8;

/** Tekst do porównań: małe litery, bez znaków diakrytycznych i odstępów na brzegach. */
export function znormalizuj(tekst: string): string {
  return tekst.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

/** Aktywa pasujące do frazy, od najlepszego dopasowania: symbol albo nazwa równe frazie, symbol od
 * niej się zaczyna, nazwa się od niej zaczyna, któreś słowo nazwy, a na końcu fraza
 * w środku symbolu albo nazwy. W tej samej klasie alfabetycznie po symbolu. Pusta fraza:
 * brak podpowiedzi (lista nie zasłania strony, zanim użytkownik zacznie pisać). */
export function podpowiedzi(
  aktywa: readonly AktywoSzukane[],
  fraza: string,
  maks = MAKS_PODPOWIEDZI,
): AktywoSzukane[] {
  const f = znormalizuj(fraza);
  if (f === "") return [];
  const ocena = (a: AktywoSzukane): number => {
    const s = znormalizuj(a.symbol);
    const n = znormalizuj(a.name);
    if (s === f || n === f) return 0;
    if (s.startsWith(f)) return 1;
    if (n.startsWith(f)) return 2;
    if (n.split(/[\s\-.]+/).some((slowo) => slowo.startsWith(f))) return 3;
    if (s.includes(f) || n.includes(f)) return 4;
    return -1;
  };
  return aktywa
    .map((a) => ({ a, o: ocena(a) }))
    .filter((x) => x.o >= 0)
    .sort((x, y) => x.o - y.o || x.a.symbol.localeCompare(y.a.symbol))
    .slice(0, maks)
    .map((x) => x.a);
}
