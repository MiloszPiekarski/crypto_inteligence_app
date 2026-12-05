import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <>
      <h1>Metody i wiarygodność</h1>
      <StanLadowania wiersze={6} wysokosc={32} />
      <StanLadowania wiersze={1} wysokosc={300} />
    </>
  );
}
