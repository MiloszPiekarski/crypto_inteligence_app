import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Jak często modele mają rację" tytul="Trafność modeli">
      <StanLadowania wiersze={6} wysokosc={32} />
      <StanLadowania wiersze={1} wysokosc={300} />
    </LadowanieSceny>
  );
}
