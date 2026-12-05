import { zEtykietamiAgentow } from "@/lib/etykiety";

/** Komunikat z szablonu E9 (tekst z API, wyłącznie opisowy); rodzaj także słowem. */
export function KomunikatOstrzegawczy({
  rodzaj,
  tekst,
}: {
  rodzaj: "ostrzeżenie" | "podpowiedź";
  tekst: string;
}) {
  const ostrzezenie = rodzaj === "ostrzeżenie";
  return (
    <div className={`komunikat komunikat--${ostrzezenie ? "ostrzezenie" : "podpowiedz"}`}>
      <span className="komunikat__ikona" aria-hidden="true">
        {ostrzezenie ? "⚠" : "ⓘ"}
      </span>
      <p>
        <span className="komunikat__rodzaj">{ostrzezenie ? "Ostrzeżenie" : "Podpowiedź"}: </span>
        {zEtykietamiAgentow(tekst)}
      </p>
    </div>
  );
}
