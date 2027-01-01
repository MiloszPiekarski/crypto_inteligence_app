// Osobny plik, bo lib/napisy.ts trafia do paczki każdej strony (budżet JS G12p3); nazwy
// strategii są potrzebne tylko w Laboratorium (generator, wyniki, stół, konto papierowe).

/** Nazwa strategii z typu podanego przez API: tylko własne klucze słownika (nie `toString`
 * z prototypu); nieznany typ zostaje nazwą techniczną (uwaga N1 recenzji E12-en-laboratorium). */
export function nazwaStrategiiN(nazwy: Readonly<Record<string, string>>, typ: string): string {
  return Object.hasOwn(nazwy, typ) ? (nazwy[typ] as string) : typ;
}
