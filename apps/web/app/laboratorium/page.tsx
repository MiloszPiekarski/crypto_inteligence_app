import type { Metadata } from "next";
import Link from "next/link";
import { FormularzStrategii } from "@/components/FormularzStrategii";
import { GeneratorStrategii } from "@/components/GeneratorStrategii";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { pobierzAktywa } from "@/lib/api";
import { logowanieDostepne } from "@/lib/auth";
import { domyslne } from "@/lib/laboratorium";
import { pobierzUzytkownika } from "@/lib/sesja";

export const metadata: Metadata = { title: "Laboratorium" };

export default async function Laboratorium() {
  const aktywa = await pobierzAktywa();
  const lista = aktywa.ok
    ? [...aktywa.data.items].sort((a, b) => a.symbol.localeCompare(b.symbol))
    : [];
  const btc = lista.find((a) => a.symbol === "BTC") ?? lista[0];
  const dostepne = logowanieDostepne();
  const uzytkownik = dostepne ? await pobierzUzytkownika() : null;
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
      <section className="stos" aria-labelledby="generator-tytul" data-testid="sekcja-generatora">
        <div className="stos-maly">
          <h2 id="generator-tytul">Strategia opisana słowami</h2>
          <p>
            Opis jednym zdaniem zamienia się w konfigurację testu do sprawdzenia; test rusza dopiero
            po potwierdzeniu podglądu.
          </p>
        </div>
        {!dostepne ? (
          <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
            <p>
              Opis słowami wymaga konta, a logowanie jest wyłączone na tym serwerze (brak
              konfiguracji klienta Google). Formularz wyżej działa bez konta.
            </p>
          </div>
        ) : uzytkownik === null ? (
          <div className="stan stan--pusty" data-stan="niezalogowany">
            <p>
              Opis słowami jest dostępny po zalogowaniu (limit liczony na konto).{" "}
              <Link href="/konto">Logowanie przez Google</Link>
            </p>
          </div>
        ) : !aktywa.ok || lista.length === 0 ? null : (
          <GeneratorStrategii aktywa={lista} />
        )}
      </section>
    </>
  );
}
