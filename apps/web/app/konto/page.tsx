import type { Metadata } from "next";
import { UsunKonto } from "@/components/UsunKonto";
import { logowanieDostepne } from "@/lib/auth";
import { pobierzUzytkownika } from "@/lib/sesja";
import { wyloguj, zaloguj } from "./actions";

export const metadata: Metadata = { title: "Konto", robots: { index: false } };
export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<{ blad?: string | string[]; usuniete?: string | string[] }> };

export default async function Konto({ searchParams }: Props) {
  const parametry = await searchParams;
  const dostepne = logowanieDostepne();
  const uzytkownik = dostepne ? await pobierzUzytkownika() : null;
  return (
    <section className="stos" aria-labelledby="tytul-konta">
      <h1 id="tytul-konta">Konto</h1>
      <p>
        Konto daje dostęp do funkcji AI: czatu z pytaniami o rynek i opisu strategii słowami.
        Przegląd rynku, strony aktywów, laboratorium i metody działają bez logowania.
      </p>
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
          <UsunKonto />
        </div>
      )}
    </section>
  );
}
