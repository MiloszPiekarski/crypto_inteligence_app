import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Dane, na których uczy się Mózg AI" tytul="Mózg AI: dane na żywo">
      <StanLadowania wiersze={4} wysokosc={32} />
      <StanLadowania wiersze={6} wysokosc={24} />
    </LadowanieSceny>
  );
}
