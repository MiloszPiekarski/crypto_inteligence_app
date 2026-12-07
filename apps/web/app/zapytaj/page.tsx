import type { Metadata } from "next";
import Link from "next/link";
import { Czat } from "@/components/Czat";
import { logowanieDostepne } from "@/lib/auth";
import { pobierzUzytkownika } from "@/lib/sesja";

export const metadata: Metadata = { title: "Pytania o rynek" };
export const dynamic = "force-dynamic";

export default async function Zapytaj() {
  const dostepne = logowanieDostepne();
  const uzytkownik = dostepne ? await pobierzUzytkownika() : null;
  return (
    <section className="stos" aria-labelledby="tytul-czatu">
      <div className="stos-maly">
        <h1 id="tytul-czatu">Pytania o rynek (czat)</h1>
        <p>
          Czat odpowiada na pytania o aktywa z obserwowanej listy na podstawie ocen, dowodów agentów
          i metryk platformy. Każda odpowiedź pokazuje, z których danych korzystał i do których
          dowodów prowadzi.
        </p>
      </div>
      {!dostepne ? (
        <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
          <p>
            Czat wymaga konta, a logowanie jest wyłączone na tym serwerze (brak konfiguracji klienta
            Google).
          </p>
        </div>
      ) : uzytkownik === null ? (
        <div className="stan stan--pusty" data-stan="niezalogowany">
          <p>
            Czat jest dostępny po zalogowaniu (limit pytań liczony na konto).{" "}
            <Link href="/konto">Logowanie przez Google</Link>
          </p>
        </div>
      ) : (
        <Czat />
      )}
    </section>
  );
}
