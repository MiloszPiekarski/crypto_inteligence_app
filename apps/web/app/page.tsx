import type { Metadata } from "next";
import Link from "next/link";
import { preload } from "react-dom";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokaz } from "@/components/kino/Pokaz";
import { Pokoj } from "@/components/kino/Pokoj";
import { PoleGwiazd } from "@/components/kino/PoleGwiazd";
import { Tabela } from "@/components/kino/Tabela";
import { WirtualneBiuro } from "@/components/kino/WirtualneBiuro";
import { Udzial } from "@/components/kino/Wskazniki";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { pobierzDziennikSygnalow, pobierzPrzeglad, pobierzSygnaly } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { rezim, TOKEN_RYZYKA } from "@/lib/etykiety";
import { cena, cenaZLiczby, czas, koniecSwiecy, procent, zmiana } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import {
  pary,
  paryKarty,
  podsumowanie,
  RYNKI,
  rynkiStrony,
  type Wiersz,
  wiersze,
  zakladkaRynkow,
} from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";
import { czynnosc, OPIS_TESTOWEGO, wynikProcent } from "@/lib/sygnaly";
import type { SignalHistory, SignalsNow } from "@/lib/typy";

// Strona główna (poprawki interfejsu 10.12.2026, punkt 1; docs/frontend-kinowy/spojnosc.md,
// „Strona główna”): pierwsze wejście wita intro z kozą (bez intro: `?intro=0`), potem jedno
// zdanie o tym, czym jest GoatCash, pasek danych na żywo z API (te same liczby co Przegląd
// rynku), „Jak to działa”, karty funkcji, „Uczciwie” i najczęstsze pytania. Przegląd rynku
// jest pod `/rynek`. Zero liczb wymyślonych na stronie: wszystkie z `/v1/overview`.
// Fala 2 (prośba właściciela 11.12.2026: „strona główna ma być lepsza, taka jak na dużych
// giełdach”): obok hasła karta „Rynek teraz” z cenami par, pod nią ruchy rynku (najwięcej
// rośnie, spada, najwyższe ryzyko), kroki z numerami, „Uczciwie” obok pytań i panel na koniec.
// Układ i ton z dużych serwisów, bez cudzej marki; wygląd tylko z klas i zmiennych sceny.
// Fala 4 (prośba właściciela 12.12.2026: „strona główna ma wyglądać jak strona Kraken”): hasło
// na środku z dwiema czynnościami, rząd trzech faktów, duże zaokrąglone panele zakładek
// (etykieta, nagłówek, opis, przycisk, obraz: dla Przeglądu rynku ceny z API, dla pozostałych
// motyw tła zakładki), tabela „Rynki teraz” z zakładkami (popularne, rosną, spadają, ryzyko;
// adres `?rynki=…`, jak przełącznik na stronie Trafność modeli), kroki, „Uczciwie” i pytania.

export const metadata: Metadata = {
  title: { absolute: pageTitle() },
};

const KOD = "https://github.com/MiloszPiekarski/crypto_inteligence_app";

const KROKI = [
  {
    tytul: "Dane z giełd",
    opis: "Co godzinę pobieramy ceny i obroty 20 kryptowalut z OKX i Bybit i sprawdzamy, czy są kompletne.",
  },
  {
    tytul: "Agenci AI",
    opis: "Kilka niezależnych modeli ocenia każdą parę: trend, ryzyko, stan rynku, podobne sytuacje z historii i model uczenia maszynowego.",
  },
  {
    tytul: "Ocena i ryzyko",
    opis: "Łączymy ich wyniki w możliwe ceny na 24 h, szansę wzrostu i poziom ryzyka. Gdy modele nie mają przewagi, piszemy to wprost.",
  },
  {
    tytul: "Ty decydujesz",
    opis: "Pokazujemy dowody i trafność modeli. Plan „kup” albo „sprzedaj” tylko wtedy, gdy typ sygnału ma przewagę po kosztach; inaczej „Brak sygnału”. Decyzja jest Twoja.",
  },
] as const;

