import { Podpowiedz } from "@/components/Podpowiedz";
import { OPIS_WERDYKTU, rezim, WERDYKT } from "@/lib/etykiety";
import { cenaZLiczby, liczba, procent, szansa } from "@/lib/format";
import { analogie, rezimRozpoznany, ryzykoKwotowo, zakresCeny } from "@/lib/scenariusze";
import { dataDnia } from "@/lib/sygnaly";
import type { Assessment, Chance, Evidence, Outlook } from "@/lib/typy";

/** Szansa z API: liczba albo granica tam, gdzie test nie potwierdził liczby (S27d). */
function zapisSzansy(s: Chance): string {
  if (s.kind === "value") return szansa(s.p);
  return s.kind === "below" ? `mniej niż ${szansa(s.p)}` : `ponad ${szansa(s.p)}`;
}

function kotwica(dowody: Evidence[], nazwa: string): Evidence | undefined {
  return dowody.find((d) => d.agent.name === nazwa && d.status === "active");
}

/** Krotność słownie: „1,8 raza”. */
const razy = (x: number) => `${liczba(x, 1)} raza`;

/** Wynik testu panelu na prawdziwych cenach (S27d), jednym zdaniem. */
function opisTestu(c: NonNullable<Outlook["checked"]>): string {
  return (
    `Sprawdzone na ${c.pairs} parach w okresie ${dataDnia(c.period_from)}–${dataDnia(c.period_to)}: ` +
    `zakres obejmował ${procent(c.range_80_coverage, 1)} przypadków (o każdej godzinie i przy ` +
    `różnych wahaniach ${procent(c.range_80_bucket_min, 1)}–` +
    `${procent(c.range_80_bucket_max, 1)}), a podane liczby szans myliły się najwyżej o ` +
    `${liczba(100 * c.chance_max_abs_error, 1)} pkt.`
  );
}

/**
 * „Co może się stać w ciągu 24 h” (poprawki interfejsu 10.12.2026, punkt 5): skalibrowane
 * informacje procentowe na pierwszym planie, każda z API i z jednym zdaniem po ludzku. Zakres,
 * szanse i wahania liczy API (`/outlook`, metody: docs/praca/metody.md, 6b); panel przelicza
 * tylko jednostki (`lib/scenariusze.ts`). Kierunek („brak przewagi”) zostaje
 * jako jedno zdanie, nie największy element strony. Brak danych dla kafla = kafel nie powstaje.
 */
