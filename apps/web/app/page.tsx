import type { Metadata } from "next";
import Link from "next/link";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { pobierzPrzeglad } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { rezim } from "@/lib/etykiety";
import { cena, czas, koniecSwiecy, zmiana } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { podsumowanie, type Wiersz, wiersze } from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";

// Strona główna (poprawki interfejsu 10.12.2026, punkt 1; docs/frontend-kinowy/spojnosc.md,
// „Strona główna”): pierwsze wejście wita intro z kozą (bez intro: `?intro=0`), potem jedno
// zdanie o tym, czym jest GoatCash, pasek danych na żywo z API (te same liczby co Przegląd
// rynku), „Jak to działa”, karty funkcji, „Uczciwie” i najczęstsze pytania. Przegląd rynku
// jest pod `/rynek`. Zero liczb wymyślonych na stronie: wszystkie z `/v1/overview`.

export const metadata: Metadata = {
  title: { absolute: pageTitle() },
};

const KOD = "https://github.com/MiloszPiekarski/crypto_inteligence_app";

const KROKI = [
  {
    ikona: "⇅",
    tytul: "Dane z giełd",
    opis: "Co godzinę pobieramy ceny i obroty 20 kryptowalut z OKX i Bybit i sprawdzamy, czy są kompletne.",
  },
  {
    ikona: "◎",
    tytul: "Agenci AI",
    opis: "Kilka niezależnych modeli ocenia każdą parę: trend, ryzyko, stan rynku, podobne sytuacje z historii i model uczenia maszynowego.",
  },
  {
    ikona: "◇",
    tytul: "Ocena i ryzyko",
    opis: "Łączymy ich wyniki w możliwe ceny na 24 h, szansę wzrostu i poziom ryzyka. Gdy modele nie mają przewagi, piszemy to wprost.",
  },
  {
    ikona: "✓",
    tytul: "Ty decydujesz",
    opis: "Pokazujemy dowody i trafność modeli. Nie podpowiadamy, co zrobić z pieniędzmi.",
  },
] as const;

const KARTY = [
  {
    href: "/rynek",
    tytul: "Przegląd rynku",
    opis: "Wszystkie pary na jednym ekranie: zmiana ceny w 24 h, ryzyko i stan rynku.",
  },
  {
    href: "/zapytaj",
    tytul: "Zapytaj rynek",
    opis: "Zadaj pytanie zwykłymi słowami, np. „dlaczego BTC spadł?”. Odpowiedź tylko z naszych danych.",
  },
  {
    href: "/laboratorium",
    tytul: "Laboratorium strategii",
    opis: "Test prostej strategii na historii cen, w porównaniu z samym posiadaniem aktywa.",
  },
  {
    href: "/metody",
    tytul: "Trafność modeli",
    opis: "Jak często modele miały rację w przeszłości i na żywo. Także wtedy, gdy wypadają słabo.",
  },
] as const;

const FAQ = [
  {
    pytanie: "Czy GoatCash podpowiada, co zrobić?",
    odpowiedz:
      "Nie. Pokazujemy, co wynika z danych i jak pewne są modele, bez porad. Decyzja zawsze jest Twoja.",
  },
  {
    pytanie: "Skąd są dane?",
    odpowiedz:
      "Ceny i obroty pochodzą z publicznych API giełd OKX i Bybit, nazwy aktywów z CoinGecko. Dane odświeżamy co godzinę.",
  },
  {
    pytanie: "Dlaczego szansa wzrostu jest często blisko 50%?",
    odpowiedz:
      "Bo w ciągu doby ruch ceny kryptowalut jest w dużej mierze przypadkowy i uczciwy model to pokazuje. Dlatego obok szansy podajemy zakres możliwych cen i ryzyko, a w zakładce Trafność modeli to, jak modele sprawdzały się do tej pory.",
  },
  {
    pytanie: "Czy muszę zakładać konto?",
    odpowiedz:
      "Nie. Przegląd rynku, strony aktywów, laboratorium i trafność modeli działają bez konta. Konto (logowanie Google) jest potrzebne tylko do czatu i opisywania strategii słowami.",
  },
  {
    pytanie: "Ile to kosztuje?",
    odpowiedz: "Nic. GoatCash jest darmowy, a jego kod jest otwarty (licencja AGPL-3.0).",
  },
  {
    pytanie: "Czy GoatCash czyta wiadomości i media społecznościowe?",
    odpowiedz:
      "Nie. Analizujemy tylko ceny i obroty z giełd. Gdy pytasz, dlaczego cena spadła, odpowiadamy z danych (skala ruchu, zmienność, stan rynku), a nie z wiadomości.",
  },
] as const;

function Para({ w }: { w: Wiersz | undefined }) {
  if (!w) return null;
  const z = w.zmiana === null ? null : zmiana(w.zmiana);
  return (
    <div className="kino-start__dana" data-testid={`start-${w.symbol}`}>
      <dt>{w.symbol}</dt>
      <dd>
        <span className="liczby">{cena(w.cena)} USDT</span>{" "}
        {z ? (
          <span className={`liczby kierunek-${z.kierunek}`} title="zmiana ceny w ostatnich 24 h">
            {z.tekst} <span className="tylko-czytnik">({z.czytnik}) w 24 h</span>
          </span>
        ) : (
          <span className="drugorzedny">zmiana: brak danych</span>
        )}
      </dd>
    </div>
  );
}

