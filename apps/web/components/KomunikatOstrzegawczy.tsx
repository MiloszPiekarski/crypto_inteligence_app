import { zEtykietamiAgentow } from "@/lib/etykiety";

/** Komunikat z szablonu E9 (tekst z API, wyłącznie opisowy); rodzaj także słowem. */
export function KomunikatOstrzegawczy({
  rodzaj,
  tekst,
  napisy: n = { ostrzezenie: "Ostrzeżenie", podpowiedz: "Podpowiedź" },
}: {
  rodzaj: "ostrzeżenie" | "podpowiedź";
  tekst: string;
  /** nazwy rodzajów w języku interfejsu; tekst komunikatu jest z API (E12, EN część 3) */
  napisy?: { ostrzezenie: string; podpowiedz: string };
}) {
  const ostrzezenie = rodzaj === "ostrzeżenie";
  return (
    <div className={`komunikat komunikat--${ostrzezenie ? "ostrzezenie" : "podpowiedz"}`}>
      <span className="komunikat__ikona" aria-hidden="true">
        {ostrzezenie ? "⚠" : "ⓘ"}
      </span>
      <p>
        <span className="komunikat__rodzaj">{ostrzezenie ? n.ostrzezenie : n.podpowiedz}: </span>
        <span data-z-api="">{zEtykietamiAgentow(tekst)}</span>
      </p>
    </div>
  );
}
