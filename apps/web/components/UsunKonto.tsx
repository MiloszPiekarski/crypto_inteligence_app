"use client";
import { useActionState, useEffect, useState } from "react";
import { type StanUsuniecia, usunKonto } from "@/app/konto/actions";

/** Usunięcie konta z potwierdzeniem (pole wymagane); błąd API pokazany przy formularzu. */
export function UsunKonto() {
  const [stan, akcja, wTrakcie] = useActionState<StanUsuniecia, FormData>(usunKonto, {
    rodzaj: "pusty",
  });
  // znacznik hydratacji dla testów, jak w `FormularzKonta` (przycisk aktywny także bez JS)
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  return (
    <form
      action={akcja}
      className="stos-maly"
      aria-label="Usunięcie konta"
      data-gotowy={gotowy ? "tak" : "nie"}
    >
      <p>
        Usunięcie konta kasuje sesje, powiązanie z Google, obserwowane aktywa i zapisane strategie.
        Tego nie da się cofnąć.
      </p>
      <label className="potwierdzenie">
        <input type="checkbox" name="potwierdzam" value="tak" required /> Rozumiem, że usunięcia
        konta nie da się cofnąć
      </label>
      <button type="submit" className="przycisk przycisk--niebezpieczny" disabled={wTrakcie}>
        {wTrakcie ? "Usuwanie…" : "Usuń konto"}
      </button>
      {stan.rodzaj === "blad" ? (
        <p role="alert" className="stan stan--blad" data-stan="blad">
          {stan.blad.title}
          {stan.blad.detail ? `: ${stan.blad.detail}` : ""}
        </p>
      ) : null}
    </form>
  );
}
