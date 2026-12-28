import type { Metadata } from "next";
import { cookies } from "next/headers";
import Link from "next/link";
import { wyloguj, zaloguj } from "@/app/konto/actions";
import { kodLogowania } from "@/app/konto/drugi-skladnik-akcje";
import { ustawKapital } from "@/app/konto/kapital-akcje";
import {
  potwierdzEmail,
  ustawNoweHaslo,
  zalogujEmailem,
  zamowNoweHaslo,
  zarejestruj,
} from "@/app/konto/konto-akcje";
import { FormularzKonta, Pole } from "@/components/FormularzKonta";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { LogowaniePasskey } from "@/components/konto/DrugiSkladnik";
import { SekcjaBezpieczenstwo, SekcjaDane, SekcjaProfil } from "@/components/konto/Sekcje";
import {
  AdminWymagaSilnegoLogowania,
  KontoZablokowane,
  SekcjaAdmin,
  SekcjaZgody,
} from "@/components/konto/Ustawienia";
import { pobierzKonto } from "@/lib/api";
import {
  daneTokenu,
  emailDostepny,
  googleDostepne,
  HASLO_MAX,
  HASLO_MIN,
  logowanieDostepne,
} from "@/lib/auth";
import { cenaZLiczby, procent } from "@/lib/format";
import { czasDanychSceny } from "@/lib/kino/czas";
import { pobierzKontoPanelu } from "@/lib/konto";
import { kursorAudytu, kursorKont } from "@/lib/profil";
import { daneDlaApi } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";
import { kapitalZCiasteczka } from "@/lib/sygnaly";

// „Moje konto” w kinowym frontendzie (prośba właściciela 08.12.2026, ADR-0004 „Zmiany”):
// logowanie Google i e-mailem, rejestracja, nowe hasło, potwierdzenie adresu, a po zalogowaniu
// sekcje Profil, Bezpieczeństwo i Dane. Jedna strona z parametrami adresu (zakładka sceny
// `/konto`, test spójności kina), akcje serwera w `actions.ts` i `konto-akcje.ts`.
export const metadata: Metadata = { title: "Moje konto", robots: { index: false } };
export const dynamic = "force-dynamic";

type Wartosc = string | string[] | undefined;
type Props = {
  searchParams: Promise<{
    blad?: Wartosc;
    error?: Wartosc;
    usuniete?: Wartosc;
    widok?: Wartosc;
    sekcja?: Wartosc;
    potwierdz?: Wartosc;
    haslo?: Wartosc;
    komunikat?: Wartosc;
    po?: Wartosc;
    przed?: Wartosc;
  }>;
};

const jeden = (w: Wartosc): string | undefined => (Array.isArray(w) ? w[0] : w);

const KOMUNIKATY: Record<string, string> = {
  "haslo-ustawione":
    "Nowe hasło ustawione; wszystkie urządzenia zostały wylogowane. Logowanie nowym hasłem jest możliwe od razu.",
  "adres-potwierdzony": "Adres e-mail potwierdzony; logowanie adresem i hasłem jest już możliwe.",
  "link-na-nowy-adres":
    "Zmiana potwierdzona z dotychczasowego adresu; link potwierdzający trafił na nowy adres (ważny godzinę).",
  "adres-zmieniony": "Adres e-mail konta zmieniony.",
  "haslo-zmienione": "Hasło zmienione; pozostałe urządzenia zostały wylogowane.",
  "google-polaczone": "Konto Google połączone; logowanie przez Google prowadzi do tego konta.",
};

function bladLogowania(blad: string | undefined, kod: string | undefined): string | null {
  if (!blad && !kod) return null;
  if (kod === "account_not_linked")
    return "Konto z tym adresem e-mail już istnieje, ale nie jest połączone z Google (albo jego adres nie jest jeszcze potwierdzony). Po zalogowaniu e-mailem i hasłem połączenie z Google jest w sekcji „Bezpieczeństwo”; przy niepamiętanym haśle pomaga zakładka „Nowe hasło”.";
  if (blad === "google")
    return "Połączenie z Google się nie udało; konto zostało bez zmian, ponowna próba jest możliwa od razu.";
  return "Logowanie się nie udało; ponowna próba jest możliwa od razu.";
}

