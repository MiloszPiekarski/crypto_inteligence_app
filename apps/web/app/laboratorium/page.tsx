import type { Metadata } from "next";
import { FormularzStrategii } from "@/components/FormularzStrategii";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { pobierzAktywa } from "@/lib/api";
import { domyslne } from "@/lib/laboratorium";

export const metadata: Metadata = { title: "Laboratorium" };

export default async function Laboratorium() {
  const aktywa = await pobierzAktywa();
  const lista = aktywa.ok
    ? [...aktywa.data.items].sort((a, b) => a.symbol.localeCompare(b.symbol))
    : [];
  const btc = lista.find((a) => a.symbol === "BTC") ?? lista[0];
  return (
    <>
      <div className="stos-maly">
        <h1>Laboratorium: test strategii na historii</h1>
        <p>
          Tu widać, jak prosta strategia zachowywałaby się w przeszłości. Wynik historyczny nie
          przesądza o przyszłych wynikach.
        </p>
      </div>
      {!aktywa.ok ? (
        <StanBledu blad={aktywa.blad} sekcja="Lista aktywów" />
      ) : btc === undefined ? (
        <StanBrakDanych powod="Lista aktywów jest pusta, więc test nie ma na czym działać." />
      ) : (
        <FormularzStrategii aktywa={lista} poczatkowe={domyslne(btc.id, new Date())} />
      )}
    </>
  );
}
