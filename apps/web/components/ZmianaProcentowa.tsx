import { Podpowiedz } from "@/components/Podpowiedz";
import { type JezykFormatu, zmiana } from "@/lib/format";

export const POWOD_BRAKU_ZMIANY =
  "Brak świecy sprzed 24 h. Zmiana pojawi się po uzupełnieniu danych.";

/** Zmiana procentowa: kierunek znakiem i prefiksem, nie tylko kolorem (WCAG SC 1.4.1). */
export function ZmianaProcentowa({
  wartosc,
  powodBraku = POWOD_BRAKU_ZMIANY,
  jezyk: jf = "pl",
}: {
  wartosc: number | null;
  powodBraku?: string;
  jezyk?: JezykFormatu;
}) {
  if (wartosc === null) {
    return (
      <span className="drugorzedny">
        brak danych <Podpowiedz tresc={powodBraku} nazwa="Dlaczego brak danych" />
      </span>
    );
  }
  const z = zmiana(wartosc, 2, jf);
  return (
    <span className={`liczby kierunek-${z.kierunek}`}>
      <span aria-hidden="true">{z.tekst}</span>
      <span className="tylko-czytnik">{z.czytnik}</span>
    </span>
  );
}
