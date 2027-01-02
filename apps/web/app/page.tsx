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
import { TOKEN_RYZYKA } from "@/lib/etykiety";
import {
  cena,
  cenaZLiczby,
  czas,
  type JezykFormatu,
  koniecSwiecy,
  procent,
  zmiana,
} from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { type NapisyEtykiet, napisyBiura, rezimN, ryzykoN, wstaw } from "@/lib/napisy";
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
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";
import { wynikProcent } from "@/lib/sygnaly";
import type { SignalHistory, SignalsNow } from "@/lib/typy";
import type pl from "@/messages/pl.json";

type NapisyStartu = (typeof pl)["start"];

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
// Napisy w języku interfejsu (E12, EN część 2): słownik `start` (messages/*.json); polski
// słownik ma dokładnie dawne teksty tej strony, więc polska wersja wygląda tak samo.

export const metadata: Metadata = {
  title: { absolute: pageTitle() },
};

const KOD = "https://github.com/MiloszPiekarski/crypto_inteligence_app";

/** Panele zakładek (układ dużych giełd: etykieta, nagłówek, opis, jedna główna czynność);
 * teksty w `start.produkty` w tej samej kolejności. */
const PRODUKTY = [
  { href: "/laboratorium", obraz: "laboratorium" },
  { href: "/metody", obraz: "stacja" },
  { href: "/zapytaj", obraz: "rozmowa" },
] as const;

/** Wiersz karty „Rynek teraz”: para (odnośnik do strony aktywa), cena i zmiana w 24 h. */
function Para({ w, n, jf }: { w: Wiersz; n: NapisyStartu; jf: JezykFormatu }) {
  const z = w.zmiana === null ? null : zmiana(w.zmiana, 2, jf);
  return (
    <li className="kino-start__para" data-testid={`start-${w.symbol}`}>
      <Link href={`/aktywa/${w.id}`} className="kino-start__para-nazwa">
        <span className="kino-start__symbol">{w.symbol}</span>{" "}
        <span className="drugorzedny">{w.nazwa}</span>
      </Link>
      <span className={`liczby${w.wyszarzony ? " drugorzedny" : ""}`}>{cena(w.cena, jf)} USDT</span>
      {z ? (
        <span className={`liczby kierunek-${z.kierunek}`} title={n.panel.zmiana24h}>
          {z.tekst}{" "}
          <span className="tylko-czytnik">
            ({z.czytnik}) {n.w24h}
          </span>
        </span>
      ) : (
        <span className="drugorzedny">{n.panel.brakDanych}</span>
      )}
    </li>
  );
}