// „Administrator” tylko dla roli `admin` z `GET /v1/me` (pełny E6, rozmowa 02); API i tak
// odrzuca każde zapytanie administratora od innej roli (403), panel tylko ukrywa sekcję.
const SEKCJE = [
  { klucz: "profil", nazwa: "Profil" },
  { klucz: "bezpieczenstwo", nazwa: "Bezpieczeństwo" },
  { klucz: "zgody", nazwa: "Zgody" },
  { klucz: "dane", nazwa: "Dane" },
  { klucz: "admin", nazwa: "Administrator" },
] as const;
type Sekcja = (typeof SEKCJE)[number]["klucz"];

const WIDOKI = [
  { klucz: "logowanie", nazwa: "Logowanie", adres: "/konto" },
  { klucz: "rejestracja", nazwa: "Nowe konto", adres: "/konto?widok=rejestracja" },
  { klucz: "reset", nazwa: "Nowe hasło", adres: "/konto?widok=reset" },
] as const;
type Widok = (typeof WIDOKI)[number]["klucz"];

const OPIS_HASLA = `Od ${HASLO_MIN} do ${HASLO_MAX} znaków; dłuższa fraza z kilku słów jest bezpieczniejsza od krótkiego hasła ze znakami specjalnymi.`;

export default async function Konto({ searchParams }: Props) {
  const p = await searchParams;
  const dostepne = logowanieDostepne();
  const email = dostepne && emailDostepny();
  const google = dostepne && googleDostepne();
  const strefa = await strefaZadania();
  const kapital = kapitalZCiasteczka((await cookies()).get("gc_kapital")?.value);
  const [konto, czasDanych] = await Promise.all([
    dostepne ? pobierzKontoPanelu() : Promise.resolve(null),
    czasDanychSceny(strefa),
  ]);
  const komunikat = KOMUNIKATY[jeden(p.komunikat) ?? ""];
  const blad = bladLogowania(jeden(p.blad), jeden(p.error));
  const tokenPotwierdzenia = email ? jeden(p.potwierdz) : undefined;
  const tokenHasla = email ? jeden(p.haslo) : undefined;
  const t = tokenPotwierdzenia ? daneTokenu(tokenPotwierdzenia) : {};
  const adresPotwierdzenia = t.rodzaj === "change-email-verification" ? t.nowy : t.email;
  // profil z API (rola, blokada, ustawienia); bez sesji albo przy awarii API: bez sekcji
  // administratora, a ustawienia profilu pokazują stan błędu
  const api = konto ? await daneDlaApi() : null;
  const profil = api ? await pobierzKonto(api) : null;
  const admin = profil?.ok === true && profil.data.role === "admin";
  const zablokowane = profil?.ok === true && profil.data.blocked;
  const sekcje = SEKCJE.filter((s) => s.klucz !== "admin" || admin);
  const sekcja: Sekcja = sekcje.some((s) => s.klucz === jeden(p.sekcja))
    ? (jeden(p.sekcja) as Sekcja)
    : "profil";
  const widok: Widok =
    email && WIDOKI.some((w) => w.klucz === jeden(p.widok))
      ? (jeden(p.widok) as Widok)
      : "logowanie";

  return (
    <div data-widok="konto" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj typ="konto" />
        <p className="kino-kicker">Logowanie · Konto</p>
        <h1 className="kino-h1" id="tytul-konta">
          Moje konto
        </h1>
        <div className="wynik-siatka">
          <Karta ikona="mozg" tytul="Z kontem">
            Konto daje dostęp do funkcji AI: czatu z pytaniami o rynek i opisu strategii słowami.
          </Karta>
          <Karta ikona="rynek" tytul="Bez logowania">
            Przegląd rynku, strony aktywów, laboratorium i metody działają bez logowania.
          </Karta>
        </div>
      </header>

      {jeden(p.usuniete) ? (
        <p className="stan stan--pusty" role="status" data-stan="usuniete">
          Konto zostało usunięte razem z danymi.
        </p>
      ) : null}
      {komunikat ? (
        <p className="stan stan--pusty" role="status" data-stan="komunikat">
          {komunikat}
        </p>
      ) : null}
      {blad ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {blad}
        </p>
      ) : null}

      {tokenPotwierdzenia ? (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-potwierdzenia"
        >
          <h2 id="tytul-potwierdzenia">Potwierdzenie adresu e-mail</h2>
          {/* adres z treści linku (recenzja „Moje konto”, R5): widać, które konto jest
              potwierdzane, zanim cokolwiek się zmieni */}
          {adresPotwierdzenia ? (
            <p data-testid="potwierdzany-adres">
              Adres: <strong>{adresPotwierdzenia}</strong>
            </p>
          ) : null}
          <p className="drugorzedny">
            Przycisk poniżej kończy potwierdzenie adresu z wiadomości (link jest ważny godzinę). Po
            potwierdzeniu logowanie odbywa się adresem i hasłem.
          </p>
          <FormularzKonta
            akcja={potwierdzEmail}
            etykieta="Potwierdzenie adresu e-mail"
            przycisk="Potwierdź adres e-mail"
            glowny
            testId="potwierdzenie-adresu"
          >
            <input type="hidden" name="token" value={tokenPotwierdzenia} />
          </FormularzKonta>
        </section>
      ) : null}

      {tokenHasla ? (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-nowego-hasla"
        >
          <h2 id="tytul-nowego-hasla">Ustawienie nowego hasła</h2>
          <FormularzKonta
            akcja={ustawNoweHaslo}
            etykieta="Ustawienie nowego hasła"
            przycisk="Ustaw nowe hasło"
            glowny
            testId="nowe-haslo"
          >
            <input type="hidden" name="token" value={tokenHasla} />
            <Pole
              formularz="nowe"
              nazwa="haslo"
              etykieta="Nowe hasło"
              typ="password"
              autouzupelnianie="new-password"
              min={HASLO_MIN}
              maks={HASLO_MAX}
              opis={OPIS_HASLA}
            />
            <Pole
              formularz="nowe"
              nazwa="haslo-powtorzone"
              etykieta="Nowe hasło jeszcze raz"
              typ="password"
              autouzupelnianie="new-password"
              min={HASLO_MIN}
              maks={HASLO_MAX}
            />
          </FormularzKonta>
        </section>
      ) : null}

      {!dostepne ? (
        <section
          className="kino-panel kino-panel--czytanie stos"
          data-kino-panel
          aria-labelledby="tytul-wejscia"
        >
          <h2 id="tytul-wejscia">Logowanie</h2>
          <div className="stos-maly" data-stan="logowanie-wylaczone">
            <button type="button" className="przycisk" disabled aria-describedby="powod-wylaczenia">
              Zaloguj przez Google
            </button>
            <p id="powod-wylaczenia" className="drugorzedny">
              Logowanie jest wyłączone na tym serwerze (brak konfiguracji klienta Google i poczty).
            </p>
          </div>
        </section>
      ) : konto === null ? (
        tokenHasla ? null : (
          <section
            className="kino-panel kino-panel--czytanie stos"
            data-kino-panel
            aria-labelledby="tytul-wejscia"
          >
            <h2 id="tytul-wejscia">{WIDOKI.find((w) => w.klucz === widok)?.nazwa}</h2>
            <div className="stos" data-stan="gosc">
              {email ? (
                <nav className="rzad" aria-label="Dostęp do konta">
                  {WIDOKI.map((w) => (
                    <Link
                      key={w.klucz}
                      href={w.adres}
                      className="przycisk przycisk--maly"
                      aria-current={w.klucz === widok ? "true" : undefined}
                    >
                      {w.nazwa}
                    </Link>
                  ))}
                </nav>
              ) : null}
              {email && jeden(p.widok) === "kod" ? (
                <FormularzKonta
                  akcja={kodLogowania}
                  etykieta="Kod weryfikacji dwuetapowej"
                  przycisk="Potwierdź kod"
                  glowny
                  testId="logowanie-kod"
                >
                  <Pole
                    formularz="kod"
                    nazwa="kod"
                    etykieta="Kod z aplikacji (6 cyfr) albo kod zapasowy"
                    autouzupelnianie="one-time-code"
                    maks={40}
                  />
                </FormularzKonta>
              ) : null}
              {widok === "logowanie" && jeden(p.widok) !== "kod" ? <LogowaniePasskey /> : null}
              {email && widok === "logowanie" && jeden(p.widok) !== "kod" ? (
                <FormularzKonta
                  akcja={zalogujEmailem}
                  etykieta="Logowanie e-mailem"
                  przycisk="Zaloguj"
                  glowny
                  testId="logowanie-email"
                >
                  <Pole
                    formularz="logowanie"
                    nazwa="email"
                    etykieta="Adres e-mail"
                    typ="email"
                    autouzupelnianie="email"
                    maks={254}
                  />
                  <Pole
                    formularz="logowanie"
                    nazwa="haslo"
                    etykieta="Hasło"
                    typ="password"
                    autouzupelnianie="current-password"
                    maks={HASLO_MAX}
                  />
                </FormularzKonta>
              ) : null}
              {email && widok === "rejestracja" ? (
                <FormularzKonta
                  akcja={zarejestruj}
                  etykieta="Zakładanie konta"
                  przycisk="Załóż konto"
                  glowny
                  testId="rejestracja"
                >
                  <Pole
                    formularz="rejestracja"
                    nazwa="nazwa"
                    etykieta="Nazwa (widoczna tylko na koncie)"
                    autouzupelnianie="name"
                    maks={100}
                  />
                  <Pole
                    formularz="rejestracja"
                    nazwa="email"
                    etykieta="Adres e-mail"
                    typ="email"
                    autouzupelnianie="email"
                    maks={254}
                  />
                  <Pole
                    formularz="rejestracja"
                    nazwa="haslo"
                    etykieta="Hasło"
                    typ="password"
                    autouzupelnianie="new-password"
                    min={HASLO_MIN}
                    maks={HASLO_MAX}
                    opis={OPIS_HASLA}
                  />
                  <Pole
                    formularz="rejestracja"
                    nazwa="haslo-powtorzone"
                    etykieta="Hasło jeszcze raz"
                    typ="password"
                    autouzupelnianie="new-password"
                    min={HASLO_MIN}
                    maks={HASLO_MAX}
                  />
                  <p className="drugorzedny">
                    Logowanie jest możliwe po potwierdzeniu adresu linkiem z wiadomości. Jakie dane
                    przechowuje konto i jak je usunąć:{" "}
                    <Link href="/prywatnosc">polityka prywatności</Link>.
                  </p>
                </FormularzKonta>
              ) : null}
              {email && widok === "reset" ? (
                <FormularzKonta
                  akcja={zamowNoweHaslo}
                  etykieta="Zamówienie linku do nowego hasła"
                  przycisk="Wyślij link"
                  glowny
                  testId="reset-hasla"
                >
                  <p className="drugorzedny">
                    Link do ustawienia nowego hasła trafia na adres konta; działa także dla kont
                    założonych przez Google (ustawia pierwsze hasło).
                  </p>
                  <Pole
                    formularz="reset"
                    nazwa="email"
                    etykieta="Adres e-mail"
                    typ="email"
                    autouzupelnianie="email"
                    maks={254}
                  />
                </FormularzKonta>
              ) : null}
              {!email ? (
                <p className="drugorzedny" data-stan="email-wylaczony">
                  Rejestracja i logowanie e-mailem są wyłączone na tym serwerze (brak konfiguracji
                  poczty).
                </p>
              ) : null}
              {google && widok !== "reset" ? (
                <form action={zaloguj} className="stos-maly kino-strefa-usuwania">
                  {email ? <p className="drugorzedny">Albo bez hasła, kontem Google:</p> : null}
                  <button
                    type="submit"
                    className={email ? "przycisk" : "przycisk przycisk--glowny"}
                  >
                    Zaloguj przez Google
                  </button>
                </form>
              ) : null}
            </div>
          </section>
        )
      ) : (
        <div className="stos" data-stan="zalogowany">
          {zablokowane ? <KontoZablokowane /> : null}
          <section
            className="kino-panel kino-panel--czytanie stos"
            data-kino-panel
            aria-labelledby="tytul-sekcji"
          >
            <div className="rzad rzad--miedzy">
              <h2 id="tytul-sekcji">{SEKCJE.find((s) => s.klucz === sekcja)?.nazwa}</h2>
              <form action={wyloguj}>
                <button type="submit" className="przycisk">
                  Wyloguj
                </button>
              </form>
            </div>
            <nav className="rzad" aria-label="Sekcje konta">
              {sekcje.map((s) => (
                <Link
                  key={s.klucz}
                  href={s.klucz === "profil" ? "/konto" : `/konto?sekcja=${s.klucz}`}
                  className="przycisk przycisk--maly"
                  aria-current={s.klucz === sekcja ? "true" : undefined}
                >
                  {s.nazwa}
                </Link>
              ))}
            </nav>
            {sekcja === "profil" ? (
              <SekcjaProfil konto={konto} strefa={strefa} email={email} profil={profil} />
            ) : sekcja === "bezpieczenstwo" ? (
              <SekcjaBezpieczenstwo konto={konto} strefa={strefa} email={email} google={google} />
            ) : sekcja === "zgody" ? (
              <SekcjaZgody strefa={strefa} zablokowane={zablokowane} />
            ) : sekcja === "admin" && !konto.silneLogowanie ? (
              <AdminWymagaSilnegoLogowania haslo={konto.haslo} totp={konto.totp} />
            ) : sekcja === "admin" ? (
              <SekcjaAdmin
                strefa={strefa}
                po={kursorKont(jeden(p.po))}
                przed={kursorAudytu(jeden(p.przed))}
                mojeId={profil?.ok ? (profil.data.id ?? null) : null}
              />
            ) : (
              <SekcjaDane strefa={strefa} zablokowane={zablokowane} />
            )}
          </section>
        </div>
      )}
      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="kapital-tytul"
        data-testid="kapital"
      >
        <h2 id="kapital-tytul" className="kino-h3">
          Kapitał i ryzyko na transakcję
        </h2>
        <p className="drugorzedny">
          Z tych liczb plan transakcji na stronie waluty liczy, ile waluty kupić albo sprzedać:
          strata na stopie to ryzyko razy kapitał (bez dźwigni). Zapis tylko w tej przeglądarce, bez
          konta.
          {kapital
            ? ` Teraz: ${cenaZLiczby(kapital.kapital)} USDT, ryzyko ${procent(kapital.ryzyko)}.`
            : ""}
        </p>
        <FormularzKonta akcja={ustawKapital} etykieta="Kapitał i ryzyko" przycisk="Zapisz">
          <Pole
            formularz="kapital"
            nazwa="kapital"
            etykieta="Kapitał (USDT)"
            autouzupelnianie="off"
            wartosc={kapital ? String(kapital.kapital) : "1000"}
          />
          <Pole
            formularz="kapital"
            nazwa="ryzyko"
            etykieta="Ryzyko na transakcję (%)"
            autouzupelnianie="off"
            wartosc={kapital ? String(kapital.ryzyko * 100) : "1"}
            opis="Typowo 0,5–2%; najwyżej 5%."
          />
        </FormularzKonta>
      </section>
      <MiejsceSceny miejsce="konto" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
