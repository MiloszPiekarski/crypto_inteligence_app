import type { Wymiana } from "@/app/zapytaj/actions";
import type { ChatStep } from "@/lib/typy";

/** Jedna wymiana czatu: pytanie, kroki agenta (wywołane narzędzia), odpowiedź z dowodami.
 * Odmowa i komunikat o niedostępności są pokazane jako stan, nie jako odpowiedź rynku. */

const STATUS: Record<Wymiana["odpowiedz"]["status"], { klasa: string; etykieta: string }> = {
  answered: { klasa: "", etykieta: "Odpowiedź z danych platformy" },
  declined: { klasa: "komunikat--podpowiedz", etykieta: "Poza zakresem czatu" },
  unavailable: { klasa: "komunikat--ostrzezenie", etykieta: "Funkcja AI niedostępna" },
};

export function opisKroku(k: ChatStep): string {
  const argumenty = Object.values(k.args).join(", ");
  return `${k.label}${argumenty ? ` (${argumenty})` : ""}`;
}

export function OdpowiedzCzatu({ wymiana }: { wymiana: Wymiana }) {
  const o = wymiana.odpowiedz;
  const s = STATUS[o.status];
  return (
    <article className="karta stos wymiana" data-testid="wymiana" data-status={o.status}>
      <p className="wymiana__pytanie" data-tekst-uzytkownika="">
        <span className="drugorzedny">Pytanie: </span>
        {wymiana.pytanie}
      </p>
      {o.steps.length > 0 ? (
        <details className="kroki">
          <summary>Kroki agenta ({o.steps.length})</summary>
          <ol className="lista" data-testid="kroki-agenta">
            {o.steps.map((k, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: kroki jednej odpowiedzi API się nie zmieniają (bez dodawania, usuwania i zmiany kolejności), a to samo narzędzie może wystąpić dwa razy
              <li key={`${k.tool}-${i}`} data-ok={k.ok ? "tak" : "nie"}>
                {opisKroku(k)}
                {k.ok ? null : <span className="drugorzedny"> (brak danych)</span>}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      <div className={`stos-maly ${s.klasa ? `komunikat ${s.klasa}` : ""}`}>
        <p className="etykieta-karty">{s.etykieta}</p>
        <p data-testid="tresc-odpowiedzi">{o.answer}</p>
      </div>
      {o.evidence.length > 0 ? (
        <div className="stos-maly">
          <p className="drugorzedny">Dowody:</p>
          <ul className="lista">
            {o.evidence.map((d) => {
              const adres = wymiana.adresy[d.asset];
              const tekst = `${d.agent}, ${d.asset}`;
              return (
                <li key={d.evidence_id}>
                  {adres ? <a href={`${adres}#agenci-tytul`}>{tekst}</a> : tekst}
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      <p className="drugorzedny">{o.note}</p>
    </article>
  );
}
