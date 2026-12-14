import type { Metadata } from "next";
import Link from "next/link";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { StanBledu } from "@/components/Stany";
import { pobierzAktywa, pobierzDziennikSygnalow, pobierzPrzeglad, pobierzSygnaly } from "@/lib/api";
import { cenaZLiczby, czas, procent } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";
import {
  czynnosc,
  dataDnia,
  naZywoTypu,
  ocenialny,
  powodyTypu,
  STATUS_TYPU,
  STATUSY,
  trafnoscTypu,
  wynikProcent,
} from "@/lib/sygnaly";
import type { SignalsNow, TradeSignal } from "@/lib/typy";

// Sygnały (E19b, ADR-0011; zakładka na tle Trafności modeli): sygnały aktywne i otwarte,
// dziennik z wynikiem (każdy sygnał zapisany przed faktem), typy sygnałów ze statusem
// strażnika przewagi. Na górze jeden wniosek zwykłymi słowami (zasada spójności 12).
export const metadata: Metadata = { title: "Sygnały" };

function Naglowek({ children }: { children?: React.ReactNode }) {
  return (
    <header className="kino-tytul">
      <p className="kino-kicker">Kup albo sprzedaj tylko z przewagą</p>
      <h1 className="kino-h1">Sygnały</h1>
      {children}
    </header>
  );
}

function Wynik({ net }: { net: number | null | undefined }) {
  if (net === null || net === undefined) return <span className="drugorzedny">—</span>;
  const p = wynikProcent(net);
  return p >= 0 ? (
    <span className="kierunek-wzrost liczby">▲ {procent(p)}</span>
  ) : (
    <span className="kierunek-spadek liczby">▼ {procent(-p)}</span>
  );
}

function KartaSygnalu({
  s,
  id,
  strefa,
}: {
  s: TradeSignal;
  id: string | undefined;
  strefa: string;
}) {
  return (
    <li className="karta stos-maly" data-testid="karta-sygnalu">
      <p className="etykieta-karty">
        {s.signal_type} · {STATUSY[s.status]}
      </p>
      <p>
        <strong className={s.side === "long" ? "kierunek-wzrost" : "kierunek-spadek"}>
          <span aria-hidden="true">{s.side === "long" ? "▲ " : "▼ "}</span>
          {czynnosc(s.side)} {s.asset}
        </strong>{" "}
        w strefie {cenaZLiczby(s.entry_low)}–{cenaZLiczby(s.entry_high)} {s.quote}
      </p>
      <p className="drugorzedny">
        stop {cenaZLiczby(s.stop)}, cel {cenaZLiczby(s.target1)}, zamknij najpóźniej{" "}
        {czas(s.close_by, strefa)}; pewność{" "}
        <span className="liczby">{procent(s.confidence, 0)}</span>
      </p>
      {id ? <Link href={`/aktywa/${id}`}>Plan krok po kroku: {s.asset}</Link> : null}
    </li>
  );
}

