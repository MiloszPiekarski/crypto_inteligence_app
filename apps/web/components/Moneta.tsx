/** Moneta 3D przy ocenie łącznej: przy werdykcie API „brak przewagi” obraca się raz i obie
 * strony pokazują ■ (żadna strona nie wygrywa), inaczej leży stroną wzrostu (▲) albo spadku
 * (▼) do góry. Dekoracja: treść jest w zdaniu obok. */
export function Moneta({ stan }: { stan: "rzut" | "wzrost" | "spadek" }) {
  return (
    <div
      className={`moneta moneta--${stan}`}
      aria-hidden="true"
      data-testid="moneta"
      data-stan={stan}
    >
      <div className="moneta__krazek">
        <span className="moneta__strona moneta__strona--wzrost">{stan === "rzut" ? "■" : "▲"}</span>
        <span className="moneta__strona moneta__strona--spadek">{stan === "rzut" ? "■" : "▼"}</span>
      </div>
    </div>
  );
}
