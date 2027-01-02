import { Zdania } from "@/components/Zdania";
import { czas, type JezykFormatu } from "@/lib/format";
import { agentN, type NapisyAktywa, type NapisyEtykiet, wstaw } from "@/lib/napisy";
import type { AssetNarrative, Evidence } from "@/lib/typy";
import pl from "@/messages/pl.json";

/** Narrator i Adwokat diabła (rozszerzenie 07.12.2026, ADR-0009 pkt 6, F-18): opis oceny
 * słowami i najmocniejszy kontrargument. Każde zdanie z dowodem ma odnośnik do karty agenta,
 * od którego pochodzi; źródło tekstu (model językowy po walidatorze albo szablon platformy)
 * jest napisane wprost. */

type Blok = AssetNarrative["narrative"];
type NapisyNarracji = NapisyAktywa["narracja"];

export function zrodlo(
  blok: Pick<Blok, "source" | "model" | "prompt" | "generated_at">,
  strefa?: string,
  n: NapisyNarracji = pl.aktywo.narracja,
  jf: JezykFormatu = "pl",
): string {
  const kiedy = czas(blok.generated_at, strefa, jf);
  return blok.source === "llm"
    ? wstaw(n.zrodloLlm, { model: String(blok.model), prompt: String(blok.prompt), kiedy })
    : wstaw(n.zrodloSzablon, { kiedy });
}

function Odnosniki({
  ids,
  dowody,
  n,
  e,
}: {
  ids: string[];
  dowody: Evidence[];
  n: NapisyNarracji;
  e: NapisyEtykiet;
}) {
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
      ({n.dowod}{" "}
      {agenci.map((a, i) => (
        <span key={a}>
          {i > 0 ? ", " : ""}
          <a href={`#agent-${a}`}>{agentN(e, a)}</a>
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
  napisy: t = pl.aktywo.narracja,
  etykiety: e = pl.etykiety,
  jezyk: jf = "pl",
}: {
  narracja: AssetNarrative;
  dowody: Evidence[];
  strefa?: string;
  napisy?: NapisyNarracji;
  etykiety?: NapisyEtykiet;
  jezyk?: JezykFormatu;
}) {
  const n = narracja.narrative.content;
  const k = narracja.counterpoint;
  return (
    <div className="karty-narracji">
      <article className="karta stos" data-testid="karta-narratora" aria-labelledby="narrator">
        <div className="stos-maly">
          <p className="etykieta-karty" id="narrator">
            {t.narrator}
          </p>
          <h3 data-z-api="">{n.headline}</h3>
        </div>
        <p data-z-api="">
          <Zdania tekst={n.summary} />
        </p>
        <div className="stos-maly">
          <h4>{t.coStoi}</h4>
          <ul className="lista">
            {n.drivers.map((d) => (
              <li key={d.text}>
                <span data-z-api="">{d.text}</span>
                <Odnosniki ids={d.evidence} dowody={dowody} n={t} e={e} />
              </li>
            ))}
          </ul>
        </div>
        {n.risks.length > 0 ? (
          <div className="stos-maly">
            <h4>{t.ryzyka}</h4>
            <ul className="lista">
              {n.risks.map((r) => (
                <li key={r} data-z-api="">
                  {r}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        <p>
          <span className="drugorzedny">{t.podwazy} </span>
          <span data-z-api="">{n.invalidation}</span>
        </p>
        <p>
          <span className="drugorzedny">{t.pewnosc} </span>
          <span data-z-api="">{n.confidence_text}</span>
        </p>
        <p className="drugorzedny" data-testid="zrodlo-narratora">
          {zrodlo(narracja.narrative, strefa, t, jf)}
        </p>
      </article>
      <article className="karta stos" data-testid="karta-adwokata" aria-labelledby="adwokat">
        <p className="etykieta-karty" id="adwokat">
          {t.adwokat}
        </p>
        {k === null ? (
          <p className="drugorzedny">{t.brakKontrargumentu}</p>
        ) : (
          <>
            <p>
              <span data-z-api="">{k.content.argument}</span>
              <Odnosniki ids={k.content.evidence} dowody={dowody} n={t} e={e} />
            </p>
            <p className="drugorzedny" data-testid="zrodlo-adwokata">
              {zrodlo(k, strefa, t, jf)}
            </p>
          </>
        )}
      </article>
      <p className="drugorzedny karty-narracji__uwaga" data-z-api="">
        {narracja.note}
      </p>
    </div>
  );
}
