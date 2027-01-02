import type { Metadata } from "next";
import Link from "next/link";
import { Kontrakt } from "@/components/Kontrakt";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Spis } from "@/components/kino/Spis";
import { Tabela } from "@/components/kino/Tabela";
import { Pierscien } from "@/components/kino/Wskazniki";
import { StanBledu } from "@/components/Stany";
import { Zdania } from "@/components/Zdania";
import {
  pobierzAktywa,
  pobierzDziennikKwartalny,
  pobierzDziennikSygnalow,
  pobierzPrzeglad,
  pobierzSygnaly,
  pobierzTrybCienia,
} from "@/lib/api";
import { cenaZLiczby, czas, procent } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";
import {
  BADANIA,
  carryLataSlowami,
  carryNaZywo,
  carryTreningSlowami,
  carryTypSlowami,
  cienSlowami,
  czynnosc,
  dataDnia,
  dziennikKwartalnySlowami,
  GIELDA_KWARTALNA,
  krokiCarry,
  krokiKwartalne,
  kwartalnyBrak,
  naZywoTypu,
  OPIS_TESTOWEGO,
  ocenialny,
  POWODY,
  powodyTypu,
  STAN_CIENIA,
  STAN_KWARTALNY,
  STATUS_TYPU,
  STATUSY,
  trafnoscTypu,
  wynikProcent,
} from "@/lib/sygnaly";
import type { QuarterlyLedger, ShadowMode, SignalsNow, TradeSignal } from "@/lib/typy";

// Sygnały (E19b, ADR-0011; zakładka na tle Trafności modeli): sygnały aktywne i otwarte,
// dziennik z wynikiem (każdy sygnał zapisany przed faktem), typy sygnałów ze statusem
// strażnika przewagi. Na górze jeden wniosek zwykłymi słowami (zasada spójności 12).
export const metadata: Metadata = { title: "Sygnały" };

