import type { Metadata } from "next";
import Link from "next/link";
import {
  PanelWypisania,
  SekcjaKanaly,
  SekcjaReguly,
  SekcjaSkrzynka,
  SekcjaUstawienia,
} from "@/components/AlertyPanel";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { kursorSkrzynki, tokenWypisania } from "@/lib/alerty";
import { logowanieDostepne } from "@/lib/auth";
import { czasDanychSceny } from "@/lib/kino/czas";
import { pobierzUzytkownika } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";

// Alerty (E13, rozmowa 08 ścieżki produktu): skrzynka, reguły, kanały i ustawienia
// zalogowanego użytkownika oraz wypisanie z e-maili bez logowania (`?wypisz=<token>`, link
// `/alerty/wypisz?token=` przekierowuje tutaj). Zakładka sceny na tle Konta (bez nowego tła),
// sekcje w parametrze adresu jak w „Moje konto”; akcje w `app/alerty/akcje.ts`.
export const metadata: Metadata = { title: "Alerty", robots: { index: false } };
export const dynamic = "force-dynamic";

type Wartosc = string | string[] | undefined;
type Props = {
  searchParams: Promise<{ sekcja?: Wartosc; przed?: Wartosc; wypisz?: Wartosc }>;
};

const jeden = (w: Wartosc): string | undefined => (Array.isArray(w) ? w[0] : w);

const SEKCJE = [
  { klucz: "skrzynka", nazwa: "Skrzynka" },
  { klucz: "reguly", nazwa: "Reguły" },
  { klucz: "kanaly", nazwa: "Kanały" },
  { klucz: "ustawienia", nazwa: "Ustawienia" },
] as const;
type Sekcja = (typeof SEKCJE)[number]["klucz"];

export default async function Alerty({ searchParams }: Props) {
  const p = await searchParams;
  const dostepne = logowanieDostepne();
  const strefa = await strefaZadania();
  const wypisanie = jeden(p.wypisz);
  const [uzytkownik, czasDanych] = await Promise.all([
    dostepne && wypisanie === undefined ? pobierzUzytkownika() : Promise.resolve(null),
    czasDanychSceny(strefa),
  ]);
  const sekcja: Sekcja = SEKCJE.some((s) => s.klucz === jeden(p.sekcja))
    ? (jeden(p.sekcja) as Sekcja)
    : "skrzynka";

  return (
    <div data-widok="alerty" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj typ="alerty" />
        <p className="kino-kicker">Powiadomienia · Konto</p>
        <h1 className="kino-h1" id="tytul-alertow">
          Alerty
        </h1>
        <div className="wynik-siatka">
          <Karta ikona="alerty" tytul="Kiedy dostaniesz alert">
            Alert to wiadomość o fakcie z danych platformy, na przykład że cena przekroczyła
            ustawiony próg albo zmienił się stan rynku. Nie mówi, co zrobić.
          </Karta>
          <Karta ikona="zapytaj" tytul="Gdzie go odbierzesz">
            Alerty trafiają do skrzynki w panelu i do wybranych kanałów: e-mail, Telegram,
            przeglądarka.
          </Karta>
        </div>
      </header>

      {wypisanie !== undefined ? (
        <PanelWypisania token={tokenWypisania(wypisanie)} />
      ) : !dostepne ? (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-alerty-wylaczone"
        >
          <h2 id="tytul-alerty-wylaczone">Logowanie wyłączone</h2>
          <p className="drugorzedny" data-stan="logowanie-wylaczone">
            Alerty należą do konta, a logowanie jest wyłączone na tym serwerze. Przegląd rynku,
            strony aktywów i sygnały działają bez logowania.
          </p>
        </section>
      ) : uzytkownik === null ? (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-alerty-gosc"
        >
          <h2 id="tytul-alerty-gosc">Alerty wymagają konta</h2>
          <div className="stos-maly" data-stan="gosc">
            <p>
              Reguły, kanały i skrzynka alertów są zapisane na koncie. Po zalogowaniu wrócisz tu
              przez zakładkę Alerty.
            </p>
            <p>
              <Link href="/konto" className="przycisk przycisk--glowny">
                Zaloguj się w „Moje konto”
              </Link>
            </p>
          </div>
        </section>
      ) : (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-sekcji-alertow"
          data-stan="zalogowany"
        >
          <h2 id="tytul-sekcji-alertow">{SEKCJE.find((s) => s.klucz === sekcja)?.nazwa}</h2>
          <nav className="rzad" aria-label="Sekcje alertów">
            {SEKCJE.map((s) => (
              <Link
                key={s.klucz}
                href={s.klucz === "skrzynka" ? "/alerty" : `/alerty?sekcja=${s.klucz}`}
                className="przycisk przycisk--maly"
                aria-current={s.klucz === sekcja ? "true" : undefined}
              >
                {s.nazwa}
              </Link>
            ))}
          </nav>
          {sekcja === "reguly" ? (
            <SekcjaReguly strefa={strefa} />
          ) : sekcja === "kanaly" ? (
            <SekcjaKanaly strefa={strefa} />
          ) : sekcja === "ustawienia" ? (
            <SekcjaUstawienia />
          ) : (
            <SekcjaSkrzynka przed={kursorSkrzynki(jeden(p.przed))} strefa={strefa} />
          )}
        </section>
      )}
      <MiejsceSceny miejsce="konto" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
