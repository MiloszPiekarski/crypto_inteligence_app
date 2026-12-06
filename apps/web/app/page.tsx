import type { Metadata } from "next";
import { GranRynku } from "@/components/GranRynku";
import { KartyPodsumowania } from "@/components/KartyPodsumowania";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { pobierzPrzeglad } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { czasUTC, godzinaUTC, koniecSwiecy } from "@/lib/format";
import { podsumowanie, wiersze } from "@/lib/przeglad";

// szablon tytułu z layout.tsx nie dotyczy strony w tym samym segmencie (Next.js), więc pełny
// tytuł z marką wprost (drugi audyt E12b, U14; WCAG 2.4.2)
export const metadata: Metadata = { title: { absolute: pageTitle("Przegląd rynku") } };

export default async function PrzegladRynku({
  searchParams,
}: {
  searchParams: Promise<{ szukaj?: string | string[] }>;
}) {
  const { szukaj } = await searchParams;
  const fraza = typeof szukaj === "string" ? szukaj.slice(0, 40) : "";
  const przeglad = await pobierzPrzeglad();

  if (!przeglad.ok) {
    return (
      <>
        <h1>Przegląd rynku</h1>
        <StanBledu blad={przeglad.blad} sekcja="Dane rynkowe" />
      </>
    );
  }
  const w = wiersze(przeglad.data.items, new Date());
  if (w.length === 0) {
    return (
      <>
        <h1>Przegląd rynku</h1>
        <StanBrakDanych
          tytul="Brak danych rynkowych"
          powod="Ostatnie pobranie nie powiodło się albo trwa uzupełnianie historii."
        />
      </>
    );
  }
  const p = podsumowanie(w);
  const podwyzszone = p.ryzyko.podwyższone + p.ryzyko.wysokie;
  return (
    <>
      <div className="stos-maly">
        <h1>Przegląd rynku</h1>
        <p data-testid="zdanie-odpowiedz">
          Pary rosnące w ostatnich 24 h: {p.rosnace} z {p.pary}. Pary z ryzykiem podwyższonym albo
          wysokim: {podwyzszone}.
        </p>
        <p className="drugorzedny">
          Stan na{" "}
          {p.ostatniaSwieca
            ? `${czasUTC(koniecSwiecy(p.ostatniaSwieca))} (koniec ostatniej pełnej świecy 1 h, ${godzinaUTC(p.ostatniaSwieca)}–${godzinaUTC(koniecSwiecy(p.ostatniaSwieca))})`
            : "czas nieznany"}
        </p>
      </div>
      <KartyPodsumowania p={p} />
      <GranRynku wiersze={w} />
      <TabelaPrzegladu wiersze={w} szukaj={fraza} />
    </>
  );
}
