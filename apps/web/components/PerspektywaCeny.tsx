import { Podpowiedz } from "@/components/Podpowiedz";
import { OPIS_WERDYKTU, rezim, WERDYKT } from "@/lib/etykiety";
import { cenaZLiczby, liczba, procent, szansa } from "@/lib/format";
import {
  analogie,
  OKNO_ZMIENNOSCI,
  perspektywa,
  rezimZPewnoscia,
  ryzykoKwotowo,
  type Szansa,
  sigma24h,
  zmiennoscWzgledna,
} from "@/lib/scenariusze";
import type { Assessment, Evidence } from "@/lib/typy";

function zapisSzansy(s: Szansa): string {
  if (s.rodzaj === "liczba") return szansa(s.p);
  return s.rodzaj === "mniej_niz" ? `mniej niż ${szansa(s.granica)}` : `ponad ${szansa(s.granica)}`;
}

function kotwica(dowody: Evidence[], nazwa: string): Evidence | undefined {
  return dowody.find((d) => d.agent.name === nazwa && d.status === "active");
}

/** Krotność słownie: „1,8 raza”. */
const razy = (x: number) => `${liczba(x, 1)} raza`;

/**
 * „Co może się stać w ciągu 24 h” (poprawki interfejsu 10.12.2026, punkt 5): skalibrowane
 * informacje procentowe na pierwszym planie, każda z API i z jednym zdaniem po ludzku. Liczby
 * liczy `lib/scenariusze.ts` (metody: docs/praca/metody.md). Kierunek („brak przewagi”) zostaje
 * jako jedno zdanie, nie największy element strony. Brak danych dla kafla = kafel nie powstaje.
 */
