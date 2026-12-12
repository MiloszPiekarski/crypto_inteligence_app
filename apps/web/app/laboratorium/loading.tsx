import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Test strategii na historii cen" tytul="Laboratorium strategii">
      <StanLadowania wiersze={5} wysokosc={48} />
    </LadowanieSceny>
  );
}
