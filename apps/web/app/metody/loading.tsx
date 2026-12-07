import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny
      kicker="Stacja kalibracji · Metody i wiarygodność"
      tytul="Metody i wiarygodność"
    >
      <StanLadowania wiersze={6} wysokosc={32} />
      <StanLadowania wiersze={1} wysokosc={300} />
    </LadowanieSceny>
  );
}