/** Panele zakładek (układ dużych giełd: etykieta, nagłówek, opis, jedna główna czynność). */
const PRODUKTY = [
  {
    href: "/laboratorium",
    etykieta: "Laboratorium strategii",
    tytul: "Strategia sprawdzona na prawdziwej historii cen",
    opis: "Prosta strategia na prawdziwych cenach z przeszłości: ile by zarobiła albo straciła po kosztach giełdy, w porównaniu z samym posiadaniem aktywa.",
    czynnosc: "Przejdź do laboratorium",
    obraz: "laboratorium",
  },
  {
    href: "/metody",
    etykieta: "Trafność modeli",
    tytul: "Jak często modele miały rację",
    opis: "Każdą prognozę sprawdzamy potem z tym, co naprawdę stało się z ceną: na historii i na żywo. Pokazujemy też, kiedy wypadają słabo.",
    czynnosc: "Przejdź do trafności modeli",
    obraz: "stacja",
  },
  {
    href: "/zapytaj",
    etykieta: "Czat o rynku",
    tytul: "Pytania zwykłymi słowami",
    opis: "Np. „dlaczego BTC spadł?”. Odpowiedź tylko z naszych danych; zdanie z liczbą, której nie ma w danych, nie trafia do Ciebie.",
    czynnosc: "Przejdź do czatu",
    obraz: "rozmowa",
  },
] as const;

