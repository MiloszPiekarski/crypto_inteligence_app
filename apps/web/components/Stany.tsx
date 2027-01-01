import type { ReactNode } from "react";
import { PonowProbe } from "@/components/PonowProbe";
import type { Blad } from "@/lib/api";
import { czas, type JezykFormatu } from "@/lib/format";

export function StanBrakDanych({
  tytul = "Brak danych",
  powod,
  ostatnie,
  strefa,
  napisOstatnie = "Ostatnie dane",
  jezyk: jf = "pl",
}: {
  tytul?: string;
  powod: string;
  ostatnie?: string | null;
  strefa?: string;
  /** napis przed czasem ostatnich danych w języku interfejsu (E12, EN część 3) */
  napisOstatnie?: string;
  jezyk?: JezykFormatu;
}) {
  return (
    <div className="stan stan--brak" data-stan="brak-danych">
      <span className="stan__ikona" aria-hidden="true">
        ⓘ
      </span>
      <div>
        <p className="stan__tytul">{tytul}</p>
        <p>{powod}</p>
        {ostatnie ? (
          <p className="drugorzedny">
            {napisOstatnie}: {czas(ostatnie, strefa, jf)}
          </p>
        ) : null}
      </div>
    </div>
  );
}

/** Błąd API (RFC 9457): tytuł i opis z odpowiedzi, w miejscu sekcji, której dotyczy. Przycisk
 * ponowienia bierze napis z kontekstu sceny (język interfejsu, E12, EN część 4). */
export function StanBledu({ blad, sekcja }: { blad: Blad; sekcja: string }) {
  return (
    <div className="stan stan--blad" role="alert" data-stan="blad">
      <span className="stan__ikona" aria-hidden="true">
        ⚠
      </span>
      <div className="stos-maly">
        <p className="stan__tytul">
          {sekcja}: {blad.title}
        </p>
        {blad.detail ? <p>{blad.detail}</p> : null}
        <div>
          <PonowProbe />
        </div>
      </div>
    </div>
  );
}

export function StanPusty({ tytul, children }: { tytul: string; children: ReactNode }) {
  return (
    <div className="stan stan--pusty" data-stan="pusty">
      <div className="stos-maly">
        <p className="stan__tytul">{tytul}</p>
        {children}
      </div>
    </div>
  );
}

/** Szkielet w kształcie docelowej treści; `aria-busy` na sekcji, tekst dla czytnika. */
export function StanLadowania({
  wiersze = 3,
  wysokosc = 20,
  napis = "Trwa ładowanie danych",
}: {
  wiersze?: number;
  wysokosc?: number;
  /** tekst dla czytnika w języku interfejsu (E12, EN część 4) */
  napis?: string;
}) {
  return (
    <div className="stan-ladowania" aria-busy="true" data-stan="ladowanie">
      <span className="tylko-czytnik">{napis}</span>
      {Array.from({ length: wiersze }, (_, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: szkielety są identyczne i nie zmieniają kolejności
        <div key={i} className="szkielet" style={{ height: wysokosc }} />
      ))}
    </div>
  );
}