export function PerspektywaCeny({
  symbol,
  ocena,
  zamkniecie,
  dowody,
  zamknieciaDzienne,
}: {
  symbol: string;
  ocena: Assessment;
  /** cena z chwili oceny (zamknięcie świecy kończącej się w `as_of`); `null` = brak ceny */
  zamkniecie: number | null;
  dowody: Evidence[];
  zamknieciaDzienne: number[];
}) {
  const q = ocena.quantiles;
  const p = q && zamkniecie !== null ? perspektywa(zamkniecie, q) : null;
  const ryzyko = kotwica(dowody, "risk");
  const sigma = sigma24h(ryzyko);
  const zm = sigma === null ? null : zmiennoscWzgledna(sigma, zamknieciaDzienne);
  const kw = ryzykoKwotowo(ryzyko);
  const rz = rezimZPewnoscia(kotwica(dowody, "regime"));
  const an = analogie(kotwica(dowody, "historical"));
  const k = ocena.direction;
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="perspektywa-tytul"
      data-testid="perspektywa"
    >
      <h2 id="perspektywa-tytul" className="kino-h3">
        Co może się stać w ciągu 24 h
      </h2>
      {p ? (
        <p className="kino-lead" data-testid="perspektywa-zakres">
          Za 24 h cena {symbol} najpewniej (w 8 na 10 przypadków) będzie między{" "}
          <strong className="liczby">{cenaZLiczby(p.cenaOd)}</strong> a{" "}
          <strong className="liczby">{cenaZLiczby(p.cenaDo)}</strong> USDT.{" "}
          <Podpowiedz tresc="Według modelu, z rozkładu możliwych zmian ceny w 24 h z oceny łącznej. To rozkład możliwości, a nie pewna prognoza." />
        </p>
      ) : (
        <p className="drugorzedny">
          Zakres ceny pojawi się razem z aktualną oceną i ceną z chwili oceny.
        </p>
      )}
      <dl className="kino-perspektywa">
        {p ? (
          <>
            <div data-testid="perspektywa-spadek">
              <dt>Szansa spadku o więcej niż {procent(p.prog, 0)}</dt>
              <dd className="liczby kierunek-spadek">
                <span aria-hidden="true">▼ </span>
                {zapisSzansy(p.spadek)}
              </dd>
            </div>
            <div data-testid="perspektywa-wzrost">
              <dt>Szansa wzrostu o więcej niż {procent(p.prog, 0)}</dt>
              <dd className="liczby kierunek-wzrost">
                <span aria-hidden="true">▲ </span>
                {zapisSzansy(p.wzrost)}
              </dd>
            </div>
          </>
        ) : null}
        {zm ? (
          <div data-testid="perspektywa-zmiennosc">
            <dt>Wahania ceny</dt>
            <dd>
              <span className="liczby">
                {zm.krotnosc >= 1 ? razy(zm.krotnosc) : razy(1 / zm.krotnosc)}
              </span>{" "}
              {zm.krotnosc >= 1 ? "większe niż zwykle" : "mniejsze niż zwykle"}
            </dd>
            <dd className="drugorzedny">
              większe niż w <span className="liczby">{procent(zm.percentyl, 0)}</span> okresów{" "}
              {OKNO_ZMIENNOSCI}-dniowych z ostatnich {zm.dni} dni
            </dd>
          </div>
        ) : null}
        {rz ? (
          <div data-testid="perspektywa-rezim">
            <dt>Stan rynku</dt>
            <dd>{rezim(rz.rezim).replace(/^./, (c) => c.toUpperCase())}</dd>
            <dd className="drugorzedny">
              pewność modelu <span className="liczby">{procent(rz.pewnosc, 0)}</span>
            </dd>
          </div>
        ) : null}
        {kw ? (
          <div data-testid="perspektywa-ryzyko">
            <dt>Zły dzień przy {liczba(kw.kapital, 0, true)} USDT</dt>
            <dd>
              strata ponad <span className="liczby">{liczba(kw.var95, 0, true)}</span> USDT
            </dd>
            <dd className="drugorzedny">
              zdarza się mniej więcej 1 dzień na 20; średnio w takich dniach{" "}
              <span className="liczby">{liczba(kw.cvar95, 0, true)}</span> USDT
            </dd>
          </div>
        ) : null}
        {an ? (
          <div data-testid="perspektywa-analogie">
            <dt>{an.k} najbardziej podobnych sytuacji z historii</dt>
            <dd>
              po 24 h wzrost w <span className="liczby">{liczba(an.wzrosty, 0)}</span>, spadek w{" "}
              <span className="liczby">{liczba(an.spadki, 0)}</span>
            </dd>
            {an.mediana !== null ? (
              <dd className="drugorzedny">
                typowa zmiana (mediana):{" "}
                <span className="liczby">
                  {an.mediana > 0 ? "+" : ""}
                  {procent(an.mediana, 1)}
                </span>
              </dd>
            ) : null}
          </div>
        ) : null}
      </dl>
      {k ? (
        <p data-testid="perspektywa-kierunek">
          Kierunek:{" "}
          <span className={WERDYKT[k].klasa}>
            {WERDYKT[k].znak} {WERDYKT[k].tekst}
          </span>
          .{" "}
          {k === "no_edge"
            ? "Sprawdziliśmy na historii: modele nie przewidują, czy cena za 24 h będzie wyższa, lepiej niż zwykła częstość wzrostów. Dlatego nie wskazujemy strony, a pokazujemy zakres i ryzyko."
            : "Ta strona ma przewagę sprawdzoną na historii, ale to nadal prawdopodobieństwo, a nie pewność."}{" "}
          <Podpowiedz tresc={OPIS_WERDYKTU} />
        </p>
      ) : null}
      <details className="szczegoly-zaawansowane">
        <summary>Szczegóły dla zaawansowanych</summary>
        <ul className="lista drugorzedny">
          <li>
            Zakres 8 na 10 i szanse ruchu o więcej niż 5%: kwantyle zwrotu logarytmicznego oceny
            łącznej (5, 25, 50, 75, 95%) z interpolacją liniową między nimi; poza 5% i 95% podajemy
            tylko granicę.
            {q ? (
              <>
                {" "}
                Kwantyle:{" "}
                <span className="liczby">
                  {[q.q05, q.q25, q.q50, q.q75, q.q95].map((x) => liczba(x, 4)).join(" · ")}
                </span>
                .
              </>
            ) : null}
          </li>
          {zm && sigma !== null ? (
            <li>
              Wahania: prognoza odchylenia zwrotu 24 h agenta Ryzyko (GARCH,{" "}
              <span className="liczby">{procent(sigma, 2)}</span>) wobec mediany zmienności dziennej
              w {zm.okna} oknach {OKNO_ZMIENNOSCI}-dniowych ze świec dziennych.
            </li>
          ) : null}
          {rz ? <li>Stan rynku: filtr ukrytych stanów (HMM) agenta „Stan rynku”.</li> : null}
          {kw ? (
            <li>
              Zły dzień: VaR 95% (strata przekroczona w 5% dni) i CVaR 95% (średnia strata w tych
              dniach) agenta Ryzyko, przeliczone na stratę przy 1000 USDT.
            </li>
          ) : null}
          {an ? (
            <li>
              Podobne sytuacje: k najbliższych sąsiadów agenta Historyczny w bibliotece sytuacji,
              których wynik był znany przed chwilą oceny.
            </li>
          ) : null}
        </ul>
      </details>
    </section>
  );
}
