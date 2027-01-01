import type { Metadata } from "next";
import Link from "next/link";
import { Czat } from "@/components/Czat";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { logowanieDostepne } from "@/lib/auth";
import { czasDanychSceny } from "@/lib/kino/czas";
import { pobierzUzytkownika } from "@/lib/sesja";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";

// Zapytaj rynek w kinowym frontendzie (plan zamiany, decyzja Z4): te same stany i ten sam czat
// co app/zapytaj/page.tsx, w scenie bez nowego miejsca w świecie (przygaszone tło Panoramy).
export async function generateMetadata(): Promise<Metadata> {
  const { s } = await slownik();
  return { title: s.zapytaj.tytul };
}
export const dynamic = "force-dynamic";

export default async function ZapytajKino() {
  const dostepne = logowanieDostepne();
  const [uzytkownik, czasDanych, { s }] = await Promise.all([
    dostepne ? pobierzUzytkownika() : Promise.resolve(null),
    Promise.all([strefaZadania(), slownik()]).then(([strefa, { jezyk }]) =>
      czasDanychSceny(strefa, undefined, jezyk),
    ),
    slownik(),
  ]);
  const t = s.zapytaj;
  return (
    <div data-widok="zapytaj" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj
          typ="zapytaj"
          napisy={{
            planBiura: s.rama.planBiura,
            doTresci: s.rama.doTresci,
            ilustracja: s.rama.ilustracja,
            sale: s.rama.sale,
          }}
        />
        <p className="kino-kicker">{t.kicker}</p>
        <h1 className="kino-h1" id="tytul-czatu">
          {t.h1}
        </h1>
        <div className="wynik-siatka">
          <Karta ikona="zapytaj" tytul={t.kartaZakres}>
            {t.kartaZakresOpis}
          </Karta>
          <Karta ikona="mozg" tytul={t.kartaZrodla}>
            {t.kartaZrodlaOpis}
          </Karta>
        </div>
        <p className="kino-drugorzedny">{t.bezPorad}</p>
      </header>
      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="tytul-czatu"
      >
        {!dostepne ? (
          <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
            <p>{t.bezLogowania}</p>
          </div>
        ) : uzytkownik === null ? (
          <div className="stan stan--pusty" data-stan="niezalogowany">
            <p>
              {t.niezalogowany} <Link href="/konto">{t.logowanie}</Link>
            </p>
          </div>
        ) : (
          <Czat napisy={{ ...t.czat, ladowanie: s.stany.ladowanie }} />
        )}
      </section>
      <MiejsceSceny miejsce="rozmowa" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
