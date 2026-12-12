import type { ReactNode } from "react";
import { pageTitle } from "@/lib/brand";
import { NaGoreStrony } from "./NaGoreStrony";

/**
 * Szkielet ładowania zakładki w scenie (`loading.tsx`): ten sam nagłówek co zakładka i panele
 * ze szkieletem `StanLadowania` (aria-busy). Nie zgłasza się do sceny: scena czeka wtedy pod
 * chmurą cząstek, a szkielet stoi na wierzchu (klasa `kino-ladowanie`, nie `kino-tresc`, której
 * scena ukrywa w czasie czekania).
 *
 * Własny `<title>` (React 19 przenosi go do `<head>`): przy przejściu do zakładki z wolnym
 * `generateMetadata` Next zdejmuje tytuł starej strony, zanim dojdzie nowy, i szkielet
 * zostawał bez tytułu dokumentu (axe `document-title`, WCAG 2.4.2).
 */
export function LadowanieSceny({
  kicker,
  tytul,
  children,
}: {
  kicker: string;
  tytul: string;
  children: ReactNode;
}) {
  return (
    <div className="kino-ladowanie">
      <title>{pageTitle(tytul)}</title>
      <NaGoreStrony />
      <header className="kino-tytul">
        <p className="kino-kicker">{kicker}</p>
        <h1 className="kino-h1">{tytul}</h1>
      </header>
      <div className="kino-panel stos">{children}</div>
    </div>
  );
}
