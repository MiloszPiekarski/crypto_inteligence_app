import type { ReactNode } from "react";
import {
  chwila,
  type Glosy,
  kwota,
  nazwaAgenta,
  nazwaStrategii,
  para,
  podzialGlosow,
  poziomy,
} from "@/lib/biurko";
import { czas } from "@/lib/format";
import type { BrainDesk } from "@/lib/typy";

// Części wspólne ekranu na żywo i dziennika decyzji Mózgu AI (E21b, BA8).

export function Kierunek({ d }: { d: "long" | "short" }) {
  return d === "long" ? (
    <span className="kierunek-wzrost">▲ na wzrost</span>
  ) : (
    <span className="kierunek-spadek">▼ na spadek</span>
  );
}

export function Wynik({ x }: { x: number | null }) {
  if (x === null) return <span className="drugorzedny">—</span>;
  if (x === 0) return <span className="liczby">{kwota(0)}</span>;
  return x > 0 ? (
    <span className="kierunek-wzrost liczby">▲ {kwota(x)}</span>
  ) : (
    <span className="kierunek-spadek liczby">▼ {kwota(-x)}</span>
  );
}

function ListaGlosow({ tytul, glosy }: { tytul: string; glosy: Glosy["votes"] }) {
  if (glosy.length === 0) return null;
  return (
    <div className="stos-maly">
      <p className="etykieta-karty">
        {tytul} ({glosy.length})
      </p>
      <ul>
        {glosy.map((g) => (
          <li key={g.agent}>
            <strong>{nazwaAgenta(g.agent)}:</strong> {g.text}{" "}
            <span className="drugorzedny">({g.source})</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function BezDanych({ brak }: { brak: Glosy["missing"] }) {
  if (brak.length === 0) return null;
  return (
    <p className="drugorzedny">
      Bez danych: {brak.map((m) => `${nazwaAgenta(m.agent)} (${m.reason})`).join("; ")}.
    </p>
  );
}

export function Okazja({
  c,
  strefa,
  children,
}: {
  c: BrainDesk["chances"][number];
  strefa: string;
  children?: ReactNode;
}) {
  const g = c.votes ? podzialGlosow(c.votes) : null;
  return (
    <li className="karta stos-maly" data-okazja={c.id}>
      <p className="etykieta-karty">
        {nazwaStrategii(`${c.family}/${c.horizon}`)} · {czas(chwila(c.at_ms), strefa)}
      </p>
      <p>
        <strong>{para(c.symbol)}</strong> <Kierunek d={c.direction} />:{" "}
        <strong>{c.accepted ? "przyjęta" : "odrzucona"}</strong>
        {c.reasons.length > 0 ? ` (${c.reasons.join("; ")})` : ""}
      </p>
      <p className="drugorzedny liczby">{poziomy(c)}</p>
      {c.votes && g ? (
        <>
          <p data-testid="sceptyk">
            <strong>Sceptyk:</strong> {c.votes.skeptic.text}
          </p>
          <details>
            <summary>
              Głosy agentów: {g.za.length} za, {g.przeciw.length} przeciw, {g.obok.length} neutralne
            </summary>
            <div className="stos-maly">
              <ListaGlosow tytul="Za" glosy={g.za} />
              <ListaGlosow tytul="Przeciw" glosy={g.przeciw} />
              <ListaGlosow tytul="Neutralne" glosy={g.obok} />
              <BezDanych brak={c.votes.missing} />
            </div>
          </details>
        </>
      ) : (
        <p className="drugorzedny">Agenci nie zdążyli ocenić tej okazji.</p>
      )}
      {children}
    </li>
  );
}