function Naglowek({ children }: { children?: React.ReactNode }) {
  return (
    <header className="kino-tytul">
      <Pokoj typ="sygnaly" />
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

/** Wynik tygodnia w trybie cienia: zwykły zwrot (nie logarytmiczny; recenzja S16, W1). */
function WynikTygodnia({ net }: { net: number | null | undefined }) {
  if (net === null || net === undefined) return <span className="drugorzedny">—</span>;
  return net >= 0 ? (
    <span className="kierunek-wzrost liczby">▲ {procent(net)}</span>
  ) : (
    <span className="kierunek-spadek liczby">▼ {procent(-net)}</span>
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
      <div className="decyzja">
        <strong className={s.side === "long" ? "kierunek-wzrost" : "kierunek-spadek"}>
          <span aria-hidden="true">{s.side === "long" ? "↗ " : "↘ "}</span>
          {czynnosc(s.side)} {s.asset}
        </strong>
        <span className="pewnosc">
          pewność <strong>{procent(s.confidence, 0)}</strong>
          <meter min={0} max={1} value={s.confidence} aria-label="Pewność sygnału" />
        </span>
      </div>
      {s.type_status === "testowy" ? (
        <p className="drugorzedny ostrzezenie" data-testid="sygnal-testowy">
          (typ testowy: {OPIS_TESTOWEGO})
        </p>
      ) : null}
      <dl className="poziomy">
        <div>
          <dt>w strefie</dt>
          <dd>
            {cenaZLiczby(s.entry_low)}–{cenaZLiczby(s.entry_high)} {s.quote}
          </dd>
        </div>
        <div>
          <dt>stop</dt>
          <dd className="kierunek-spadek">{cenaZLiczby(s.stop)}</dd>
        </div>
        <div>
          <dt>cel</dt>
          <dd className="kierunek-wzrost">{cenaZLiczby(s.target1)}</dd>
        </div>
        <div>
          <dt>zamknij najpóźniej</dt>
          <dd>{czas(s.close_by, strefa)}</dd>
        </div>
      </dl>
      {id ? <Link href={`/aktywa/${id}`}>Plan krok po kroku: {s.asset}</Link> : null}
    </li>
  );
}

function TabelaTypow({ t }: { t: SignalsNow }) {
  const min = t.min_signals;
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Tabela typów sygnałów, przewijana">
      <Tabela data-testid="tabela-typow">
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
      </Tabela>
    </section>
  );
}

function wniosekSygnalow(t: SignalsNow): string {
  const kierunek =
    t.signals.length === 1 ? "1 sygnał kierunku" : `${t.signals.length} sygnały kierunku`;
  const carry = t.carry.length === 1 ? "1 sygnał carry" : `${t.carry.length} sygnały carry`;
  if (t.signals.length > 0 || t.carry.length > 0) {
    const czesci = [t.signals.length > 0 ? kierunek : null, t.carry.length > 0 ? carry : null];
    return `Teraz: ${czesci.filter(Boolean).join(" i ")}. Każdy ma pewność co najmniej 60% i dodatni oczekiwany wynik po kosztach.`;
  }
  if (t.carry_type && t.carry_type.status !== "wyłączony") {
    return "Teraz nie ma otwartych sygnałów. Sygnały kierunku (kup albo sprzedaj) nie mają przewagi; carry ma przewagę w teście i czeka na moment z pewnością co najmniej 60%.";
  }
  return t.enabled_types === 0
    ? "Teraz nie ma sygnałów: żaden typ sygnału nie ma potwierdzonej przewagi, więc aplikacja milczy zamiast zgadywać."
    : "Teraz nie ma sygnałów: model nie widzi dziś żadnej waluty z pewnością co najmniej 60%.";
}

const STAN_CARRY = {
  open: "otwarty",
  closed: "zamknięty po 7 dniach",
  invalidated: "nierozliczony (brak danych)",
} as const;

function Brak() {
  return <span className="drugorzedny">—</span>;
}

type Strona = "long" | "short";

/** Strony nóg w rozliczonych decyzjach: H1 ma obie, H2 (S18) same shorty, H3 (S20) same
 *  longi, więc tabela nie ma pustej kolumny. */
function strony(h: ShadowMode["hypotheses"][number]): Strona[] {
  return (["long", "short"] as const).filter((s) =>
    h.recent.some((w) => w.legs.some((g) => g.side === s)),
  );
}

function naglowekStrony(s: Strona, obie: boolean): string {
  if (obie) return s === "long" ? "Noga long" : "Noga short";
  return s === "long" ? "Long" : "Short";
}

function TrybCienia({ c, strefa }: { c: ShadowMode; strefa: string }) {
  return (
    <>
      <p className="drugorzedny" data-testid="cien-opis">
        {c.note} Pierwsza preregistracja z {dataDnia(c.preregistered)}; dziś hipotez {c.family},
        każda testowana na poziomie istotności {procent(c.alpha, 1)} (poprawka na liczbę hipotez:
        łącznie {procent(c.alpha * c.family, 0)} dla całej rodziny).
      </p>
      {!c.available ? (
        <p className="drugorzedny" data-testid="cien-niedostepny">
          Dziennik trybu cienia jest chwilowo niedostępny; wynik obserwacji wróci przy następnym
          odświeżeniu. Sygnały i prognozy działają dalej.
        </p>
      ) : null}
      <ul className="stos" data-testid="cien-hipotezy">
        {c.hypotheses.map((h) => (
          <li key={h.hypothesis} className="karta stos">
            <p className="etykieta-karty">{h.title}</p>
            {h.settled > 0 && h.since && h.status !== "nieuruchomiona" ? (
              <div className="miara-cienia">
                <Pierscien ile={h.hits} razem={h.settled} />
                <strong>
                  {h.hits} / {h.settled}
                </strong>{" "}
                trafione decyzje
              </div>
            ) : null}
            <p>
              <Zdania tekst={cienSlowami(h, strefa)} />
            </p>
            {h.recent.length > 0 ? (
              // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
              <section className="przewijanie" tabIndex={0} aria-label="Decyzje w cieniu">
                <Tabela data-testid="tabela-cienia">
                  <caption>
                    Rozliczone decyzje od najnowszej; wynik po kosztach. To nie były sygnały.
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Decyzja</th>
                      {strony(h).map((s) => (
                        <th key={s} scope="col">
                          {naglowekStrony(s, strony(h).length === 2)}
                        </th>
                      ))}
                      <th scope="col">Stan</th>
                      <th scope="col">Wynik</th>
                    </tr>
                  </thead>
                  <tbody>
                    {h.recent.map((w) => (
                      <tr key={w.made_at}>
                        <th scope="row">{czas(w.made_at, strefa)}</th>
                        {strony(h).map((s) => (
                          <td key={s}>
                            {w.legs
                              .filter((g) => g.side === s)
                              .map((g) => g.asset)
                              .join(", ")}
                          </td>
                        ))}
                        <td>{STAN_CIENIA[w.status]}</td>
                        <td>
                          <WynikTygodnia net={w.net} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </Tabela>
              </section>
            ) : null}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Dziennik kontraktów z datą wygaśnięcia (S26b): sygnały zapisane przed faktem i wyniki. */
function DziennikKwartalny({ d, strefa }: { d: QuarterlyLedger; strefa: string }) {
  return (
    <>
      <p className="drugorzedny" data-testid="kwartalny-opis">
        {d.note}
      </p>
      {!d.available ? (
        <p className="drugorzedny" data-testid="kwartalny-niedostepny">
          Dziennik jest chwilowo niedostępny; wpisy wrócą przy następnym odświeżeniu.
        </p>
      ) : (
        <p data-testid="kwartalny-podsumowanie">
          <Zdania tekst={dziennikKwartalnySlowami(d)} />
        </p>
      )}
      {d.entries.length > 0 ? (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Wpisy dziennika kontraktów">
          <Tabela data-testid="tabela-kwartalna">
            <caption>Wpisy od najnowszego; wynik po kosztach na nominał jednej nogi.</caption>
            <thead>
              <tr>
                <th scope="col">Zapis</th>
                <th scope="col">Kontrakt</th>
                <th scope="col">Zamknięte przy wejściu</th>
                <th scope="col">Wygasa</th>
                <th scope="col">Stan</th>
                <th scope="col">Wynik</th>
              </tr>
            </thead>
            <tbody>
              {d.entries.map((e) => (
                <tr key={`${e.exchange}-${e.contract}`}>
                  <td>{czas(e.recorded_at, strefa)}</td>
                  <th scope="row">
                    {e.contract} ({e.exchange === "deribit" ? "Deribit" : "Binance"})
                  </th>
                  <td className="liczby">
                    {procent(e.locked, 2)} ({procent(e.annual, 1)} rocznie)
                  </td>
                  <td>{czas(e.expiry, strefa)}</td>
                  <td>{STAN_KWARTALNY[e.status]}</td>
                  <td className="liczby">
                    {e.realized === null || e.realized === undefined ? (
                      <Brak />
                    ) : (
                      procent(e.realized, 2)
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      ) : null}
    </>
  );
}

export default async function Sygnaly() {
  const [teraz, dziennik, aktywa, przeglad, cien, kwartalny] = await Promise.all([
    pobierzSygnaly(),
    pobierzDziennikSygnalow(),
    pobierzAktywa(),
    pobierzPrzeglad(),
    pobierzTrybCienia(),
    pobierzDziennikKwartalny(),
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
        <div data-widok="sygnaly" className="kino-tresc">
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
      <div data-widok="sygnaly" className="kino-tresc">
        <Naglowek>
          <nav className="liczniki" aria-label="Sygnały według rodzaju">
            <a href="#teraz-tytul">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="m3 17 6-7 5 4 7-9m-7 0h7v7" />
              </svg>
              Kierunek<strong>{t.signals.length}</strong>
            </a>
            <a href="#kwartalne-tytul">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <rect x="3" y="5" width="18" height="16" rx="3" />
                <path d="M7 3v5m10-5v5M3 11h18m-13 5h3" />
              </svg>
              Kontrakty<strong>{t.quarterly.filter((q) => q.signal).length}</strong>
            </a>
            <a href="#carry-tytul">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M3 7h17l-4-4M21 17H4l4 4" />
              </svg>
              Carry<strong>{t.carry.length}</strong>
            </a>
          </nav>
          <p className="kino-lead" data-testid="sygnaly-wniosek">
            {wniosekSygnalow(t)}
          </p>
          <p className="kino-drugorzedny">
            Następne sprawdzenie: <strong>{czas(t.next_check, strefa)}</strong>.
          </p>
          {t.note ? (
            <details className="objasnienia">
              <summary>Jak czytać sygnały</summary>
              <p>{t.note}</p>
            </details>
          ) : null}
        </Naglowek>
        <Spis
          sekcje={[
            ["teraz-tytul", "Teraz"],
            ["kwartalne-tytul", "Kontrakty"],
            ["carry-tytul", "Carry"],
            ["dziennik-tytul", "Dziennik"],
            ["kwartalny-tytul", "Rozliczenia"],
            ["cien-tytul", "Tryb cienia"],
            ["badania-tytul", "Badania"],
            ["typy-tytul", "Typy"],
          ]}
        />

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

        <section className="kino-panel stos" data-kino-panel aria-labelledby="kwartalne-tytul">
          <h2 id="kwartalne-tytul" className="kino-h3">
            Kontrakty z datą wygaśnięcia
          </h2>
          <details className="objasnienia">
            <summary>Jak działa kontrakt z datą wygaśnięcia?</summary>
            <p className="drugorzedny">
              Kupujesz walutę na spot i sprzedajesz kontrakt z datą wygaśnięcia na tę samą ilość
              (Binance) albo tę samą wartość w USD (Deribit). Ruch ceny się znosi, a w dniu
              wygaśnięcia kontrakt rozlicza się po średniej indeksu z ostatnich 30 minut; w tym
              oknie sprzedajesz spot (na Deribit 95%, resztę po rozliczeniu), więc zysk z premii
              jest znany przy wejściu. Sygnał tylko przy premii po kosztach co najmniej 5% w skali
              roku.
            </p>
          </details>
          {t.quarterly.length === 0 ? (
            <p className="drugorzedny" data-testid="kwartalne-brak-danych">
              Brak świeżych cen kontraktów z datą wygaśnięcia z Binance i Deribit.
            </p>
          ) : (
            <ul className="stos" data-testid="kwartalne-teraz">
              {t.quarterly.map((q) =>
                q.signal ? (
                  <li key={q.contract} className="karta stos-maly" data-testid="karta-kwartalna">
                    <p className="etykieta-karty">
                      {q.asset}: kup spot, sprzedaj {q.contract} ({GIELDA_KWARTALNA[q.exchange]}) ·
                      zysk <span className="liczby">{procent(q.locked, 2)}</span>
                    </p>
                    <Kontrakt q={q} strefa={strefa} />
                    <details className="objasnienia">
                      <summary>Plan krok po kroku</summary>
                      <ol className="stos-maly">
                        {krokiKwartalne(q, strefa).map((k) => (
                          <li key={k}>{k}</li>
                        ))}
                      </ol>
                    </details>
                  </li>
                ) : (
                  <li key={q.contract} className="drugorzedny" data-testid="kwartalny-brak">
                    {kwartalnyBrak(q)}
                  </li>
                ),
              )}
            </ul>
          )}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="carry-tytul">
          <h2 id="carry-tytul" className="kino-h3">
            Carry teraz
          </h2>
          <details className="objasnienia">
            <summary>Na czym polega carry?</summary>
            <p className="drugorzedny">
              Carry nie zgaduje kierunku ceny: kupujesz walutę na spot i sprzedajesz kontrakt
              wieczysty na tę samą ilość, więc ruch ceny się znosi, a zarabiasz funding, gdy jest
              dodatni (płacą go wtedy kupujący kontrakt). Model wskazuje chwile, gdy po kosztach
              wychodzi na plus.
            </p>
          </details>
          {t.carry_type ? (
            <>
              <p data-testid="carry-typ">
                Status: {STATUS_TYPU[t.carry_type.status]}
                {t.carry_type.status === "wyłączony"
                  ? ` (${t.carry_type.disabled_reasons.map((r) => POWODY[r]).join("; ")})`
                  : ""}
                . {carryTypSlowami(t.carry_type, t.min_signals)}
              </p>
              <details className="objasnienia">
                <summary>Historia i trening modelu</summary>
                <p className="drugorzedny" data-testid="carry-lata">
                  {carryLataSlowami(t.carry_type, t.min_signals)}{" "}
                  {carryNaZywo(t.carry_type, t.min_signals)}
                </p>
                <p className="drugorzedny" data-testid="carry-trening">
                  {carryTreningSlowami(t.carry_type, t.min_signals)}
                </p>
              </details>
            </>
          ) : null}
          {t.carry.length > 0 ? (
            <ul className="stos" data-testid="carry-teraz">
              {t.carry.map((c) => (
                <li key={c.signal_id} className="karta stos-maly" data-testid="karta-carry">
                  <p className="etykieta-karty">
                    Carry {c.asset} · pewność{" "}
                    <span className="liczby">{procent(c.confidence, 0)}</span>
                    {c.type_status === "testowy" ? ` · typ testowy: ${OPIS_TESTOWEGO}` : ""}
                  </p>
                  <ol className="stos-maly">
                    {krokiCarry(c, strefa, t.as_of).map((k) => (
                      <li key={k}>{k}</li>
                    ))}
                  </ol>
                  {idAktywa.get(c.asset) ? (
                    <Link href={`/aktywa/${idAktywa.get(c.asset)}`}>Strona {c.asset}</Link>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="drugorzedny" data-testid="carry-brak">
              {t.carry_type?.status === "wyłączony"
                ? "Brak sygnałów carry: typ jest wyłączony, więc model nie wydaje sygnałów, dopóki przewaga nie wróci w nowym teście."
                : "Brak otwartych sygnałów carry. Model sprawdza to co 8 godzin (00:00, 08:00 i 16:00 UTC)."}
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
            <div data-testid="sygnaly-wynik" className="wynik-dziennika">
              <p>
                Rozliczonych sygnałów:{" "}
                <span className="liczby">
                  {d.settled}
                  <span className="tylko-czytnik">, </span>
                </span>
              </p>
              <p>
                trafione (cel przed stopem):{" "}
                <span className="liczby">
                  {procent(d.hit_rate ?? 0, 0)}
                  <span className="tylko-czytnik">. </span>
                </span>
              </p>
              <p>
                Średni wynik jednej transakcji po kosztach (prowizja i poślizg):{" "}
                <span>
                  <Wynik net={d.mean_net} />
                  <span className="tylko-czytnik">.</span>
                </span>
              </p>
            </div>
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
              <Tabela data-testid="tabela-dziennika">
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
              </Tabela>
            </section>
          ) : null}
          {d && d.carry.length > 0 ? (
            // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
            <section className="przewijanie" tabIndex={0} aria-label="Dziennik carry, przewijany">
              <Tabela data-testid="tabela-carry">
                <caption>
                  Sygnały carry od najnowszego; wynik po kosztach zleceń z limitem, na nominał
                  jednej nogi.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Chwila</th>
                    <th scope="col">Waluta</th>
                    <th scope="col">Pewność</th>
                    <th scope="col">Stan</th>
                    <th scope="col">Wynik</th>
                  </tr>
                </thead>
                <tbody>
                  {d.carry.map((c) => (
                    <tr key={c.signal_id}>
                      <td>{czas(c.as_of, strefa)}</td>
                      <th scope="row">{c.asset}</th>
                      <td className="liczby">{procent(c.confidence, 0)}</td>
                      <td>{STAN_CARRY[c.status]}</td>
                      <td className="liczby">
                        {c.net === null || c.net === undefined ? <Brak /> : procent(c.net, 2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            </section>
          ) : null}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="kwartalny-tytul">
          <h2 id="kwartalny-tytul" className="kino-h3">
            Dziennik: kontrakty z datą wygaśnięcia
          </h2>
          {!kwartalny.ok ? (
            <StanBledu blad={kwartalny.blad} sekcja="Dziennik kontraktów z datą wygaśnięcia" />
          ) : (
            <DziennikKwartalny d={kwartalny.data} strefa={strefa} />
          )}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="cien-tytul">
          <h2 id="cien-tytul" className="kino-h3">
            Tryb cienia: hipotezy w obserwacji
          </h2>
          {!cien.ok ? (
            <StanBledu blad={cien.blad} sekcja="Tryb cienia" />
          ) : (
            <TrybCienia c={cien.data} strefa={strefa} />
          )}
        </section>

        <section className="kino-panel stos" data-kino-panel aria-labelledby="badania-tytul">
          <h2 id="badania-tytul" className="kino-h3">
            Co sprawdziliśmy
          </h2>
          <p className="drugorzedny" data-testid="badania-opis">
            Każdy pomysł na sygnał najpierw zapisujemy razem z warunkiem zaliczenia, a dopiero potem
            liczymy wynik na danych, których model nie widział, po kosztach. Pomysł, który nie
            przejdzie, nie daje sygnału, nawet gdy wygląda obiecująco.
          </p>
          <ul className="stos" data-testid="badania">
            {BADANIA.map((b) => (
              <li key={b.krok} className="karta stos-maly" data-testid="karta-badania">
                <p className="etykieta-karty">
                  {b.krok} · {b.tytul}
                </p>
                <p>
                  <Zdania tekst={b.wynik} />
                </p>
                <details className="objasnienia">
                  <summary>Co badano</summary>
                  <p className="drugorzedny">
                    <Zdania tekst={b.co} />
                  </p>
                </details>
                <details className="objasnienia">
                  <summary>Źródło wyniku</summary>
                  <p className="drugorzedny">Raport: {b.raport}</p>
                </details>
              </li>
            ))}
          </ul>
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