function TabelaTypow({ t }: { t: SignalsNow }) {
  const min = t.min_signals;
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Tabela typów sygnałów, przewijana">
      <table data-testid="tabela-typow">
        <caption>
          Typ: horyzont i odległość celu i stopu (H24_k1 = 24 h, cel i stop o jedną typową zmianę
          ceny). Test: wynik poza próbą od {dataDnia(t.walk_forward_from)} do{" "}
          {dataDnia(t.walk_forward_to)}, sygnały z pewnością co najmniej 60% wybrane jak na żywo
          (jedna transakcja na parę, najwyżej 3 otwarte naraz; w teście liczone dla każdego typu
          osobno), po kosztach 0,3% na transakcję; miesiące kalendarzowe. Przy mniej niż {min}{" "}
          sygnałach trafność i wynik nic nie mówią, więc ich nie pokazujemy. Na żywo: rozliczone
          sygnały.
        </caption>
        <thead>
          <tr>
            <th scope="col">Typ</th>
            <th scope="col">Strona</th>
            <th scope="col">Status</th>
            <th scope="col">Test: sygnałów</th>
            <th scope="col">Test: trafność</th>
            <th scope="col">Test: średni wynik</th>
            <th scope="col">Miesiące z zyskiem</th>
            <th scope="col">Dlaczego taki status</th>
            <th scope="col">Na żywo</th>
          </tr>
        </thead>
        <tbody>
          {t.types.map((x) => {
            const ocena = ocenialny(x.walk_forward_n, min);
            return (
              <tr key={`${x.signal_type}-${x.side}`} data-testid="wiersz-typu">
                <th scope="row">{x.signal_type}</th>
                <td>{x.side === "long" ? "kupno" : "sprzedaż"}</td>
                <td>{STATUS_TYPU[x.status]}</td>
                <td className="liczby">{x.walk_forward_n}</td>
                <td className="liczby">{trafnoscTypu(x, min)}</td>
                <td>{ocena ? <Wynik net={x.walk_forward_mean_net} /> : <Brak />}</td>
                <td className="liczby">
                  {ocena ? (
                    `${x.walk_forward_months_positive} z ${x.walk_forward_months}`
                  ) : (
                    <Brak />
                  )}
                </td>
                <td>{powodyTypu(x, min)}</td>
                <td className="liczby">{naZywoTypu(x, min)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

function Brak() {
  return <span className="drugorzedny">—</span>;
}

export default async function Sygnaly() {
  const [teraz, dziennik, aktywa, przeglad] = await Promise.all([
    pobierzSygnaly(),
    pobierzDziennikSygnalow(),
    pobierzAktywa(),
    pobierzPrzeglad(),
  ]);
  const strefa = await strefaZadania();
  const wp = przeglad.ok ? wiersze(przeglad.data.items, new Date()) : [];
  const czasDanych = czasDanychNaglowka(
    wp.length > 0 ? podsumowanie(wp).ostatniaSwieca : null,
    strefa,
  );
  const scena = <MiejsceSceny miejsce="stacja" dane={{ ryzyko: null, stozek: null, czasDanych }} />;
  if (!teraz.ok) {
    return (
      <>
        <div className="kino-tresc">
          <Naglowek />
          <div className="kino-panel" data-kino-panel>
            <StanBledu blad={teraz.blad} sekcja="Sygnały" />
          </div>
        </div>
        {scena}
      </>
    );
  }
  const idAktywa = new Map((aktywa.ok ? aktywa.data.items : []).map((a) => [a.symbol, a.id]));
  const t = teraz.data;
  const d = dziennik.ok ? dziennik.data : null;
  return (
    <>
      <div className="kino-tresc">
        <Naglowek>
          <p className="kino-lead" data-testid="sygnaly-wniosek">
            {t.signals.length > 0
              ? `Teraz ${t.signals.length === 1 ? "jest 1 sygnał" : `są sygnały: ${t.signals.length}`}. Każdy ma pewność co najmniej 60% i dodatni oczekiwany wynik po kosztach.`
              : t.enabled_types === 0
                ? "Teraz nie ma sygnałów: żaden typ sygnału nie ma potwierdzonej przewagi, więc aplikacja milczy zamiast zgadywać."
                : "Teraz nie ma sygnałów: model nie widzi dziś żadnej waluty z pewnością co najmniej 60%."}
          </p>
          <p className="kino-drugorzedny">
            Następne sprawdzenie: {czas(t.next_check, strefa)}. {t.note}
          </p>
        </Naglowek>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="teraz-tytul">
          <h2 id="teraz-tytul" className="kino-h3">
            Sygnały teraz
          </h2>
          {t.signals.length > 0 ? (
            <ul className="stos" data-testid="sygnaly-teraz">
              {t.signals.map((s) => (
                <KartaSygnalu key={s.signal_id} s={s} id={idAktywa.get(s.asset)} strefa={strefa} />
              ))}
            </ul>
          ) : (
            <p className="drugorzedny" data-testid="sygnaly-brak">
              Brak aktywnych i otwartych sygnałów.
            </p>
          )}
        </section>

        <section
          className="kino-panel kino-panel--tabela stos"
          data-kino-panel
          aria-labelledby="dziennik-tytul"
        >
          <h2 id="dziennik-tytul" className="kino-h3">
            Dziennik i wynik
          </h2>
          {!dziennik.ok ? (
            <StanBledu blad={dziennik.blad} sekcja="Dziennik sygnałów" />
          ) : d && d.settled >= d.min_signals ? (
            <p data-testid="sygnaly-wynik">
              Rozliczonych sygnałów: <span className="liczby">{d.settled}</span>, trafione (cel
              przed stopem): <span className="liczby">{procent(d.hit_rate ?? 0, 0)}</span>. Średni
              wynik jednej transakcji po kosztach (prowizja i poślizg): <Wynik net={d.mean_net} />.
            </p>
          ) : d && d.settled > 0 ? (
            <p data-testid="sygnaly-wynik">
              Rozliczonych sygnałów: <span className="liczby">{d.settled}</span>. Trafność i średni
              wynik pokażemy od {d.min_signals} rozliczonych: przy mniejszej liczbie nic nie mówią.
              Wynik każdego sygnału jest w tabeli niżej.
            </p>
          ) : (
            <p className="drugorzedny" data-testid="sygnaly-wynik">
              Jeszcze żaden sygnał nie został rozliczony. Wynik pojawi się tu po pierwszym
              zamknięciu (na celu, na stopie albo po czasie).
            </p>
          )}
          {d && d.signals.length > 0 ? (
            // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
            <section className="przewijanie" tabIndex={0} aria-label="Dziennik, przewijany">
              <table data-testid="tabela-dziennika">
                <caption>Sygnały od najnowszego; wynik po prowizji i poślizgu.</caption>
                <thead>
                  <tr>
                    <th scope="col">Chwila</th>
                    <th scope="col">Waluta</th>
                    <th scope="col">Czynność</th>
                    <th scope="col">Pewność</th>
                    <th scope="col">Stan</th>
                    <th scope="col">Wynik</th>
                  </tr>
                </thead>
                <tbody>
                  {d.signals.map((s) => (
                    <tr key={s.signal_id}>
                      <td>{czas(s.as_of, strefa)}</td>
                      <th scope="row">{s.asset}</th>
                      <td>{czynnosc(s.side)}</td>
                      <td className="liczby">{procent(s.confidence, 0)}</td>
                      <td>{STATUSY[s.status]}</td>
                      <td>
                        <Wynik net={s.net} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ) : null}
        </section>

        <section
          className="kino-panel kino-panel--tabela stos"
          data-kino-panel
          aria-labelledby="typy-tytul"
        >
          <h2 id="typy-tytul" className="kino-h3">
            Typy sygnałów i strażnik przewagi
          </h2>
          <p className="drugorzedny" data-testid="warunki-straznika">
            Typ działa tylko, gdy w teście poza próbą miał co najmniej {t.min_signals} sygnałów z
            pewnością od 60%, trafiał w co najmniej 60% przypadków i nie rzadziej, niż obiecywał
            model (najwyżej 5 pkt proc. mniej), dawał zysk po kosztach, miał sygnały w co najmniej 6
            miesiącach i był na plusie w co najmniej 60% z nich. Na żywo wyłącza się, gdy ostatnie{" "}
            {t.min_signals} sygnałów ma trafność poniżej 55%, niższą od pewności o więcej niż 5 pkt
            proc. albo wynik nie większy od zera. Szczegóły:{" "}
            <Link href="/metody">Trafność modeli</Link>.
          </p>
          <TabelaTypow t={t} />
        </section>
      </div>
      {scena}
    </>
  );
}
