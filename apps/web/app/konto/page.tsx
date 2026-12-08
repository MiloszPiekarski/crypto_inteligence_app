import type { Metadata } from "next";
import { wyloguj, zaloguj } from "@/app/konto/actions";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { UsunKonto } from "@/components/UsunKonto";
import { logowanieDostepne } from "@/lib/auth";
import { czasDanychSceny } from "@/lib/kino/czas";
import { pobierzUzytkownika } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";

// Konto w kinowym frontendzie (plan zamiany, decyzja Z4): te same akcje serwera, stany
// i usuwanie konta co app/konto/page.tsx, w scenie bez nowego miejsca w świecie.
export const metadata: Metadata = { title: "Konto", robots: { index: false } };
export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<{ blad?: string | string[]; usuniete?: string | string[] }> };

export default async function KontoKino({ searchParams }: Props) {
  const parametry = await searchParams;
  const dostepne = logowanieDostepne();
  const [uzytkownik, czasDanych] = await Promise.all([
    dostepne ? pobierzUzytkownika() : Promise.resolve(null),
    strefaZadania().then((strefa) => czasDanychSceny(strefa)),
  ]);
  return (
    <div className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <p className="kino-kicker">Logowanie · Konto</p>
        <h1 className="kino-h1" id="tytul-konta">
          Konto
        </h1>
        <p className="kino-drugorzedny">
          Konto daje dostęp do funkcji AI: czatu z pytaniami o rynek i opisu strategii słowami.
          Przegląd rynku, strony aktywów, laboratorium i metody działają bez logowania.
        </p>
      </header>
      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="tytul-konta"
      >
        {parametry.usuniete ? (
          <p className="stan stan--pusty" role="status" data-stan="usuniete">
            Konto zostało usunięte razem z danymi.
          </p>
        ) : null}
        {parametry.blad ? (
          <p className="stan stan--blad" role="alert" data-stan="blad">
            Logowanie się nie udało; ponowna próba jest możliwa od razu.
          </p>
        ) : null}
        {!dostepne ? (
          <div className="stos-maly" data-stan="logowanie-wylaczone">
            <button type="button" className="przycisk" disabled aria-describedby="powod-wylaczenia">
              Zaloguj przez Google
            </button>
            <p id="powod-wylaczenia" className="drugorzedny">
              Logowanie jest wyłączone na tym serwerze (brak konfiguracji klienta Google).
            </p>
          </div>
        ) : uzytkownik === null ? (
          <form action={zaloguj} data-stan="gosc">
            <button type="submit" className="przycisk przycisk--glowny">
              Zaloguj przez Google
            </button>
          </form>
        ) : (
          <div className="stos" data-stan="zalogowany">
            <dl className="dane-konta">
              <dt>Nazwa</dt>
              <dd>{uzytkownik.nazwa}</dd>
              <dt>E-mail</dt>
              <dd>{uzytkownik.email}</dd>
            </dl>
            <form action={wyloguj}>
              <button type="submit" className="przycisk">
                Wyloguj
              </button>
            </form>
            <div className="kino-strefa-usuwania">
              <UsunKonto />
            </div>
          </div>
        )}
      </section>
      <MiejsceSceny miejsce="konto" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
