import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

// E18 (rozmowa 11): szkielet zakładki „Skaner Solana” na czas skanu (do 45 s przy nowym
// tokenie; wynik z pamięci podręcznej API przychodzi od razu).
export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Tokeny Solana · Ocena ryzyka" tytul="Skaner tokenów Solana">
      <StanLadowania wiersze={3} wysokosc={32} />
      <StanLadowania wiersze={6} wysokosc={24} />
    </LadowanieSceny>
  );
}
