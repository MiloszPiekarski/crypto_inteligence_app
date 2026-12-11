"use server";
import { randomUUID } from "node:crypto";
import { MAKS_PYTANIA, wymianaPoprawna } from "@/lib/ai";
import { type Blad, pobierzAktywa, zapytajRynek } from "@/lib/api";
import { daneDlaApi } from "@/lib/sesja";
import type { ChatAnswer } from "@/lib/typy";

/** „Zapytaj rynek” (ADR-0009 pkt 7, F-19): pytanie idzie do API z tokenem zalogowanego
 * (JWT z Better Auth); odpowiedź, odmowa albo komunikat przychodzi gotowa z API. Panel
 * dokłada tylko adresy stron aktywów do dowodów. Historia rozmowy jest w stanie formularza
 * (najwyżej `MAKS_HISTORII` ostatnich wymian), nie na serwerze. */

const MAKS_HISTORII = 5;

export type Wymiana = {
  /** stały klucz wymiany na liście rozmowy (historia jest obcinana do ostatnich wymian) */
  id: string;
  pytanie: string;
  odpowiedz: ChatAnswer;
  /** symbol → adres strony aktywa (dowody w odpowiedzi) */
  adresy: Record<string, string>;
};

export type StanCzatu = {
  historia: Wymiana[];
  blad:
    | null
    | { rodzaj: "pytanie"; tekst: string }
    | { rodzaj: "bez-sesji" }
    | { rodzaj: "limit"; blad: Blad }
    | { rodzaj: "api"; blad: Blad };
};

export async function zapytaj(poprzedni: StanCzatu, dane: FormData): Promise<StanCzatu> {
  // poprzedni stan przychodzi z przeglądarki: tylko wymiany o kształcie odpowiedzi API (F6)
  const historia = (Array.isArray(poprzedni?.historia) ? poprzedni.historia : [])
    .slice(-MAKS_HISTORII)
    .filter(wymianaPoprawna);
  const surowe = dane.get("pytanie");
  const pytanie = typeof surowe === "string" ? surowe.trim() : "";
  if (pytanie === "" || pytanie.length > MAKS_PYTANIA) {
    const tekst =
      pytanie === ""
        ? "Pole pytania jest puste (przykład: „Czemu BTC ostatnio spadł?”)."
        : `Pytanie może mieć najwyżej ${MAKS_PYTANIA} znaków.`;
    return { historia, blad: { rodzaj: "pytanie", tekst } };
  }
  const konto = await daneDlaApi();
  if (konto === null) return { historia, blad: { rodzaj: "bez-sesji" } };
  const wynik = await zapytajRynek(pytanie, konto);
  if (!wynik.ok) {
    if (wynik.blad.status === 401) return { historia, blad: { rodzaj: "bez-sesji" } };
    const rodzaj = wynik.blad.status === 429 ? "limit" : "api";
    return { historia, blad: { rodzaj, blad: wynik.blad } };
  }
  const aktywa = await pobierzAktywa();
  const adresy: Record<string, string> = {};
  if (aktywa.ok) {
    for (const d of wynik.data.evidence) {
      const a = aktywa.data.items.find((x) => x.symbol === d.asset);
      if (a) adresy[d.asset] = `/aktywa/${a.id}`;
    }
  }
  return {
    historia: [...historia, { id: randomUUID(), pytanie, odpowiedz: wynik.data, adresy }].slice(
      -MAKS_HISTORII,
    ),
    blad: null,
  };
}
