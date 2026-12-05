import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <>
      <h1>Przegląd rynku</h1>
      <StanLadowania wiersze={1} wysokosc={24} />
      <StanLadowania wiersze={1} wysokosc={120} />
      <StanLadowania wiersze={8} wysokosc={32} />
    </>
  );
}
