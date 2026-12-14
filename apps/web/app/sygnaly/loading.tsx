import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Kup albo sprzedaj tylko z przewagą" tytul="Sygnały">
      <StanLadowania wiersze={3} wysokosc={64} />
      <StanLadowania wiersze={6} wysokosc={32} />
    </LadowanieSceny>
  );
}
