/** Stałe formularzy funkcji AI (tak samo jak w API: `ChatQuestion`, `StrategySentence`). */
export const MAKS_PYTANIA = 500;
export const MAKS_ZDANIA = 400;

/** Historia czatu wraca z przeglądarki jako poprzedni stan formularza (`useActionState`), więc
 * jest danymi od klienta (recenzja logowania panelu, F6). Panel tylko ją pokazuje i nigdy nie
 * wysyła do API ani do modelu językowego; mimo to przepuszcza wyłącznie wymiany o kształcie
 * odpowiedzi API, a adresy dowodów tylko jako ścieżki stron aktywów. */
const ADRES_AKTYWA = /^\/aktywa\/[A-Za-z0-9_-]{1,64}$/;
const STATUSY = new Set(["answered", "declined", "unavailable"]);
const MAKS_ODPOWIEDZI = 20_000;
const MAKS_POZYCJI = 50;

const tekst = (x: unknown, maks: number): x is string => typeof x === "string" && x.length <= maks;
const obiekt = (x: unknown): x is Record<string, unknown> =>
  typeof x === "object" && x !== null && !Array.isArray(x);
const lista = (x: unknown, czy: (e: unknown) => boolean): boolean =>
  Array.isArray(x) && x.length <= MAKS_POZYCJI && x.every(czy);

const ID_WYMIANY = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Kształt tokenu pamięci rozmowy z kontraktu `ChatQuestion.context` (base64url.mac,
 * najwyżej 1900 znaków). Token z przeglądarki o innym kształcie nie trafia do API. */
const KONTEKST = /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{43}$/;
export const MAKS_KONTEKSTU = 1900;
export function kontekstPoprawny(k: unknown): k is string {
  return typeof k === "string" && k.length <= MAKS_KONTEKSTU && KONTEKST.test(k);
}

/** Okresy testu, które obsługuje generator strategii (opis pola `period_skipped`
 * w `StrategyDraftAnswer`; kontrakt nie ma na nie enumu, zgodność pilnuje `lib/ai.test.ts`). */
export const OKRESY_GENERATORA = "1, 3 i 6 miesięcy oraz 1, 2 i 3 lata";

/** Zdanie pod podglądem szkicu, gdy opis podał okres spoza listy (rozmowa 05, #496). */
export function opisOkresuPominietego(okres: string): string {
  return `Okres „${okres}” jest spoza listy obsługiwanych (${OKRESY_GENERATORA}); test liczy okres domyślny.`;
}

export function wymianaPoprawna(w: unknown): boolean {
  if (!obiekt(w) || !tekst(w.pytanie, MAKS_PYTANIA) || !obiekt(w.odpowiedz) || !obiekt(w.adresy)) {
    return false;
  }
  // identyfikator wymiany (klucz listy w rozmowie): UUID nadany przez akcję serwera
  if (typeof w.id !== "string" || !ID_WYMIANY.test(w.id)) return false;
  const o = w.odpowiedz;
  const krok = (k: unknown) =>
    obiekt(k) && tekst(k.tool, 64) && tekst(k.label, 500) && typeof k.ok === "boolean";
  const dowod = (d: unknown) =>
    obiekt(d) && tekst(d.evidence_id, 64) && tekst(d.agent, 64) && tekst(d.asset, 20);
  const adresy = Object.entries(w.adresy);
  return (
    typeof o.status === "string" &&
    STATUSY.has(o.status) &&
    tekst(o.answer, MAKS_ODPOWIEDZI) &&
    tekst(o.disclaimer, 4000) &&
    tekst(o.note, 4000) &&
    lista(o.steps, krok) &&
    lista(o.evidence, dowod) &&
    adresy.length <= MAKS_POZYCJI &&
    adresy.every(([k, v]) => tekst(k, 20) && typeof v === "string" && ADRES_AKTYWA.test(v))
  );
}
