import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Panorama grani · Przegląd rynku" tytul="Przegląd rynku">
      <StanLadowania wiersze={1} wysokosc={24} />
      <StanLadowania wiersze={1} wysokosc={120} />
      <StanLadowania wiersze={8} wysokosc={32} />
    </LadowanieSceny>
  );
}
