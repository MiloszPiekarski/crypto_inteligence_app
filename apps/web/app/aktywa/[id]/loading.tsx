import { StanLadowania } from "@/components/Stany";

export default function Ladowanie() {
  return (
    <>
      <h1>Aktywo</h1>
      <div className="siatka">
        <div className="kol-8">
          <StanLadowania wiersze={1} wysokosc={440} />
        </div>
        <div className="kol-4">
          <StanLadowania wiersze={3} wysokosc={140} />
        </div>
      </div>
      <StanLadowania wiersze={1} wysokosc={300} />
    </>
  );
}
