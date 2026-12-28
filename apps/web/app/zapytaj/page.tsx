import type { Metadata } from "next";
import Link from "next/link";
import { Czat } from "@/components/Czat";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { logowanieDostepne } from "@/lib/auth";
import { czasDanychSceny } from "@/lib/kino/czas";
import { pobierzUzytkownika } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";

// Zapytaj rynek w kinowym frontendzie (plan zamiany, decyzja Z4): te same stany i ten sam czat
// co app/zapytaj/page.tsx, w scenie bez nowego miejsca w świecie (przygaszone tło Panoramy).
export const metadata: Metadata = { title: "Pytania o rynek" };
export const dynamic = "force-dynamic";

export default async function ZapytajKino() {
  const dostepne = logowanieDostepne();
  const [uzytkownik, czasDanych] = await Promise.all([
    dostepne ? pobierzUzytkownika() : Promise.resolve(null),
    strefaZadania().then((strefa) => czasDanychSceny(strefa)),
  ]);
  return (
    <div data-widok="zapytaj" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj typ="zapytaj" />
        <p className="kino-kicker">Czat · Pytania o rynek</p>
        <h1 className="kino-h1" id="tytul-czatu">
          Pytania o rynek (czat)
        </h1>
        <div className="wynik-siatka">
          <Karta ikona="zapytaj" tytul="Zakres pytań">
            Czat odpowiada na pytania o rynek i ceny aktywów, o to, jak działa platforma, oraz o
            pojęcia ze świata kryptowalut.
          </Karta>
          <Karta ikona="mozg" tytul="Źródła odpowiedzi">
            Odpowiedź z danych platformy pokazuje, z których danych korzystał i do których dowodów
            prowadzi; odpowiedź z wiedzy ogólnej ma etykietę „Wiedza ogólna” i nie zawiera liczb z
            danych platformy.
          </Karta>
        </div>
        <p className="kino-drugorzedny">Porad finansowych czat nie daje.</p>
      </header>
      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="tytul-czatu"
      >
        {!dostepne ? (
          <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
            <p>
              Czat wymaga konta, a logowanie jest wyłączone na tym serwerze (brak konfiguracji
              klienta Google i poczty).
            </p>
          </div>
        ) : uzytkownik === null ? (
          <div className="stan stan--pusty" data-stan="niezalogowany">
            <p>
              Czat jest dostępny po zalogowaniu (limit pytań liczony na konto).{" "}
              <Link href="/konto">Logowanie i nowe konto</Link>
            </p>
          </div>
        ) : (
          <Czat />
        )}
      </section>
      <MiejsceSceny miejsce="rozmowa" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