export default async function StronaGlowna({
  searchParams,
}: {
  searchParams: Promise<{ intro?: string | string[] }>;
}) {
  const { intro } = await searchParams;
  const teraz = new Date();
  const strefa = await strefaZadania();
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa);
  const btc = w.find((x) => x.symbol === "BTC");
  const eth = w.find((x) => x.symbol === "ETH");

  return (
    <>
      <div className="kino-tresc">
        <header className="kino-tytul kino-tytul--scena kino-start__hero">
          <p className="kino-kicker">GoatCash · darmowa analiza rynku kryptowalut</p>
          <h1 className="kino-h1">Zrozum rynek kryptowalut, zanim podejmiesz decyzję</h1>
          <p className="kino-lead">
            Co godzinę sprawdzamy 20 kryptowalut i mówimy zwykłymi słowami, co może się stać z ceną
            w ciągu doby, jak duże jest ryzyko i jak często nasze modele miały rację.
          </p>
          <p className="kino-start__przyciski">
            <Link href="/rynek" className="przycisk przycisk--glowny">
              Przegląd rynku
            </Link>
            <Link href="/zapytaj" className="przycisk">
              Zapytaj rynek
            </Link>
          </p>
        </header>

        <section
          className="kino-panel kino-start__pasek"
          data-kino-panel
          aria-label="Rynek teraz"
          data-testid="start-pasek"
        >
          {p ? (
            <dl className="kino-start__dane">
              <Para w={btc} />
              <Para w={eth} />
              <div className="kino-start__dana">
                <dt>Ostatnie 24 h</dt>
                <dd>
                  <span className="kierunek-wzrost">▲ {p.rosnace} rośnie</span>{" "}
                  <span className="kierunek-spadek">▼ {p.spadajace} spada</span>
                  {p.bezZmiany > 0 ? (
                    <span className="kierunek-neutralny"> ■ {p.bezZmiany} bez zmiany</span>
                  ) : null}
                </dd>
              </div>
              <div className="kino-start__dana">
                <dt>Stan rynku (BTC)</dt>
                <dd>{p.rezimBtc ? rezim(p.rezimBtc) : "brak aktualnej oceny"}</dd>
              </div>
              <div className="kino-start__dana">
                <dt>Dane na</dt>
                <dd className="liczby">
                  {ostatniaSwieca ? czas(koniecSwiecy(ostatniaSwieca), strefa) : "czas nieznany"}
                </dd>
              </div>
            </dl>
          ) : przeglad.ok ? (
            <StanBrakDanych
              tytul="Brak danych rynkowych"
              powod="Pasek pokaże ceny, gdy pojawią się pierwsze pełne godziny danych."
            />
          ) : (
            <StanBledu blad={przeglad.blad} sekcja="Rynek teraz" />
          )}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="start-jak">
          <h2 id="start-jak" className="kino-h3">
            Jak to działa
          </h2>
          <ol className="kino-start__kroki">
            {KROKI.map((k, i) => (
              <li key={k.tytul} className="kino-start__krok">
                <span className="kino-start__ikona" aria-hidden="true">
                  {k.ikona}
                </span>
                <h3>
                  <span className="tylko-czytnik">Krok {i + 1}: </span>
                  {k.tytul}
                </h3>
                <p className="drugorzedny">{k.opis}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-label="Funkcje GoatCash" className="kino-start__karty">
          {KARTY.map((k) => (
            <Link
              key={k.href}
              href={k.href}
              className="kino-panel kino-start__karta"
              data-kino-panel
            >
              <h2 className="kino-h3">{k.tytul} →</h2>
              <p className="drugorzedny">{k.opis}</p>
            </Link>
          ))}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="start-uczciwie">
          <h2 id="start-uczciwie" className="kino-h3">
            Uczciwie
          </h2>
          <ul className="lista">
            <li>
              Kierunku ceny na dobę nikt nie zna na pewno. Gdy nasze modele nie mają przewagi,
              piszemy „brak przewagi”, a nie zgadujemy.
            </li>
            <li>
              Trafność modeli pokazujemy publicznie, także na prognozach sprawdzonych na żywo, a nie
              tylko na historii.
            </li>
            <li>
              Liczby w odpowiedziach czatu są sprawdzane z danymi; zdanie z liczbą, której nie ma w
              danych, nie trafia do Ciebie.
            </li>
            <li>Pokazujemy informacje, bez porad. Decyzje są Twoje.</li>
          </ul>
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="start-faq">
          <h2 id="start-faq" className="kino-h3">
            Najczęstsze pytania
          </h2>
          {FAQ.map((f) => (
            <details key={f.pytanie} className="kino-start__faq">
              <summary>{f.pytanie}</summary>
              <p>{f.odpowiedz}</p>
            </details>
          ))}
        </section>

        <nav className="kino-start__stopka drugorzedny" aria-label="Informacje">
          <Link href="/prywatnosc">Polityka prywatności</Link>
          <a href={KOD} rel="noreferrer">
            Kod na GitHubie
          </a>
          <a href={`${KOD}/blob/main/LICENSE`} rel="noreferrer">
            Licencja AGPL-3.0
          </a>
          <span>Informacje, bez porad.</span>
        </nav>
      </div>
      <MiejsceSceny
        miejsce="start"
        intro={intro !== "0"}
        dane={{ ryzyko: null, stozek: null, czasDanych, gran: null }}
      />
    </>
  );
}
