import { czas, liczba, procent } from "@/lib/format";
import { kwartalneRyzyko, kwartalnySlowami, zwrotNaKapitale } from "@/lib/sygnaly";
import type { QuarterlyPlan } from "@/lib/typy";
import { Zdania } from "./Zdania";

export function Kontrakt({
  q,
  strefa,
  plan = false,
}: {
  q: QuarterlyPlan;
  strefa: string;
  plan?: boolean;
}) {
  return (
    <>
      <dl className="parametry">
        <div>
          <dt>Po kosztach · jedna noga</dt>
          <dd>{procent(q.locked, 2)}</dd>
        </div>
        <div>
          <dt>Zaangażowanie</dt>
          <dd>{liczba(q.days, 0)} dni</dd>
        </div>
        <div>
          <dt>Wygaśnięcie</dt>
          <dd>{czas(q.expiry, strefa)}</dd>
        </div>
        <div>
          <dt>Rocznie na kapitale</dt>
          <dd>≈ {procent(zwrotNaKapitale(q), 1)}</dd>
        </div>
      </dl>
      <details className="objasnienia">
        <summary>Jak obliczono wynik i co pokazał test</summary>
        <p>
          <Zdania tekst={kwartalnySlowami(q, strefa)} />
        </p>
      </details>
      <p
        className="ryzyka-kontraktu"
        data-testid={plan ? "plan-kwartalny-ryzyko" : "kwartalny-ryzyko"}
      >
        <Zdania tekst={kwartalneRyzyko(q)} />
      </p>
    </>
  );
}
