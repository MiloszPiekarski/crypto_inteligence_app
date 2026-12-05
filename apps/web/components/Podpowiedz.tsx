import { useId } from "react";

/** Podpowiedź ⓘ dostępna z klawiatury: przycisk z opisem widocznym po fokusie i najechaniu. */
export function Podpowiedz({ tresc, nazwa = "Wyjaśnienie" }: { tresc: string; nazwa?: string }) {
  const id = useId();
  return (
    <span className="podpowiedz">
      <button
        type="button"
        className="podpowiedz__przycisk"
        aria-describedby={id}
        aria-label={nazwa}
      >
        ⓘ
      </button>
      <span role="tooltip" id={id} className="podpowiedz__tresc">
        {tresc}
      </span>
    </span>
  );
}
