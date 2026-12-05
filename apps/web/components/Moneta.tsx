/** Moneta 3D przy ocenie łącznej: kręci się, gdy ocena jest „blisko rzutu monetą” (komunikat
 * z API), inaczej leży stroną wzrostu (▲) albo spadku (▼) do góry. Dekoracja: treść jest
 * w zdaniu obok. */
export function Moneta({ stan }: { stan: "rzut" | "wzrost" | "spadek" }) {
  return (
    <div
      className={`moneta moneta--${stan}`}
      aria-hidden="true"
      data-testid="moneta"
      data-stan={stan}
    >
      <div className="moneta__krazek">
        <span className="moneta__strona moneta__strona--wzrost">▲</span>
        <span className="moneta__strona moneta__strona--spadek">▼</span>
      </div>
    </div>
  );
}
