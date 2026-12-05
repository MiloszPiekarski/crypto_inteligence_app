import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <>
      <h1>Laboratorium: test strategii na historii</h1>
      <StanLadowania wiersze={5} wysokosc={48} />
    </>
  );
}