const FAQ = [
  {
    pytanie: "Czy GoatCash podpowiada, co zrobić?",
    odpowiedz:
      "Tylko wtedy, gdy ma przewagę. Sygnał „kup” albo „sprzedaj” z wejściem, stopem, celem i godziną zamknięcia pojawia się wyłącznie przy pewności modelu co najmniej 60% i dodatnim oczekiwanym wyniku po kosztach; każdy jest zapisany przed faktem i rozliczony publicznie. W pozostałych przypadkach widzisz „Brak sygnału”. To nie jest porada inwestycyjna i decyzja zawsze jest Twoja.",
  },
  {
    pytanie: "Skąd są dane?",
    odpowiedz:
      "Ceny i obroty pochodzą z publicznych API giełd OKX i Bybit, nazwy aktywów z CoinGecko. Dane odświeżamy co godzinę.",
  },
  {
    pytanie: "Dlaczego często widzę „Brak sygnału”?",
    odpowiedz:
      "Bo w ciągu doby ruch ceny kryptowalut jest w dużej mierze przypadkowy, a wyniku „około 50%” nie pokazujemy jako sygnału. Typ sygnału działa dopiero, gdy na historii trafiał w co najmniej 60% przypadków przy pewności od 60%, nie rzadziej, niż obiecywała pewność, i zarabiał po kosztach w większości miesięcy. Do tego czasu pokazujemy zakres możliwych cen, ryzyko i ścieżki ceny, a w zakładce Sygnały wynik każdego typu.",
  },
  {
    pytanie: "Czy muszę zakładać konto?",
    odpowiedz:
      "Nie. Przegląd rynku, strony aktywów, laboratorium i trafność modeli działają bez konta. Konto jest potrzebne tylko do czatu, opisywania strategii słowami, obserwowania aktywów i zapisu strategii z laboratorium.",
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

/** Wiersz karty „Rynek teraz”: para (odnośnik do strony aktywa), cena i zmiana w 24 h. */
function Para({ w }: { w: Wiersz }) {
  const z = w.zmiana === null ? null : zmiana(w.zmiana);
  return (
    <li className="kino-start__para" data-testid={`start-${w.symbol}`}>
      <Link href={`/aktywa/${w.id}`} className="kino-start__para-nazwa">
        <span className="kino-start__symbol">{w.symbol}</span>{" "}
        <span className="drugorzedny">{w.nazwa}</span>
      </Link>
      <span className={`liczby${w.wyszarzony ? " drugorzedny" : ""}`}>{cena(w.cena)} USDT</span>
      {z ? (
        <span className={`liczby kierunek-${z.kierunek}`} title="zmiana ceny w ostatnich 24 h">
          {z.tekst} <span className="tylko-czytnik">({z.czytnik}) w 24 h</span>
        </span>
      ) : (
        <span className="drugorzedny">brak danych</span>
      )}
    </li>
  );
}

/** Wiersz tabeli „Rynki teraz”: aktywo, cena, zmiana w 24 h, ryzyko z aktualnej oceny. */
function WierszRynku({ w }: { w: Wiersz }) {
  const z = w.zmiana === null ? null : zmiana(w.zmiana);
  return (
    <tr data-testid={`rynki-${w.symbol}`}>
      <th scope="row">
        <Link href={`/aktywa/${w.id}`} className="kino-start__para-nazwa">
          <span className="kino-start__symbol">{w.symbol}</span>{" "}
          <span className="drugorzedny kino-start__nazwa">{w.nazwa}</span>
        </Link>
      </th>
      <td className={`liczby${w.wyszarzony ? " drugorzedny" : ""}`}>{cena(w.cena)}</td>
      <td>
        {z ? (
          <span className={`liczby kierunek-${z.kierunek}`}>
            {z.tekst} <span className="tylko-czytnik">({z.czytnik})</span>
          </span>
        ) : (
          <span className="drugorzedny">brak danych</span>
        )}
      </td>
      <td>
        {w.ocena ? (
          <span className={`plakietka plakietka--${TOKEN_RYZYKA[w.ocena.ryzyko]}`}>
            {w.ocena.ryzyko}
          </span>
        ) : (
          <span className="drugorzedny">brak aktualnej oceny</span>
        )}
      </td>
    </tr>
  );
}

/** „Sygnały teraz” (E19b, ADR-0011): aktywne sygnały albo „Brak sygnału” i średni wynik
 * rozliczonych sygnałów. Bez zestawienia z „kup i trzymaj BTC”: średni wynik jednej transakcji
 * i wynik całego okresu to różne jednostki (audyt 14.12.2026, D2; decyzja S24). */
function SygnalyTeraz({
  sygnaly,
  dziennik,
  ids,
  strefa,
}: {
  sygnaly: SignalsNow | null;
  dziennik: SignalHistory | null;
  ids: Record<string, string>;
  strefa: string;
}) {
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="start-sygnaly"
      data-testid="start-sygnaly"
    >
      <h2 id="start-sygnaly" className="kino-h3">
        Sygnały teraz
      </h2>
      {sygnaly === null ? (
        <p className="drugorzedny">Sygnały są chwilowo niedostępne.</p>
      ) : sygnaly.signals.length > 0 ? (
        <ul className="stos wynik-sygnaly">
          {sygnaly.signals.map((s) => (
            <li key={s.signal_id}>
              <strong className={s.side === "long" ? "kierunek-wzrost" : "kierunek-spadek"}>
                <span aria-hidden="true">{s.side === "long" ? "▲ " : "▼ "}</span>
                {czynnosc(s.side)} {s.asset}
              </strong>{" "}
              {s.type_status === "testowy" ? (
                <span className="drugorzedny" data-testid="sygnal-testowy">
                  (typ testowy: {OPIS_TESTOWEGO}){" "}
                </span>
              ) : null}
              <span>
                w strefie{" "}
                <b className="liczby">
                  {cenaZLiczby(s.entry_low)}–{cenaZLiczby(s.entry_high)} {s.quote}
                </b>
                ,
              </span>{" "}
              <span>
                pewność <b className="liczby">{procent(s.confidence, 0)}</b>.
                <Udzial ile={s.confidence} razem={1} />
              </span>{" "}
              {ids[s.asset] ? (
                <Link href={`/aktywa/${ids[s.asset]}`}>Plan krok po kroku</Link>
              ) : null}
            </li>
          ))}
        </ul>
      ) : sygnaly.carry.length === 0 ? (
        <p data-testid="start-sygnaly-brak">
          {sygnaly.enabled_types === 0
            ? "Brak sygnału: żaden typ sygnału nie ma teraz potwierdzonej przewagi, więc nie podpowiadamy „kup” ani „sprzedaj”."
            : sygnaly.carry_type && sygnaly.carry_type.status !== "wyłączony"
              ? "Brak sygnału teraz. Carry ma przewagę w teście; model nie widzi dziś pary z pewnością co najmniej 60%."
              : "Brak sygnału teraz: model nie widzi dziś żadnej waluty z pewnością co najmniej 60%."}
        </p>
      ) : null}
      {sygnaly && sygnaly.carry.length > 0 ? (
        <ul className="stos" data-testid="start-carry">
          {sygnaly.carry.map((c) => (
            <li key={c.signal_id}>
              <strong>Carry {c.asset}</strong>
              {c.type_status === "testowy" ? (
                <span className="drugorzedny" data-testid="carry-testowy">
                  {" "}
                  (typ testowy: {OPIS_TESTOWEGO})
                </span>
              ) : null}
              :{" "}
              {new Date(sygnaly.as_of).getTime() > new Date(c.enter_until).getTime()
                ? `w trakcie (okno wejścia minęło, nie otwieraj teraz), zamknięcie po ${czas(c.close_by, strefa)}`
                : `kup na spot i sprzedaj kontrakt na tę samą ilość do ${czas(c.enter_until, strefa)}, zamknij po ${czas(c.close_by, strefa)}`}
              ; pewność <span className="liczby">{procent(c.confidence, 0)}</span>.{" "}
              <Link href="/sygnaly">Plan krok po kroku</Link>
            </li>
          ))}
        </ul>
      ) : null}
      {dziennik && dziennik.settled === 0 ? (
        // audyt 19.12.2026 (C1, decyzja S46): pierwszy ekran mówi wprost, że dziennik jest pusty
        <p className="drugorzedny" data-testid="start-sygnaly-pusty-dziennik">
          Dziennik sygnałów nie ma jeszcze żadnego rozliczonego sygnału, więc wyniku na żywo jeszcze
          nie ma.
        </p>
      ) : null}
      {dziennik && dziennik.settled >= dziennik.min_signals ? (
        <p className="drugorzedny" data-testid="start-sygnaly-wynik">
          Średni wynik jednego sygnału po kosztach: {procent(wynikProcent(dziennik.mean_net ?? 0))}{" "}
          ({dziennik.settled} rozliczonych).
        </p>
      ) : null}
      <p>
        <Link href="/sygnaly" className="przycisk przycisk--glowny">
          Przejdź do sygnałów
        </Link>
      </p>
    </section>
  );
}

export default async function StronaGlowna({
  searchParams,
}: {
  searchParams: Promise<{ intro?: string | string[]; rynki?: string | string[] }>;
}) {
  const { intro, rynki } = await searchParams;
  // tło strony głównej jest elementem LCP (Lighthouse, E12-10): przeglądarka pobiera je od razu
  // z HTML, a nie dopiero po wczytaniu CSS sceny
  preload("/kino/orbita.webp", { as: "image", fetchPriority: "high" });
  const teraz = new Date();
  const strefa = await strefaZadania();
  const [przeglad, sygnaly, dziennik] = await Promise.all([
    pobierzPrzeglad(),
    pobierzSygnaly(),
    pobierzDziennikSygnalow(),
  ]);
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa);
  const zakladka = zakladkaRynkow(rynki);
  const tabela = rynkiStrony(w, zakladka, 10);
  const przyklad = w.find((a) => a.symbol === "BTC") ?? w[0];

  return (
    <>
      <div className="kino-tresc kino-start">
        <header className="kino-tytul kino-start__hero">
          <PoleGwiazd />
          <p className="kino-kicker">GoatCash · darmowa analiza rynku kryptowalut</p>
          <h1 className="kino-h1">
            Zrozum rynek kryptowalut, <span>zanim podejmiesz decyzję</span>
          </h1>
          <p className="kino-lead">
            Co godzinę sprawdzamy kryptowaluty z giełd OKX i Bybit i mówimy zwykłymi słowami, co
            może się stać z ceną w ciągu doby, jak duże jest ryzyko i jak często nasze modele miały
            rację.
          </p>
          <p className="kino-start__przyciski">
            <Link href="/rynek" className="przycisk przycisk--glowny">
              Przegląd rynku
            </Link>
            <Link href="/zapytaj" className="przycisk">
              Zapytaj rynek
            </Link>
          </p>
          <div className="pasek-rynku">
            {p ? (
              <div className="notowania">
                {paryKarty(w, 4).map((x) => (
                  <Link key={x.id} href={`/aktywa/${x.id}`}>
                    <strong>
                      <span aria-hidden="true" className="znak-pary" data-symbol={x.symbol}>
                        {x.symbol === "BTC" ? "₿" : x.symbol === "ETH" ? "♦" : x.symbol[0]}
                      </span>
                      {x.symbol}
                    </strong>
                    <span className="liczby">{cena(x.cena)} USDT</span>
                    {x.zmiana !== null && !x.wyszarzony ? (
                      <span className={`kierunek-${zmiana(x.zmiana).kierunek}`}>
                        {zmiana(x.zmiana).tekst} <span className="tylko-czytnik">w 24 h</span>
                      </span>
                    ) : null}
                  </Link>
                ))}
              </div>
            ) : null}
            <Pokoj typ="" />
          </div>
        </header>

        <ul className="kino-start__fakty" aria-label="GoatCash w skrócie">
          <li>
            <strong>{p ? `${p.pary} ${pary(p.pary)} co godzinę` : "Dane co godzinę"}</strong>
            <span className="drugorzedny">ceny i obroty z publicznych API OKX i Bybit</span>
          </li>
          <li>
            <strong>Trafność modeli publicznie</strong>
            <span className="drugorzedny">
              także prognozy sprawdzone na żywo, nie tylko historia
            </span>
          </li>
          <li>
            <strong>Za darmo, kod otwarty</strong>
            <span className="drugorzedny">bez opłat, licencja AGPL-3.0</span>
          </li>
        </ul>

        <section className="kino-start__biuro" aria-labelledby="tytul-biura">
          <p className="kino-kicker">GoatCash · modele</p>
          <h2 className="kino-h3" id="tytul-biura">
            Jak agenci czytają rynek?
          </h2>
          <WirtualneBiuro
            aktywo={przyklad ? { id: przyklad.id, symbol: przyklad.symbol } : undefined}
          />
        </section>

        <SygnalyTeraz
          sygnaly={sygnaly.ok ? sygnaly.data : null}
          dziennik={dziennik.ok ? dziennik.data : null}
          ids={Object.fromEntries(w.map((x) => [x.symbol, x.id]))}
          strefa={strefa}
        />

        <section
          className="kino-panel kino-start__produkt"
          data-kino-panel
          aria-labelledby="start-rynek"
          data-testid="start-pasek"
        >
          <div className="kino-start__opis">
            <p className="kino-kicker">Przegląd rynku</p>
            <h2 id="start-rynek" className="kino-h3">
              Cały rynek na jednym ekranie
            </h2>
            <p className="drugorzedny">
              Zmiana ceny w 24 h, ryzyko i stan rynku dla każdej pary, z oceną modeli i zakresem
              możliwych cen na stronie aktywa.
            </p>
            <p>
              <Link href="/rynek" className="przycisk przycisk--glowny">
                Przejdź do Przeglądu rynku
              </Link>
            </p>
          </div>
          <div className="kino-start__obraz kino-start__obraz--dane">
            {p ? (
              <>
                <ul className="kino-start__pary">
                  {paryKarty(w, 5).map((x) => (
                    <Para key={x.id} w={x} />
                  ))}
                </ul>
                <dl className="kino-start__dane">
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
                      {ostatniaSwieca
                        ? czas(koniecSwiecy(ostatniaSwieca), strefa)
                        : "czas nieznany"}
                    </dd>
                  </div>
                </dl>
              </>
            ) : przeglad.ok ? (
              <StanBrakDanych
                tytul="Brak danych rynkowych"
                powod="Ceny pojawią się tu, gdy będą pierwsze pełne godziny danych."
              />
            ) : (
              <StanBledu blad={przeglad.blad} sekcja="Rynek teraz" />
            )}
          </div>
        </section>

        {PRODUKTY.map((x, i) => (
          <section
            key={x.href}
            className={`kino-panel kino-start__produkt${i % 2 === 0 ? " kino-start__produkt--odwrotny" : ""}`}
            data-kino-panel
            aria-labelledby={`start-${x.obraz}`}
          >
            <div className="kino-start__opis">
              <p className="kino-kicker">{x.etykieta}</p>
              <h2 id={`start-${x.obraz}`} className="kino-h3">
                {x.tytul}
              </h2>
              <p className="drugorzedny">{x.opis}</p>
              <p>
                <Link href={x.href} className="przycisk przycisk--glowny">
                  {x.czynnosc}
                </Link>
              </p>
            </div>
            <div className={`kino-start__obraz kino-start__obraz--${x.obraz}`}>
              <Pokaz typ={x.obraz} />
            </div>
          </section>
        ))}

        <section
          className="kino-panel kino-panel--tabela stos"
          data-kino-panel
          aria-labelledby="start-rynki"
          data-testid="start-rynki"
        >
          <h2 id="start-rynki" className="kino-h3">
            Rynki teraz
          </h2>
          <nav className="kino-start__zakladki" aria-label="Którą listę pokazać">
            {RYNKI.map((r) => (
              <Link
                key={r.id}
                href={r.id === "popularne" ? "/?intro=0" : `/?intro=0&rynki=${r.id}`}
                scroll={false}
                className="przycisk przycisk--maly"
                aria-current={r.id === zakladka ? "true" : undefined}
              >
                {r.nazwa}
              </Link>
            ))}
          </nav>
          {!przeglad.ok ? (
            <StanBledu blad={przeglad.blad} sekcja="Rynki teraz" />
          ) : tabela.length > 0 ? (
            <Tabela className="kino-start__tabela">
              <caption className="tylko-czytnik">
                {RYNKI.find((r) => r.id === zakladka)?.opis}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Aktywo</th>
                  <th scope="col">Cena (USDT)</th>
                  <th scope="col">Zmiana 24 h</th>
                  <th scope="col">Ryzyko</th>
                </tr>
              </thead>
              <tbody>
                {tabela.map((x) => (
                  <WierszRynku key={x.id} w={x} />
                ))}
              </tbody>
            </Tabela>
          ) : (
            <p className="drugorzedny">{RYNKI.find((r) => r.id === zakladka)?.pusto}</p>
          )}
          {p ? (
            <p>
              <Link href="/rynek">
                Wszystkie {p.pary} {pary(p.pary)} w Przeglądzie rynku →
              </Link>
            </p>
          ) : null}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="start-jak">
          <h2 id="start-jak" className="kino-h3">
            Jak to działa
          </h2>
          <ol className="kino-start__kroki">
            {KROKI.map((k, i) => (
              <li key={k.tytul} className="kino-start__krok">
                <span className="kino-start__numer liczby" aria-hidden="true">
                  {String(i + 1).padStart(2, "0")}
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

        <div className="kino-start__dwie">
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
                Trafność modeli pokazujemy publicznie, także na prognozach sprawdzonych na żywo, a
                nie tylko na historii.
              </li>
              <li>
                Liczby w odpowiedziach czatu są sprawdzane z danymi; zdanie z liczbą, której nie ma
                w danych, nie trafia do Ciebie.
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
        </div>

        <section
          className="kino-panel stos kino-start__koniec"
          data-kino-panel
          aria-labelledby="start-koniec"
        >
          <h2 id="start-koniec" className="kino-h3">
            Co dzieje się z Twoją kryptowalutą?
          </h2>
          <p className="drugorzedny">
            Bez konta i bez opłat. Nazwę pary można wpisać w wyszukiwarce na górze strony, a
            wszystkie pary są w Przeglądzie rynku.
          </p>
          <p className="kino-start__koniec-przyciski">
            <Link href="/rynek" className="przycisk przycisk--glowny">
              Przegląd rynku
            </Link>
            <Link href="/metody" className="przycisk">
              Trafność modeli
            </Link>
          </p>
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
