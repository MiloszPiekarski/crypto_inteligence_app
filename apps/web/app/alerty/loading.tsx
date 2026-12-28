import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Powiadomienia · Konto" tytul="Alerty">
      <StanLadowania wiersze={4} wysokosc={48} />
    </LadowanieSceny>
  );
}
