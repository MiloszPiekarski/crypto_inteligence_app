import { agent as etykietaAgenta } from "@/lib/etykiety";
import { czas } from "@/lib/format";
import type { AssetNarrative, Evidence } from "@/lib/typy";

/** Narrator i Adwokat diabła (rozszerzenie 07.12.2026, ADR-0009 pkt 6, F-18): opis oceny
 * słowami i najmocniejszy kontrargument. Każde zdanie z dowodem ma odnośnik do karty agenta,
 * od którego pochodzi; źródło tekstu (model językowy po walidatorze albo szablon platformy)
 * jest napisane wprost. */

type Blok = AssetNarrative["narrative"];

export function zrodlo(
  blok: Pick<Blok, "source" | "model" | "prompt" | "generated_at">,
  strefa?: string,
): string {
  const kiedy = czas(blok.generated_at, strefa);
  return blok.source === "llm"
    ? `Tekst: model językowy ${blok.model} (${blok.prompt}), sprawdzony z danymi oceny, ${kiedy}`
    : `Tekst: szablon platformy (model językowy wyłączony albo niedostępny), ${kiedy}`;
}

function Odnosniki({ ids, dowody }: { ids: string[]; dowody: Evidence[] }) {
  const agenci = [
    ...new Set(
      ids
        .map((id) => dowody.find((d) => d.evidence_id === id)?.agent.name)
        .filter((n): n is string => n !== undefined),
    ),
  ];
  if (agenci.length === 0) return null;
  return (
    <span className="odnosniki-dowodow">
      {" "}
      (dowód:{" "}
      {agenci.map((n, i) => (
        <span key={n}>
          {i > 0 ? ", " : ""}
          <a href={`#agent-${n}`}>{etykietaAgenta(n)}</a>
        </span>
      ))}
      )
    </span>
  );
}

export function KartyNarracji({
  narracja,
  dowody,
  strefa,
}: {
  narracja: AssetNarrative;
  dowody: Evidence[];
  strefa?: string;
}) {
  const n = narracja.narrative.content;
  const k = narracja.counterpoint;
  return (
    <div className="karty-narracji">
      <article className="karta stos" data-testid="karta-narratora" aria-labelledby="narrator">
        <div className="stos-maly">
          <p className="etykieta-karty" id="narrator">
            Narrator: ocena słowami
          </p>
          <h3>{n.headline}</h3>
        </div>
        <p>{n.summary}</p>
        <div className="stos-maly">
          <h4>Co za tym stoi</h4>
          <ul className="lista">
            {n.drivers.map((d) => (
              <li key={d.text}>
                {d.text}
                <Odnosniki ids={d.evidence} dowody={dowody} />
              </li>
            ))}
          </ul>
        </div>
        {n.risks.length > 0 ? (
          <div className="stos-maly">
            <h4>Ryzyka</h4>
            <ul className="lista">
              {n.risks.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        ) : null}
        <p>
          <span className="drugorzedny">Co podważy ten obraz: </span>
          {n.invalidation}
        </p>
        <p>
          <span className="drugorzedny">Pewność: </span>
          {n.confidence_text}
        </p>
        <p className="drugorzedny" data-testid="zrodlo-narratora">
          {zrodlo(narracja.narrative, strefa)}
        </p>
      </article>
      <article className="karta stos" data-testid="karta-adwokata" aria-labelledby="adwokat">
        <p className="etykieta-karty" id="adwokat">
          Adwokat diabła: najmocniejszy kontrargument
        </p>
        {k === null ? (
          <p className="drugorzedny">
            Brak kontrargumentu do tej oceny (żaden dowód nie wskazuje przeciwnej strony).
          </p>
        ) : (
          <>
            <p>
              {k.content.argument}
              <Odnosniki ids={k.content.evidence} dowody={dowody} />
            </p>
            <p className="drugorzedny" data-testid="zrodlo-adwokata">
              {zrodlo(k, strefa)}
            </p>
          </>
        )}
      </article>
      <p className="drugorzedny karty-narracji__uwaga">{narracja.note}</p>
    </div>
  );
}
