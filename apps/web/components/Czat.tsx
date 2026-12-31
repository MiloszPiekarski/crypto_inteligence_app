"use client";
import { useActionState, useEffect, useState } from "react";
import { type StanCzatu, zapytaj } from "@/app/zapytaj/actions";
import { OdpowiedzCzatu } from "@/components/OdpowiedzCzatu";
import { StanLadowania } from "@/components/Stany";
import { MAKS_PYTANIA } from "@/lib/ai";
import { wstaw, wstawElementy } from "@/lib/napisy";
import type pl from "@/messages/pl.json";

/** Napisy czatu w języku interfejsu (gotowe teksty od strony, E12, EN część 4). */
export type NapisyCzatu = (typeof pl)["zapytaj"]["czat"] & { ladowanie: string };
type SzablonyLimitu = NapisyCzatu["limit"];

const LIMIT = {
  pytanie: ["Limit pytań jest wyczerpany.", "Kolejne pytanie"],
  opis: ["Limit opisów strategii jest wyczerpany.", "Kolejny opis"],
} as const;

const LIMIT_PL: Omit<SzablonyLimitu, "pytanie" | "kolejne"> = {
  pozniej: "{limit} {kolejne} będzie możliwe później.",
  sekundy: "{limit} {kolejne} za {ile} s.",
  minuty: "{limit} {kolejne} za {ile} min.",
  godziny: "{limit} {kolejne} za {ile} h.",
};

/** Tekst stanu „limit wyczerpany” (429 z `Retry-After`, G6p2); szablony czatu w języku
 * interfejsu, domyślnie polskie (generator strategii zostaje po polsku, docs/gates/G12.md). */
export function opisLimitu(
  sekundy: number | undefined,
  rzecz: keyof typeof LIMIT,
  t?: SzablonyLimitu,
): string {
  const [limit, kolejne] = t ? [t.pytanie, t.kolejne] : LIMIT[rzecz];
  const s = t ?? LIMIT_PL;
  if (sekundy === undefined) return wstaw(s.pozniej, { limit, kolejne });
  if (sekundy < 60) return wstaw(s.sekundy, { limit, kolejne, ile: String(sekundy) });
  const minuty = Math.ceil(sekundy / 60);
  if (minuty < 60) return wstaw(s.minuty, { limit, kolejne, ile: String(minuty) });
  return wstaw(s.godziny, { limit, kolejne, ile: String(Math.ceil(minuty / 60)) });
}

/** Pusta rozmowa: bez historii i bez tokenu pamięci (`context`). */
const NOWA_ROZMOWA: StanCzatu = { historia: [], kontekst: null, blad: null };

export function Czat({ napisy: t }: { napisy: NapisyCzatu }) {
  const [stan, akcja, trwa] = useActionState<StanCzatu, FormData>(zapytaj, NOWA_ROZMOWA);
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  const b = stan.blad;
  return (
    <div className="stos">
      <form
        action={akcja}
        className="formularz"
        data-testid="formularz-czatu"
        data-gotowy={gotowy ? "tak" : "nie"}
      >
        <div className="pole-formularza">
          <label htmlFor="pytanie">{t.pytanie}</label>
          <textarea
            id="pytanie"
            name="pytanie"
            className="pole"
            rows={3}
            maxLength={MAKS_PYTANIA}
            required
            aria-describedby="pytanie-podpowiedz"
            aria-invalid={b?.rodzaj === "pytanie" ? true : undefined}
          />
          <p id="pytanie-podpowiedz" className="drugorzedny">
            {wstaw(t.podpowiedz, { przyklady: t.przyklady.join(" · ") })}
          </p>
          {b?.rodzaj === "pytanie" ? (
            <p className="blad-pola" role="alert">
              <span aria-hidden="true">⚠ </span>
              {b.tekst}
            </p>
          ) : null}
        </div>
        <div className="rzad">
          <button type="submit" className="przycisk przycisk--glowny" disabled={trwa || !gotowy}>
            {trwa ? t.trwa : t.zapytaj}
          </button>
          {stan.historia.length > 0 ? (
            // pamięć rozmowy (token `context`) i historia giną; następne pytanie jest pierwsze
            <button
              type="submit"
              name="nowa"
              value="tak"
              formNoValidate
              className="przycisk"
              disabled={trwa || !gotowy}
              data-pamiec={stan.kontekst === null ? "brak" : "jest"}
            >
              {t.nowa}
            </button>
          ) : null}
        </div>
      </form>
      {b?.rodzaj === "limit" ? (
        <p className="stan stan--blad" role="alert" data-stan="limit">
          {opisLimitu(b.blad.ponowZa, "pytanie", t.limit)}
        </p>
      ) : b?.rodzaj === "bez-sesji" ? (
        <p className="stan stan--blad" role="alert" data-stan="bez-sesji">
          {wstawElementy(t.sesja, { link: <a href="/konto">{t.zalogujPonownie}</a> })}
        </p>
      ) : b?.rodzaj === "api" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {b.blad.title}
          {b.blad.detail ? `: ${b.blad.detail}` : ""}
        </p>
      ) : null}
      {trwa ? <StanLadowania wiersze={2} napis={t.ladowanie} /> : null}
      <div className="stos" aria-live="polite" data-testid="rozmowa">
        {[...stan.historia].reverse().map((w) => (
          <OdpowiedzCzatu key={w.id} wymiana={w} />
        ))}
      </div>
    </div>
  );
}
