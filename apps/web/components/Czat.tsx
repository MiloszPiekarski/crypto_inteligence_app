"use client";
import { useActionState, useEffect, useState } from "react";
import { type StanCzatu, zapytaj } from "@/app/zapytaj/actions";
import { OdpowiedzCzatu, PRZYKLADY } from "@/components/OdpowiedzCzatu";
import { StanLadowania } from "@/components/Stany";
import { MAKS_PYTANIA } from "@/lib/ai";

const LIMIT = {
  pytanie: ["Limit pytań jest wyczerpany.", "Kolejne pytanie"],
  opis: ["Limit opisów strategii jest wyczerpany.", "Kolejny opis"],
} as const;

/** Tekst stanu „limit wyczerpany” (429 z `Retry-After`, G6p2). */
export function opisLimitu(sekundy: number | undefined, rzecz: keyof typeof LIMIT): string {
  const [limit, kolejne] = LIMIT[rzecz];
  if (sekundy === undefined) return `${limit} ${kolejne} będzie możliwe później.`;
  if (sekundy < 60) return `${limit} ${kolejne} za ${sekundy} s.`;
  const minuty = Math.ceil(sekundy / 60);
  if (minuty < 60) return `${limit} ${kolejne} za ${minuty} min.`;
  return `${limit} ${kolejne} za ${Math.ceil(minuty / 60)} h.`;
}

/** Pusta rozmowa: bez historii i bez tokenu pamięci (`context`). */
const NOWA_ROZMOWA: StanCzatu = { historia: [], kontekst: null, blad: null };

export function Czat() {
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
          <label htmlFor="pytanie">Pytanie o rynek</label>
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
            Czat odpowiada na pytania o rynek i ceny, o działanie platformy i o pojęcia ze świata
            kryptowalut. Przykłady: {PRZYKLADY.join(" · ")}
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
            {trwa ? "Trwa odpowiedź…" : "Zapytaj"}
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
              Nowa rozmowa
            </button>
          ) : null}
        </div>
      </form>
      {b?.rodzaj === "limit" ? (
        <p className="stan stan--blad" role="alert" data-stan="limit">
          {opisLimitu(b.blad.ponowZa, "pytanie")}
        </p>
      ) : b?.rodzaj === "bez-sesji" ? (
        <p className="stan stan--blad" role="alert" data-stan="bez-sesji">
          Sesja wygasła. <a href="/konto">Zaloguj się ponownie</a>, żeby zadać pytanie.
        </p>
      ) : b?.rodzaj === "api" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {b.blad.title}
          {b.blad.detail ? `: ${b.blad.detail}` : ""}
        </p>
      ) : null}
      {trwa ? <StanLadowania wiersze={2} /> : null}
      <div className="stos" aria-live="polite" data-testid="rozmowa">
        {[...stan.historia].reverse().map((w) => (
          <OdpowiedzCzatu key={w.id} wymiana={w} />
        ))}
      </div>
    </div>
  );
}