export function PerspektywaCeny({
  symbol,
  ocena,
  zamkniecie,
  dowody,
  perspektywa,
}: {
  symbol: string;
  ocena: Assessment;
  /** cena z chwili oceny (zamknięcie świecy kończącej się w `as_of`); `null` = brak ceny */
  zamkniecie: number | null;
  dowody: Evidence[];
  /** `GET /v1/assets/{id}/outlook` tej samej oceny; `null` = brak (błąd albo inna ocena) */
  perspektywa: Outlook | null;
}) {
  const pp = perspektywa?.assessment_id === ocena.assessment_id ? perspektywa : null;
  const zakres = pp?.range_80 && zamkniecie !== null ? zakresCeny(zamkniecie, pp.range_80) : null;
  const zm = pp?.volatility ?? null;
  const kw = ryzykoKwotowo(kotwica(dowody, "risk"));
  const rz = rezimRozpoznany(kotwica(dowody, "regime"));
  const an = analogie(kotwica(dowody, "historical"));
  const k = ocena.direction;
  const q = ocena.quantiles;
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
      {zakres ? (
        <p className="kino-lead" data-testid="perspektywa-zakres">
          Za 24 h cena {symbol} najpewniej (w 8 na 10 przypadków) będzie między{" "}
          <strong className="liczby">{cenaZLiczby(zakres.od)}</strong> a{" "}
          <strong className="liczby">{cenaZLiczby(zakres.do)}</strong> USDT.{" "}
          <Podpowiedz
            tresc={`Z prognozy wahań agenta Ryzyko i z tego, jak zmieniała się cena przy podobnych wahaniach. ${pp?.checked ? opisTestu(pp.checked) : ""} To rozkład możliwości, a nie pewna prognoza.`}
          />
        </p>
      ) : pp?.chances_hidden === "macro" ? (
        <p className="drugorzedny" data-testid="perspektywa-zakres-makro">
          W ciągu 24 h publikacja danych FOMC albo CPI: w takie dni zakres ceny obejmował w teście
          wyraźnie rzadziej niż 8 na 10 przypadków, więc go nie podajemy.
        </p>
      ) : (
        <p className="drugorzedny">
          Zakres ceny pojawi się, gdy będzie aktualna prognoza wahań agenta Ryzyko, cena z chwili
          oceny i co najmniej 30 dni świec godzinowych.
        </p>
      )}
      <dl className="kino-perspektywa">
        {pp?.drop && pp.rise ? (
          <>
            <div data-testid="perspektywa-spadek">
              <dt>Szansa spadku o więcej niż {procent(pp.move_threshold, 0)}</dt>
              <dd className="liczby kierunek-spadek">
                <span aria-hidden="true">▼ </span>
                {zapisSzansy(pp.drop)}
              </dd>
            </div>
            <div data-testid="perspektywa-wzrost">
              <dt>Szansa wzrostu o więcej niż {procent(pp.move_threshold, 0)}</dt>
              <dd className="liczby kierunek-wzrost">
                <span aria-hidden="true">▲ </span>
                {zapisSzansy(pp.rise)}
              </dd>
            </div>
          </>
        ) : pp?.chances_hidden === "macro" ? (
          <div data-testid="perspektywa-szanse-makro">
            <dt>Szanse ruchu o więcej niż {procent(pp.move_threshold, 0)}</dt>
            <dd className="drugorzedny">
              w ciągu 24 h publikacja danych FOMC albo CPI: w takie dni szanse były w teście
              wyraźnie niższe od prognozy, więc ich nie podajemy
            </dd>
          </div>
        ) : null}
        {zm ? (
          <div data-testid="perspektywa-zmiennosc">
            <dt>Wahania ceny</dt>
            <dd>
              <span className="liczby">{zm.ratio >= 1 ? razy(zm.ratio) : razy(1 / zm.ratio)}</span>{" "}
              {/* S27 (weryfikacja 19.12.2026): „zwykle” bez okresu kłóciło się z prognozami,
                  które porównują z ostatnimi 30 dniami; tu okres podany wprost */}
              {zm.ratio >= 1 ? "większe" : "mniejsze"} niż typowo w ostatnich {zm.days} dniach
            </dd>
            <dd className="drugorzedny">
              większe niż w <span className="liczby">{procent(zm.percentile, 0)}</span> okresów{" "}
              {zm.window_days}-dniowych z ostatnich {zm.days} dni
            </dd>
          </div>
        ) : null}
        {rz ? (
          <div data-testid="perspektywa-rezim">
            <dt>Stan rynku</dt>
            <dd>{rezim(rz.rezim).replace(/^./, (c) => c.toUpperCase())}</dd>
            {/* audyt 19.12.2026 (C2, decyzja S46): prawdopodobieństwo stanu z filtra HMM nie ma
                sprawdzonej trafności, więc bez liczby (warunek właściciela: nic fałszywego) */}
            <dd className="drugorzedny">
              według modelu statystycznego; jego trafności nie sprawdzaliśmy, więc bez procentu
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
            {an.przewaga ? (
              <dd>
                po 24 h wzrost w <span className="liczby">{liczba(an.wzrosty, 0)}</span>, spadek w{" "}
                <span className="liczby">{liczba(an.spadki, 0)}</span>
              </dd>
            ) : (
              <dd data-testid="analogie-bez-przewagi">
                agent oparty na podobnych sytuacjach nie zgaduje kierunku lepiej niż zwykła częstość
                wzrostów, więc bez liczby
              </dd>
            )}
            {an.przewaga && an.mediana !== null ? (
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
            Zakres 8 na 10 i szanse ruchu o więcej niż 5%: zmiana ceny w 24 h dzielona przez
            prognozę wahań agenta Ryzyko, zmierzona osobno dla każdej godziny dnia i przy spokojnym
            i burzliwym rynku (20 par, Binance), szanse dodatkowo wyrównane do częstości z historii.
            Liczbę szansy podajemy od 3% do 12,5%; poniżej tylko „mniej niż 3%”, a od 12,5% tylko
            granicę („ponad 10%” albo „ponad 5%”), bo tam test nie potwierdził liczby. W dni z
            publikacją FOMC albo CPI nie podajemy ani zakresu, ani szans (liczy API).
            {pp?.checked ? <> {opisTestu(pp.checked)}</> : null}
            {q ? (
              <>
                {" "}
                Kwantyle oceny łącznej:{" "}
                <span className="liczby">
                  {[q.q05, q.q25, q.q50, q.q75, q.q95].map((x) => liczba(x, 4)).join(" · ")}
                </span>
                .
              </>
            ) : null}
          </li>
          {zm ? (
            <li>
              Wahania: prognoza odchylenia zwrotu 24 h agenta Ryzyko (GARCH,{" "}
              <span className="liczby">{procent(zm.sigma_24h, 2)}</span>) wobec mediany zmienności
              dziennej (<span className="liczby">{procent(zm.norm, 2)}</span>) w {zm.windows} oknach{" "}
              {zm.window_days}-dniowych ze świec dziennych.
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
