import { LadowanieSceny } from "@/components/kino/LadowanieSceny";
import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <LadowanieSceny kicker="Obserwatorium · Strona aktywa" tytul="Aktywo">
      <StanLadowania wiersze={1} wysokosc={440} />
      <StanLadowania wiersze={3} wysokosc={140} />
      <StanLadowania wiersze={1} wysokosc={300} />
    </LadowanieSceny>
  );
}
