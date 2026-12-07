import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny
      kicker="Stół reliefowy · Laboratorium"
      tytul="Laboratorium: test strategii na historii"
    >
      <StanLadowania wiersze={5} wysokosc={48} />
    </LadowanieSceny>
  );
}