/** Wiersz tabeli „Rynki teraz”: aktywo, cena, zmiana w 24 h, ryzyko z aktualnej oceny. */
function WierszRynku({
  w,
  n,
  e,
  jf,
}: {
  w: Wiersz;
  n: NapisyStartu;
  e: NapisyEtykiet;
  jf: JezykFormatu;
}) {
  const z = w.zmiana === null ? null : zmiana(w.zmiana, 2, jf);
  return (
    <tr data-testid={`rynki-${w.symbol}`}>
      <th scope="row">
        <Link href={`/aktywa/${w.id}`} className="kino-start__para-nazwa">
          <span className="kino-start__symbol">{w.symbol}</span>{" "}
          <span className="drugorzedny kino-start__nazwa">{w.nazwa}</span>
        </Link>
      </th>
      <td className={`liczby${w.wyszarzony ? " drugorzedny" : ""}`}>{cena(w.cena, jf)}</td>
      <td>
        {z ? (
          <span className={`liczby kierunek-${z.kierunek}`}>
            {z.tekst} <span className="tylko-czytnik">({z.czytnik})</span>
          </span>
        ) : (
          <span className="drugorzedny">{n.rynki.brakDanych}</span>
        )}
      </td>
      <td>
        {w.ocena ? (
          <span className={`plakietka plakietka--${TOKEN_RYZYKA[w.ocena.ryzyko]}`}>
            {ryzykoN(e, w.ocena.ryzyko)}
          </span>
        ) : (
          <span className="drugorzedny">{n.rynki.brakOceny}</span>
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
  n,
  jf,
}: {
  sygnaly: SignalsNow | null;
  dziennik: SignalHistory | null;
  ids: Record<string, string>;
  strefa: string;
  n: NapisyStartu["sygnaly"];
  jf: JezykFormatu;
}) {
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="start-sygnaly"
      data-testid="start-sygnaly"
    >
      <h2 id="start-sygnaly" className="kino-h3">
        {n.tytul}
      </h2>
      {sygnaly === null ? (
        <p className="drugorzedny">{n.niedostepne}</p>
      ) : sygnaly.signals.length > 0 ? (
        <ul className="stos wynik-sygnaly">
          {sygnaly.signals.map((s) => (
            <li key={s.signal_id}>
              <strong className={s.side === "long" ? "kierunek-wzrost" : "kierunek-spadek"}>
                <span aria-hidden="true">{s.side === "long" ? "▲ " : "▼ "}</span>
                {s.side === "long" ? n.kup : n.sprzedaj} {s.asset}
              </strong>{" "}
              {s.type_status === "testowy" ? (
                <span className="drugorzedny" data-testid="sygnal-testowy">
                  {wstaw(n.typTestowy, { opis: n.opisTestowego })}{" "}
                </span>
              ) : null}
              <span>
                {n.wStrefie}{" "}
                <b className="liczby">
                  {cenaZLiczby(s.entry_low, jf)}–{cenaZLiczby(s.entry_high, jf)} {s.quote}
                </b>
                ,
              </span>{" "}
              <span>
                {n.pewnosc} <b className="liczby">{procent(s.confidence, 0, jf)}</b>.
                <Udzial ile={s.confidence} razem={1} />
              </span>{" "}
              {ids[s.asset] ? <Link href={`/aktywa/${ids[s.asset]}`}>{n.plan}</Link> : null}
            </li>
          ))}
        </ul>
      ) : sygnaly.carry.length === 0 ? (
        <p data-testid="start-sygnaly-brak">
          {sygnaly.enabled_types === 0
            ? n.brakTypow
            : sygnaly.carry_type && sygnaly.carry_type.status !== "wyłączony"
              ? n.brakCarry
              : n.brak}
        </p>
      ) : null}
      {sygnaly && sygnaly.carry.length > 0 ? (
        <ul className="stos" data-testid="start-carry">
          {sygnaly.carry.map((c) => (
            <li key={c.signal_id}>
              <span>
                <strong>Carry {c.asset}</strong>
                {c.type_status === "testowy" ? (
                  <span className="drugorzedny" data-testid="carry-testowy">
                    {" "}
                    {wstaw(n.typTestowy, { opis: n.opisTestowego })}
                  </span>
                ) : null}
                :{" "}
              </span>
              <span>
                {new Date(sygnaly.as_of).getTime() > new Date(c.enter_until).getTime()
                  ? wstaw(n.carryWTrakcie, { zamkniecie: czas(c.close_by, strefa, jf) })
                  : wstaw(n.carryWejscie, {
                      wejscie: czas(c.enter_until, strefa, jf),
                      zamkniecie: czas(c.close_by, strefa, jf),
                    })}
                ;
              </span>{" "}
              <span>
                {n.pewnosc} <b className="liczby">{procent(c.confidence, 0, jf)}</b>.
                <Udzial ile={c.confidence} razem={1} />
              </span>{" "}
              <Link href="/sygnaly">{n.plan}</Link>
            </li>
          ))}
        </ul>
      ) : null}
      {dziennik && dziennik.settled === 0 ? (
        // audyt 19.12.2026 (C1, decyzja S46): pierwszy ekran mówi wprost, że dziennik jest pusty
        <p className="drugorzedny" data-testid="start-sygnaly-pusty-dziennik">
          {n.pustyDziennik}
        </p>
      ) : null}
      {dziennik && dziennik.settled >= dziennik.min_signals ? (
        <p className="drugorzedny" data-testid="start-sygnaly-wynik">
          {wstaw(n.sredniWynik, {
            wynik: procent(wynikProcent(dziennik.mean_net ?? 0), 1, jf),
            n: String(dziennik.settled),
          })}
        </p>
      ) : null}
      <p>
        <Link href="/sygnaly" className="przycisk przycisk--glowny">
          {n.przejdz}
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
  const [strefa, { jezyk, s }] = await Promise.all([strefaZadania(), slownik()]);
  const jf = jezyk;
  const n = s.start;
  const e = s.etykiety;
  const [przeglad, sygnaly, dziennik] = await Promise.all([
    pobierzPrzeglad(),
    pobierzSygnaly(),
    pobierzDziennikSygnalow(),
  ]);
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa, jezyk);
  const zakladka = zakladkaRynkow(rynki);
  const tabela = rynkiStrony(w, zakladka, 10);
  const przyklad = w.find((a) => a.symbol === "BTC") ?? w[0];

  return (
    <>
      <div className="kino-tresc kino-start">
        <header className="kino-tytul kino-start__hero">
          <PoleGwiazd napis={n.powtorzWejscie} />
          <p className="kino-kicker">{n.kicker}</p>
          <h1 className="kino-h1">
            {n.tytul}
            <span>{n.tytulAkcent}</span>
          </h1>
          <p className="kino-lead">{n.lead}</p>
          <p className="kino-start__przyciski">
            <Link href="/rynek" className="przycisk przycisk--glowny">
              {n.przegladRynku}
            </Link>
            <Link href="/zapytaj" className="przycisk">
              {n.zapytajRynek}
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
                    <span className="liczby">{cena(x.cena, jf)} USDT</span>
                    {x.zmiana !== null && !x.wyszarzony ? (
                      <span className={`kierunek-${zmiana(x.zmiana, 2, jf).kierunek}`}>
                        {zmiana(x.zmiana, 2, jf).tekst}{" "}
                        <span className="tylko-czytnik">{n.w24h}</span>
                      </span>
                    ) : null}
                  </Link>
                ))}
              </div>
            ) : null}
            <Pokoj
              typ=""
              napisy={{
                planBiura: s.rama.planBiura,
                doTresci: s.rama.doTresci,
                ilustracja: s.rama.ilustracja,
                sale: s.rama.sale,
              }}
            />
          </div>
        </header>

        <ul className="kino-start__fakty" aria-label={n.fakty}>
          <li>
            <strong>
              {p
                ? wstaw(n.paryCoGodzine, { n: String(p.pary), pary: pary(p.pary, jezyk) })
                : n.daneCoGodzine}
            </strong>
            <span className="drugorzedny">{n.zrodla}</span>
          </li>
          <li>
            <strong>{n.trafnosc}</strong>
            <span className="drugorzedny">{n.trafnoscOpis}</span>
          </li>
          <li>
            <strong>{n.zaDarmo}</strong>
            <span className="drugorzedny">{n.zaDarmoOpis}</span>
          </li>
        </ul>

        <section className="kino-start__biuro" aria-labelledby="tytul-biura">
          <p className="kino-kicker">{n.biuroKicker}</p>
          <h2 className="kino-h3" id="tytul-biura">
            {n.biuroTytul}
          </h2>
          <WirtualneBiuro
            aktywo={przyklad ? { id: przyklad.id, symbol: przyklad.symbol } : undefined}
            napisy={napisyBiura(s)}
          />
        </section>

        <SygnalyTeraz
          sygnaly={sygnaly.ok ? sygnaly.data : null}
          dziennik={dziennik.ok ? dziennik.data : null}
          ids={Object.fromEntries(w.map((x) => [x.symbol, x.id]))}
          strefa={strefa}
          n={n.sygnaly}
          jf={jezyk}
        />

        <section
          className="kino-panel kino-start__produkt"
          data-kino-panel
          aria-labelledby="start-rynek"
          data-testid="start-pasek"
        >
          <div className="kino-start__opis">
            <p className="kino-kicker">{n.panel.kicker}</p>
            <h2 id="start-rynek" className="kino-h3">
              {n.panel.tytul}
            </h2>
            <p className="drugorzedny">{n.panel.opis}</p>
            <p>
              <Link href="/rynek" className="przycisk przycisk--glowny">
                {n.panel.przejdz}
              </Link>
            </p>
          </div>
          <div className="kino-start__obraz kino-start__obraz--dane">
            {p ? (
              <>
                <ul className="kino-start__pary">
                  {paryKarty(w, 5).map((x) => (
                    <Para key={x.id} w={x} n={n} jf={jezyk} />
                  ))}
                </ul>
                <dl className="kino-start__dane">
                  <div className="kino-start__dana">
                    <dt>{n.panel.ostatnie24h}</dt>
                    <dd>
                      <span className="kierunek-wzrost">
                        {wstaw(n.panel.rosnie, { n: String(p.rosnace) })}
                      </span>{" "}
                      <span className="kierunek-spadek">
                        {wstaw(n.panel.spada, { n: String(p.spadajace) })}
                      </span>
                      {p.bezZmiany > 0 ? (
                        <span className="kierunek-neutralny">
                          {wstaw(n.panel.bezZmiany, { n: String(p.bezZmiany) })}
                        </span>
                      ) : null}
                    </dd>
                  </div>
                  <div className="kino-start__dana">
                    <dt>{n.panel.stanRynku}</dt>
                    <dd>{p.rezimBtc ? rezimN(e, p.rezimBtc) : n.panel.brakOceny}</dd>
                  </div>
                  <div className="kino-start__dana">
                    <dt>{n.panel.daneNa}</dt>
                    <dd className="liczby">
                      {ostatniaSwieca
                        ? czas(koniecSwiecy(ostatniaSwieca), strefa, jf)
                        : n.panel.czasNieznany}
                    </dd>
                  </div>
                </dl>
              </>
            ) : przeglad.ok ? (
              <StanBrakDanych tytul={n.panel.brakTytul} powod={n.panel.brakPowod} />
            ) : (
              <StanBledu blad={przeglad.blad} sekcja={n.panel.sekcjaBledu} />
            )}
          </div>
        </section>

        {PRODUKTY.map(({ href, obraz }, i) => ({ href, obraz, ...n.produkty[i] })).map((x, i) => (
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
              <Pokaz typ={x.obraz} napisy={n.pokazy[x.obraz]} />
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
            {n.rynki.tytul}
          </h2>
          <nav className="kino-start__zakladki" aria-label={n.rynki.zakladki}>
            {RYNKI.map((r) => (
              <Link
                key={r.id}
                href={r.id === "popularne" ? "/?intro=0" : `/?intro=0&rynki=${r.id}`}
                scroll={false}
                className="przycisk przycisk--maly"
                aria-current={r.id === zakladka ? "true" : undefined}
              >
                {n.rynki.lista[r.id].nazwa}
              </Link>
            ))}
          </nav>
          {!przeglad.ok ? (
            <StanBledu blad={przeglad.blad} sekcja={n.rynki.sekcjaBledu} />
          ) : tabela.length > 0 ? (
            <Tabela className="kino-start__tabela">
              <caption className="tylko-czytnik">{n.rynki.lista[zakladka].opis}</caption>
              <thead>
                <tr>
                  <th scope="col">{n.rynki.aktywo}</th>
                  <th scope="col">{n.rynki.cena}</th>
                  <th scope="col">{n.rynki.zmiana}</th>
                  <th scope="col">{n.rynki.ryzyko}</th>
                </tr>
              </thead>
              <tbody>
                {tabela.map((x) => (
                  <WierszRynku key={x.id} w={x} n={n} e={e} jf={jezyk} />
                ))}
              </tbody>
            </Tabela>
          ) : (
            <p className="drugorzedny">{n.rynki.lista[zakladka].pusto}</p>
          )}
          {p ? (
            <p>
              <Link href="/rynek">
                {wstaw(n.rynki.wszystkie, { n: String(p.pary), pary: pary(p.pary, jezyk) })}
              </Link>
            </p>
          ) : null}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="start-jak">
          <h2 id="start-jak" className="kino-h3">
            {n.jak.tytul}
          </h2>
          <ol className="kino-start__kroki">
            {n.jak.kroki.map((k, i) => (
              <li key={k.tytul} className="kino-start__krok">
                <span className="kino-start__numer liczby" aria-hidden="true">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <h3>
                  <span className="tylko-czytnik">{wstaw(n.jak.krok, { n: String(i + 1) })}</span>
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
              {n.uczciwie.tytul}
            </h2>
            <ul className="lista">
              {n.uczciwie.punkty.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </section>

          <section className="kino-panel stos" data-kino-panel aria-labelledby="start-faq">
            <h2 id="start-faq" className="kino-h3">
              {n.faq.tytul}
            </h2>
            {n.faq.pytania.map((f) => (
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
            {n.koniec.tytul}
          </h2>
          <p className="drugorzedny">{n.koniec.opis}</p>
          <p className="kino-start__koniec-przyciski">
            <Link href="/rynek" className="przycisk przycisk--glowny">
              {n.koniec.przegladRynku}
            </Link>
            <Link href="/metody" className="przycisk">
              {n.koniec.trafnosc}
            </Link>
          </p>
        </section>

        <nav className="kino-start__stopka drugorzedny" aria-label={n.stopka.obszar}>
          <Link href="/prywatnosc">{n.stopka.prywatnosc}</Link>
          <a href={KOD} rel="noreferrer">
            {n.stopka.kod}
          </a>
          <a href={`${KOD}/blob/main/LICENSE`} rel="noreferrer">
            {n.stopka.licencja}
          </a>
          <span>{n.stopka.bezPorad}</span>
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
